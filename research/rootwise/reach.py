"""How far does an error reach? Correlation of S - H between two boards of the
same tree, by the number of squares on which they differ and by what they share.

    python -B research/rootwise/reach.py             # static scores
    python -B research/rootwise/reach.py --settled   # after the capture search
"""

import gzip
import sys

import numpy as np

from classes import board, groups
from locality import CLIP
from make import OUT


def main():
    bins = [1, 2, 3, 4, 5, 6, 8, 10, 13, 17, 30]
    top, mass, n = (np.zeros(len(bins)-1) for _ in range(3))
    ordering = np.zeros((len(bins)-1, 2))
    keys = ("pawns", "White pieces", "Black pieces", "pawns + kings", "both sides' minors + kings", "material")
    shared = {k: np.zeros((2, 3)) for k in keys}
    power = 0
    var = []
    after, at = None, 0
    if "--settled" in sys.argv:
        with gzip.open(OUT / "settled.txt.gz", "rt") as f:
            after = np.array([line.split()[2:] for line in f], float)
    for rows in groups():
        h, s = (np.array([r[k] for r in rows], float) for k in (1, 2))
        if after is not None:
            h, s = after[at:at+len(rows)].T
        at += len(rows)
        black = np.array([r[3].split()[1] == "b" for r in rows])
        sign = np.where(black, -1., 1.)
        cells = np.stack([board(r[3]) for r in rows])
        r = (s-h).clip(-CLIP, CLIP)
        r = r-(r[black].mean()+r[~black].mean())/2      # value of the move
        r = r*sign
        r -= r.mean()
        var.append(r.var())
        i, j = np.triu_indices(len(rows), 1)
        diff = (cells[i] != cells[j]).sum(1)
        ok = diff > 0
        i, j, diff = i[ok], j[ok], diff[ok]
        prod = r[i]*r[j]
        half = (r[i]**2+r[j]**2)/2
        b = np.digitize(diff, bins)-1
        for a in range(len(bins)-1):
            m = b == a
            top[a] += prod[m].sum()
            mass[a] += half[m].sum()
            n[a] += m.sum()
            same = m & (black[i] == black[j])
            ds, dh = ((x*sign)[i]-(x*sign)[j] for x in (s, h))
            q = same & (np.abs(ds) >= 20)
            ordering[a] += [((ds[q]*dh[q]) > 0).sum(), q.sum()]
        def mask(which):
            return np.where(np.isin(cells, which), cells, 12)
        parts = {"pawns": [0, 6], "White pieces": [1, 2, 3, 4, 5], "Black pieces": [7, 8, 9, 10, 11],
                 "pawns + kings": [0, 6, 5, 11], "both sides' minors + kings": [1, 2, 5, 7, 8, 11]}
        for k in keys:
            if k == "material":
                m = np.stack([(cells == c).sum(1) for c in range(12)], 1)
            else:
                m = mask(parts[k])
            _, g = np.unique(m, axis=0, return_inverse=True)
            same = g[i] == g[j]
            far = diff >= 5
            for t, sel in enumerate((same & far, ~same & far)):
                shared[k][t] += [prod[sel].sum(), half[sel].sum(), sel.sum()]
        power += 1
    print(f"{power} trees; sd of the error inside a tree {np.mean(var)**.5:.0f} cp (tempo removed)")
    print("squares that differ   correlation of the error      H orders the pair like the teacher (same mover)   pairs")
    for a in range(len(bins)-1):
        lab = f"{bins[a]}" if bins[a+1] == bins[a]+1 else f"{bins[a]}-{bins[a+1]-1}"
        print(f"{lab:>12s} {top[a]/mass[a]:20.3f} {100*ordering[a][0]/max(ordering[a][1], 1):30.1f}% {int(n[a]):25,d}")
    print("\nat five or more differing squares, correlation when the two boards share / do not share")
    for k in keys:
        a, b = shared[k]
        print(f"  {k:28s} {a[0]/a[1]:6.3f} / {b[0]/b[1]:6.3f}    ({100*a[2]/(a[2]+b[2]):.0f}% of pairs share it)")


if __name__ == "__main__":
    main()
