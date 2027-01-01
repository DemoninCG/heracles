"""Recounts behind entry 3 of docs/AGENT_DISCUSSION_ROUND_TABLE_2.md. No games, no training.

    python -B research/referee/roundtable2.py            # archives
    python -B research/referee/roundtable2.py siblings   # needs build/full*.bin

Everything on referee/starts uses the same resampled opening families, so
differences between arms keep their pairing.
"""

import gzip
import json
import math
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
REF, BIG = ROOT / "research/referee/matches", ROOT / "research/bigdata/matches"
K = 1600/math.log(10)           # Elo per unit of score near an even match


def read(path):
    with gzip.open(path, "rt") as f:
        return [json.loads(s) for s in f]


GROUP = {r["id"]: r["cluster"] for r in read(ROOT / "research/referee/starts.jsonl.gz")}
FAMILIES = sorted(set(GROUP.values()))
MEMBER = {f: [i for i in GROUP if GROUP[i] == f] for f in FAMILIES}
RNG = np.random.default_rng(1)
DRAWS = [np.concatenate([MEMBER[f] for f in RNG.choice(FAMILIES, len(FAMILIES))]) for _ in range(4000)]


def elo(p):
    return 400*math.log10(p/(1-p))


class Arm:
    def __init__(self, *paths):
        self.v = np.full(512, np.nan)
        self.seconds = 0
        for p in paths:
            h, *rows = read(p)
            self.cap, self.other = h["cap"], h["other"]
            self.seconds += h["seconds"]
            for r in rows:
                self.v[r["id"]] = sum(g[0] for g in r["games"])/4
        self.elo = elo(np.nanmean(self.v))
        self.boot = np.array([elo(np.nanmean(self.v[d])) for d in DRAWS])
        self.price = math.log2(self.other/self.cap)


def show(label, value, boot, form="{:+.0f}"):
    lo, hi = np.percentile(boot, [2.5, 97.5])
    print(f"  {label:66s} {form.format(value)} [{form.format(lo)}, {form.format(hi)}]")


def contrast(label, a, b):
    d = a.v-b.v
    show(label, 100*np.nanmean(d), np.array([100*np.nanmean(d[k]) for k in DRAWS]), "{:+.2f}")


def pooled(arms, slope, at):
    """Every arm moved to one price at a common slope, then weighted by precision."""
    y = np.array([a.elo+slope*(a.price-at) for a in arms])
    b = np.array([a.boot+slope*(a.price-at) for a in arms])
    w = np.linalg.inv(np.cov(b)).sum(0)
    w /= w.sum()
    return w @ y, w @ b, w


def archives():
    r, b = lambda n: Arm(REF/f"{n}.jsonl.gz"), lambda n: Arm(BIG/f"{n}.jsonl.gz")
    print("What is speed worth to 3.6 itself? (points per doubling)")
    slow, fast, half65, half160 = r("slow-b"), r("fast-b"), r("half-65"), r("half-160")
    for name, a in (("9% fewer counts, 65k", slow), ("25% more counts, 65k", fast), ("half the counts, 65k", half65), ("half the counts, 164k", half160)):
        show(name, a.elo/-a.price, a.boot/-a.price)
    x = np.array([-a.price for a in (slow, fast, half65)])
    w = np.array([1/a.boot.std()**2 for a in (slow, fast, half65)])
    fit = lambda e: (w*x*e).sum()/(w*x*x).sum()
    e = np.array([slow.elo, fast.elo, half65.elo])
    s = fit(e)
    show("one slope for all three 65k matches", s, np.array([fit(np.array(t)) for t in zip(slow.boot, fast.boot, half65.boot)]))
    print(f"  misfit: chi-square {(w*(e-s*x)**2).sum():.1f} on 2 degrees of freedom")

    print("\nRC32+E: the published four, and all of them read together")
    a65, b65, a164, b164 = (b(f"RC32E_{n}") for n in ("PR976_65k", "PR950_65k", "PR976_164k", "PR950_164k"))
    for n, a in (("65k at 1.024x", a65), ("65k at 1.052x", b65), ("164k at 1.024x", a164), ("164k at 1.053x", b164)):
        show(n, a.elo, a.boot)
    ram, ram160 = r("ram"), r("ram-160")
    for slope in (141, 185, 260):
        for at in (0.0, math.log2(1.024), math.log2(1.045)):
            v, d, w = pooled((a164, b164), slope, at)
            v2, d2, _ = pooled((a65, b65, a164, b164), slope, at)
            print(f"  slope {slope}, price {2**at:.3f}x:  164k pair {v:+.0f} [{np.percentile(d,2.5):+.0f}, {np.percentile(d,97.5):+.0f}]"
                  f"   all four {v2:+.0f} [{np.percentile(d2,2.5):+.0f}, {np.percentile(d2,97.5):+.0f}]")
    show("the gap between the two 164k arms", a164.elo-b164.elo, a164.boot-b164.boot)
    print(f"  a slope of 141 to 260 predicts {141*(b164.price-a164.price):.0f} to {260*(b164.price-a164.price):.0f}")
    contrast("RC32+E 164k at 1.024x minus full RAM1C equal, points", a164, ram160)

    print("\nIs it three-bit activation, or width?")
    small, ch = r("ram-real"), b("CH80_T36_RCS_EQ_65k")
    contrast("integer H80 + RAM1C small, minus RAM1C on 3.6's network, equal 65k, points", ch, ram)
    for n in ("F2_ALL_65k", "F2_ALL_PRICED_65k", "F3_ALL_PRICED_65k", "F7_3B_C_PRICED_65k"):
        h, *rows = read(BIG/f"{n}.jsonl.gz")
        p = np.array([sum(g[0] for g in q["games"])/4 for q in rows])
        se = p.std(ddof=1)/math.sqrt(len(p))
        d = math.log2(h["cap"]/h["other"])
        print(f"  {n:24s} {elo(p.mean()):+.0f} +- {K*se:.0f} at {h['cap']} v {h['other']}; moved to equal counts at 185 a doubling {elo(p.mean())-185*d:+.0f}")
    h7 = b("DIAG_H_F7_16k")
    show("F7 (H96, three-bit, float sums) on its own, equal 16k", h7.elo, h7.boot)

    print("\nWhat can a match of n pairs see?")
    direct = np.mean([np.nanstd(a.v, ddof=1) for a in (a65, b65, ram)])
    direct164 = np.mean([np.nanstd(a.v, ddof=1) for a in (a164, b164, ram160)])
    diff = np.nanstd(a65.v-b65.v, ddof=1)
    boot = lambda a: a.boot.std()
    print(f"  spread of one pair's score: 65k {100*direct:.1f} points, 164k {100*direct164:.1f}; of a difference of two arms, 65k {100*diff:.1f}")
    se = 100*diff/16
    from statistics import NormalDist
    z = NormalDist()
    for true in (0, 5, 10, 15):
        print(f"  a change truly worth {true:+d} Elo passes '+1.0 point' on 256 starts with probability {1-z.cdf((1-100*true/K)/se):.2f}")
    for k in (5, 10):
        best = np.mean(np.max(RNG.normal(0, se, (20000, k)), 1))*K/100
        print(f"  the best of {k} worthless changes shows {best:+.0f} Elo on average")
    for n in (256, 1024, 4096):
        print(f"  {n:5d} direct pairs: +-{1.96*K*direct/math.sqrt(n):.0f} Elo at 65k, +-{1.96*K*direct164/math.sqrt(n):.0f} at 164k")
    print(f"  host time for 256 pairs with six workers: 65k {a65.seconds/60:.0f} minutes, 164k {a164.seconds/60:.0f}")


def siblings():
    """How much of a child's error do the siblings already searched reveal?"""
    sys.path.insert(0, str(ROOT / "research/referee"))
    from inherit import FULL
    from pilot import PLAIN
    x = np.concatenate([np.fromfile(p, FULL) for p in sorted((ROOT / "research/referee/build").glob("full*.bin"))])
    ok = (x["kind"] == PLAIN) & (np.abs(x["value"]) < 2000)
    use = (ok.sum(1) >= 6) & (np.abs(x["parent"]) < 1000)
    x, ok = x[use], ok[use]
    order = np.argsort(~ok, 1, kind="stable")[:, :6]        # the first six ordinary safe quiets, in history's order
    t = np.take_along_axis(x["value"], order, 1).astype(float)
    h = np.take_along_axis(x["own"], order, 1).astype(float)
    c = np.polyfit(h.ravel(), t.ravel(), 1)
    e = t-np.polyval(c, h)
    a, b = slice(0, None, 2), slice(1, None, 2)
    print(f"{len(x):,} families, first six ordinary safe quiet moves in history's order. Error of 3.6 against Stockfish's static score")
    print("  child   as it is   after its elder siblings' mean error   best factor")
    for k in range(1, 6):
        seen = e[:, :k].mean(1)
        g = (seen[a] @ e[a, k])/(seen[a] @ seen[a])
        print(f"  {k+1:3d}     {np.sqrt(np.mean(e[b, k]**2)):6.0f}     {np.sqrt(np.mean((e[b, k]-g*seen[b])**2)):6.0f}                                  {g:.2f}")
    p = x["parent"]-np.polyval(np.polyfit(x["parent_own"].astype(float), x["parent"].astype(float), 1), x["parent_own"])
    g = (p[a] @ e[a, 1])/(p[a] @ p[a])
    print(f"  second child after the parent's own error instead: {np.sqrt(np.mean((e[b, 1]-g*p[b])**2)):.0f} (factor {g:.2f})")
    for name, noise in (("60 cp", 60), ("120 cp", 120)):
        seen = e[:, 0]+RNG.normal(0, noise, len(e))
        g = (seen[a] @ e[a, 1])/(seen[a] @ seen[a])
        print(f"  second child if the first one's error is known only to {name}: {np.sqrt(np.mean((e[b, 1]-g*seen[b])**2)):.0f} (factor {g:.2f})")


if __name__ == "__main__":
    siblings() if "siblings" in sys.argv else archives()
