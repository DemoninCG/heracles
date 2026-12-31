"""Is the CCRL -> move quality line of Heracles 3.3 and 3.6 typical? The same measure for other CCRL engines (play_ccrl.py), by two judges.

Each engine's loss per move is set against the loss expected of a 2400 player in the same positions (quick.py), and tied to 3.3 and 3.6 on
those positions, whose ratings on all 14,686 are better known. Raw move-quality scale: README.md has the step to FIDE.

  python ccrl_line.py judge MOVES.jsonl WORKERS      values of moves nobody chose before -> ccrl_values.jsonl (resumes)
  python ccrl_line.py fit MOVES.jsonl                writes ccrl_line.json
"""
import collections, json, multiprocessing as mp, os, sys, tempfile
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import judge as J, quick as Q
OUT = HERE / "ccrl_values.jsonl"; NODES = 200000
JUDGES = {"sf19": (J.SF, "judge.jsonl"), "sf10": (os.path.expanduser("~/engines/ccrl/sf10/stockfish"), "judge_sf10.jsonl")}
CCRL = {k: v["ccrl"] for k, v in json.load(open(HERE.parent / "gauntlet/engines.json"))["engines"].items()} | {"h33": [2312, 43, 160], "h36": [2697, 39, 200]}
load = lambda f: [json.loads(l) for l in open(f)]


def init(engine): J.init(NODES, engine); os.nice(10)


def one(job): i, fen, mv = job; return i, mv, J.value(fen, mv)[1]


def moves(f):
    d = collections.defaultdict(dict)
    for r in load(f):
        if "error" not in r: d[r["engine"]][r["id"]] = r["move"]
    return d


def judge(f, workers):
    fens = {r["id"]: r["fen"] for r in load(HERE / "baseline.jsonl")}; want = {(i, m) for d in moves(f).values() for i, m in d.items()}
    have = {(r["judge"], r["id"], r["move"]) for r in load(OUT)} if OUT.exists() else set()
    for name, (engine, file) in JUDGES.items():
        known = {(r["id"], m) for r in load(HERE / file) for m in r["values"]}
        jobs = [(i, fens[i], m) for i, m in sorted(want - known) if (name, i, m) not in have]; print(name, len(want), "moves,", len(jobs), "to judge", flush=True)
        if jobs:
            with mp.Pool(workers, init, (engine,)) as pool, open(OUT, "a") as o:
                for i, m, v in pool.imap_unordered(one, jobs, chunksize=8): o.write(json.dumps(dict(judge=name, id=i, move=m, value=v)) + "\n")


def tables(name, file):
    """The human baseline under this judge, by quick.py's own fit."""
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as t:
        t = Path(t)
        for a, b in (("positions.jsonl",) * 2, ("moves.jsonl",) * 2, ("judge.jsonl", file)): (t / a).symlink_to(HERE / b)
        Q.BASE, Q.META = t / "b.jsonl", t / "b.json"; Q.fit(t); return {r["id"]: r for r in load(Q.BASE)}, json.loads(Q.META.read_text())


def line(C, y, sd, deg):
    """Weighted polynomial in (CCRL - 2600)/400 with free scatter between engines (restricted likelihood)."""
    X = np.vander((np.asarray(C, float) - 2600) / 400, deg + 1, increasing=True)
    def at(ls):
        w = 1 / (sd ** 2 + np.exp(2 * ls)); V = np.linalg.inv((X.T * w) @ X); b = V @ X.T @ (w * y); r = y - X @ b
        return b, V, .5 * (np.sum(w * r * r) - np.log(w).sum() - np.linalg.slogdet(V)[1])
    ls = min(np.linspace(0, 5.5, 200), key=lambda s: at(s)[2]); b, V, l = at(ls); return b, V, float(np.exp(ls))


def fit(f):
    M = moves(f); new = collections.defaultdict(dict); out = {}; rng = np.random.default_rng(1)
    for r in load(OUT) if OUT.exists() else []: new[r["judge"], r["id"]][r["move"]] = r["value"]
    for name, (_, file) in JUDGES.items():
        print("==", name); B, m = tables(name, file); ex = lambda v: float(Q.expect(v, m["scale"])); full = {h: Q.rating(np.array([r[h] for r in B.values()]), np.array([r["base"] for r in B.values()]), m["slope"]) for h in ("h33", "h36")}
        res = {h: dict(raw=round(float(full[h])), se=0, n=len(B)) for h in full}
        for e, mv in M.items():
            ids = [i for i in mv if i in B and (mv[i] in B[i]["values"] or mv[i] in new[name, i])]; L, h33, h36, b = [], [], [], []
            for i in ids:
                v = B[i]["values"]; L.append(max(0., ex(max(v.values())) - ex(v[mv[i]] if mv[i] in v else new[name, i][mv[i]]))); h33.append(B[i]["h33"]); h36.append(B[i]["h36"]); b.append(B[i]["base"])
            L, h33, h36, b = map(np.array, (L, h33, h36, b)); k = np.vstack([np.arange(len(L)), rng.integers(len(L), size=(1000, len(L)))])
            r = lambda x: 100 * np.log(x[k].sum(1) / b[k].sum(1)) / m["slope"] + 2400
            A = np.c_[r(h33), r(h36)]; own = r(L); c = np.linalg.lstsq(A[1:] - A[1:].mean(0), own[1:] - own[1:].mean(), rcond=None)[0]     # how far luck with the positions is shared with Heracles
            tied = own - (A - np.array([full["h33"], full["h36"]])) @ c; res[e] = dict(raw=round(float(tied[0])), se=round(float(tied[1:].std())), alone=round(float(own[0])), n=len(ids))
        her = lambda c: full["h33"] + (full["h36"] - full["h33"]) * (c - 2312) / 385
        print(f"  {'engine':16s} CCRL   raw   +-    n   off Heracles' line")
        for e in sorted(res, key=lambda e: CCRL[e][0]): c = CCRL[e][0]; print(f"  {e:16s} {c}  {res[e]['raw']}  {res[e]['se']:3d} {res[e]['n']:5d}   {res[e]['raw'] - her(c):+.0f}")
        E = [e for e in res if not e.startswith("h3")]; stat = lambda e: 21 if e.startswith("h3") else res[e]["se"]
        for lab, S in (("without Heracles", E), ("all", list(res))):
            if len(S) < 4: continue
            C = np.array([CCRL[e][0] for e in S]); y = np.array([res[e]["raw"] for e in S], float); sd = np.array([np.hypot(stat(e), CCRL[e][1] / 1.96 * .8) for e in S])
            for deg in (1, 2):
                q, V, s = line(C, y, sd, deg); at = lambda c: (lambda x: f"{c}: {x @ q:.0f}+-{(x @ V @ x) ** .5:.0f}")(((c - 2600) / 400) ** np.arange(deg + 1.))
                print(f"  {lab}, degree {deg}: slope {q[1] / 400:.2f}+-{V[1, 1] ** .5 / 400:.2f}" + (f", bend {q[2]:+.0f}+-{V[2, 2] ** .5:.0f}" if deg == 2 else "") + f", scatter between engines {s:.0f} |", ", ".join(map(at, (2312, 2697, 2950))))
        out[name] = res
    (HERE / "ccrl_line.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__": judge(sys.argv[2], int(sys.argv[3])) if sys.argv[1] == "judge" else fit(sys.argv[2])
