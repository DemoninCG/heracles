"""Best order of lane groups for an early exit: greedy choice by residual sd, given the parent's evaluation and its group sums."""
import numpy as np
exec(open("ana1.py").read().split("print(\"evaluations per node")[0])
rng = np.random.default_rng(1); tr = rng.random(len(r)) < .5
def parts(c):
    c = c / 16.0; d = np.diff(c, axis=1, prepend=0.0); d[:, 0] -= 0; return d
S, P, Gp = parts(r["s"]), parts(r["p"]), parts(r["g"])
V = np.array([0, 95, 380, 400, 500, 1020, 0, 0])
pred = np.where(pe == 32767, 0, -pe - np.where(mv == 2, V[vic], 0)).astype(float) - mat
net = (E - mat).astype(float)
thr = np.where(kind < 2, be, be + RFP[np.minimum(depth, 60)] - corr).astype(float) - mat
ok = (be - al == 1) & (np.abs(E) < 5000) & (np.abs(thr) < 6000) & (depth <= 6) & (pe != 32767) & (pv_ == 1)
for name, w in [("q first quiet", (kind == 0) & (mv == 1)), ("q later capture", (kind == 1) & (mv == 2)), ("main quiet", (kind == 2) & (mv == 1))]:
    w = w & ok
    print(f"\n{name}: {w.sum()} samples with the parent's sums known")
    base = [pred[w], np.ones(w.sum())]
    y, t, sd = net[w], tr[w], side[w]
    s, p = S[w], P[w]
    # interactions with the side to move: fit both sides separately
    def resid(sel):
        out = np.zeros(len(y))
        for sv in (0, 1):
            m = sd == sv
            cols = [pred[w][m], np.ones(m.sum())]
            if sel: cols.append(s[m][:, sel].sum(1)); cols.append(p[m][:, sel].sum(1))
            rest = [g for g in range(20) if g not in sel]
            if rest: cols.append(p[m][:, [g for g in rest if g < 10]].sum(1) if any(g < 10 for g in rest) else np.zeros(m.sum())); cols.append(p[m][:, [g for g in rest if g >= 10]].sum(1) if any(g >= 10 for g in rest) else np.zeros(m.sum()))
            A = np.column_stack(cols); c, *_ = np.linalg.lstsq(A[t[m]], y[m][t[m]], rcond=None); out[m] = y[m] - A @ c
        return out
    cut = y >= thr[w]
    def decided(e, lim=.004):
        q = y - e; d = (q - thr[w])[~t]; c = cut[~t]; o = np.argsort(-d); n = np.searchsorted(np.cumsum(~c[o]), lim * len(c), side="right"); return c[o][:n].sum() / c.sum()
    sel = []; e = resid(sel); print(f"   0 groups: residual sd {e[~t].std():5.1f}, cuts decided at 0.4% false highs {100*decided(e):5.1f}%, at 1% {100*decided(e, .01):5.1f}%")
    for step in range(12):
        best = min((resid(sel + [g])[t].std(), g) for g in range(20) if g not in sel); sel.append(best[1]); e = resid(sel)
        print(f"  {step+1:2d} groups (+{'white' if best[1] < 10 else 'black'} {best[1] % 10}): residual sd {e[~t].std():5.1f}, cuts decided {100*decided(e):5.1f}%, at 1% {100*decided(e, .01):5.1f}%")
    pairs = [9, 19, 8, 18, 7, 17, 6, 16, 5, 15]
    for n in (2, 4, 6, 8, 10):
        e = resid(pairs[:n]); print(f"  fixed order cold first, {n} groups: residual sd {e[~t].std():5.1f}, decided {100*decided(e):5.1f}%, at 1% {100*decided(e, .01):5.1f}%")
