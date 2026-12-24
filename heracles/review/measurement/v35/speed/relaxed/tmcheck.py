"""tmcheck.py RUNNER PLAIN: with today's values the run-time constants must reproduce the plain engine's games on the clock"""
import subprocess as sp, sys, threading, time
sys.path.insert(0, "."); import tmfact as T
from common import book
base = [str(v[0]) for v in T.P.values()]; fens = book(30000, 30003); out = {}
def go(e, f): t = time.time(); out[e, f] = (sp.check_output([f"bin/{e}/tm_runner", f, *base, *base], text=True), time.time() - t)
th = [threading.Thread(target=go, args=(e, f)) for e in sys.argv[1:3] for f in fens]; [t.start() for t in th]; [t.join() for t in th]
for f in fens: a, b = out[sys.argv[1], f], out[sys.argv[2], f]; print("same" if a[0] == b[0] else "DIFFERENT", a[0].split("\n")[:2], "%.0f s" % a[1])
