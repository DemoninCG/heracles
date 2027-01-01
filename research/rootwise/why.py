"""Why did teaching on search-tree positions lose games?

Splits the unseen trees by whether the capture search has anything to do, and
measures how much each network's bonus for having the move varies by position.

    python -B research/rootwise/why.py        # after where.py
"""

import gzip

import numpy as np

from classes import BUCKET, WEIGHT, board, groups
from make import OUT
import width


def spread(name, cells, black, head):
    """Mean and sd over boards of the even part: (score with White to move + with Black) / 2."""
    width.MODELS = OUT if (OUT / f"{name}.envnet").exists() else width.ROOT / "research/envelope/models"
    net = width.Net(name)
    raw = np.frombuffer((width.MODELS / f"{name}.envnet").read_bytes(), "<f4")
    gain = raw[-16:-8][head]
    a, b = (gain*net.lanes(cells, side, head)[1].sum(1) for side in (black, ~black))
    even = (a+b)/2
    return even.std()


def main():
    trees = groups()
    with gzip.open(OUT / "settled.txt.gz", "rt") as f:
        h, s, hq, sq = np.array([line.split() for line in f], float).T
    names = ("games-H112", "tree-H112", "both-H112", "games-threats", "tree-threats", "both-threats")
    judged = {"H112 as shipped": h, **{n: np.load(OUT / f"judged-{n}.npy")[:, 0] for n in names}}
    quiet = (h == hq) & (s == sq)
    black = np.array([r[3].split()[1] == "b" for rows in trees for r in rows])
    sign = np.where(black, -1., 1.)
    print(f"{100*quiet.mean():.0f}% of positions are quiet: neither judge gains from the capture search")
    print("static error inside a tree, own slope and tempo     quiet      other")
    for name, x in judged.items():
        out = []
        for part in (quiet, ~quiet):
            at, pairs, num, den = 0, [], 0., 0.
            for rows in trees:
                i = np.arange(at, at+len(rows))
                at += len(rows)
                i = i[part[i]]
                b, m = black[i], sign[i]
                if min(b.sum(), (~b).sum()) < 20:
                    continue
                u, v = (np.clip(z[i], -1500, 1500) for z in (x, s))
                u, v = ((z-(z[b].mean()+z[~b].mean())/2)*m for z in (u, v))
                u, v = u-u.mean(), v-v.mean()
                num, den = num+u @ v, den+u @ u
                pairs.append((u, v))
            out.append(np.mean([((v-num/den*u).clip(-400, 400)**2).mean() for u, v in pairs])**.5)
        print(f"  {name:46s} {out[0]:8.1f} {out[1]:10.1f}")
    pick = np.random.default_rng(1).choice(len(h), 30000, replace=False)
    fens = [r[3] for rows in trees for r in rows]
    cells = np.stack([board(fens[i]) for i in pick])
    count = np.stack([(cells == k).sum(1) for k in range(12)], 1)
    head = BUCKET[(count @ np.tile(WEIGHT, 2)).clip(0, 24)]
    print("variation between positions of the bonus for having the move (sd, cp)")
    for name in ("x1_check_cal", "games-H112", "tree-H112", "both-H112"):
        print(f"  {name:46s} {spread(name, cells, black[pick], head):8.1f}")


if __name__ == "__main__":
    main()
