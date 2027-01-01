"""What is speed worth, and how much slowdown can each gain pay for?

    python -B research/referee/exchange.py

Elo differences, not score differences, so that lopsided and even matches can
be compared. Intervals resample opening families, the same draw for every arm
on the same starts.
"""

import math

import numpy as np

from match import DATA, clusters, points, read


def main():
    group = clusters()
    families = np.unique(list(group.values()))
    member = {f: [i for i in group if group[i] == f] for f in families}
    rng = np.random.default_rng(1)
    draws = [np.concatenate([member[f] for f in rng.choice(families, len(families))]) for _ in range(4000)]
    elo = lambda p: 400*math.log10(p/(1-p))

    def arm(*names):
        x = {}
        for n in names:
            x.update(points(read(DATA / f"{n}.jsonl.gz")[1:]))
        value = np.full(max(group)+1, np.nan)
        for i, v in x.items():
            value[i] = v
        return elo(np.nanmean(value)), np.array([elo(np.nanmean(value[d])) for d in draws])

    def show(label, value, boot, form="{:+.0f}"):
        lo, hi = np.percentile(boot, [2.5, 97.5])
        print(f"{label:58s} {form.format(value)} [{form.format(lo)}, {form.format(hi)}]")

    print("3.6 against itself, Elo per doubling")
    h65, h160 = arm("half-65"), arm("half-160")
    slow, fast = arm("slow-b"), arm("fast-b")
    small, quarter = math.log2(65536/59584), math.log2(81920/65536)
    show("  half the counts, at 65k", -h65[0], -h65[1])
    show("  half the counts, at 164k", -h160[0], -h160[1])
    show("    change with depth", h65[0]-h160[0], h65[1]-h160[1])
    show("  9% fewer counts, at 65k", -slow[0]/small, -slow[1]/small)
    show("  25% more counts, at 65k", fast[0]/quarter, fast[1]/quarter)
    for name, low, high in (("RAM1C", ("ram",), ("ram-160",)), ("family player", ("fam-65",), ("fam-160",))):
        a, b = arm(*low), arm(*high)
        print(f"\n{name}, starts 0-255")
        show("  equal counts, 65k", *a)
        show("  equal counts, 164k", *b)
        show("    change with depth", b[0]-a[0], b[1]-a[1])
        show("  slowdown it can pay for, 65k", 2**(-a[0]/h65[0]), 2**(-a[1]/h65[1]), "{:.2f}x")
        show("  slowdown it can pay for, 164k", 2**(-b[0]/h160[0]), 2**(-b[1]/h160[1]), "{:.2f}x")
    print()
    show("RAM1C, 65k, all 512 starts", *arm("ram", "ram-b"))
    show("RAM1C, 65k, 1.10x and small memory, all 512 starts", *arm("ram-real", "ram-real-b"))


if __name__ == "__main__":
    main()
