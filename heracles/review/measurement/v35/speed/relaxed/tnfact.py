"""Mirror factorial of rules (option RX) and search constants on the switchboard engine.

  tnfact.py design OUT.json NAME ENGINE SEED LO HI [R6]
  tnfact.py run DESIGN.json OUT.jsonl        (under mguard; resumes; workers from J)
  tnfact.py show DESIGN.json OUT.jsonl
Each opening is one pair: setting x against its exact opposite. Rows come from 128-run Hadamard blocks
with random columns and signs, so in every block all factors are balanced and orthogonal.
"""
import json, multiprocessing as mp, os, sys, time
from pathlib import Path
import numpy as np
A = Path(__file__).resolve().parent
sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/method")
import factorial as F
from common import UCI, book, digest, guarded
RULES = "R1D R1S CUT CLMR TTC CCNT SOFT OPW H1 CAPF QTT TTPV SEEH NULLE QLAZY HTT PCM LMRC NOTSQ NOMT NOK1 NOCM BDEEP EVG NO7 EVQ".split()
CONST = dict(rfp=(84, 114), rfpi=(20, 54), razor=(-70, 70), nmpdiv=(4, 6), nmpx=(2, 7), nmpg=(-20, 20), lmpi=(-1, 1), lmpn=(-1, 1), fut=(24, 84),
             futm=(90, 142), hprune=(750, 1500), seeq=(22, 52), seec=(50, 100), lazy=(440, 640), lmrb=(145, 235), lmrd=(570, 760), hbm=(13, 28),
             hbx=(900, 1800), asp=(9, 21), qdelta=(130, 240), corrg=(13, 23), qmargin=(16, 46), sef=(3, 6), sed=(8, 36), semin=(5, 7), sen=(1, 3),
             iir=(3, 5), lmrh=(5, 12), ared=(8, 20), contb=(2, 6), malus=(2, 6), caph=(5, 12), age=(1, 4), corrb=(5, 12), rfpd=(5, 7),
             qlz=(350, 560), aspg=(4, 7))
# Second run, around the bundle s_b1. R1D and R1S stay on; the constants from fhb on are new (r6src.py).
R6 = dict(rules="CUT NOTSQ NOMT NOK1 LMRC TTPV EVQ PCM".split(), rx="R1D R1S".split(), const=dict(
    malus=(4, 8), nmpg=(6, 34), qdelta=(195, 285), contb=(4, 8), qlz=(470, 650), lmpn=(-2, 0), lmrb=(105, 185), asp=(6, 12),
    rfpi=(30, 60), nmpx=(3, 7), seec=(70, 104), hbm=(18, 30), corrg=(12, 20), lmrh=(8, 12), age=(2, 4),
    rfp=(87, 111), hprune=(850, 1370), seeq=(27, 45), lazy=(480, 600), lmrd=(600, 720), hbx=(1000, 1600), qmargin=(20, 42), sef=(3, 5),
    sed=(12, 28), semin=(5, 7), sen=(1, 3), iir=(3, 5), ared=(9, 15), caph=(6, 11), corrb=(6, 10), aspg=(4, 6), lmpi=(-1, 1),
    fhb=(0, 1), lmrl=(2, 3), lmrq=(0, 1), lmpd=(4, 6), cxd=(4, 63), nmpmin=(2, 3), aspb=(0, 1), aspd=(0, 2), imp4=(0, 1), kred=(0, 1),
    pvr=(0, 1), chr=(0, 1), cmat=(0, 1)))
N = 128
H = np.array([[(-1) ** bin(a & b).count("1") for b in range(N)] for a in range(N)])

def rows(d):
    lo, hi = d["lines"]; k = len(d["levels"]); out = {}
    for start in range(lo, hi, N):
        g = np.random.default_rng([d["seed"], start])
        B = H[g.permutation(N)][:, g.choice(np.arange(1, N), size=k, replace=False)] * g.choice([-1, 1], size=k)
        for j, l in enumerate(range(start, min(start + N, hi))): out[l] = [int(v) for v in B[j]]
    return out

def options(d, x):
    rx, o = d.get("rx", 0), []      # rules that are on in every game
    for (k, v), s in zip(d["levels"].items(), x):
        if v[0] == "rule": rx |= (s > 0) << v[2]
        else: o.append((k, v[s > 0]))
    return [("RX", rx), *o]

class Eng(UCI):
    def __init__(self, exe, opts):
        super().__init__(exe)
        for k, v in opts: self.send(f"setoption name {k} value {v}")
        self.send("ucinewgame"); assert not [l for l in self.ready() if "unknown" in l or "error" in l]
    def go(self, fen, moves, nodes): return F.Seat.go(self, fen, moves, nodes)

def pair(job):
    d, line, fen, x = job; exe = A / "bin" / d["engine"] / "uci"; o = (options(d, x), options(d, [-v for v in x])); out = []
    for g in (0, 1):
        w, b = Eng(exe, o[g]), Eng(exe, o[1 - g])
        try: t = time.monotonic(); r, plies, why = F.play(w, b, fen, d["nodes"], d["nodes"])
        finally: w.close(); b.close()
        out.append([line, x, g, r if g == 0 else 1. - r, plies, why, 0, 0, round(time.monotonic() - t, 3)])
    return out

def load(p):
    by = {}
    for l in p.read_text().splitlines(): r = json.loads(l); by.setdefault(r[0], []).append(r)
    return {k: v for k, v in by.items() if len(v) == 2}

def run(dp, dest):
    d = json.loads(dp.read_text()); assert digest(A / "bin" / d["engine"] / "uci") == d["sha256"]
    guarded(); monitor = os.getppid(); done = load(dest) if dest.exists() else {}
    dest.write_text("".join(json.dumps(r) + "\n" for k in sorted(done) for r in done[k]))
    lo, hi = d["lines"]; fens = dict(zip(range(lo, hi), book(lo, hi)))
    todo = [(d, l, fens[l], x) for l, x in sorted(rows(d).items()) if l not in done]
    print(f"{d['name']}: {len(todo)} pairs to play, {len(done)} done", flush=True); t = time.monotonic(); n = 0
    with mp.Pool(int(os.environ.get("J", 6))) as pool, dest.open("a", buffering=1) as f:
        for recs in pool.imap_unordered(pair, todo, chunksize=1):
            for r in recs: f.write(json.dumps(r) + "\n")
            n += 1
            if n % 250 == 0: print(f"{n}/{len(todo)} pairs, {time.monotonic()-t:.0f} s", flush=True)
            if os.getppid() != monitor: pool.terminate(); raise SystemExit("guard gone")

def show(dp, p):
    d = json.loads(dp.read_text()); by = load(p); x = np.array([v[0][1] for v in by.values()], float); y = np.array([(v[0][3] + v[1][3]) / 2 for v in by.values()])
    R = rows(d); assert all(R[k] == v[0][1] for k, v in by.items())
    e, s = F.fit(x, y); tau2 = max(0., float(np.mean(e**2 - s**2)))
    print(f"{d['name']}: {len(by)} pairs, mean SE {s.mean():.2f}, spread of true effects about {tau2**.5:.2f} Elo; effect = upper level or rule on, against lower or off")
    for j in np.argsort(-e / s): k, v = list(d["levels"].items())[j]; print(f"  {k:8s} {str(v[:2]) if v[0] != 'rule' else 'rule':14s} {e[j]:+6.2f} +- {s[j]:4.2f}  z {e[j]/s[j]:+5.2f}  shrunk {e[j]*tau2/(tau2+s[j]**2):+5.2f}")

if __name__ == "__main__":
    a = sys.argv
    if a[1] == "design":
        lv = {**{r: ["rule", r, i] for i, r in enumerate(RULES)}, **{k: list(v) for k, v in CONST.items()}}
        if len(a) > 8: lv = {**{r: ["rule", r, RULES.index(r)] for r in R6["rules"]}, **{k: list(v) for k, v in R6["const"].items()}}
        d = dict(name=a[3], rx=sum(1 << RULES.index(r) for r in R6["rx"]) if len(a) > 8 else 0, levels=lv, nodes=98304, lines=[int(a[6]), int(a[7])], seed=int(a[5]), engine=a[4], sha256=digest(A / "bin" / a[4] / "uci"))
        X = np.array(list(rows(d).values())); print(len(lv), "factors,", len(X), "pairs, balance", np.abs(X.mean(0)).max(), "correlation", np.abs(X.T @ X / len(X) - np.eye(len(lv))).max())
        Path(a[2]).write_text(json.dumps(d, indent=1))
    else: (run if a[1] == "run" else show)(Path(a[2]).resolve(), Path(a[3]).resolve())
