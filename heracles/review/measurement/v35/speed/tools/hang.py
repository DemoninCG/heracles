"""Smallest node limit at which a search hangs or differs: hang.py NAME SUITE GROUP SEARCH LO HI"""
import sys, subprocess as sp
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed")
import lab
name, suite, grp, num, lo, hi = sys.argv[1], sys.argv[2], *map(int, sys.argv[3:7])
g, = [x for x in lab.groups([suite]) if x[1] == grp]
D = str(lab.OUT / "out" / name / "mac.dsk")
def bad(cap):
    w = lab.HeraclesMacWorker(D, core="jit"); n = -1
    try:
        for l in g[3]:
            if l[0] == "+": w.play_move(l[1:]); continue
            if l[0] != "?":
                w.reset_snapshot(); w.new_game()
                if l[0] == "!": continue
                w.set_fen(l)
            n += 1
            r = w.search(0, 0, max_nodes=cap if n == num else g[2])
            if n == num: print(cap, [r[k] for k in ("move", "score", "depth", "nodes")], flush=True); return False
    except Exception as e:
        print(cap, "HANG", str(e)[-40:], flush=True); return True
    finally:
        w.close()
while hi - lo > 64:
    m = (lo + hi) // 2 // 64 * 64
    if bad(m): hi = m
    else: lo = m
print("first bad", hi)
