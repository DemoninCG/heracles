"""Replay the fixed games from experiment 1 with a new alpha-beta observer."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import subprocess
import sys
from pathlib import Path

from positions import HERE, read, write

CONT = HERE.parent / "continuations"
sys.path.append(str(CONT))
from build import ENGINE, NET, OUT as PREVIOUS, SIMPLE
from study import CASES, RESULTS, proposals, request


OUT = HERE / "build"
EXE = OUT / ("exact.exe" if os.name == "nt" else "exact")
RESULT = HERE / "exact.jsonl.gz"
FIELDS = "order D total visited cuts paid eligible loose sharp lower_diff k seen enter unwind lower full trace low high".split()


def build(repair=False):
    OUT.mkdir(exist_ok=True)
    original = (CONT / "observe.c").read_text(encoding="utf8")
    left = original.index("static void emit(")
    right = original.index("static HMove play(")
    (OUT / "exact.c").write_text(original[:left] + '#include "exact.inc"\n' + original[right:], encoding="utf8")
    cc = os.getenv("CC", "gcc")
    cxx = os.getenv("CXX", "g++")
    subprocess.run([cc, "-O3", "-std=c11", "-Wall", "-Wextra", "-Wno-unused-function",
                    *(["-DREPAIR"] if repair else []),
                    "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31", "-I", ENGINE, "-I", SIMPLE,
                    "-I", PREVIOUS, "-I", CONT, "-I", HERE,
                    "-c", OUT / "exact.c", "-o", OUT / "exact.o"], check=True)
    options = ["-static", "-Wl,--stack,33554432"] if os.name == "nt" else []
    objs = [PREVIOUS / f"{k}.o" for k in ("history", "board", "movegen", "tt")]
    subprocess.run([cxx, *options, OUT / "exact.o", *objs, *sorted(PREVIOUS.glob("sf_*.o")),
                    "-lpthread", "-o", EXE], check=True)


def run(rows):
    result = subprocess.run([EXE, NET], input="".join(request(r)+"\n" for r in rows), text=True,
                            stdout=subprocess.PIPE, check=True)
    return [dict(id=c["id"], **json.loads(line)) for c, line in
            zip(rows, result.stdout.splitlines(), strict=True)]


def verify(data, repair=False):
    base = read(RESULTS)
    audit = {r["id"]: r for r in read(RESULT)} if repair else None
    for old, new in zip(base, data, strict=True):
        assert new["id"] == old["id"] and new["cert"] == old["cert"]
        for m, v in new["moves"].items():
            assert v["hs"] == old["moves"][m]["scores"][15][2:]
            assert v["slots"] == old["moves"][m]["slots"]
            if repair:
                assert len(v["rows"]) == 8
                for row, saved in zip(v["rows"], audit[new["id"]]["moves"][m]["rows"][8:16], strict=True):
                    assert row[:5] == [saved[i] for i in (1, 3, 5, 15, 16)]
                continue
            assert len(v["rows"]) == 24
            for r in v["rows"]:
                z = dict(zip(FIELDS, r, strict=True))
                assert 0 <= z["eligible"] <= z["paid"] <= v["slots"]
                assert z["low"] <= z["full"] <= z["high"]


def price(data):
    import numpy as np
    cases = read(CASES)
    by_id = {r["id"]: r for r in data}
    arms = [m for x in data for m in x["moves"].values()]
    print("D, extra resume calls and new stops (% traversal), fresh second calls and stops, "
          "pair cost (% first calls / stops), peak bins, peak stack entries, candidate visits")
    for i in range(8):
        rows = np.array([m["rows"][i] for m in arms])
        s = rows.sum(axis=0)
        c = np.zeros(4)
        for case in cases:
            a, b = case["proposals"][:2]
            if a != b:
                x, y = (by_id[case["id"]]["moves"][m]["rows"][i] for m in (a, b))
                c += [x[1]+y[1],x[2]+y[2],y[11],y[12]]
        print(f"{rows[0,0]:3} | {s[5]/s[1]:6.2%} {s[7]/s[2]:6.2%} | {s[8]/s[1]:6.2%} "
              f"{s[9]/s[2]:6.2%} | {c[2]/c[0]:6.2%} {c[3]/c[1]:6.2%} | "
              f"{max(rows[:,13])} {max(rows[:,15])} {s[14]}")


def report(data):
    import numpy as np
    arms = [m for x in data for m in x["moves"].values()]
    n = sum(m["slots"] for m in arms)
    print(len(arms), "proposals", n, "static occurrences")
    for i in range(24):
        rows = np.array([m["rows"][i] for m in arms])
        mode, d = rows[0, :2]
        z = dict(zip(FIELDS, rows.sum(axis=0)))
        same = sum(rows[:, -3] == rows[:, -4])
        single = sum(rows[:, -2] == rows[:, -1])
        if i % 8 == 0:
            print("order D | visits/total, static/full | recall: present entry return lower | "
                  "loose, exact ranges, lower differs | >=4 eligible | after four: false/uncertain")
        print(f"{mode} {d:3} | {z['visited']/z['total']:6.2%} {z['paid']/n:6.2%} |",
              " ".join(f"{z[k]/z['k']:6.2%}" for k in ("seen", "enter", "unwind", "lower")),
              f"| {z['loose']/z['paid']:6.2%} {z['sharp']/z['paid']:6.2%} {z['lower_diff']} |",
              sum(rows[:, 6] >= 4), "|", len(arms)-same, len(arms)-single)
    by_id = {r["id"]: r for r in data}
    print("Pilot order, primary pair only: D, naive decisions differing from full replay, "
          "strict interval decisions, wrong strict decisions")
    cases = read(CASES)
    for k in range(8, 16):
        errors = decided = wrong = 0
        for c in cases:
            m, n = c["proposals"][:2]
            if m == n:
                continue
            a, b = (by_id[c["id"]]["moves"][s]["rows"][k] for s in (m, n))
            delta = np.sign(a[-4]-b[-4]) != np.sign(a[-3]-b[-3])
            errors += delta
            if a[-2] > b[-1] or b[-2] > a[-1]:
                decided += 1
                wrong += delta
        assert not wrong
        print(arms[0]["rows"][k][1], errors, decided, wrong)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--repair", action="store_true")
    parser.add_argument("-j", type=int, default=3)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    args.out = args.out or (HERE / "repair.jsonl.gz" if args.repair else RESULT)
    if args.run:
        if args.out.exists():
            parser.error("choose a new --out to avoid overwriting the record")
        build(args.repair)
        cases = [r for r in read(CASES) if len(proposals(r)) > 1]
        with ThreadPoolExecutor(args.j) as pool:
            batches = pool.map(run, [cases[k::args.j] for k in range(args.j)])
            data = sorted((r for batch in batches for r in batch), key=lambda r: r["id"])
        verify(data, args.repair)
        write(args.out, data)
    else:
        data = read(args.out)
        verify(data, args.repair)
    (price if args.repair else report)(data)
