"""USCF <-> FIDE from players who held both ratings in the same month.

Model: true strength s ~ N(m, w) on the FIDE scale; FIDE rating F = s + e_F; USCF rating U = s + a + b (s - 2300)/100 + e_U.
FIDE published a man only from 2200 (F >= floor), so the likelihood is that of (F, U) given F >= floor; a plain mean of U - F is
biased downward near the floor and a plain regression has the wrong slope. The two error sds cannot both come from the
same table, so they carry priors: about the steady-state error of an Elo rating, sqrt(K x 87): FIDE K = 15 -> 36, more for players
with few games -> 45 +- 10; USCF K = 24 (2100-2399) and 16 (2400+) -> 45 +- 10. Student-like outliers (misread or stale ratings)
are handled by a 3% wide component.
"""
import numpy as np
from scipy.optimize import minimize
from scipy.stats import norm

NAMES = ["m", "w", "a", "b", "sF", "sU"]


def nll(t, F, U, floor):
    m, w, a, b, sF, sU = t[0], np.exp(t[1]), t[2], t[3], np.exp(t[4]), np.exp(t[5])
    k = 1 + b / 100; vF = w * w + sF * sF; mU = m + a + b * (m - 2300) / 100
    c = k * w * w; vU = k * k * w * w + sU * sU
    lF = norm.logpdf(F, m, vF ** .5) - norm.logsf(floor - 2.5, m, vF ** .5)
    r = U - (mU + c / vF * (F - m)); s2 = vU - c * c / vF
    lU = np.logaddexp(np.log(.97) + norm.logpdf(r, 0, s2 ** .5), np.log(.03) + norm.logpdf(r, 0, 200))
    prior = ((np.log(45) - t[4]) / .22) ** 2 / 2 + ((np.log(45) - t[5]) / .22) ** 2 / 2 + (b / 15) ** 2 / 2 + ((m - 2250) / 150) ** 2 / 2
    return -np.sum(lF + lU) + prior


def fit(F, U, floor=2200, start=None):
    F, U = np.asarray(F, float), np.asarray(U, float); keep = F >= floor; F, U = F[keep], U[keep]
    x0 = start if start is not None else np.array([np.mean(F), np.log(90), np.median(U - F), 5., np.log(50), np.log(42)])
    o = minimize(nll, x0, args=(F, U, floor), method="Nelder-Mead", options=dict(maxiter=20000, maxfev=20000, xatol=1e-3, fatol=1e-6))
    return o.x


def usmap(t, fide):
    return fide + t[2] + t[3] * (np.asarray(fide, float) - 2300) / 100


def boot(F, U, floor=2200, n=200, at=(2100, 2200, 2300, 2400, 2500, 2600), rng=np.random.default_rng(1), group=None):
    """Point fit and bootstrap sd of USCF - FIDE at the given true FIDE strengths. group: player ids, resampled whole."""
    F, U = np.asarray(F, float), np.asarray(U, float); t = fit(F, U, floor); at = np.array(at, float); B = []
    g = np.arange(len(F)) if group is None else np.unique(group, return_inverse=True)[1]
    idx = [np.flatnonzero(g == i) for i in range(g.max() + 1)]
    for _ in range(n):
        k = np.concatenate([idx[i] for i in rng.integers(len(idx), size=len(idx))])
        B.append(usmap(fit(F[k], U[k], floor, t), at) - at)
    return t, usmap(t, at) - at, np.std(B, 0), at


if __name__ == "__main__":                       # recovery test on made-up players
    rng = np.random.default_rng(7); out = []; naive = []
    for _ in range(20):
        s = rng.normal(2230, 110, 700); F = np.round((s + rng.normal(0, 45, 700)) / 5) * 5; U = np.round(s + 80 + 4 * (s - 2300) / 100 + rng.normal(0, 45, 700))
        k = F >= 2200; t = fit(F[k], U[k]); out.append(usmap(t, np.array([2100, 2300, 2500])) - [2100, 2300, 2500]); naive.append([np.mean(U[k] - F[k]), np.polyfit(F[k], U[k], 1)[0]])
    print("truth 72 80 88 at 2100 / 2300 / 2500; fitted", np.mean(out, 0).round(1), "+-", np.std(out, 0).round(1), f"on {k.sum()} players; plain mean {np.mean(naive, 0)[0]:.0f}, plain slope {np.mean(naive, 0)[1]:.2f} (truth 1.04)")
