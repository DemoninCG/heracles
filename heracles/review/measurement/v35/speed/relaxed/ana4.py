"""Skipping evaluations at quiescence nodes far from the window, by an estimate from the parent's evaluation."""
import numpy as np
exec(open("ana1.py").read().split("print(\"evaluations per node")[0])
V = np.array([0, 95, 380, 400, 500, 1020, 0, 0])
ok = (be - al == 1) & (np.abs(E) < 5000) & (pe != 32767) & (kind < 2)
rng = np.random.default_rng(1); tr = rng.random(len(r)) < .5
for name, w in [("q first quiet", (kind == 0) & (mv == 1)), ("q first capture", (kind == 0) & (mv == 2)), ("q later capture", (kind == 1) & (mv == 2)), ("q later quiet", (kind == 1) & (mv == 1))]:
    w = w & ok
    if w.sum() < 1000: continue
    X = np.column_stack([-pe[w].astype(float), mat[w], *[(mv[w] == 2) & (vic[w] == k) for k in range(1, 6)], np.ones(w.sum())]).astype(float)
    y = E[w].astype(float); t = tr[w]
    c, *_ = np.linalg.lstsq(X[t], y[t], rcond=None); q = X @ c
    te = ~t; e = (y - q)[te]; a = al[w][te].astype(float); yy = y[te]; qq = q[te]
    print(f"\n{name}: {w.sum()*per:.4f}/node, residual sd {e.std():.0f}, p99 {np.quantile(np.abs(e), .99):.0f}; coefficients", np.round(c, 2))
    for M in (0, 50, 100, 150, 200, 250, 300, 400):
        lo = qq + M <= a; hi = qq - M > a
        print(f"   margin {M:3d}: below alpha {lo.mean()*100:5.1f}% (wrong {100*(yy[lo] > a[lo]).mean() if lo.any() else 0:5.2f}%)   above beta {hi.mean()*100:5.1f}% (wrong {100*(yy[hi] <= a[hi]).mean() if hi.any() else 0:5.2f}%)")
