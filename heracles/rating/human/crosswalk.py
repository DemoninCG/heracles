"""CCRL 40/15 <-> SSDF (Athlon 1200, 40/2) from engine versions that stand on both lists.

The published SSDF figures are NOT used for the scale: they are a mean opponent plus a performance term, which squeezes the list,
and editions cannot be mixed: Dec 1988 -> Apr 1990 moved the pool's anchors by -69 to -105, Apr 1990 -> Feb 1997 by +43 to -11, and
Jan 1999 -> Dec 2023 by a nearly even -91 to -97. ssdf_refit.json, made by ssdf_raw.py from the 164,420 game scores printed in the
2023 list, replaces them. `python crosswalk.py published` shows the difference.

Both are the same amount of chess: 40 moves in 15 minutes of an i7-4770K is close to 40 moves in 2 hours of an Athlon 1200.
CCRL rows are the single-CPU (32-bit where both exist) entries of 24 December 2026; SSDF rows are from the list of
31 December 2023. Error-in-variables least squares with a free scatter term for version and hardware mismatch.
"""
import json, sys
from pathlib import Path
import numpy as np
from scipy.optimize import minimize

# name: SSDF rating, its half-width; CCRL rating, its half-width (both 95%)
PAIRS = {
    "Hiarcs 14": (3095, 29, 2983, 8), "Naum 4": (2990, 23, 2954, 9), "Fritz 13": (2988, 43, 2983, 9),
    "Shredder 12": (2979, 24, 2951, 6), "Fritz 12": (2949, 25, 2906, 9), "Fritz 11": (2909, 23, 2868, 9),
    "Rybka 1.2": (2907, 24, 2879, 13), "Hiarcs 11.1": (2874, 21, 2801, 12), "Junior 10.1": (2865, 17, 2719, 21),
    "Fritz 10": (2845, 33, 2788, 13), "Junior 10": (2841, 21, 2750, 11), "Hiarcs 10 HM": (2834, 20, 2723, 17),
    "Zap!Chess Zanzibar": (2833, 19, 2791, 14), "Fruit 2.2.1": (2830, 18, 2749, 11), "Shredder 10": (2825, 20, 2780, 11),
    "Spike 1.2": (2818, 22, 2750, 6), "Fritz 9": (2814, 16, 2749, 12), "Shredder 9": (2812, 20, 2734, 15),
    "Chess Tiger 2007": (2802, 20, 2680, 10), "Pro Deo 2": (2793, 30, 2680, 18), "Junior 9": (2783, 25, 2673, 15),
    "Pro Deo 1.86": (2762, 28, 2690, 24), "Spike 1.1": (2762, 30, 2690, 13), "Hiarcs 9": (2737, 17, 2621, 16),
    "Gandalf 6": (2733, 22, 2628, 9), "Chess Tiger 2004": (2725, 21, 2585, 21), "Chess Tiger 15": (2720, 19, 2632, 14),
    "Pro Deo 1.1": (2709, 22, 2569, 24), "Ruffian 1.0.x": (2677, 23, 2599, 17),
}
ROW = {"Hiarcs 10 HM": "Hiarcs 10 HyperModern", "Shredder 10": "Shredder 10 UCI", "Shredder 9": "Shredder 9 UCI", "Ruffian 1.0.x": "Ruffian 1.0.1",
       "Hiarcs 14": "Hiarcs 14"}
REFIT = json.loads(Path(__file__).with_name("ssdf_refit.json").read_text())


def refitted():
    out = {}
    for k, (s, se, c, ce) in PAIRS.items():
        r = REFIT[ROW.get(k, k) + " Athlon 1.2 GHz"]
        assert r["published"] == s, (k, r)
        out[k] = (r["refit"], 1.96 * r["se"], c, ce)
    return out


def fit(pairs=PAIRS, centre=2700.0):
    s, se, c, ce = (np.array(x, float) for x in zip(*pairs.values()))
    se, ce = se / 1.96, ce / 1.96

    def nll(t, full=False):
        a, b, ls = t
        v = se ** 2 + (b * ce) ** 2 + np.exp(2 * ls)
        r = s - a - b * (c - centre)
        return 0.5 * np.sum(r * r / v + np.log(v))
    o = minimize(nll, [2780, 1, 3], method="Nelder-Mead", options=dict(maxiter=20000, xatol=1e-6, fatol=1e-9))
    h = 1e-2 * np.array([10, 0.02, 0.5])
    H = np.array([[(nll(o.x + ei + ej) - nll(o.x + ei - ej) - nll(o.x - ei + ej) + nll(o.x - ei - ej)) / (4 * h[i] * h[j])
                   for j, ej in enumerate(np.diag(h))] for i, ei in enumerate(np.diag(h))])
    return dict(centre=centre, a=o.x[0], b=o.x[1], scatter=float(np.exp(o.x[2])), cov=np.linalg.inv(H)[:2, :2].tolist(), n=len(s))


if __name__ == "__main__":
    P = PAIRS if "published" in sys.argv else refitted()
    f = fit(P)
    print(f"SSDF = {f['a']:.0f} + {f['b']:.3f} (CCRL - {f['centre']:.0f});  se {f['cov'][0][0]**.5:.0f}, {f['cov'][1][1]**.5:.3f};"
          f"  scatter {f['scatter']:.0f};  n {f['n']}")
    for x in (2300, 2500, 2600, 2700, 2800):
        d = np.array([1, x - f["centre"]])
        print(x, round(f["a"] + f["b"] * (x - f["centre"])), "+-", round(1.96 * float(d @ np.array(f["cov"]) @ d) ** 0.5))
    print("mean SSDF - CCRL:", round(np.mean([p[0] - p[2] for p in P.values()])))
    if P is not PAIRS:
        Path(__file__).with_suffix(".json").write_text(json.dumps(f, indent=1) + "\n")
