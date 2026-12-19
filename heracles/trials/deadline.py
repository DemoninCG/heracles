#!/usr/bin/env python3
"""Two-turn MC68000 replay. Transfer time without changing the next position."""
import argparse
import json
import multiprocessing as mp

import chess
import numpy as np

from build import OUT
from grade import interval
from judge import label, ledger
from pairs import Mac, PERIOD, limits, deck

ARMS = ("Bcheck", "Tguest", "Wideguest")
MODES = ("soft", "early", "even", "late")


def selected():
    rows = []
    for row in deck("dev"):
        b = chess.Board()
        for move in row["moves"][:-2]:
            b.push_uci(move)
        if b.fullmove_number % 40 == 0 or b.legal_moves.count() < 2 or b.is_game_over(claim_draw=True):
            continue
        rows.append(row)
        if len(rows) == 64:
            break
    assert len(rows) == 64
    return rows


def run(task):
    arm, mode = task
    path = OUT / arm / f"deadlines-{mode}.json"
    mac = Mac(arm)
    data = []
    unit, _ = limits(PERIOD, 5)
    mac.start([])
    try:
        for row in selected():
            moves = row["moves"]
            mac.mac.reset_snapshot()
            mac.mac.new_game()
            for move in moves[:-2]:
                mac.play(move)
            remaining, turns = PERIOD, []
            for t in range(2):
                if mode == "soft":
                    # The first two own searches after an imposed opening.
                    r = mac.search(remaining, 5+t, moves)
                else:
                    # Hard deadlines; transfer a quarter of one turn in
                    # either direction. Charge actual previous delivery.
                    hard = (remaining - PERIOD + 2*unit if t else
                            unit * {"early": 5, "even": 4, "late": 3}[mode] // 4)
                    assert hard > 0
                    start = mac.clock()
                    r = mac.mac.search(0, hard)
                    r.update(soft=0, hard=hard, debit=(mac.clock()-start) & 0xffffffff)
                    del r["wall_s"], r["move_raw"]
                assert r["nodes"] and r["debit"] >= r["ticks"] and r["debit"] < remaining
                remaining -= r["debit"]
                turns.append(r)
                if not t:
                    # Rejoin the game line even when the answer was different.
                    for move in moves[-2:]:
                        mac.play(move)
            data.append(turns)
    finally:
        mac.finish()
    with path.open("x") as f:
        json.dump(data, f)
    print(arm, mode, "ticks", sum(t["debit"] for pair in data for t in pair),
          "mean depth", np.mean([t["depth"] for pair in data for t in pair]), flush=True)


def grade(workers):
    rows = selected()
    contrasts = {}
    tasks = []
    for mode in MODES:
        runs = {arm: json.loads((OUT/arm/f"deadlines-{mode}.json").read_text()) for arm in ARMS}
        for arm in ARMS[1:]:
            changes = []
            for i, (a, b) in enumerate(zip(runs[ARMS[0]], runs[arm], strict=True)):
                for t in range(2):
                    if a[t]["move"] == b[t]["move"]:
                        continue
                    prefix = rows[i]["moves"] if t else rows[i]["moves"][:-2]
                    choices = ["moves " + " ".join(prefix + [r[t]["move"]]) for r in (a, b)]
                    tasks.extend(("sf", 15, x) for x in choices)
                    changes.append((i, t, *choices))
            contrasts[mode, arm] = changes
    label(tasks, workers, "deadline", 10000-sum(k[:2] == ("sf",15) for k in ledger()))
    scores = ledger()
    results = {}
    for (mode, arm), changes in contrasts.items():
        diff = np.zeros((len(rows),2))
        for i, t, a, b in changes:
            base, cand = (scores["sf",15,x] for x in (a,b))
            assert "bound" not in (base[-1], cand[-1])
            diff[i,t] = 100*(base[1]-cand[1])
        ci = interval(diff.mean(1), [r["cluster"] for r in rows])
        print(arm, mode, "changed", len(changes), "per turn", diff.mean(0).round(3),
              "joint", round(diff.mean(),3), ci)
        results[arm+"-"+mode] = diff.tolist()
    (OUT/"deadline-results.json").write_text(json.dumps(results))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--grade", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    if args.grade:
        grade(args.workers)
    else:
        with mp.Pool(args.workers) as pool:
            pool.map(run, [(arm, m) for m in MODES for arm in ARMS])
