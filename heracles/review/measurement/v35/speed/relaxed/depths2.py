"""Counts to equal depth over about 2,250 searches at 98,304 counts, with a standard error.
  depths2.py BASE NAME...       (main suites and the held-out positions)
"""
import json, math, subprocess as sp, sys
from multiprocessing.pool import ThreadPool
from pathlib import Path
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed")
import lab
from depths import parse
A = Path(__file__).resolve().parent; CAP = 98304
S = [x["lines"] for x in lab.suites() if x["key"] in lab.MAIN] + [x["lines"] for x in json.load(open(A.parent / "out/astra-heldout/positions.json"))]
def chunks(lines, k=60):
    """Split at fresh positions, so that every piece is independent."""
    out = [[]]
    for l in lines:
        if l[0] not in "+?" and sum(x[0] not in "+!" for x in out[-1]) >= k: out.append([])
        out[-1].append(l)
    return out
C = [c for s in S for c in chunks(s)]
def go(job):
    n, i = job; r = sp.run([str(A / "bin" / n / "probe"), str(CAP)], input="\n".join(C[i]) + "\n", stdout=sp.PIPE, stderr=sp.DEVNULL, text=True).stdout.splitlines()
    return n, i, [parse(l) for l in r]
if __name__ == "__main__":
    names = sys.argv[1:]; j = 5; out = {}
    with ThreadPool(j) as p:
        for n, i, r in p.imap_unordered(go, [(n, i) for i in range(len(C)) for n in names]): out[n, i] = r
    full = {n: sum((out[n, i] for i in range(len(C))), []) for n in names}; B = full[names[0]]
    for n in names:
        V = full[n]; assert len(V) == len(B)
        r = [math.log(v[0][d] / b[0][d]) for b, v in zip(B, V) if b[0] and v[0] for d in [min(max(b[0]), max(v[0]))] if d >= 4 and b[0][d] > 3000]
        m = sum(r) / len(r); sd = math.sqrt(sum((x - m) ** 2 for x in r) / len(r) ** 2)
        print(f"{n:10} {len(r)} searches  counts to equal depth x{math.exp(m):.4f} ± {math.exp(m)*sd:.4f}   mean depth {sum(max(v[0]) if v[0] else 0 for v in V)/len(V):6.3f}   changed moves {100*sum(b[1] != v[1] for b, v in zip(B, V))/len(V):.1f}%", flush=True)
