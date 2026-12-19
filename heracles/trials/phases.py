#!/usr/bin/env python3
"""Post-mortem on audited selection games. Never adjudicate or change a game.

Sample both colors at the same absolute game plies. Carry finished results
forward, so the comparison still contains every opening. Separately replace
the result by perfect conversion from the first five-man capture. Only this
entry has a known zero clock; don't treat later WDL probes as DTZ.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import chess
import chess.syzygy
import numpy as np

from build import OUT
from grade import interval
from judge import label, ledger

MARKS = (40, 80, 120, 160, 200)


def sample(run, tables):
    src = OUT / "pairs" / run
    summary = json.loads((src / "summary.json").read_text())
    files = sorted(src.glob("[0-9]*.json"))
    assert summary["pairs"] == len(files) == 96 and "clock" in summary
    assert not (summary["ends"].get("ILLEGAL") or summary["ends"].get("FLAG"))
    assert summary["games_sha256"] == hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest()
    games = []
    for file in files:
        pair = json.loads(file.read_text())
        for game in pair["games"]:
            board = chess.Board()
            moves = pair["prefix"] + [r["move"] for r in game["turns"]]
            entry = None
            for i, move in enumerate(moves, 1):
                board.push_uci(move)
                if entry is None and chess.popcount(board.occupied) == 5:
                    assert not board.halfmove_clock and not board.castling_rights
                    wdl = tables.probe_wdl(board)
                    if board.turn != (game["white"] == 0):
                        wdl = -wdl
                    entry = dict(ply=i, wdl=wdl, points=.5 + .5 * (int(wdl == 2) - int(wdl == -2)))
            # Even plies: white to move. No fresh FEN, keep full claim history.
            marks = [("sf", 15, "moves " + " ".join(moves[:n])) if n < len(moves) else None
                     for n in MARKS]
            games.append(dict(cluster=pair["cluster"], color=game["white"], marks=marks,
                              entry=entry, score=game["score"]))
    return summary, games


def report(run, summary, games, values):
    def estimate(scores):
        pairs = np.array(scores).reshape(-1, 2).mean(1) * 100
        return dict(points=round(float(pairs.mean()), 3),
                    ci=interval(pairs, [g["cluster"] for g in games[::2]]))

    curve = {}
    raw = [g["score"] for g in games]
    for j, n in enumerate(MARKS):
        scores = raw.copy()
        live = 0
        for i, g in enumerate(games):
            key = g["marks"][j]
            if key:
                live += 1
                _, white, _, _, tag = values[key]
                assert tag in ("wdl", "mate", "terminal")
                scores[i] = 1 - white if g["color"] else white
        curve[n] = dict(live=live, **estimate(np.array(scores) - .5))
    entries = [g for g in games if g["entry"]]
    matrix = Counter((g["entry"]["points"], g["score"]) for g in entries)
    exact = [g["entry"]["points"] if g["entry"] else g["score"] for g in games]
    result = dict(engines=summary["engines"], games_sha256=summary["games_sha256"],
                  sf15=curve, entries=len(entries),
                  wdl_by_result=[[matrix[e, r] for r in (0, .5, 1)] for e in (0, .5, 1)],
                  at_entry=estimate(np.array(exact)-.5), after_entry=estimate(np.subtract(raw, exact)),
                  final=estimate(np.array(raw)-.5))
    assert abs(result["final"]["points"] - summary["margin"]) < .001
    (OUT/"pairs"/run/"phases.json").write_text(json.dumps(result, indent=2)+"\n")
    print(run, result, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run")
    ap.add_argument("--tables", type=Path, default=Path("/home/corban/syzygy/3-4-5-wdl"))
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()
    with chess.syzygy.open_tablebase(args.tables) as tb:
        summary, games = sample(args.run, tb)
    keys = {k for g in games for k in g["marks"] if k}
    data = ledger()
    if keys - data.keys():
        spent = sum(k[:2] == ("sf", 15) for k in data)
        label(keys, args.workers, "phases-"+args.run, min(960, 10000-spent))
        data = ledger()
    report(args.run, summary, games, data)
