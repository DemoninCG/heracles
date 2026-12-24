"""Reversed pairs between two relaxed host builds with a count budget each, scaled to equal time on the Mac.

  match.py run OUT.jsonl A COUNTS_A B COUNTS_B LO HI [-j N]     (under mguard)
  match.py show OUT.jsonl...

Rules of the 3.6 screens (method/factorial.py): resign and draw adjudication, Syzygy at five pieces, a fresh
process per game. Opening lines [12000, 16000) were used up by the 3.6 stage S1.
"""
import json, math, multiprocessing as mp, os, sys, time
from pathlib import Path
A = Path(__file__).resolve().parent
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/method")

def elo(p):
    s = [json.loads(l) for l in open(p)]
    by = {}
    for r in s: by.setdefault(r["line"], []).append(r["score"])
    x = [sum(v) / 2 for v in by.values() if len(v) == 2]; n = len(x)
    if n < 2: return None
    m = sum(x) / n; sd = math.sqrt(sum((v - m) ** 2 for v in x) / (n - 1) / n); f = lambda q: -400 * math.log10(1 / q - 1)
    w = sum(r["score"] == 1 for r in s); l = sum(r["score"] == 0 for r in s)
    return dict(pairs=n, wdl=(w, len(s) - w - l, l), score=m, elo=f(m), se=sd * 400 / math.log(10) / (m * (1 - m)))

def show(p):
    r = elo(p)
    if r: print(f"{Path(p).stem:28} {r['pairs']:5} pairs  W/D/L {r['wdl'][0]}/{r['wdl'][1]}/{r['wdl'][2]}  {r['elo']:+6.2f} ± {r['se']:.2f} Elo (z {r['elo']/r['se']:+.2f}, 95% {r['elo']-1.96*r['se']:+.1f} to {r['elo']+1.96*r['se']:+.1f})", flush=True)

def pair(job):
    import factorial as F
    from common import UCI
    class Eng(UCI):
        def go(self, fen, moves, nodes): return F.Seat.go(self, fen, moves, nodes)
    a, na, b, nb, line, fen = job; out = []
    for g in (0, 1):
        ea, eb = Eng(A / "bin" / a / "uci"), Eng(A / "bin" / b / "uci")
        try:
            for e in (ea, eb): e.send("ucinewgame"); e.ready()
            r, plies, why = F.play(ea, eb, fen, na, nb) if g == 0 else F.play(eb, ea, fen, nb, na)
        finally: ea.close(); eb.close()
        out.append(dict(line=line, g=g, score=r if g == 0 else 1. - r, plies=plies, why=why))
    return out

def run(dest, a, na, b, nb, lo, hi, workers):
    from common import book, guarded
    guarded(); monitor = os.getppid(); dest = Path(dest); done = {}
    if dest.exists():
        for l in dest.read_text().splitlines(): r = json.loads(l); done.setdefault(r["line"], []).append(r)
        done = {k: v for k, v in done.items() if len(v) == 2}
        dest.write_text("".join(json.dumps(r) + "\n" for k in sorted(done) for r in done[k]))
    fens = book(lo, hi); todo = [(a, na, b, nb, lo + i, f) for i, f in enumerate(fens) if lo + i not in done]
    dest.with_suffix(".json").write_text(json.dumps(dict(a=a, na=na, b=b, nb=nb, lo=lo, hi=hi)) + "\n")
    print(f"{a} ({na}) vs {b} ({nb}): {len(todo)} pairs to play", flush=True); t = time.time(); n = 0
    with mp.Pool(workers) as pool, dest.open("a", buffering=1) as f:
        for recs in pool.imap_unordered(pair, todo, chunksize=1):
            for r in recs: f.write(json.dumps(r) + "\n")
            n += 1
            if n % 50 == 0: print(f"{time.time()-t:6.0f} s ", end=""); show(dest)
            if os.getppid() != monitor: pool.terminate(); raise SystemExit("guard gone")
    show(dest)

if __name__ == "__main__":
    if sys.argv[1] == "show": [show(p) for p in sys.argv[2:]]
    else:
        v = sys.argv[2:]; j = 5
        if "-j" in v: i = v.index("-j"); j = int(v[i + 1]); del v[i:i + 2]
        run(v[0], v[1], int(v[2]), v[3], int(v[4]), int(v[5]), int(v[6]), j)
