"""As equate.py, but the offset U - F is a piecewise-linear curve g(s) of true FIDE strength s, integrated over s numerically.

A gentle smoothness prior ties neighbouring knots (sd 25 per 100 points of change in g, sd 25 per change of slope).
"""
import numpy as np
from scipy.optimize import minimize
from scipy.stats import norm

S = np.arange(1720, 2900, 20.0)


def make(F, U, floor, knots, years=None, e0=(45, 45), esd=.22):
    F, U = np.asarray(F, float), np.asarray(U, float); knots = np.array(knots, float); K = len(knots)
    ys = np.unique(years) if years is not None else np.array([0]); Y = np.searchsorted(ys, years) if years is not None else np.zeros(len(F), int)
    B = np.array([np.interp(S, knots, np.eye(K)[k]) for k in range(K)])          # flat outside the end knots
    dk = np.diff(knots) / 100

    def f(t):
        m, w, sF, sU = t[0], np.exp(t[1]), np.exp(t[2]), np.exp(t[3]); g = t[4:4 + K]; off = np.r_[t[4 + K:], -np.sum(t[4 + K:])] if len(ys) > 1 else np.zeros(1)
        lp = -.5 * ((S - m) / w) ** 2; lp -= np.logaddexp.reduce(lp)
        a = -.5 * ((F[:, None] - S) / sF) ** 2 - np.log(sF)
        r = U[:, None] - S - g @ B - off[Y][:, None]
        b = np.logaddexp(np.log(.97) - .5 * (r / sU) ** 2 - np.log(sU), np.log(.03) - .5 * (r / 200) ** 2 - np.log(200))
        seen = np.logaddexp.reduce(lp + norm.logsf(floor - 2.5, S, sF))
        L = np.logaddexp.reduce(lp + a + b, axis=1) - seen
        sl = np.diff(g) / dk
        pr = ((t[2] - np.log(e0[0])) / esd) ** 2 / 2 + ((t[3] - np.log(e0[1])) / esd) ** 2 / 2 + np.sum((sl / 25) ** 2) / 2 / K + np.sum((np.diff(sl) / 25) ** 2) / 2 + np.sum((off / 30) ** 2) / 2 + ((m - 2250) / 200) ** 2 / 2
        return -L.sum() + pr
    x0 = np.r_[np.mean(F) - 30, np.log(100), np.log(e0[0]), np.log(e0[1]), np.full(K, np.median(U - F)), np.zeros(len(ys) - 1)]
    return f, x0, ys, knots


def fit(*a, start=None, **k):
    f, x0, ys, knots = make(*a, **k)
    o = minimize(f, x0 if start is None else start, method="L-BFGS-B", options=dict(maxiter=400))
    return o.x, ys, knots


def curve(t, knots, at):
    return np.interp(at, knots, t[4:4 + len(knots)])


def boot(F, U, floor, knots, years=None, group=None, n=60, at=(2100, 2200, 2300, 2400, 2500, 2600), seed=1, **k):
    F, U = np.asarray(F, float), np.asarray(U, float); t, ys, kn = fit(F, U, floor, knots, years, **k); rng = np.random.default_rng(seed); g = np.unique(group, return_inverse=True)[1] if group is not None else np.arange(len(F))
    idx = [np.flatnonzero(g == i) for i in range(g.max() + 1)]; R = []
    for _ in range(n):
        q = np.concatenate([idx[i] for i in rng.integers(len(idx), size=len(idx))])
        R.append(curve(fit(F[q], U[q], floor, knots, None if years is None else years[q], start=t, **k)[0], kn, at))
    return t, curve(t, kn, at), np.std(R, 0), ys


def show(lab, F, U, floor, knots, Y, N, at, n=20):
    F, U, Y, N = map(np.asarray, (F, U, Y, N)); k = (F >= floor) & (np.abs(U - F) < 350); F, U, Y, N = F[k], U[k], Y[k], N[k]; Y1 = Y if len(set(Y)) > 1 else None
    print(f"{lab}: {len(F)} pairs, {len(set(N))} players; other rating minus FIDE at true FIDE {at}", flush=True)
    for e0 in ((45, 45), (35, 45), (45, 35), (55, 55)):
        t, ys, kn = fit(F, U, floor, knots, Y1, e0=e0, esd=.22 if e0 == (45, 45) else .03)
        print("  errors", e0, "|", " ".join(f"{a:+.0f}" for a in curve(t, kn, at)), "| m %.0f w %.0f sF %.0f sU %.0f" % (t[0], *np.exp(t[1:4])), "| years", dict(zip(ys.tolist(), np.r_[t[4 + len(kn):], -t[4 + len(kn):].sum()].round().astype(int).tolist())) if Y1 is not None else "", flush=True)
    t, c, e, ys = boot(F, U, floor, knots, Y1, N, n=n, at=at)
    print("  result      |", " ".join(f"{a:+.0f}+-{b:.0f}" for a, b in zip(c, e)), flush=True)
    return dict(at=list(at), offset=c.round(1).tolist(), se=e.round(1).tolist(), n=len(F))


if __name__ == "__main__":
    import json, sys, uscf
    which = sys.argv[1]; out = {}; sys.argv = sys.argv[:1]
    if which == "us":
        P = uscf.pairs("pairs_86_91.csv"); out["uscf_1986_91"] = show("USCF Jan 1986-91", *([p[i] for p in P] for i in (2, 3)), 2200, (2150, 2250, 2350, 2450, 2600), [p[0] for p in P], [p[1] for p in P], (2100, 2200, 2300, 2400, 2500, 2600))
        P = uscf.pairs("pairs_98.csv"); out["uscf_1998"] = show("USCF Dec 1998", *([p[i] for p in P] for i in (2, 3)), 2000, (1950, 2050, 2150, 2250, 2350, 2450, 2600), [p[0] for p in P], [p[1] for p in P], (1900, 2000, 2100, 2200, 2300, 2400, 2500, 2600))
    else:
        import british
        Q = [(x, y) for y in (1994, 1995, 1996, 1997) for x in british.pairs(y)]
        out["british_1994_97"] = show("8 x grade + 600, July 1994-97", [x[1] for x, y in Q], [x[2] for x, y in Q], 2000, (1950, 2050, 2150, 2250, 2350, 2450, 2600), [y for x, y in Q], [x[0] for x, y in Q], (1900, 2000, 2100, 2200, 2300, 2400, 2500))
    json.dump(out, open(f"curve_{which}.json", "w"), indent=1)
