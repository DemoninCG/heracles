"""Mirror factorial of the relaxed rules (switchboard bin/s_all, option RX), rules and analysis of method/factorial.py.

  rxfact.py run DESIGN.json OUT.jsonl        (under mguard; resumes)
  rxfact.py show DESIGN.json OUT.jsonl
"""
import json, multiprocessing as mp, os, sys, time
from pathlib import Path
A = Path(__file__).resolve().parent
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/method")
import factorial as F
from common import UCI, book, digest, guarded
NAMES = "R1D R1S CUT CLMR TTC CCNT SOFT OPW H1 CAPF QTT TTPV SEEH NULLE QLAZY".split()

class Eng(UCI):
    def __init__(self, exe, mask):
        super().__init__(exe); self.send(f"setoption name RX value {mask}"); self.send("ucinewgame")
        assert not [l for l in self.ready() if "unknown" in l or "error" in l]
    def go(self, fen, moves, nodes): return F.Seat.go(self, fen, moves, nodes)

def mask(d, x): return sum(1 << NAMES.index(f) for f, v in zip(d["factors"], x) if v > 0)

def pair(job):
    d, line, fen, x = job; exe = A / "bin" / d["engine"] / "uci"; m = (mask(d, x), mask(d, [-v for v in x])); out = []
    for g in (0, 1):
        w, b = Eng(exe, m[g]), Eng(exe, m[1 - g])
        try: t = time.monotonic(); r, plies, why = F.play(w, b, fen, d["nodes"], d["nodes"])
        finally: w.close(); b.close()
        out.append([line, x, g, r if g == 0 else 1. - r, plies, why, m[g], m[1 - g], round(time.monotonic() - t, 3)])
    return out

def run(dp, dest):
    d = json.loads(dp.read_text()); assert digest(A / "bin" / d["engine"] / "uci") == d["sha256"]
    guarded(); monitor = os.getppid(); done = {}
    if dest.exists():
        for l in dest.read_text().splitlines(): r = json.loads(l); done.setdefault(r[0], []).append(r)
        done = {k: v for k, v in done.items() if len(v) == 2}
        dest.write_text("".join(json.dumps(r) + "\n" for k in sorted(done) for r in done[k]))
    lo, hi = d["lines"]; fens = dict(zip(range(lo, hi), book(lo, hi)))
    todo = [(d, l, fens[l], x) for l, x in sorted(F.rows(d).items()) if l not in done]
    print(f"{d['name']}: {len(todo)} pairs to play, {len(done)} done", flush=True); t = time.monotonic(); n = 0
    with mp.Pool(int(os.environ.get("J", d["workers"]))) as pool, dest.open("a", buffering=1) as f:
        for recs in pool.imap_unordered(pair, todo, chunksize=1):
            for r in recs: f.write(json.dumps(r) + "\n")
            n += 1
            if n % 100 == 0: print(f"{n}/{len(todo)} pairs, {time.monotonic()-t:.0f} s", flush=True)
            if os.getppid() != monitor: pool.terminate(); raise SystemExit("guard gone")

if __name__ == "__main__":
    a, b = Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve()
    run(a, b) if sys.argv[1] == "run" else F.analyze(a, b)
