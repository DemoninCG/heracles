"""Would an elder sibling's surprise have cut its younger sibling, rightly? No games.

    python -B research/search37/siblings.py [games]

Replays RC32+E's own moves in bigdata's archive at 64,000 counts with
build/trace.exe, which searches exactly as the player does and only counts.
See the engine's TRACE blocks and PLAN.md for the definitions.
"""

from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import sys

import numpy as np

from match import Engine, HERE, ROOT, read


def one(row):
    starts = {r["id"]: r["fen"] for r in read(ROOT / "research/referee/starts.jsonl.gz")}
    e = Engine(64000, HERE / "build/trace.exe")
    e.ask("new")
    line = []
    for i, t in enumerate(row["games"][0][2]):
        if i % 2 == 0:
            a = json.loads(e.ask(starts[row["id"]]+("\t"+" ".join(line) if line else "")))
            assert a[:5] == t[:5], "the trace changed the search"
        line.append(t[0])
    out = json.loads(e.ask("trace"))
    e.close()
    return out


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 24
    rows = read(ROOT / "research/bigdata/matches/RC32E_PR976_65k.jsonl.gz")[1:1+n]
    with ThreadPoolExecutor(5) as pool:
        got = list(pool.map(one, rows))
    counts = np.array([g["counts"] for g in got], float)
    would = np.array([g["would"] for g in got], float)
    reverse = np.array([g["reverse"] for g in got], float)
    total = counts.sum()
    print(f"{n} games, {total/1e6:.0f}M counts, every search as archived")
    print(f"children with something to inherit: {sum(g['later'] for g in got)/total:.3f} per count, "
          f"their searches {100*sum(g['later_nodes'] for g in got)/total:.1f}% of all counts")
    rng = np.random.default_rng(1)
    draws = rng.integers(0, n, (4000, n))

    def rate(x, d):
        r = x[draws, d].sum(1)
        with np.errstate(invalid="ignore", divide="ignore"):
            lo, hi = np.nanpercentile(r[:, 1]/r[:, 0], [2.5, 97.5])
        return x[:, d, 1].sum()/max(x[:, d, 0].sum(), 1), lo, hi
    print("depth   would cut   wrong                 counts saved   today's reverse futility: wrong")
    for d in range(7):
        w, r = rate(would, d), rate(reverse, d)
        text = f"{100*w[0]:5.1f}% [{100*w[1]:4.1f}, {100*w[2]:4.1f}]"
        base = f"{100*r[0]:5.1f}% [{100*r[1]:4.1f}, {100*r[2]:4.1f}] of {reverse[:, d, 0].sum():.0f}" if d and reverse[:, d, 0].sum() else "(stand pat)"
        print(f"{d:5d}   {would[:, d, 0].sum():9.0f}   {text}   {100*would[:, d, 2].sum()/total:10.2f}%   {base}")
    near = np.array([g["near"] for g in got], float).sum(0).reshape(3, 10, 3, 3)
    print("\nThe fair control: children that missed the cut by d centipawns, whatever their siblings showed")
    print("depth  missed by   no surprise known         surprise too small        half the surprise covers it")
    for d, name in enumerate(("1", "2", "3+")):
        for i in range(0, 10):
            cell = [f"{100*near[d, i, k, 1]/max(near[d, i, k, 0], 1):5.1f}% wrong of {near[d, i, k, 0]:7.0f}" for k in range(3)]
            print(f"{name:>5s}  {10*i:3d}-{10*i+9:3d}    " + "   ".join(cell))
    for d, name in enumerate(("1", "2", "3+")):
        k2 = near[d, :, 2]
        saved, wrong = k2[:, 2].sum()/total, k2[:, 1].sum()/max(k2[:, 0].sum(), 1)
        every = near[d].sum(1)
        cum = np.cumsum(every, 0)
        cut = np.searchsorted(cum[:, 2]/total, saved)
        f = f"{100*cum[min(cut, 9), 1]/cum[min(cut, 9), 0]:.1f}% wrong for {100*cum[min(cut, 9), 2]/total:.2f}% at {10*min(cut, 9)+10} cp less margin"
        print(f"depth {name}: the sibling rule saves {100*saved:.2f}% of counts, wrong {100*wrong:.1f}%. A smaller margin: {f}")
    print(f"all depths: {100*would[:, :, 2].sum()/total:.2f}% of counts, wrong {100*would[:, :, 1].sum()/would[:, :, 0].sum():.1f}%")


if __name__ == "__main__":
    main()
