"""Re-derive the 13 anchors that have US or British human results, with the measured conversions instead of the judged -80 and -20.

Raw figures are those of chessmaster/docs/Anchor_Pool_Proposal.md section 3.1. US: USCF from CRA tests (48 games) with 80 off for game-in-30
tests, as there. UK: Hallsworth's human column (opponents at 8 x grade + 600). The British conversion moved between 1983-84 and 1994-97; the games
fall between, so a share W of the later curve is used and its uncertainty carried. Era FIDE, not today's.
"""
import json, sys
import numpy as np
from scipy.optimize import brentq
sys.path.insert(0, "../human")
import fit as H

US86 = json.load(open("curve_us.json"))["uscf_1986_91"]; US98 = json.load(open("curve_us.json"))["uscf_1998"]; UK95 = json.load(open("curve_uk.json"))["british_1994_97"]
UK84 = dict(at=[1900, 2000, 2100, 2200, 2300, 2400, 2500], offset=[-31, -26, -20, -15, -9, -4, 2], se=[20, 17, 13, 9, 6, 7, 10])      # sccu.py
W, WSD = .6, .25                      # share of the 1994-97 curve for games of about 1986-96
# name: (USCF, games), (British Elo, games), prior mean of the project
RAW = dict(supercon=((2018, 48), (1784, 60), 1840), fexcelp=(None, (1916, 220), 1900), cforteb=(None, (1959, 220), 1940), cexpert=(None, (2012, 68), 1990),
           sfortea=((2139, 48), (1975, 200), 2005), amsterd=(None, (2054, 182), 2050), dallas32=(None, (2069, 197), 2055), diablo68=((2229, 48), (2122, 138), 2095),
           fdes2265=((2265, 48), (2105, 230), 2125), alm32=(None, (2156, 241), 2135), risc2500=((2307, 48), (2270, 67), 2240), montreux=((2415, 48), (2288, 54), 2280),
           port32t=((2376, 48), (2340, 82), 2300))
# When the human results were earned: CRA test or release (human/year_effect.py); British results came in over the years after it, taken as two years later, 1996 at most (J).
YEAR = dict(supercon=1985, fexcelp=1986, cforteb=1987, cexpert=1987, sfortea=1988, amsterd=1986, dallas32=1987, fdes2265=1988, alm32=1989, diablo68=1991, risc2500=1993, montreux=1995, port32t=1990)
rng = np.random.default_rng(3); n = 4000


def to_1986(name, era):
    """Undo the drift of the FIDE scale between a machine's own years and 1986. Drift 1986 to 1998: combine.py; nobody was listed below 2200 in 1986, so its value at 2200 is kept below that.
    anchors.json holds a first pass; a second one, with the drift that results from it, moves no machine by more than 3, so the stored file, which Chessmaster was fitted on, is kept: do not commit a rewrite of it alone."""
    d = json.load(open("../combine.json"))["drift_1986_98"]; us, uk, _ = RAW[name]; t = [(YEAR[name], 1 / (330 ** 2 / us[1] + 45 ** 2))] if us else []
    t.append((min(YEAR[name] + 2, 1996), 1 / (330 ** 2 / uk[1] + 45 ** 2))); t = sum(a * w for a, w in t) / sum(w for _, w in t)
    return era - (d["d0"] + d["d1"] * (max(era, 2200) - d["centre"]) / 100) * (t - 1986) / 12, t


def us_offset(f, z):
    """1986-91 curve from 2200 up; below, the shape of 1998 (floor 2000) shifted to meet it at 2200."""
    hi = np.interp(f, US86["at"], np.array(US86["offset"]) + z[0] * np.array(US86["se"]))
    if f >= 2200: return hi
    o = np.array(US98["offset"]) + z[0] * np.array(US98["se"])
    return np.interp(f, US98["at"], o) - np.interp(2200, US98["at"], o) + np.interp(2200, US86["at"], np.array(US86["offset"]) + z[0] * np.array(US86["se"]))


def uk_offset(f, z):
    w = np.clip(W + WSD * z[1], 0, 1); a = [np.interp(f, c["at"], np.array(c["offset"]) + z[0] * np.array(c["se"])) for c in (UK84, UK95)]
    return (1 - w) * a[0] + w * a[1]


inv = lambda r, off, z: brentq(lambda f: f + off(f, z) - r, 1500, 2900)
if __name__ == "__main__":
    line = {a: H.REFIT[r]["refit"] for a, r, *_ in H.dedicated()}; rows = []; Z = rng.normal(size=(400, 2)); d_us, d_uk = [], []
    print("anchor     USCF -> FIDE        British -> FIDE     gap US-UK (was)   combined    prior  change   line from FIDE-rated games")
    for a, (us, uk, pr) in RAW.items():
        g = [None, None]
        for k, (x, off) in enumerate(((us, us_offset), (uk, uk_offset))):
            if x:
                q = np.array([inv(x[0], off, z) for z in Z]); g[k] = (inv(x[0], off, (0, 0)), q.std(), 330 / x[1] ** .5)
        v = [(m, (s * s + e * e + 40 ** 2) ** -1) for m, s, e in filter(None, g)]                # 40: identity, level and pool differences between routes
        c = sum(m * w for m, w in v) / sum(w for _, w in v); se = sum(w for _, w in v) ** -.5; rows.append((a, c, se, pr, line[a], g))
        old = (us[0] - 80 - (uk[0] - 20)) if us else None
        L = 2536 + .55 * (line[a] - 2500)
        f = lambda t: f"{t[0]:4.0f} +-{(t[1] ** 2 + t[2] ** 2) ** .5:3.0f}" if t else "         "
        print(f"{a:9s} {us[0] if us else '':>4} -> {f(g[0])}   {uk[0]} -> {f(g[1])}   " + (f"{g[0][0] - g[1][0]:+4.0f} ({old:+4.0f})" if us else " " * 11) + f"      {c:4.0f} +-{se:3.0f}   {pr}  {c - pr:+4.0f}     {L:4.0f}")
    b = [r for r in rows if r[5][0]]; gap = [r[5][0][0] - r[5][1][0] for r in b]
    print("mean US - UK gap %+.0f +- %.0f on %d machines (old conversions %+.0f)" % (np.mean(gap), np.std(gap, ddof=1) / len(gap) ** .5, len(gap), np.mean([RAW[r[0]][0][0] - 80 - RAW[r[0]][1][0] + 20 for r in b])))
    c, p, s = (np.array([r[k] for r in rows]) for k in (1, 3, 4)); print("mean change from the prior %+.0f; spread of the 13: %.0f, prior %.0f" % ((c - p).mean(), c.std(), p.std()))
    k = np.polyfit(s - 1900, c, 1); print("anchors on SSDF refit: %.0f at 1900, slope %.2f; the line from FIDE-rated games gives %.0f, slope 0.55" % (k[1], k[0], 2536 - .55 * 600))
    print("line minus anchors: mean %+.0f, for the five strongest %+.0f" % (np.mean(2536 + .55 * (s - 2500) - c), np.mean((2536 + .55 * (s - 2500) - c)[np.argsort(s)[-5:]])))
    out = {r[0]: dict(fide_era=round(r[1]), fide_1986=round(to_1986(r[0], r[1])[0]), year=round(to_1986(r[0], r[1])[1], 1), se=round(r[2]), prior=r[3]) for r in rows}
    print("on the 1986 scale: " + ", ".join(f"{k} {v['fide_1986']} ({v['fide_1986'] - v['fide_era']:+d}, {v['year']})" for k, v in out.items())); json.dump(out, open("anchors.json", "w"), indent=1)
