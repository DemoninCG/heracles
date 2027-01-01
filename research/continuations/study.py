"""Freeze the source rows or run the two pilots and the common game."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import time

from build import EXE, HERE, LOCAL, NET, NET_HASH


CASES = HERE / "cases.jsonl.gz"
RESULTS = HERE / "results.jsonl.gz"
SELECTION = HERE / "selection.jsonl.gz"
COVERAGE = HERE / "coverage.jsonl.gz"
SOURCE = LOCAL.parent / "work/out/errors.jsonl"
SOURCE_HASH = "e7a23b3e9d5f43d58097949cfb96ef35c125b752784c23d9121438ba6b413eba"


def write(path, rows):
    data = "".join(json.dumps(r, separators=(",", ":"), allow_nan=False) + "\n" for r in rows)
    with path.open("xb") as f:
        f.write(gzip.compress(data.encode("ascii"), mtime=0))
    print(path.name, len(rows), "rows, uncompressed SHA-256", hashlib.sha256(data.encode()).hexdigest())


def read(path):
    with gzip.open(path, "rt", encoding="ascii") as f:
        return list(map(json.loads, f))


def extract():
    data = SOURCE.read_bytes()
    if hashlib.sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("Wrong review ledger")
    cases = []
    for row in map(json.loads, data.splitlines()):
        if "choice" not in row:
            continue
        moves = [row["choice"][k] for k in ("x1", "hs", "x8")]
        # 1/2000 game point units: a win per mille counts twice a draw.
        grades = [round(row["grades"][m][0] * 2000) for m in moves]
        cases.append(dict(id=row["i"], start=row["start"], past=row["moves"],
                          proposals=moves, grades=grades))
    assert len(cases) == len({r["id"] for r in cases}) == 600
    write(CASES, sorted(cases, key=lambda r: r["id"]))


def proposals(row):
    return list(dict.fromkeys(row["proposals"]))


def request(row):
    return "\t".join([row["start"], " ".join(row["past"]) or "-", " ".join(proposals(row))])


def batch(cases, mode=None):
    cmd = [EXE, NET] + ([mode] if mode else [])
    run = subprocess.run(cmd, input="".join(request(r) + "\n" for r in cases),
                         stdout=subprocess.PIPE, text=True)
    lines = run.stdout.splitlines()
    if run.returncode or len(lines) != len(cases):
        raise RuntimeError(f"Observer exit {run.returncode} after {len(lines)} rows; "
                           f"next id: {[r['id'] for r in cases[len(lines):][:1]]}")
    output = []
    for r, line in zip(cases, lines, strict=True):
        result = json.loads(line)
        assert list(result["moves"]) == proposals(r)
        assert len(result["cert"]) + 1 == len(proposals(r))
        output.append(dict(id=r["id"], **result))
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extract", action="store_true", help="One-time extraction from local review")
    parser.add_argument("-j", type=int, default=3)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--select", action="store_true", help="Replay the study with selective substitutions")
    mode.add_argument("--coverage", action="store_true", help="Audit unvisited replies")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.extract:
        extract()
        return
    args.out = args.out or (SELECTION if args.select else COVERAGE if args.coverage else RESULTS)
    if args.out.exists():
        parser.error("Use a new --out path to preserve the evidence")
    if not 1 <= args.j <= 8:
        parser.error("Choose 1 to 8 workers")
    assert hashlib.sha256(NET.read_bytes()).hexdigest() == NET_HASH
    cases = [r for r in read(CASES) if len(proposals(r)) > 1]
    start = time.monotonic()
    with ThreadPoolExecutor(args.j) as pool:
        flag = "--select" if args.select else "--coverage" if args.coverage else None
        chunks = pool.map(batch, [cases[i::args.j] for i in range(args.j)], [flag] * args.j)
        results = sorted((item for part in chunks for item in part), key=lambda r: r["id"])
    if args.select or args.coverage:
        key = "chosen" if args.select else "audit"
        chosen = [{"id": r["id"], "moves": {m: v.pop(key) for m, v in r["moves"].items()}}
                  for r in results]
        assert results == read(RESULTS), "base game changed on replay"
        results = chosen
    write(args.out, results)
    print("Elapsed seconds:", round(time.monotonic() - start, 2), "workers:", args.j)


if __name__ == "__main__":
    main()
