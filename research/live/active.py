"""Inspect first-request substitutions in a real Simple search."""

import argparse
from statistics import mean

import chess

from run import execute, HERE, read, write


def check(cases, rows, previous):
    for case, r, base in zip(cases, rows, previous, strict=True):
        assert case["id"] == base["id"] == r["id"]
        assert r["H"] == base["H"] and r["twice"] == base["twice"]
        assert r["all"][:4] == base["S"][:4] and r["all"][5] == base["S"][5]
        assert r["zero64"][:4] == r["H"][:4] and r["zero64"][8] == 0
        legal = {m.uci() for m in chess.Board(case["fen"]).legal_moves}
        for k, item in r.items():
            if k in {"id", "H", "twice"}:
                continue
            assert item[0] in legal
            assert 0 <= max(item[6:]) <= item[5] <= item[4]
            if k == "main":
                assert item[6] == item[5]
            elif k == "q":
                assert item[6] == 0
            elif k == "all":
                assert item[4] == item[5]
            else:
                assert item[5] <= int(k.split("c24")[0].lstrip("abcdefghijklmnopqrstuvwxyz"))


def report(rows):
    print(len(rows), "turns: mean calls / main / open / final eighth, changed score / move / to S / away from S")
    for k in rows[0]:
        if k in ("id", "H", "twice"):
            continue
        print(f"{k:15}", " ".join(f"{mean(r[k][j] for r in rows):7.2f}" for j in (5, 6, 7, 10)),
              sum(r[k][1] != r["H"][1] for r in rows),
              sum(r[k][0] != r["H"][0] for r in rows),
              sum(r[k][0] == r["all"][0] != r["H"][0] for r in rows),
              sum(r[k][0] != r["all"][0] == r["H"][0] for r in rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=("pilot", "dev"))
    parser.add_argument("--cap", type=int, default=16384)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("-j", type=int, default=2)
    args = parser.parse_args()
    path = HERE / f"{args.split}-active-{args.cap}.jsonl.gz"
    cases = read(HERE / f"{args.split}.jsonl.gz")
    previous = read(HERE / f"{args.split}-trace-{args.cap}.jsonl.gz")
    if args.run:
        if path.exists():
            parser.error("Archive exists")
        rows = execute(cases, [args.cap, "active"], args.j)
        check(cases, rows, previous)
        write(path, rows)
    else:
        rows = read(path)
        check(cases, rows, previous)
    report(rows)
