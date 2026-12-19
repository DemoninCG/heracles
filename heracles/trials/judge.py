#!/usr/bin/env python3
"""Separate cleared UCI searches for paired children. Append-only call ledger."""
import argparse
import json
import multiprocessing as mp
from multiprocessing.util import Finalize
from pathlib import Path
import random
import time

import chess
import chess.engine

from build import OUT, digest
from campaign import records

ENGINES = {
    "sf": Path("/home/corban/engines/stockfish/stockfish/stockfish-linux-x86-64-universal"),
    "pat": Path("/home/corban/chessmaster/eval/engines/patricia/patricia"),
    "dem": Path("/home/corban/chessmaster/eval/engines/demolito/demolito"),
}
LIVE = {}
LEDGER = OUT / "labels.jsonl"


def rate(task):
    who, depth, pos = task
    if pos.startswith("moves "):
        b = chess.Board()
        for mv in pos.split()[1:]:
            b.push_uci(mv)
    else:
        b = chess.Board(pos)
    assert b.is_valid(), pos
    terminal = b.outcome(claim_draw=True)
    if terminal:
        u = .5 if terminal.winner is None else int(terminal.winner == b.turn)
        return [*task, int(20000*(u-.5)), u, 0, 0, "terminal"]
    if who not in LIVE:
        engine = chess.engine.SimpleEngine.popen_uci(str(ENGINES[who]))
        Finalize(engine, engine.quit, exitpriority=1)
        config = {"Threads": 1, "Hash": 8}
        if who == "sf":
            config["UCI_ShowWDL"] = True
        if who == "dem":
            config["Contempt"] = 0
        engine.configure(config)
        LIVE[who] = engine
    engine = LIVE[who]
    info = engine.analyse(b, chess.engine.Limit(depth=depth), game=object(),
                          info=chess.engine.INFO_SCORE | chess.engine.INFO_BASIC)
    score = info["score"].relative
    cp = score.score(mate_score=10000)
    if score.is_mate():
        u, tag = int(cp > 0), "mate"
    elif "wdl" in info:
        u, tag = info["wdl"].relative.expectation(), "wdl"
    else:
        u, tag = 1 / (1 + 10 ** (-cp / 400)), "logistic"
    if info.get("upperbound") or info.get("lowerbound"):
        tag = "bound"
    return [*task, cp, u, info["depth"], info["nodes"], tag]


def ledger():
    if not LEDGER.exists():
        return {}
    return {tuple(x[:3]): x[3:] for x in map(json.loads, LEDGER.read_text().splitlines())}


def label(tasks, workers, batch, cap):
    before = ledger()
    jobs = sorted(set(tasks) - before.keys())
    assert len(jobs) <= cap and len(jobs) + len(before) <= 100000, (len(jobs), len(before))
    plan = OUT / (batch + "-calls.json")
    plan.write_text(json.dumps(dict(versions={who: digest(ENGINES[who]) for who in {x[0] for x in jobs}},
                                    planned=jobs)))
    tic = time.monotonic()
    print(batch, "new calls", len(jobs), flush=True)
    random.Random(321217).shuffle(jobs)
    with LEDGER.open("a", buffering=1) as f, mp.Pool(workers) as pool:
        for result in pool.imap_unordered(rate, jobs, chunksize=8):
            f.write(json.dumps(result) + "\n")
        pool.close()
        pool.join()
    print(batch, "elapsed %.1f s" % (time.monotonic() - tic), "ledger", len(ledger()), flush=True)


def sample():
    rng = random.Random(321217)
    rows = []
    for path in (OUT / "pilot.tsv", OUT / "Ref/train-200-1000-102400.tsv", OUT / "mine.tsv"):
        rows.extend(records(path))
    assert [r["R"][0] for r in rows] == list(range(1600))
    # Balance roots first, then draw visits without replacing duplicates.
    points, pairs, seen = [], [], set()
    for i in (0, 1):
        lists = []
        for row in rows:
            visits = [v for v in row["V"] if int(v[0]) == i]
            rng.shuffle(visits)
            lists.append((row["R"][0], visits))
        rng.shuffle(lists)
        count = 0
        for k in range(10):
            for idx, visits in lists:
                if k < len(visits) and count < 10000:
                    _, n, fen = visits[k]
                    key = tuple(fen.split()[:2])
                    if key in seen:
                        continue
                    seen.add(key)
                    points.append((idx, i, int(n), fen))
                    count += 1
        print("point stratum", i, count, flush=True)
    for row in rows:
        for d in row["D"]:
            pairs.append([row["R"][0], *d])
    data = dict(points=points, pairs=pairs)
    (OUT / "sample.json").write_text(json.dumps(data))
    print("frontier", len(pairs), flush=True)
    return data


def train(workers):
    data = sample()
    tasks = [(who, d, row[-1]) for row in data["points"] for who, d in (("pat", 6), ("sf", 8))]
    tasks.extend(("sf", 10, fen) for row in data["pairs"] for fen in row[-4:])
    label(tasks, workers, "training", 72000)
    scores = ledger()
    rng = random.Random(321217)
    shuffled = data["pairs"].copy()
    rng.shuffle(shuffled)
    disputed, ordinary = [], []
    for row in shuffled:
        ca, cb, la, lb = [scores["sf", 10, pos][0] for pos in row[-4:]]
        (disputed if (cb - ca) * (int(row[3]) - int(row[4])) < 0 else ordinary).append(row)
    sample2 = disputed[:1000] + ordinary[:1000]
    print("training disagreements", len(disputed), "rechecks", len(sample2), flush=True)
    label([("sf", 14, pos) for row in sample2 for pos in row[-4:-2]], workers, "rechecks", 4000)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workers", type=int, default=6)
    train(ap.parse_args().workers)
