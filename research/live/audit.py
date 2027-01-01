"""Count exact revisits and the effects of one occurrence-specific intervention."""

import argparse
from statistics import median

import numpy as np

from run import HERE, RULES, execute, read, write


def check(rows, base, cases):
    for r, ref, case in zip(rows, base, cases, strict=True):
        assert case["id"] == r["id"] == ref["id"]
        assert r["twice"] == ref["twice"]
        assert r["meta"]["end"] == ref["done"][1]
        assert r["meta"]["range"][3][0] == ref["zero1"][5]
        for rule in RULES:
            observed = r["meta"][rule]
            for k in range(4):
                assert sum(observed[k]) == ref[f"{rule}{8 if k < 2 else 64}f"][4]
            assert len(observed[4]) == ref[f"{rule}8f"][4]


def report(rows, base):
    for k, stage in enumerate(("8 immediately", "8 at N", "64 immediately", "64 at N")):
        print(stage, "Q / main eval / TT / other / different halfmove only / absent")
        for rule in RULES:
            print(rule, np.sum([r["meta"][rule][k] for r in rows], axis=0).tolist())
    for rule in RULES:
        print(rule)
        visits = np.asarray([v for r in rows for v in r["meta"][rule][4]])
        print("  first eight: ply median", median(visits[:, 1]), "wide / entry gap <=8 / previous <=8:",
              *(round(100 * v.mean(), 1) for v in (visits[:, 2] > 1, visits[:, 6] <= 8, visits[:, 8] <= 8)))
        changed = []
        for arm in ("Minus", "Teach", "Plus"):
            z = [r[rule + arm] for r in rows]
            changed.append({r["id"] for t, r in zip(z, base) if t[0] != r["H"][0]})
            print(" ", arm, "score/move/to S/away", sum(t[1] != r["H"][1] for t, r in zip(z, base)),
                  len(changed[-1]), sum(t[0] == r["S"][0] != r["H"][0] for t, r in zip(z, base)),
                  sum(t[0] != r["S"][0] == r["H"][0] for t, r in zip(z, base)))
        print("  either / both ±48", len(changed[0] | changed[2]), len(changed[0] & changed[2]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=("pilot", "dev"))
    parser.add_argument("--cap", type=int, default=16384)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("-j", type=int, default=2)
    args = parser.parse_args()
    path = HERE / f"{args.split}-audit-{args.cap}.jsonl.gz"
    cases = read(HERE / f"{args.split}.jsonl.gz")
    base = read(HERE / f"{args.split}-trace-{args.cap}.jsonl.gz")
    if args.run:
        if path.exists():
            parser.error("Archive already exists")
        rows = execute(cases, [args.cap, "audit"], args.j)
        check(rows, base, cases)
        write(path, rows)
    else:
        rows = read(path)
        check(rows, base, cases)
    report(rows, base)
