"""Heracles 3.3 and 3.6 on the FIDE scale of 1986 and of today: all evidence in one estimate (30 Dec 2026).  python combine.py   (numpy, scipy; writes combine.json)

Move quality is judged by Stockfish 19 (31 Dec 2026). `python combine.py sf10` or `both` shows the result with Stockfish 10 or the mean of the two, and writes nothing.

Unknowns, on the 1986 scale: 3.3, 3.6, the mean of 13 old machines of known rating (y), the bias b of the move-quality measure on machines, and the drift
d(x) = d0 + d1 (x - 2450) / 100: the rating in 1998 less the rating in 1986 for the same play. Observations:
  1 CCRL     timed games against CCRL engines -> SSDF refit (human/crosswalk.json) -> line through 705 games of machines against FIDE-rated people, mean year 1998.7 (human/fit.py)
  2 vintage  3.3's 361 games against 17 old machines on measured USCF and British conversions (uscf/, exact joint fit); their mean date is about 1990
  3 moves    Heracles and the 13 machines against players of 1985-87 and of 1993-2003 (moves/era86.py)
  4 machines the same 13 by their conversions and by the line of route 1
Routes 1 and 2 rest on games against machines, so they share the error of one program doing better or worse against people than its strength against machines
says (tau, 35 in the human games); it is added after the weighting. JUDGED figures are marked J.
Today's FIDE: the 1998 figure less the drift between the 1993-2003 and the present players of the same move quality.
"""
import json, sys
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares

WHICH = {"sf19": ["judge"], "sf10": ["judge_sf10"], "both": ["judge", "judge_sf10"]}[sys.argv[1] if len(sys.argv) > 1 and __name__ == "__main__" else "sf19"]
H = Path(__file__).resolve().parent; rng = np.random.default_rng(4); N = 400_000; Z = lambda s=1.0: rng.normal(0, s, N)
pair = lambda s, r: (lambda c: (r ** .5 * c + (1 - r) ** .5 * Z(s), r ** .5 * c + (1 - r) ** .5 * Z(s)))(Z(s))      # two errors of sd s with correlation r
CCRL = dict(h33=(2312, 22), h36=(2697, 20))                                   # gauntlet/summary.py
VINTAGE = 2468, 37, .77                                                       # joint_check.py --priors era; sd; its rise to 2495 on the anchors dated to 1986, as a share of the drift at 2300
X = json.load(open(H / "human/crosswalk.json")); xab = rng.multivariate_normal([X["a"], X["b"]], X["cov"], N)
LINE = [2535.96, 0.55052], [[259.66, 0.18626], [0.18626, 0.0025420]]          # human/fit.py, "games only"
M = json.load(open(H / "moves/era86.json")); mo = np.mean([M[k]["obs"] for k in WHICH], 0); mc = np.mean([M[k]["cov"] for k in WHICH], 0)
A = json.load(open(H / "uscf/anchors.json")); w = np.array([M["judge"]["w"][k] for k in A]); known = float(w @ [A[k]["fide_era"] for k in A])
sys.argv = sys.argv[:1]; sys.path.insert(0, str(H / "human")); import fit as F
ssdf = float(w @ [{a: F.REFIT[r]["refit"] for a, r, *_ in F.dedicated()}[k] for k in A])

hab = rng.multivariate_normal(*LINE, N); sc = pair(X["scatter"], .7); cond = Z(12)                                  # J: pondering, book, clock
def r1(i, v):
    c = CCRL[v][0] + Z(CCRL[v][1]); s = xab[:, 0] + xab[:, 1] * (c - X["centre"]) + sc[i]; return hab[:, 0] + hab[:, 1] * (s - 2500) + cond
conv = Z(30)                                                                  # shared error of the conversions
e = rng.multivariate_normal(np.zeros(6), mc, N).T; g = pair(42, .6); one = Z(25)                                    # J: judge and method for Heracles; the 13 machines as a sample
OBS = np.array([r1(0, "h33"), r1(1, "h36"), VINTAGE[0] + Z(VINTAGE[1]) + conv, known + conv + Z(12), hab[:, 0] + hab[:, 1] * (ssdf - 2500) + Z(12),
                mo[0] + e[0] + g[0], mo[1] + e[1] + g[1], mo[2] + e[2] + g[0], mo[3] + e[3] + g[1], known + mo[4] + e[4] + one, known + mo[5] + e[5] + one])
NAMES = ["CCRL 3.3 (1998)", "CCRL 3.6 (1998)", "vintage 3.3 (1990)", "13 machines, conversions", "13 machines, human games", "moves 3.3 (1986)", "moves 3.6 (1986)", "moves 3.3 (1998)", "moves 3.6 (1998)",
         "moves, machines (1986)", "moves, machines (1998)"]
y, V = OBS.mean(1), np.cov(OBS); Li = np.linalg.inv(np.linalg.cholesky(V)); d = lambda x, p: p[4] + p[5] * (x - 2450) / 100
PRIOR = [(2, 2160, 100), (3, 0, 60), (4, 0, 40), (5, 10, 20)]                                 # J: the 13 machines (nearly free); bias; drift; its slope (from 1998 to today low ratings fell more too, 30 per 100 points)


def model(p):
    a, c, m, b = p[:4]; D = d(np.array([a, c, m, 2300]), p)
    return np.array([a + D[0], c + D[1], a + VINTAGE[2] * D[3], m + .3 * D[2], m + D[2], a + b, c + b, a + D[0] + b, c + D[1] + b, m + b, m + D[2] + b])


def solve(y, prior=PRIOR, keep=None):
    k = np.arange(len(y)) if keep is None else np.array(keep); L = Li if keep is None else np.linalg.inv(np.linalg.cholesky(V[np.ix_(k, k)]))
    o = least_squares(lambda p: np.r_[L @ (y - model(p))[k], [(p[i] - m) / s for i, m, s in prior]], [2480, 2690, 2160, 20, -20, 10]); return o.x, np.linalg.inv(o.jac.T @ o.jac), 2 * o.cost


if __name__ == "__main__":
    p, C, chi = solve(y); tau = np.array([[1, .7], [.7, 1]]) * 35.4 ** 2 * .8  # J: route 3 carries part of the weight and does not share it
    print("observation                 value   fitted"); [print(f"  {n:26s} {a:.0f}+-{s:.0f}  {f:.0f}") for n, a, s, f in zip(NAMES, y, V.diagonal() ** .5, model(p))]
    print(f"chi2 {chi:.1f} on {len(y) + len(PRIOR) - len(p)}; bias of move quality {p[3]:+.0f}+-{C[3, 3] ** .5:.0f}; drift 1986 to 1998: " + "  ".join(f"{x}: {d(x, p):+.0f}+-{(C[4, 4] + 2 * C[4, 5] * (x - 2450) / 100 + C[5, 5] * ((x - 2450) / 100) ** 2) ** .5:.0f}" for x in (2100, 2200, 2300, 2400, 2500, 2600, 2700)))
    for lab, k, pr in (("without move quality", [0, 1, 2, 3, 4], PRIOR), ("move quality and machines only", [3, 4, 5, 6, 7, 8, 9, 10], PRIOR), ("without the machines", [0, 1, 2, 5, 6, 7, 8], PRIOR), ("no prior on the drift", None, PRIOR[:2])):
        q, _, _ = solve(y, pr, k); print(f"  {lab:32s} 3.3 {q[0]:.0f}  3.6 {q[1]:.0f}  drift at them {d(q[0], q):+.0f} {d(q[1], q):+.0f}")
    P = rng.multivariate_normal(p, C, N) ; t = rng.multivariate_normal([0, 0], tau, N); now86 = P[:, :2] + t; at98 = np.stack([P[:, i] + d(P[:, i], P.T) + t[:, i] for i in (0, 1)], 1)
    D = [dict(judge=((2438, 131), (2695, 53)), judge_sf10=((2510, 143), (2805, 87)))[k] for k in WHICH]      # moves: (1998 rating, drift to today) of 3.3 and 3.6 by judge
    drift = lambda x: float(np.mean([np.interp(x, [a[0], b[0]], [a[1], b[1]]) if a[0] <= x <= b[0] else a[1] + (x - a[0]) * (b[1] - a[1]) / (b[0] - a[0]) for a, b in D]))
    e98 = at98.mean(0); dz = pair(28, .6); T = np.stack([at98[:, i] - drift(e98[i]) - (drift(e98[i] + 50) - drift(e98[i] - 50)) / 100 * (at98[:, i] - e98[i]) + dz[i] for i in (0, 1)], 1)
    US = [2300, 2400, 2500, 2600], [64, 91, 98, 94]; out = {}                     # USCF 1986-91 less FIDE (uscf/curve_us.json); 1986 alone is the same
    for i, v in enumerate(("3.3", "3.6")):
        f = now86[:, i]; o = dict(fide_1986=f.mean(), sd=f.std(), fide_1998=e98[i], fide_today=T[:, i].mean(), sd_today=T[:, i].std(), uscf_1986=f.mean() + np.interp(f.mean(), *US)); out[v] = {k: round(float(z), 1) for k, z in o.items()}
        print(f"{v}: CCRL {CCRL['h' + v.replace('.', '')][0]} | FIDE 1986 {o['fide_1986']:.0f} +- {o['sd']:.0f} (95% {f.mean() - 1.96 * f.std():.0f} to {f.mean() + 1.96 * f.std():.0f}) | 1998 {e98[i]:.0f} +- {at98[:, i].std():.0f} | today {o['fide_today']:.0f} +- {o['sd_today']:.0f} | USCF 1986 {o['uscf_1986']:.0f}")
    g6, gt = now86[:, 1] - now86[:, 0], T[:, 1] - T[:, 0]; print(f"gain 1986 {g6.mean():.0f} +- {g6.std():.0f}, today {gt.mean():.0f} +- {gt.std():.0f}")
    out["gain"] = dict(fide_1986=round(g6.mean(), 1), sd=round(g6.std(), 1), today=round(gt.mean(), 1), sd_today=round(gt.std(), 1)); out["drift_1986_98"] = dict(d0=p[4], d1=p[5], centre=2450)
    if WHICH == ["judge"]: json.dump(out, open(H / "combine.json", "w"), indent=1)
