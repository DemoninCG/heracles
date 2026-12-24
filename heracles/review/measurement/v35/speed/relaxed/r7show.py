"""r7show.py DESIGN GAMES: all effects of R7 by regression on the mirror pairs; soft = mix x pow x dis"""
import json, sys
import numpy as np
import tnfact
d = json.load(open(sys.argv[1])); X = tnfact.rows(d); by = {}
for l in open(sys.argv[2]): r = json.loads(l); by.setdefault(r[0], []).append(r)
L = [l for l, v in by.items() if len(v) == 2]; names = list(d["levels"]); A = np.array([X[l] for l in L], float); y = np.array([sum(r[3] for r in by[l]) / 2 for l in L])
three = next((k, "mixe", "pow") for k in ("oldm", "mixm") if k in names) if "mixe" in names else ("mix", "pow", "dis")
if set(three) <= set(names): i = [names.index(k) for k in three]; A = np.c_[A, A[:, i].prod(1)]; names.append("soft")
B = np.c_[np.ones(len(y)), A]; G = np.linalg.inv(B.T @ B); c = G @ B.T @ y; e = y - B @ c; s = np.sqrt(np.diag(G) * (e @ e) / (len(y) - B.shape[1])); k = 400 / np.log(10) / .25
flags = sum(r[9] > 0 for v in by.values() for r in v)
print(f"{len(y)} pairs, flags {flags}, first player {c[0]:.4f}, mean plies {np.mean([r[4] for v in by.values() for r in v]):.0f}")
out = {}
for n, b, q in sorted(zip(names, c[1:], s[1:]), key=lambda t: -abs(t[1] / t[2])): lv = d["levels"].get(n, ["off", "on"]); out[n] = (b * k, q * k); print(f"{n:6} {str(lv[0]):>5} -> {str(lv[1]):<5} {b * k:+7.2f} +- {q * k:.2f}  z {b / q:+.2f}")
if len(sys.argv) > 3: json.dump(out, open(sys.argv[3], "w"))
