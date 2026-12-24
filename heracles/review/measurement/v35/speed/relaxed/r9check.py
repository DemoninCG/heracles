"""whole games on the clock: run-time choices of r9.py against plain builds"""
import subprocess as sp, sys
from concurrent.futures import ThreadPoolExecutor
import r9
from common import book
F = book(30000, 30003); N = r9.ON; V = lambda on, net=8: r9.vals(N, [1 if n in on else -1 for n in N], net)
def go(j): return sp.check_output([f"bin/{j[0]}/tm_runner", j[1], *j[2], *j[3]], text=True)
C = [("x1, all off", V([]), "r9_x1_plain"), ("x1, hist2", V(["hist2"]), "r9_x1h_plain")] + [(f"network y{i}", V([], i), f"r9_y{i}_plain") for i in (3, 5) if len(sys.argv) > 1]
jobs = [(e, f, v, v) for _, v, y in C for e in ("r9", y) for f in F]
with ThreadPoolExecutor(6) as p: R = list(p.map(go, jobs)); n = len(F)
for i, (t, v, y) in enumerate(C): a, b = R[2*n*i:2*n*i+n], R[2*n*i+n:2*n*(i+1)]; print(t, "->", "same games" if a == b else "DIFFERENT", [x.split("\n")[0] for x in a])
for k in ("hist2", "pcmx", "pcmc"): print(k, "changes the game:", go(("r9", F[0], V([k]), V([k]))) != go(("r9", F[0], V([]), V([]))))
print("net of oldm + pow:", r9.vals(N, [-1, -1, -1, 1, -1, 1])[-1], "(5)")
