"""make_avg.py out.epd --pat P1.epd [P2.epd ...] --sf S1.epd [S2.epd ...]
For every Patricia line (duplicates kept, order kept) whose position has a Stockfish label, write the average of
Patricia's label and Stockfish's label (quantile-mapped onto Patricia's cp distribution) in win-probability space.
Mates (|cp| >= 10000) are kept as +-10000 before averaging. The third field (wdl or -1) is copied from the
Patricia line. Format: 'FEN4 | cp | third'."""
import sys, numpy as np
K = np.log(10) / 400
a = sys.argv[1:]; out = a[0]; ip = a.index("--pat"); isf = a.index("--sf")
pfiles = a[ip + 1:isf]; sfiles = a[isf + 1:]
S = {}
for fn in sfiles:
    for l in open(fn):
        k, v, _ = l.rstrip("\n").split(" | ")
        S.setdefault(k.strip(), int(v))
lines = []  # (key, patricia cp, third field)
for fn in pfiles:
    for l in open(fn):
        k, v, t = l.rstrip("\n").split(" | ")
        k = k.strip()
        if k in S:
            lines.append((k, int(v), t.strip()))
p = np.array([x[1] for x in lines], float); s = np.array([S[x[0]] for x in lines], float)
mate = lambda x: np.abs(x) >= 10000
ok = ~mate(p) & ~mate(s)
xs, ys = np.sort(s[ok]), np.sort(p[ok])
sm = np.where(mate(s), s, np.interp(s, xs, ys))
sig = lambda v: 1 / (1 + np.exp(-K * v))
pe = np.clip((sig(p) + sig(sm)) / 2, 1e-9, 1 - 1e-9)
e = np.log(pe / (1 - pe)) / K
with open(out, "w") as f:
    f.write("".join(f"{x[0]} | {int(round(v))} | {x[2]}\n" for x, v in zip(lines, e)))
print(f"{out}: {len(lines)} lines averaged (Stockfish labels available for {len(S)} positions)")
