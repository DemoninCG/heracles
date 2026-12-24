"""Compare host builds on the main suites: completed depth, changed moves.  depths.py BASE NAME..."""
import subprocess as sp, sys, threading, collections
from pathlib import Path
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed")
import lab
A = Path(__file__).resolve().parent
S = [x for x in lab.suites() if x["key"] in lab.MAIN]
def run(name, exe="probe"):
    res = {}; ps = [(x, sp.Popen([str(A / "bin" / name / exe), str(x["nodes"])], stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.DEVNULL, text=True)) for x in S]
    def go(x, p): res[x["key"]] = p.communicate("\n".join(x["lines"]) + "\n")[0]
    th = [threading.Thread(target=go, args=a) for a in ps]; [t.start() for t in th]; [t.join() for t in th]
    out = []
    for x in S:
        last = None
        for l in res[x["key"]].splitlines(): out.append((x["key"], l))
    return out
def parse(l):
    it = {}; w = l.split()
    for x in w:
        if x.count(":") == 3: d, sc, n, m = x.split(":"); it[int(d)] = int(n)
    return it, w[-4], int(w[-1])
if __name__ == "__main__":
    import math
    names = sys.argv[1:]; out = {}
    th = [threading.Thread(target=lambda n=n: out.__setitem__(n, run(n))) for n in names]
    for i in range(0, len(th), 2):
        [t.start() for t in th[i:i+2]]; [t.join() for t in th[i:i+2]]
    B = [parse(l) for _, l in out[names[0]]]
    for n in names:
        V = [parse(l) for _, l in out[n]]
        r = [math.log(v[0][min(max(b[0]), max(v[0]))] / b[0][min(max(b[0]), max(v[0]))]) for b, v in zip(B, V) if b[0] and v[0] and min(max(b[0]), max(v[0])) >= 4]
        print(f"{n:10} mean depth {sum(max(v[0]) if v[0] else 0 for v in V)/len(V):6.3f}  counts to the last common depth x{math.exp(sum(r)/len(r)):.3f}  changed moves {sum(b[1] != v[1] for b, v in zip(B, V))}/{len(V)}")
