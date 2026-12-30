"""Heracles, and the 13 machines of known rating, on the FIDE scales of 1985-87 and 1993-2003, and the drift between the two, by quality of moves.

Same measure as analyze.py: loss against the judge, set against Heracles' loss on the same positions.   python era86.py [ANCHORS.json]
Needs positions/moves/judge(_sf10).jsonl and the same with _86 (sample86.py, play.py, judge.py). Writes era86.json (used by combine.py)."""
import collections, json, sys
from pathlib import Path
import numpy as np
H = Path(__file__).resolve().parent; L = lambda f: map(json.loads, open(H / f)); rng = np.random.default_rng(7); N = 400; AT = np.arange(2200, 2701, 100)
A = json.load(open(sys.argv[1] if len(sys.argv) > 1 else H.parent / "uscf/anchors.json")); KEY = "fide_era"
pos = {r["id"]: r for f in ("positions.jsonl", "positions_86.jsonl") for r in L(f)}; her = collections.defaultdict(dict)
for f in ("moves.jsonl", "moves_86.jsonl"):
    for r in L(f): her[r["engine"]][r["id"]] = r["move"]


def curve(R, own, ref):
    t = (R - 2400) / 100; w = np.vstack([np.ones(len(t)), t]); ab = np.array([np.log(own.sum() / ref.sum()), -.1])
    for _ in range(40):
        m = np.exp(ab @ w) * ref; st = np.linalg.solve((w * m) @ w.T, w @ (own - m)); ab = ab + st
        if abs(st).max() < 1e-9: break
    return ab


at = lambda c, q: 2400 + 100 * (q - c[0]) / c[1]
out = {}
for name, scale in (("judge", 125), ("judge_sf10", 119)):
    J = {r["id"]: r["values"] for f in (name + ".jsonl", name + "_86.jsonl") for r in L(f)}; E = lambda c: 1 / (1 + np.exp(-np.clip(c, -3000, 3000) / scale)); Z = []
    for i, v in J.items():
        p = pos[i]; b = E(max(v.values()))
        if .05 < b < .95 and p["kind"] != "human": Z.append((p["kind"], p["who"], p["rating"] or 0, p["game"], b - E(v[p["move"]]), b - E(v[her["h33"][i]]), b - E(v[her["h36"][i]])))
    kind, who = (np.array([z[k] for z in Z]) for k in (0, 1)); R, own, a, c = (np.array([z[k] for z in Z], float) for k in (2, 4, 5, 6)); g = np.unique([z[3] for z in Z], return_inverse=True)[1]; ref = (a + c) / 2

    def parts(m):
        i = np.flatnonzero(m); o = i[np.argsort(g[i], kind="stable")]; return np.split(o, np.flatnonzero(np.diff(g[o])) + 1)
    P = {k: parts(kind == k) for k in ("y86", "old")}; M = {w: parts((kind == "machine") & (who == w)) for w in A}

    def stat(draw):
        s = {k: draw(P[k]) for k in P}; q = {k: curve(R[i], own[i], ref[i]) for k, i in s.items()}
        h = [at(curve(R[i], own[i], x[i]), 0) for i in s.values() for x in (a, c)]                                   # 3.3, 3.6 on 1986; 3.3, 3.6 on 1993-2003
        dr = [r - at(q["y86"], q["old"][0] + q["old"][1] * (r - 2400) / 100) for r in AT]                              # rating in 1993-2003 less rating in 1986, same play
        m = [at(q["y86"], np.log(own[i].sum() / ref[i].sum())) for i in (draw(M[w]) for w in A)]
        n = [at(q["old"], np.log(own[i].sum() / ref[i].sum())) for i in (draw(M[w]) for w in A)]
        return np.r_[h, dr, m, n]
    x = stat(np.concatenate); B = np.array([stat(lambda p: np.concatenate([p[j] for j in rng.integers(len(p), size=len(p))])) for _ in range(N)]); se = B.std(0)
    print(f"\n== {name}: 1985-87 {(kind == 'y86').sum()} positions, 1993-2003 {(kind == 'old').sum()}")
    for k in ("y86", "old"):
        print("  ", k, "loss own / Heracles by band:", "  ".join(f"{b}: {own[m].mean():.4f}/{ref[m].mean():.4f}" for b in sorted(set(who[kind == k])) for m in [(kind == k) & (who == b)]))
    print("   3.3 and 3.6 on the 1986 scale %.0f+-%.0f, %.0f+-%.0f; on 1993-2003 %.0f+-%.0f, %.0f+-%.0f" % tuple(np.c_[x[:4], se[:4]].ravel()))
    print("   drift (1993-2003 rating less 1986 rating for the same play):", "  ".join(f"{r}: {d:+.0f}+-{s:.0f}" for r, d, s in zip(AT, x[4:10], se[4:10])))
    nm = len(A); k = np.array([A[w][KEY] for w in A], float); sp = np.array([A[w]["se"] for w in A], float); v = 1 / (sp ** 2 + 60 ** 2); v /= v.sum()                                        # 60: spread of single machines beyond sampling
    W = np.zeros((6, len(x))); W[range(4), range(4)] = 1; W[4, 10:10 + nm] = v; W[5, 10 + nm:] = v; o = W @ x; o[4:] -= v @ k; C = np.cov((B @ W.T).T)
    print(f"   mean of 13 machines less {KEY}: on the 1986 curve {o[4]:+.0f}+-{C[4, 4] ** .5:.0f}, on the 1993-2003 curve {o[5]:+.0f}+-{C[5, 5] ** .5:.0f}; known mean {v @ k:.0f}")
    out[name] = dict(obs=o.tolist(), cov=C.tolist(), known=float(v @ k), w=dict(zip(A, v.tolist())), at=AT.tolist(), drift=x[4:10].tolist(), drift_se=se[4:10].tolist())
json.dump(out, open(H / "era86.json", "w"), indent=1)
