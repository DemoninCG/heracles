"""R8: R7's settings in five groups and the second round of networks (net9.py), mirror pairs on the clock of tmfact_r7.py.
  r8.py nets TREE | build TREE | design OUT.json SEED LO HI | run DESIGN.json OUT.jsonl (under mguard, resumes, workers from J)"""
import json, multiprocessing as mp, os, subprocess as sp, sys
from pathlib import Path
import tmfact_r7 as T, tnfact
from common import book, digest, guarded
A = T.A; NAME = os.environ.get("RUNNER", "r8"); NETFILE = A / "bin" / f"nets_{NAME}.bin"
ON = dict(clock=dict(tdom=64, tcut=98, tfl=185, ttr2=60), gain=dict(gL=122, gM=116, gH=116, oM=6), value=dict(mP=100, mN=320, mB=371, mR=532), pcm=dict(pcm=1), hist=dict(hist=1),
          mixm=dict(mix=1), mixe=dict(pow=1), pow=dict(dis=1))        # network v<4 mixm + 2 mixe + pow>; the last three use the network slots of tmfact_r7
BASE = {k: v[0] for k, v in T.P.items()} | dict(mix=0, pow=0, dis=0)
def vals(names, x, **more):
    v = BASE | more
    for n, s in zip(names, x):
        if s > 0: v = v | ON[n]
    return [str(q) for q in v.values()]
def play(fen, a, b): return sp.check_output([str(A / "bin" / NAME / "tm_runner"), fen, *a, *b], text=True)
def pair(job):
    names, line, fen, x = job; out = []
    for s in play(fen, vals(names, x), vals(names, [-v for v in x])).split("\n"):
        if s.strip(): g, score, plies, why, flag = s.split(); out.append([line, x, int(g), float(score), int(plies), why, 0, 0, 0, int(flag)])
    assert len(out) == 2; return out
def main(a):
    if a[1] == "nets":
        T.NETS = [f"v{i}" for i in range(8)] + ["c3q"]; T.nets(a[2]); (A / "bin/nets.bin").rename(NETFILE)
    elif a[1] == "build":
        old = str(A / "bin/nets.bin"); assert T.LOADER.count(old) == 1; T.LOADER = T.LOADER.replace(old, str(NETFILE)); T.build(NAME, a[2])
    elif a[1] == "design":
        import numpy as np
        d = dict(name=NAME, levels={k: ["off", "on"] for k in ON}, lines=[int(a[4]), int(a[5])], seed=int(a[3]), sha256=digest(A / "bin" / NAME / "tm_runner"), nets=digest(NETFILE))
        X = np.array(list(tnfact.rows(d).values())); X = np.c_[X, X[:, -3:].prod(1)]; print(len(X), "pairs; largest correlation with soft included", np.abs(X.T @ X / len(X) - np.eye(X.shape[1])).max().round(3)); Path(a[2]).write_text(json.dumps(d, indent=1))
    else:
        d = json.loads(Path(a[2]).read_text()); dest = Path(a[3]); assert digest(A / "bin" / NAME / "tm_runner") == d["sha256"] and digest(NETFILE) == d["nets"]
        guarded(); monitor = os.getppid(); done = tnfact.load(dest) if dest.exists() else {}; dest.write_text("".join(json.dumps(r) + "\n" for k in sorted(done) for r in done[k]))
        lo, hi = d["lines"]; fens = dict(zip(range(lo, hi), book(lo, hi))); names = list(d["levels"]); todo = [(names, l, fens[l], x) for l, x in sorted(tnfact.rows(d).items()) if l not in done]
        print(f"{len(todo)} pairs to play, {len(done)} done", flush=True)
        with mp.Pool(int(os.environ.get("J", 6))) as pool, dest.open("a", buffering=1) as f:
            for recs in pool.imap_unordered(pair, todo, chunksize=1):
                for r in recs: f.write(json.dumps(r) + "\n")
                if os.getppid() != monitor: pool.terminate(); raise SystemExit("guard gone")
if __name__ == "__main__": main(sys.argv)
