#!/usr/bin/env python3
"""Cold and warm deterministic host replay; each arm owns its own process."""
import argparse
from collections import Counter
import json
import multiprocessing as mp
from pathlib import Path
import statistics
import subprocess

from build import HOME, OUT
from measure import deck


def inputs(rows, start):
    return "".join(f"{i} {i%2} {' '.join(r['moves'])}\n" for i, r in enumerate(rows, start))


def records(path):
    for line in path.read_text().splitlines():
        fields = line.split("\t")
        tag = fields.pop(0)
        if tag == "R":
            rec = dict(R=[*map(int, fields[:-1]), fields[-1]], V=[], X=[], D=[], W=[])
        elif tag == "C":
            rec["C"] = list(map(int, fields))
            yield rec
        else:
            rec[tag].append(fields)


def report(path):
    rows = list(records(path))
    roots = [row["R"] for row in rows]
    total = sum(r[2] for r in roots)
    print(path.stem, len(rows), "work", *map(sum, zip(*(r["C"] for r in rows))),
          "depth %.3f" % statistics.mean(r[3] for r in roots),
          "passes %d retries %.2f%% unfinished %.2f%%" %
          (sum(r[5] for r in roots), 100 * sum(r[7] for r in roots) / total,
           100 * sum(r[8] for r in roots) / total),
          "switches", sum(r[9] for r in roots), "triggers", [sum(r[k] for r in roots) for k in range(10,14)],
          "pairs", sum(len(r["D"]) for r in rows), flush=True)
    for site in range(4):
        events = [list(map(int, x[:14])) + x[14:] for r in rows for x in r["X"] if int(x[0]) == site]
        for gate in ([0,1] if site in (1,2) else [None]):
            selected = [x for x in events if gate is None or x[3] == gate]
            if not selected:
                continue
            valid = [x for x in selected if x[11] >= 0]
            flips = [x for x in valid if (x[8] > x[5]) != (x[9] > x[5])]
            verdict = Counter()
            for x in flips:
                if len(x) < 19 or "-31000" in x[-2:]:
                    verdict["unknown"] += 1
                else:
                    ok = sum((int(v) > x[5]) == (x[9] > x[5]) for v in x[-2:])
                    verdict[["hurt", "mixed", "help"][ok]] += 1
            print(" ", ["P", "lazy-low", "lazy-high", "any"][site], gate, len(valid), "of", len(selected),
                  "flips", len(flips), dict(verdict), "local delta", sum(x[11] - x[10] for x in valid),
                  "root changes", sum(x[12] for x in selected), flush=True)


def run(task):
    name, args = task
    dst = OUT / name
    flags = json.loads((dst / "manifest.json").read_text())["flags"]
    subprocess.run(["gcc", "-Wall", "-Wextra", "-std=c99", "-O3", *flags, "-I", HOME / "trials",
                    "-I", dst / "heracles/engine", HOME / "trials/replay.c", "-o", dst / "replay"], check=True)
    rows = deck(args.deck)
    if args.deck == "dev":
        rows.extend(deck("stress"))
    rows = rows[args.start:args.end]
    path = dst / f"{args.deck}-{args.start}-{args.start+len(rows)}-{args.nodes}.tsv"
    with path.open("x") as f:
        subprocess.run([dst / "replay", str(args.nodes), str(args.mode)],
                       input=inputs(rows, args.start), text=True, stdout=f, check=True)
    report(path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("arms", nargs="+")
    ap.add_argument("--deck", default="train")
    ap.add_argument("--nodes", default=102400, type=int)
    ap.add_argument("--start", default=0, type=int)
    ap.add_argument("--end", type=int)
    ap.add_argument("--mode", type=int, default=0, choices=range(4), help="0 screen, 1 mine, 2 interior fork, 3 retry fork")
    ap.add_argument("--workers", type=int, default=5)
    args = ap.parse_args()
    if len(args.arms) == 1:
        run((args.arms[0], args))
    else:
        with mp.Pool(min(args.workers, len(args.arms))) as pool:
            pool.map(run, [(name, args) for name in args.arms])
