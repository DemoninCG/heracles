import numpy as np
G = 10
dt = np.dtype([("f", "<i2", 24), ("s", "<i4", 2*G), ("p", "<i4", 2*G), ("g", "<i4", 2*G)])
NODES = 20455454; STR = 31
r = np.concatenate([np.fromfile(f"obs_{k}.bin", dt) for k in ("ordinary", "second", "late")])
f = r["f"].astype(np.int32)
kind, depth, side, bkt, phase, al, be, E, mat, corr, pe, ge, mv, vic, mover, ttf, tts, pv_, gv_, ply, px = (f[:, i] for i in range(21))
RFP = np.array([0, 99, 198, 297, 396, 495, 594] + [20000]*60)
per = STR / NODES
KN = ["q first", "q later", "main zw", "main pv"]; MN = ["null", "quiet", "capture", "promo", "castle"]
zw = be - al == 1
print("evaluations per node:", len(r) * per)
print(f"{'kind':8} {'move':8} {'per node':>9} {'zero win':>8} {'cut %':>6} {'of cuts, predicted by parent at 31':>10}")
V = np.array([0, 95, 380, 400, 500, 1020, 0, 0])
pred = np.where(pe == 32767, 0, -pe - np.where(mv == 2, V[vic], 0))
Ec = E + np.where(kind >= 2, corr, 0)
thr = np.where(kind < 2, be, be + RFP[np.minimum(depth, 60)])       # cut when Ec >= thr (no TT adjustment, not improving)
cut = Ec >= thr
for k in range(4):
    for m in range(5):
        w = (kind == k) & (mv == m)
        if w.sum() < 300: continue
        z = w & zw
        print(f"{KN[k]:8} {MN[m]:8} {w.sum()*per:9.4f} {z.sum()/w.sum():8.3f} {100*(z&cut).sum()/max(z.sum(),1):6.1f}   parent known {((pe!=32767)&w).sum()/w.sum():.3f}  exact {((px==1)&w).sum()/w.sum():.3f}/{((px==2)&w).sum()/w.sum():.3f}  parent sums {(pv_[w]==1).mean():.3f}  grandparent sums {(gv_[w]==1).mean():.3f}")
print("main zero window by depth: ", [(int(d), round(((kind==2)&zw&(depth==d)).sum()*per,4), round(100*((kind==2)&zw&(depth==d)&cut).sum()/max(1,((kind==2)&zw&(depth==d)).sum()))) for d in range(1,10)])
# accuracy of the parent as a predictor
for k in range(4):
    for m in range(5):
        w = (kind == k) & (mv == m) & (pe != 32767) & zw
        if w.sum() < 300: continue
        e = (Ec - pred)[w]
        print(f"{KN[k]:8} {MN[m]:8} n {w.sum():6d} E - predicted: mean {e.mean():7.1f} sd {e.std():6.1f}  quantiles 1% {np.quantile(e,.01):6.0f} 10% {np.quantile(e,.1):6.0f} 50% {np.quantile(e,.5):6.0f} 90% {np.quantile(e,.9):6.0f} 99% {np.quantile(e,.99):6.0f}")
