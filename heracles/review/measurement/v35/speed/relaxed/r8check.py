"""whole games on the clock: run-time groups and networks against plain builds"""
import subprocess as sp
from concurrent.futures import ThreadPoolExecutor
import r8
from common import book
F = book(30000, 30003); N = list(r8.ON); C3Q = dict(mix=2, pow=0, dis=0); K = len(r8.BASE)
V = lambda on, **m: r8.vals(N, [1 if n in on else -1 for n in N], **m)
def go(j): return sp.check_output([f"bin/{j[0]}/tm_runner", j[1], *j[2], *j[3]], text=True)
c3 = lambda on: [str(x) for x in ({**r8.BASE, **{k: v for n in on for k, v in r8.ON[n].items()}, **C3Q}).values()]
C = [("present network, all groups off", V([], **C3Q), "r7_plain"), ("present network, clock value pcm hist on", c3(["clock", "value", "pcm", "hist"]), "r8_b3_plain"), ("network v2 (mixe)", V(["mixe"]), "r8_v2_plain"), ("network v5 (mixm, pow)", V(["mixm", "pow"]), "r8_v5_plain")]
jobs = [(e, f, v, v) for _, v, y in C for e in ("r8", y) for f in F]
with ThreadPoolExecutor(6) as p: R = list(p.map(go, jobs)); n = len(F)
for i, (t, v, y) in enumerate(C): a, b = R[2*n*i:2*n*i+n], R[2*n*i+n:2*n*(i+1)]; print(t, "->", "same games" if a == b else "DIFFERENT", [x.split("\n")[0] for x in a])
x = [1, -1, 1, 1, -1, 1, -1, 1]; a = r8.pair((N, 0, F[0], x)); b = r8.pair((N, 0, F[0], [-v for v in x])); print("exchange of sides mirrors:", [q[3] for q in a], [q[3] for q in b]); print("gain changes the game:", go(("r8", F[0], c3(["gain"]), c3(["gain"]))) != go(("r8", F[0], c3([]), c3([]))))
