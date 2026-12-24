"""r7check.py: whole games on the clock, run-time choices against plain builds of the same thing"""
import subprocess as sp, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, "."); import tmfact_r7 as T
from common import book
base = {k: v[0] for k, v in T.P.items()}; F = book(30000, 30003)
def v(**k): assert set(k) <= set(base); return [str(x) for x in {**base, **k}.values()]
B2 = dict(pcm=1, evq=1, sing=1, hist=1, prun=1, kchk=1, corrg=14)
def net(i): return dict(mix=i >> 2 & 1, pow=i >> 1 & 1, dis=i & 1)
go = lambda j: sp.check_output([f"bin/{j[0]}/tm_runner", j[1], *j[2], *j[3]], text=True)
C = [("today's values", "r7", v(), v(), "r7_plain"), ("bundle 2 off, history without clamps", "r7_nc", v(), v(), "r7_nc_plain"), ("all pieces of bundle 2 on", "r7_nc", v(**B2), v(**B2), "r7_b2_plain"),
     ("network w1 on both sides", "r7", v(**net(1)), v(**net(1)), "r7_w1_plain"), ("network w6 on both sides", "r7", v(**net(6)), v(**net(6)), "r7_w6_plain")]
jobs = [(e, f, a, b) for _, x, a, b, y in C for e in (x, y) for f in F]
with ThreadPoolExecutor(6) as p: R = list(p.map(go, jobs))
n = len(F)
for i, c in enumerate(C): a, b = R[2 * n * i:2 * n * i + n], R[2 * n * i + n:2 * n * (i + 1)]; print(c[0], "->", "same games" if a == b else "DIFFERENT", [x.split("\n")[0] for x in a])
# every new factor must change games, and two different networks in one game must be symmetric: x against y equals y against x with the colours exchanged
f = F[0]; ref = go(("r7", f, v(), v()))
for k in "pcm evq sing hist prun kchk corrg".split(): print(k, "changes the game" if go(("r7", f, v(**{k: T.P[k][2]}), v(**{k: T.P[k][2]}))) != ref else "NO EFFECT")
a = go(("r7", f, v(**net(1)), v(**net(6)))).split("\n"); b = go(("r7", f, v(**net(6)), v(**net(1)))).split("\n"); print("w1 against w6", a[:2], "| w6 against w1", b[:2])
