"""Every switch and constant: counts how many of 40 searches change when it alone is moved. checks.py ENGINE DESIGN.json"""
import json, subprocess as sp, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
A = Path(__file__).resolve().parent; sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/method")
from common import book
exe = str(A / "bin" / sys.argv[1] / "uci"); F = json.loads(Path(sys.argv[2]).read_text())["levels"]; fens = book(30000, 30040)
def play(opts):
    t = "".join(f"setoption name {k} value {v}\n" for k, v in opts) + "".join(f"ucinewgame\nposition fen {f}\ngo nodes 12288\n" for f in fens)
    r = sp.run([exe], input=t + "quit\n", capture_output=True, text=True).stdout
    assert "unknown" not in r and "error" not in r, r[:300]
    return [l for l in r.splitlines() if l.startswith(("info depth", "bestmove"))]
def split(ls):
    out, cur = [], []
    for l in ls:
        cur.append(l.split(" nps ")[0]);
        if l.startswith("bestmove"): out.append(cur); cur = []
    return out
if __name__ == "__main__":
    jobs = [("-", [])] + [(f"{k} {v}", [("RX", 1 << v[2])] if v[0] == "rule" else [(k, v[i])]) for k, v in F.items() for i in ((0,) if v[0] == "rule" else (0, 1))]
    with ThreadPoolExecutor(5) as ex: res = list(ex.map(lambda j: split(play(j[1])), jobs))
    base = res[0]; assert len(base) == 40
    for (n, o), r in zip(jobs[1:], res[1:]): print(f"{sum(a != b for a, b in zip(r, base)):3d}/40  {o}")
