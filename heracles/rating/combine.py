"""Heracles 3.3 and 3.6 on a human scale: all routes in one estimate (30 Dec 2026).  python combine.py   (numpy; writes combine.json)

Routes, all to "1990s FIDE" (the scale of the 705 games against FIDE-rated players, 1991-2009, mean year 1998):
  1 CCRL     timed games against CCRL engines -> SSDF refit (human/crosswalk.json) -> the line through the human games (human/fit.py, games only)
  2 vintage  3.3's 361 games against 17 old machines, anchors on measured USCF and British conversions (uscf/, exact joint fit)
  3 moves    quality of the moves against 1993-2003 players, less the same measure's bias on 13 machines of known rating (moves/, uscf/machines_by_moves.py)
Routes 1 and 2 rest on games against machines, so they share the error of one program doing better or worse against people than its strength against machines says
(tau, 35 in the human games); it is added after the weighting. JUDGED figures are marked J.
Today's FIDE: the 1990s figure less the drift between the 1993-2003 and the present players of the same move quality.
"""
import json
from pathlib import Path
import numpy as np

H = Path(__file__).resolve().parent; rng = np.random.default_rng(4); N = 400_000; Z = lambda s=1.0: rng.normal(0, s, N)
pair = lambda s, r: (lambda c: (r ** .5 * c + (1 - r) ** .5 * Z(s), r ** .5 * c + (1 - r) ** .5 * Z(s)))(Z(s))      # two errors of sd s with correlation r

# route 1
CCRL = dict(h33=(2312, 22), h36=(2697, 20))                                   # gauntlet/summary.py
X = json.load(open(H / "human/crosswalk.json")); xab = rng.multivariate_normal([X["a"], X["b"]], X["cov"], N)
LINE = [2535.96, 0.55052], [[259.66, 0.18626], [0.18626, 0.0025420]]          # human/fit.py, "games only"
hab = rng.multivariate_normal(*LINE, N); sc = pair(X["scatter"], .7); cond = Z(12)                                  # J: pondering, book, clock
def r1(i, v):
    c = CCRL[v][0] + Z(CCRL[v][1]); s = xab[:, 0] + xab[:, 1] * (c - X["centre"]) + sc[i]; return hab[:, 0] + hab[:, 1] * (s - 2500) + cond
R = [r1(0, "h33"), r1(1, "h36")]
# route 2: joint fit +-37, shared scale +-30, nine years between the two scales +-20 (J)
R.append(2468 + Z(37) + Z(30) + Z(20))
# route 3: mean of the two judges (Stockfish 19, 10), each less its bias on the machines; sampling, bias, and choice of judge and method (J)
MQ = dict(h33=((2438 - 5) + (2510 - 26)) / 2, h36=((2695 - 5) + (2805 - 26)) / 2)
b = Z(30); g = pair(42, .6); R += [MQ["h33"] + Z(22) + b + g[0], MQ["h36"] + Z(42) + 1.2 * b + g[1]]
R = np.array(R); y = R.mean(1); V = np.cov(R); A = np.array([[1, 0], [0, 1], [1, 0], [1, 0], [0, 1]], float); W = np.linalg.inv(V)
C = np.linalg.inv(A.T @ W @ A); e = C @ A.T @ W @ y; res = y - A @ e; chi = float(res @ W @ res)
tau = np.array([[1, .7], [.7, 1]]) * 35.4 ** 2 * .8                           # J: route 3 carries part of the weight and does not share it
C = C + tau
# today's FIDE
D = [((2438, 131), (2695, 53)), ((2510, 143), (2805, 87))]                    # moves: (1990s rating, drift) of 3.3 and 3.6 by judge
drift = lambda x: float(np.mean([np.interp(x, [p[0], q[0]], [p[1], q[1]]) if p[0] <= x <= q[0] else p[1] + (x - p[0]) * (q[1] - p[1]) / (q[0] - p[0]) for p, q in D]))
P = rng.multivariate_normal(e, C, N); dz = pair(28, .6)
M = np.stack([P[:, i] - np.vectorize(drift)(np.round(e[i])) - (drift(e[i] + 50) - drift(e[i] - 50)) / 100 * (P[:, i] - e[i]) + dz[i] for i in (0, 1)])
US = [2300, 2400, 2500, 2600], [64, 91, 98, 94]                               # USCF 1986-91 minus FIDE (uscf/curve_us.json)
out = {}
for i, v in enumerate(("3.3", "3.6")):
    m = [e[i], C[i, i] ** .5, M[i].mean(), M[i].std(), e[i] + np.interp(e[i], *US)]; out[v] = dict(zip(("fide_1990s", "sd", "fide_today", "sd_today", "uscf_1986_91"), np.round(m, 1).tolist()))
    print(f"{v}: CCRL {CCRL['h' + v.replace('.', '')][0]} | 1990s FIDE {m[0]:.0f} +- {m[1]:.0f} | today {m[2]:.0f} +- {m[3]:.0f} (95% {m[2] - 1.96 * m[3]:.0f} to {m[2] + 1.96 * m[3]:.0f}) | USCF then {m[4]:.0f} | drift {drift(e[i]):.0f}")
g = P[:, 1] - P[:, 0]; gm = M[1] - M[0]; print(f"gain 1990s {g.mean():.0f} +- {g.std():.0f}, today {gm.mean():.0f} +- {gm.std():.0f}; chi2 {chi:.2f} on 3")
for n, a, s in zip(("CCRL 3.3", "CCRL 3.6", "vintage 3.3", "moves 3.3", "moves 3.6"), y, V.diagonal() ** .5): print(f"  {n:12s} {a:.0f} +- {s:.0f}")
print("weights", np.round(C * 0 + (np.linalg.inv(A.T @ W @ A) @ A.T @ W)[:, :2], 2).tolist(), np.round((np.linalg.inv(A.T @ W @ A) @ A.T @ W)[:, 2:], 2).tolist())
out["gain"] = dict(fide_1990s=round(g.mean(), 1), sd=round(g.std(), 1), today=round(gm.mean(), 1), sd_today=round(gm.std(), 1)); json.dump(out, open(H / "combine.json", "w"), indent=1)
# Kaufman's CCRL -> FIDE figures (TalkChess, 2021), which assume the reference PC at the list's own time control
for v, (c, _) in CCRL.items(): print(v, "Kaufman 2021: 3/4 CCRL + 738 (rapid; 2293 = 2458) less 100 for slow games %.0f; CCRL + 80 (his SSDF remark) %.0f" % (.75 * c + 738 - 100, c + 80))
