"""How early is a cutoff decidable?  Linear predictors at each checkpoint, false-high rate against savings."""
import numpy as np
exec(open("ana1.py").read().split("print(\"evaluations per node")[0])
rng = np.random.default_rng(1); half = rng.random(len(r)) < .5
sgn = np.where(side == 0, 1, -1)
net = (E - mat).astype(float)
s = r["s"] / 16.0; p = r["p"] / 16.0; g = r["g"] / 16.0
V = np.array([0, 95, 380, 400, 500, 1020, 0, 0])
pred = np.where(pe == 32767, 0, -pe - np.where(mv == 2, V[vic], 0)).astype(float)
Ec = E + np.where(kind >= 2, corr, 0)
thr = np.where(kind < 2, be, be + RFP[np.minimum(depth, 60)] - corr).astype(float)
ok = (be - al == 1) & (np.abs(E) < 5000) & (np.abs(thr) < 6000) & (depth <= 6)
kinds = [("q first quiet", (kind == 0) & (mv == 1)), ("main d1+ quiet", (kind == 2) & (mv == 1)), ("q later capture", (kind == 1) & (mv == 2)),
         ("q first capture", (kind == 0) & (mv == 2)), ("main capture", (kind == 2) & (mv == 2)), ("null child", mv == 0)]
def fit(X, y, tr):
    A = np.column_stack([X[tr], np.ones(tr.sum())]); c, *_ = np.linalg.lstsq(A, y[tr], rcond=None); return np.column_stack([X, np.ones(len(X))]) @ c
CK = [0, 2, 4, 6, 8, 10, 11, 12, 13, 14, 15, 16, 17, 18]
for name, w in kinds:
    w = w & ok & (pe != 32767)
    y, th, pr, sd_, tr = net[w], (thr - mat)[w], (pred - mat)[w], side[w], half[w]
    cut = y >= th
    haveP = pv_[w] == 1; haveG = gv_[w] == 1
    print(f"\n{name}: {w.sum()*per:.4f}/node, cuts {cut.mean()*100:.1f}%   (sd of the net part {y.std():.0f})")
    print("  checkpoint (groups of 12 lanes)          residual sd: sum only | + parent eval | + parent sums (where known) | + grandparent sums;   at 0.4% false highs of all decisions: share of cuts decided")
    for k in [-1] + CK:
        cols = []
        for sd1 in (0, 1): pass
        res = []; dec = []
        for feat in range(4):
            q = np.zeros(len(y)); valid = np.ones(len(y), bool)
            for sv in (0, 1):
                m = sd_ == sv
                X = [s[w][m][:, k]] if k >= 0 else []
                if feat >= 1: X.append(pr[m])
                sub = np.ones(m.sum(), bool)
                if feat == 2:
                    P = p[w][m]; X += [P[:, k] if k >= 0 else P[:, 0]*0, P[:, 9], P[:, 19]]; sub = haveP[m]
                if feat == 3:
                    Q = g[w][m]; P = p[w][m]; X += [Q[:, k] if k >= 0 else Q[:, 0]*0, Q[:, 9], Q[:, 19], P[:, k] if k >= 0 else P[:, 0]*0, P[:, 9], P[:, 19]]; sub = haveG[m] & haveP[m]
                if not X: X = [np.zeros(m.sum())]
                X = np.column_stack(X)
                t = tr[m] & sub
                if t.sum() < 200: valid[np.flatnonzero(m)] = False; continue
                q[m] = fit(X, y[m], t); v = np.zeros(len(y), bool); valid[np.flatnonzero(m)[~sub]] = False
            te = valid & ~tr
            if te.sum() < 300: res.append(float("nan")); dec.append(float("nan")); continue
            e = (y - q)[te]; res.append(e.std())
            d = (q - th)[te]; c = cut[te]
            o = np.argsort(-d); fh = np.cumsum(~c[o]); lim = 0.004 * te.sum(); n = np.searchsorted(fh, lim, side="right"); dec.append((c[o][:n]).sum() / max(1, c.sum()))
        print(f"  {k:3d}   " + " | ".join(f"{x:6.1f}" for x in res) + "    " + " | ".join(f"{100*x:5.1f}%" for x in dec))
