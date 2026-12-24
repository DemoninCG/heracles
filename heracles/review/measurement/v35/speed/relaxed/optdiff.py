"""optdiff.py ENGINE "k=v" ...: share of 60 searches changed by each option, mean depth, and crashes"""
import subprocess as sp, sys, threading
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/method"); from common import book
fens = book(30000, 30060); E = f"bin/{sys.argv[1]}/uci"; out = {}
def go(o):
    t = "".join(f"setoption name {k} value {v}\n" for k, v in (x.split("=") for x in o.split())) + "".join(f"ucinewgame\nposition fen {f}\ngo nodes 98304\n" for f in fens)
    r = sp.run([E], input=t + "quit\n", capture_output=True, text=True); assert r.returncode == 0 and "unknown" not in r.stdout, (o, r.returncode); L = r.stdout.splitlines()
    out[o] = [(l, int(L[i - 1].split()[2])) for i, l in enumerate(L) if l.startswith("bestmove")]; assert len(out[o]) == 60, o
th = [threading.Thread(target=go, args=(o,)) for o in ["", *sys.argv[2:]]]; [t.start() for t in th]; [t.join() for t in th]
for o, v in out.items(): print(f"{o or 'centre':12s} moves changed {sum(a[0].split()[1] != b[0].split()[1] for a, b in zip(v, out[''])):3d}/60  mean depth {sum(d for _, d in v)/60:.2f}")
