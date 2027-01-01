"""Run the host observer or inspect a saved batch, always preserving archives."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
from statistics import mean, median
import subprocess
import time

import chess

from positions import HERE, read, write
from live_build import EXE, NET
from build import NET_HASH

RULES = ("range", "lower", "entry", "distance", "duo", "random")


def prefix(row):
    return chess.STARTING_FEN + "\t" + " ".join(row["past"]) + "\n"


def batch(rows, args, executable=EXE):
    p = subprocess.run([executable, NET, *map(str, args)], input="".join(map(prefix, rows)),
                       text=True, stdout=subprocess.PIPE)
    lines = p.stdout.splitlines()
    if p.returncode or len(lines) != len(rows):
        raise RuntimeError(f"Host exited {p.returncode}, last/next ids: "
                           f"{[r['id'] for r in rows[max(0, len(lines)-1):len(lines)+1]]}")
    return [dict(id=c["id"], **json.loads(x)) for c, x in zip(rows, lines, strict=True)]


def execute(rows, args, workers=3, executable=EXE):
    assert hashlib.sha256(NET.read_bytes()).hexdigest() == NET_HASH
    with ThreadPoolExecutor(workers) as pool:
        jobs = [pool.submit(batch, rows[i::workers], args, executable)
                for i in range(min(workers, len(rows)))]
        results = {r["id"]: r for job in jobs for r in job.result()}
    assert len(results) == len(rows)
    return [results[r["id"]] for r in rows]


def check(cases, rows):
    for case, r in zip(cases, rows, strict=True):
        assert case["id"] == r["id"]
        b = chess.Board(case["fen"])
        legal = {m.uci() for m in b.legal_moves}
        for k, v in r.items():
            if k in ("id", "done", "stops"):
                continue
            assert v[0] in legal
            if k != "S":
                assert v[5] <= v[4] and v[7] <= v[6]
        assert r["zero0"][:4] == r["H"][:4] and r["zero1"][:4] == r["twice"][:4]
        # The unaltered replay must hit every selected key at least once.
        assert r["zero0"][4] == r["zero0"][5]


def summary(rows):
    print(len(rows), "turns. H changes with double work / full swap:",
          sum(r["twice"][0] != r["H"][0] for r in rows),
          sum(r["S"][0] != r["H"][0] for r in rows))
    print("Completed attempt differs from submission:",
          sum(r["done"][4] != r["H"][0] for r in rows))
    print("Median sites / distinct:", *(median(r["stops"][k] for r in rows) for k in (0, 1)))
    counts = [sum(r["stops"][k] for r in rows) for k in range(8)]
    print("sites distinct auxiliary cached wide exact equal-lower zero-lower", counts)
    print("Median full swap calls", median(r["S"][5] for r in rows))
    print("prefix slots touched (no change) / forward:",
          *(sum(r[k][5] for r in rows) for k in ("zero0", "zero1")))
    for arm, control in (("r", "H"), ("f", "twice")):
        print(arm, "mean calls / score changed / move changed / to S / away from S / key score mismatch")
        for k in (8, 64):
            for rule in RULES:
                key = f"{rule}{k}{arm}"
                print(f"  {key:12} {mean(r[key][5] for r in rows):6.2f}",
                      sum(r[key][1] != r[control][1] for r in rows),
                      sum(r[key][0] != r[control][0] for r in rows),
                      sum(r[key][0] == r["S"][0] != r[control][0] for r in rows),
                      sum(r[control][0] == r["S"][0] != r[key][0] for r in rows),
                      sum(r[key][8] for r in rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=("pilot", "dev", "test"))
    parser.add_argument("--cap", type=int, default=16384)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("-j", type=int, default=3)
    args = parser.parse_args()
    path = args.out or HERE / f"{args.split}-trace-{args.cap}.jsonl.gz"
    cases = read(HERE / f"{args.split}.jsonl.gz")
    if args.run:
        if path.exists():
            parser.error("Use a new --out to preserve the evidence")
        t = time.time()
        rows = execute(cases, [args.cap], args.j)
        check(cases, rows)
        write(path, rows)
        print("Wall seconds", round(time.time()-t, 2))
    else:
        rows = read(path)
        check(cases, rows)
    summary(rows)


if __name__ == "__main__":
    main()
