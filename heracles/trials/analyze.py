#!/usr/bin/env python3
"""Check complete game logs before scoring. One observation per opening."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random

import chess
import numpy as np
from scipy.stats import t

from build import OUT, digest
from grade import interval
from pairs import deck, limits


def audit_game(game, prefix, cfg, turns):
    board = chess.Board()
    for move in prefix:
        board.push_uci(move)
    period = cfg["period"]
    balances = [period, period]
    outcome = None
    for i, turn in enumerate(game["turns"]):
        assert i < 400 and not board.outcome(claim_draw=True)
        side = game["white"] ^ (i & 1)
        done = (len(prefix) + i) // 2
        if not cfg["nodes"]:
            assert turn["rem"] == balances[side]
            assert (turn["soft"], turn["hard"]) == limits(balances[side], done)
            assert turn["nodes"] > 0 and 0 <= turn["ticks"] <= turn["debit"]
            turns[side].append(turn)
            balances[side] -= turn["debit"]
            if balances[side] <= 0:
                outcome = "FLAG", side
                break
            if done % 40 == 39:
                balances[side] += period
        try:
            if not board.push_uci(turn["move"]):
                raise ValueError("null")
        except ValueError:
            outcome = "ILLEGAL", side
            break
    if outcome:
        assert i == len(game["turns"])-1
    else:
        end = board.outcome(claim_draw=True)
        if end:
            points = .5 if end.winner is None else int(end.winner == (game["white"] == 0))
            outcome = end.termination.name, points
        else:
            assert len(game["turns"]) == 400
            outcome = "CAP", .5
    assert outcome == (game["end"], game["score"])


def checked(name):
    path = OUT / "pairs" / name
    manifest = json.loads((path/"manifest.json").read_text())
    cfg = manifest["args"]
    assert cfg["run"] == name and manifest["chess"] == chess.__version__
    for file, sha in manifest["files"].items():
        assert digest(Path(file)) == sha, file
    rng = random.Random(manifest["seed"])
    openings = deck(cfg["deck"])
    files = sorted(path.glob("[0-9]*.json"))
    assert len(files) == len(openings) and len({r["family"] for r in openings}) == len(files)
    checksum = hashlib.sha256()
    rows = []
    turns = [[], []]
    for i, (file, opening) in enumerate(zip(files, openings, strict=True)):
        raw = file.read_bytes()
        checksum.update(raw)
        r = json.loads(raw)
        assert r["idx"] == i and r["cluster"] == opening["cluster"]
        assert r["prefix"] == opening["moves"][:10]
        first = rng.randrange(2)
        assert [g["white"] for g in r["games"]] == [first, 1-first]
        for game in r["games"]:
            audit_game(game, r["prefix"], cfg, turns)
        assert r["y"] == sum(g["score"] for g in r["games"])/2
        rows.append(r)
    return rows, cfg, turns, checksum.hexdigest()


def cost_draws(name, base, rng):
    """Jointly resample guest positions and the independent calibration pairs."""
    def ticks(arm):
        run = json.loads((OUT/arm/"trace-102400-56.json").read_text())
        results = run["guest"]
        assert all(r["nodes"] == 102400 for r in results)
        a = np.array([r["ticks"] for r in results])
        return np.r_[a[:32], a[32:].reshape(8,3).sum(1)]
    control, candidate = ticks(base), ticks(name)
    ix = np.c_[rng.integers(32, size=(10000,32)), rng.integers(32,40, size=(10000,8))]
    price = [json.loads(f.read_text())["y"] for f in sorted((OUT/"pairs/price").glob("[0-9]*.json"))]
    assert len(price) == 160
    slopes = 100*(rng.choice(price, (10000,len(price))).mean(1)-.5)/np.log(128000/81920)
    effect = 100*(np.mean(price)-.5)/np.log(128000/81920)*np.log(control.sum()/candidate.sum())
    return effect, slopes*np.log(control[ix].sum(1)/candidate[ix].sum(1))


def analyze(name):
    rows, cfg, turns, checksum = checked(name)
    x = np.array([r["y"] for r in rows])
    keys = [r["cluster"] for r in rows]
    n = len(rows)
    y = (x-.5)*100
    games = [g for r in rows for g in r["games"]]
    ends = Counter(g["end"] for g in games)
    se = y.std(ddof=1)/np.sqrt(n)
    ci = y.mean()+t.ppf([.025,.975], n-1)*se
    result = dict(games_sha256=checksum, engines=cfg["engines"], pairs=n,
                  counts=[int((x == v/4).sum()) for v in range(5)], margin=y.mean(),
                  se=se, ci=ci.tolist(), clusters=len(set(keys)), bootstrap=interval(y, keys),
                  pessimistic=y.mean()-25*ends["CAP"]/n, ends=ends,
                  plies=sum(len(g["turns"]) for g in games))
    if cfg["nodes"] == [102400,102400]:
        rng = np.random.default_rng(321217)
        cost, samples = cost_draws(*cfg["engines"], rng)
        adjusted = rng.choice(y, (10000,n)).mean(1) + samples
        result.update(speed_pp=cost, adjusted=y.mean()+cost, adjusted_se=adjusted.std(ddof=1),
                      adjusted_ci=np.percentile(adjusted, [2.5,97.5]).tolist())
    if not cfg["nodes"]:
        clock = []
        for side in turns:
            ticks = sum(r["debit"] for r in side)
            clock.append(dict(turns=len(side), ticks=ticks, nps=60*sum(r["nodes"] for r in side)/ticks,
                              depth=np.mean([r["depth"] for r in side]),
                              hard_stops=sum(r["ticks"] >= r["hard"] for r in side),
                              max_over=max(r["ticks"]-r["hard"] for r in side),
                              outside=max(r["debit"]-r["ticks"] for r in side),
                              minimum_left=min(r["rem"]-r["debit"] for r in side)))
        result["clock"] = clock
    text = json.dumps(result, indent=2)
    print(name, text, flush=True)
    (OUT/"pairs"/name/"summary.json").write_text(text+"\n")
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("runs", nargs="+")
    args = ap.parse_args()
    runs = [analyze(name) for name in args.runs]
    for run, name in zip(runs[1:], args.runs[1:]):
        if [r["prefix"] for r in run] == [r["prefix"] for r in runs[0]]:
            delta = np.array([100*(a["y"]-b["y"]) for a,b in zip(run,runs[0])])
            print(name, "minus", args.runs[0], delta.mean(), "paired SE",
                  delta.std(ddof=1)/np.sqrt(len(delta)), interval(delta, [r["cluster"] for r in run]))
