"""split_old.py base|main|targeted: the older 5.57 million averages again (tuner/make_avg.py), with both teachers' scores as in split_labels.py; every average is compared with the stored file"""
import sys, numpy as np
R = "/home/corban/heracles_review_work"; K = np.log(10) / 400; n = sys.argv[1]
P = dict(base=["/home/corban/heracles/heracles/tuner/data/patricia_1400k_d4.epd"], main=[f"{R}/dataset/v2/heracles_main_d8.epd", f"{R}/dataset/v2/heracles_main_d6.epd"], targeted=[f"{R}/dataset/heracles_targeted_d6.epd"])[n]
S = {}
for f in (sys.argv[2].split(",") if len(sys.argv) > 2 else ("sf_sub2m_d8", "sf_rest_d8", "sf_other_d8")):
    for l in open(f"{R}/sf/{f}.epd"): a, v, _ = l.rstrip("\n").split(" | "); S.setdefault(a.strip(), int(v))
keys, pv, sv, w = [], [], [], []
for f in P:
    for l in open(f):
        a, v, t = l.rstrip("\n").split(" | "); a = a.strip(); s = S.get(a)
        if s is not None: keys.append(a); pv.append(int(v)); sv.append(s); w.append(t.strip())
p = np.array(pv, float); s = np.array(sv, float); mate = lambda x: np.abs(x) >= 10000; ok = ~mate(p) & ~mate(s)
sm = np.where(mate(s), s, np.interp(s, np.sort(s[ok]), np.sort(p[ok]))); sig = lambda v: 1 / (1 + np.exp(-K * v))
pe = np.clip((sig(p) + sig(sm)) / 2, 1e-9, 1 - 1e-9); e = np.rint(np.log(pe / (1 - pe)) / K).astype(int); bad = m = near = 0
with open(f"old_two_{n}.txt", "w") as f, open(f"{R}/qq/{n}_E.epd") as g:
    for i, l in enumerate(g):
        a, v, t = l.rstrip("\n").split(" | "); m += 1; b = i >= len(keys) or a != keys[i] or int(v) != e[i]; bad += b; near += b and i < len(keys) and a == keys[i] and abs(int(v) - e[i]) <= 1
        if i < len(keys): f.write(f"{keys[i]} | {e[i]} | {w[i]} | {pv[i]} | {int(round(sm[i]))}\n")
print(f"{n}: {m} stored rows, {len(keys)} rebuilt, {bad} differ ({near} of them by 1); the teachers differ by more than 0.2 in {100 * (np.abs(sig(p) - sig(sm)) > .2).mean():.1f}%")
