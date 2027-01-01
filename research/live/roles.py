"""Cross the first writer and each reader of the raw static evaluation cache."""

import argparse
from itertools import permutations
from pathlib import Path

import numpy as np

from results import fmt, measure, vote
from run import EXE, HERE, execute, read, write

BASE = HERE / "dev-active-16384.jsonl.gz"
SCORES = HERE / "dev-roles-16384-grades.jsonl.gz"
ARCHIVE = HERE / "dev-roles-16384.jsonl.gz"


def check(rows):
    data = read(BASE)
    for new, base in zip(rows, data, strict=True):
        assert new["id"] == base["id"]
        for i, control in ((0, "H"), (3, "main"), (12, "q"), (15, "all")):
            t, c = new[f"r{i}"], base[control]
            assert t[:4] == c[:4] and t[5] == c[5], (new["id"], i, t, c)
        for i in range(16):
            t = new[f"r{i}"]
            assert t[4] == t[14]+t[17] and 0 <= t[5] <= t[6] <= t[4]
            if i in (1, 2, 4, 8):
                assert t[5] == t[14+i.bit_length()-1]


def usage(rows):
    print("mask paid / prepared / total / main-main / main-Q / Q-main / Q-Q distinct uses, "
          "changes vs 0, tag aliases, halfmove differences, emergency")
    for i in range(16):
        x = np.array([r[f"r{i}"][1:] for r in rows])
        print(f"{i:2}", *(round(z) for z in x[:, [4, 5, 3, 13, 14, 15, 16]].mean(axis=0)),
              sum(r[f"r{i}"][0] != r["r0"][0] for r in rows), *x[:, 6:9].sum(axis=0))


def full_report(rows, records, cases):
    group = np.array([r["cluster"] for r in cases])
    tables = [q["scores"] for q in records]
    moves = [[r[f"r{i}"][0] for r in rows] for i in range(16)]
    assert all(r["id"] == g["id"] == c["id"] for r,g,c in zip(rows,records,cases,strict=True))
    print("mask, comparator, changes | SF better/worse, WDL pp | panel better/worse, net/100")
    for i, j in [(i, 0) for i in range(1, 16)] + [(12,8), (3,1), (10,5), (12,15),
                                                   (8,4), (4,2), (15,14), (15,13), (15,11), (15,7)]:
        print(f"{i:2} {j:2}", end=" ")
        measure(group, tables, moves[i], moves[j])
    # Each edge contrasts two policies differing by exactly one route.
    # Votes are pairwise, hence those columns need not sum to the 15-vs-0 vote.
    grade = np.array([[t[m]["S"][4]/20 for t, m in zip(tables, seq)] for seq in moves])
    cp = np.array([[[t[m][k][0] for k in "PRV"] for t, m in zip(tables, seq)] for seq in moves])
    total = np.zeros((4, len(rows), 2))
    for order in permutations(range(4)):
        prev = 0
        for k in order:
            i = prev | (1 << k)
            total[k, :, 0] += grade[i]-grade[prev]
            total[k, :, 1] += 100*vote(cp[i]-cp[prev], 20)
            prev = i
    total /= 24
    assert np.allclose(total[:, :, 0].sum(axis=0), grade[15]-grade[0])
    print("Per-role average marginal WDL, average edge votes")
    for k, label in enumerate(("MM","MQ","QM","QQ")):
        print(label, fmt(total[k,:,0],group), fmt(total[k,:,1],group))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--exe", type=Path, default=EXE)
    parser.add_argument("--grades", action="store_true")
    parser.add_argument("-j", type=int, default=2)
    args = parser.parse_args()
    cases = read(HERE / "dev.jsonl.gz")
    if args.run:
        if ARCHIVE.exists():
            parser.error("Archive already exists")
        rows = execute(cases, [16384, "roles"], args.j, args.exe)
        check(rows)
        write(ARCHIVE, rows)
    else:
        rows = read(ARCHIVE)
        check(rows)
    usage(rows)
    if args.grades:
        full_report(rows, read(SCORES), cases)
