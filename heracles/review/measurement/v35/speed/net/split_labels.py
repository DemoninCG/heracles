"""split_labels.py K: big_avg_part0K.epd again, with both teachers' scores: 'FEN4 | average | wdl | patricia d4 | stockfish d8 mapped to Patricia's scale'.
Same steps as tuner/make_avg.py; every average is compared with the stored file."""
import sys, numpy as np
k = int(sys.argv[1]); D = "/home/corban/heracles-tune-data/sf"; K = np.log(10) / 400
S = {}
for l in open(f"{D}/big_sf_d8_part0{k}.epd"): a, v, _ = l.rstrip("\n").split(" | "); S.setdefault(a.strip(), int(v))
keys, pv, sv, w = [], [], [], []
for l in open("/home/corban/heracles_review_work/big/big_d4.epd"):
    a, v, t = l.rstrip("\n").split(" | "); a = a.strip(); s = S.get(a)
    if s is not None: keys.append(a); pv.append(int(v)); sv.append(s); w.append(int(t))
p = np.array(pv, float); s = np.array(sv, float); mate = lambda x: np.abs(x) >= 10000; ok = ~mate(p) & ~mate(s)
sm = np.where(mate(s), s, np.interp(s, np.sort(s[ok]), np.sort(p[ok]))); sig = lambda v: 1 / (1 + np.exp(-K * v))
pe = np.clip((sig(p) + sig(sm)) / 2, 1e-9, 1 - 1e-9); e = np.rint(np.log(pe / (1 - pe)) / K).astype(int); bad = n = 0
with open(f"big_two_part0{k}.txt", "w") as f, open(f"{D}/big_avg_part0{k}.epd") as g:
    for i, l in enumerate(g):
        a, v, t = l.rstrip("\n").split(" | "); n += 1; bad += a != keys[i] or int(v) != e[i]
        f.write(f"{keys[i]} | {e[i]} | {w[i]} | {pv[i]} | {int(round(sm[i]))}\n")
print(f"part {k}: {n} stored rows, {len(keys)} rebuilt, {bad} differ; |difference of the teachers| in win probability: mean {np.abs(sig(p) - sig(sm)).mean():.4f}, above 0.2 in {100 * (np.abs(sig(p) - sig(sm)) > .2).mean():.1f}%")
