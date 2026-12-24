"""Are two host builds identical on the 299 searches?  same.py A B..."""
import subprocess as sp, sys, threading
from pathlib import Path
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed")
import lab
A = Path(__file__).resolve().parent; S = lab.suites()
def run(n, exe):
    out = {}; ps = [sp.Popen([str(A / "bin" / n / exe), str(s["nodes"])], stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.DEVNULL, text=True) for s in S]
    th = [threading.Thread(target=lambda i=i, s=s, p=p: out.__setitem__(i, p.communicate("\n".join(s["lines"]) + "\n")[0].splitlines())) for i, (s, p) in enumerate(zip(S, ps))]
    [t.start() for t in th]; [t.join() for t in th]; return [l for i in range(len(S)) for l in out[i]]
r = run(sys.argv[1], "probe")
for n in sys.argv[1:]:
    for exe in ("probe", "probe6"):
        q = run(n, exe); print(n, exe, len(q), "searches,", sum(a != b for a, b in zip(r, q)), "differ from", sys.argv[1])
