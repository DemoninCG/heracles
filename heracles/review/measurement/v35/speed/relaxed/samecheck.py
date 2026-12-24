"""samecheck.py UCI_A UCI_B [n]: identical search output on n openings at 98,304 counts, in parallel parts, one hash table per part"""
import subprocess as sp, sys, threading
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/method"); from common import book
a, b = sys.argv[1:3]; n = int(sys.argv[3]) if len(sys.argv) > 3 else 60; fens = book(30000, 30000 + n); K = 3
def go(e, part):
    t = "".join(f"ucinewgame\nposition fen {f}\ngo nodes 98304\n" for f in fens[part::K]); r = sp.run([e], input=t + "quit\n", capture_output=True, text=True).stdout
    return [l.split(" nps ")[0] for l in r.splitlines() if l.startswith(("info depth", "bestmove"))]
out = {}; th = [threading.Thread(target=lambda e=e, p=p: out.__setitem__((e, p), go(e, p))) for e in (a, b) for p in range(K)]; [t.start() for t in th]; [t.join() for t in th]
d = [sum(x != y for x, y in zip(out[a, p], out[b, p])) + abs(len(out[a, p]) - len(out[b, p])) for p in range(K)]
print("identical" if not sum(d) else "DIFFERENT", sum(len(out[a, p]) for p in range(K)), "lines,", sum(d), "differ")
for p in range(K):
    for x, y in zip(out[a, p], out[b, p]):
        if x != y: print(" A", x[:150], "\n B", y[:150]); break
