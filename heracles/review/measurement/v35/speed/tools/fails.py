"""List every differing search: fails.py DISKNAME [suites...]"""
import sys, time
from multiprocessing import Pool
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed")
import lab
D = str(lab.OUT / "out" / sys.argv[1] / "mac.dsk")
KEYS = sys.argv[2:] or [*lab.MAIN, *lab.SPECIAL]
def go(jobs):
    w = lab.HeraclesMacWorker(D, core="jit"); bad = []
    for key, i, cap, lines, exp in jobs:
        n = 0
        for l in lines:
            if l[0] == "+": w.play_move(l[1:]); continue
            if l[0] != "?":
                w.reset_snapshot(); w.new_game()
                if l[0] == "!": continue
                w.set_fen(l)
            try: r = w.search(0, 0, max_nodes=cap)
            except Exception as e:
                bad.append((key, i, n, "HANG", exp[n].split()[-4:]))
                try: w.close()
                except Exception: pass
                w = lab.HeraclesMacWorker(D, core="jit"); break
            row = [str(r[k]) for k in ("move", "score", "depth", "nodes")]
            if row != exp[n].split()[-4:]: bad.append((key, i, n, row, exp[n].split()[-4:])); 
            n += 1
    w.close(); return bad
if __name__ == "__main__":
    t = time.time(); g = sorted(lab.groups(KEYS), key=lambda g: -g[2] * len(g[4]))
    with Pool(6) as p: res = sum(p.map(go, [g[k::6] for k in range(6)]), [])
    for b in sorted(res)[:20]: print(*b)
    print(len(res), "differ", f"{time.time() - t:.0f}s")
