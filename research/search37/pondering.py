"""What would each pondering system gain against the real guesses and thinking times of guess.py?

    python -B research/search37/pondering.py [PLAYER]

Search is valued at 185 self-play Elo per doubling (referee's estimate). Time is in
units of Heracles' own average move, and the player's times are scaled to the same
average, since both have 40 moves in 2 hours. No game is played here.
"""

import json
import sys

import numpy as np

from guess import HERE, games

SLOPE, FLOOR, MOST = 185, 0.08, 3.0     # least and most own time on a move
name = sys.argv[1] if len(sys.argv) > 1 else "C2"
rng = np.random.default_rng(1)
G = {g["id"]: g for g in games()}
rows = [(json.loads(s)[0], *x) for s in (HERE / f"quality/guess-{name}.txt").read_text().splitlines() for x in json.loads(s)[1]]
rows = [r for r in rows if r[10] is not None]
game = np.array([r[0] for r in rows])
same, first, second = (np.array([f(r) for r in rows]) for f in (lambda r: r[1], lambda r: r[3] == r[4], lambda r: r[7] == r[4]))
guess = np.array([r[2] == r[4] for r in rows])
gap = np.array([min(400, r[8]-r[9]) for r in rows], float)
x = np.maximum(0, np.array([r[10] for r in rows], float))
print(f"{len(rows)} guesses with a known time; mean {x.mean():.0f} s")
x /= x.mean()


def rate(v):
    ids, k = np.unique(game, return_inverse=True)
    t = np.zeros((len(ids), 2))
    np.add.at(t, k, np.c_[v*1.0, np.ones(len(v))])
    s = t[rng.integers(len(t), size=(2000, len(t)))].sum(1)
    return f"{v.mean():.3f} +- {(s[:, 0]/s[:, 1]).std():.3f}"


print("first guess right:", rate(first), "  second:", rate(second), "  either:", rate(first | second))
print("weighted by the player's time, first:", round((first*x).sum()/x.sum(), 3), " second:", round((second*x).sum()/x.sum(), 3))
print("by the player's time, in our average moves")
for lo, hi in ((0, .05), (.05, .15), (.15, .4), (.4, 1), (1, 2), (2, 4), (4, 99)):
    m = (x >= lo) & (x < hi)
    print(f"  {lo:5.2f} to {hi:5.2f}: {m.mean():5.1%} of moves, {x[m].sum()/x.sum():5.1%} of the time, first {first[m].mean():.2f}, second {second[m].mean():.2f}")
print("by how far the second choice is behind")
for lo, hi in ((-999, 5), (5, 15), (15, 30), (30, 60), (60, 120), (120, 999)):
    m = (gap >= lo) & (gap < hi)
    print(f"  {lo:4d} to {hi:3d} cp: {m.mean():5.1%}, first {first[m].mean():.2f}, second {second[m].mean():.2f}, mean time {x[m].mean():.2f}")


def pondered(change):
    """Useful pondering time when the first guess gets `change` and the rest is split evenly with the second."""
    rest = np.maximum(0, x-change)
    return np.where(first, np.minimum(x, change)+rest/2, np.where(second, rest/2, 0))


def swap(change):
    """The same, but the second guess gets all the rest."""
    return np.where(first, np.minimum(x, change), np.where(second, np.maximum(0, x-change), 0))


def level(have, budget):
    """Total search per move that a mean own time of `budget` can keep up, given how pondering usually turns out."""
    lo, hi = 0.0, 60.0
    for _ in range(40):
        mid = (lo+hi)/2
        lo, hi = (mid, hi) if np.clip(mid-have, FLOOR, MOST).mean() < budget else (lo, mid)
    return lo


def clock(have, bank, periods=1500):
    """Whole 40-move periods with random moves from the data. Own time is planned from the clock that is left, as on the Mac."""
    grid = np.linspace(.02, 4, 200)
    table = np.array([level(have, b) for b in grid])
    draw = np.random.default_rng(2).integers(len(have), size=(periods, 40))
    left, total = np.full(periods, 40.0), 0.0
    for move in range(40):
        h = have[draw[:, move]]
        budget = left/(40-move)
        own = np.clip(np.interp(budget, grid, table)-h, FLOOR, MOST) if bank else budget
        own = np.minimum(own, left-FLOOR*(39-move))
        left = left-own
        total += SLOPE*np.log2(h+own).mean()
    return total/40


print("\nself-play Elo over no pondering, whole 40-move periods")
plain = pondered(1e9)
base = clock(plain, False)
print(f"  as 3.6 {base:+.0f}")
print(f"  banked time {clock(plain, True):+.0f}   (over 3.6 {clock(plain, True)-base:+.0f})")
for f, text in ((pondered, "after that, half and half"), (swap, "after that, only the second")):
    for c in (.5, 1, 1.5, 2, 3, 4):
        h = f(c)
        print(f"  second reply after {c:3.1f} moves' time, {text:28s} {clock(h, False)-base:+5.1f}   with banked time {clock(h, True)-base:+5.1f}")
ids = np.unique(game)
some = []
for _ in range(200):
    pick = rng.choice(ids, len(ids))
    k = np.concatenate([np.flatnonzero(game == i) for i in pick]) if _ == 0 else None
    break
order = np.argsort(game, kind="stable")
parts = np.split(order, np.flatnonzero(np.diff(game[order]))+1)
for text, h in (("as 3.6", plain),):
    a, b = [], []
    for _ in range(60):
        k = np.concatenate([parts[i] for i in rng.integers(len(parts), size=len(parts))])
        s = clock(h[k], False, 300)
        a.append(s)
        b.append(clock(h[k], True, 300)-s)
    print(f"  sampling error: 3.6's system +- {np.std(a):.0f}, banking's extra +- {np.std(b):.1f}")
