"""Rate Heracles, and as a check the 17 dedicated machines, by the quality of their moves against FIDE-rated humans.

Loss of a move = expected score of the best move minus that of the move played (Stockfish 19, equal nodes), with
expected score a logistic in centipawns whose scale is fitted to the results of the human games themselves.
Every group's loss is set against Heracles' loss *on the same positions*, so differences in how hard the positions are
largely cancel: q = log(loss of group / loss of Heracles). Humans give q as a function of FIDE rating; Heracles' own rating
is where q = 0; a machine's is where the human curve has the machine's q.

  python analyze.py DIR [REFERENCE ...]      DIR holds positions.jsonl, moves.jsonl, judge.jsonl
"""
import collections, json, sys
from pathlib import Path
import numpy as np
from scipy.optimize import brentq, minimize

D = Path(sys.argv[1])
REFS = sys.argv[2:] or ["h33", "h36"]
CUT = 0.05            # leave out positions already decided: best move's expected score outside [CUT, 1 - CUT]
rng = np.random.default_rng(1)
load = lambda n: map(json.loads, open(D / n))
pos = {r["id"]: r for r in load("positions.jsonl")}
judge = {r["id"]: r["values"] for r in load("judge.jsonl")}
her = collections.defaultdict(dict)
for r in load("moves.jsonl"):
    her[r["engine"]][r["id"]] = r["move"]
ids = [i for i in pos if i in judge and all(i in her[h] for h in REFS)]

# centipawn scale: results of 2400+ human games against the evaluation at the sampled position
hum = [i for i in ids if pos[i]["kind"] == "human" and pos[i]["rating"] >= 2300 and abs(pos[i]["opp"] - pos[i]["rating"]) < 100]
x = np.array([max(judge[i].values()) for i in hum], float).clip(-1500, 1500); y = np.array([pos[i]["score"] for i in hum])
nll = lambda t: -np.sum(y * -np.logaddexp(0, -(x / t[0] + t[1])) + (1 - y) * -np.logaddexp(0, x / t[0] + t[1]))
SCALE = float(minimize(nll, [250, 0], method="Nelder-Mead").x[0])
E = lambda cp: 1 / (1 + np.exp(-np.clip(cp, -3000, 3000) / SCALE))

kind, who, rating, game, own, ref = [], [], [], [], [], {h: [] for h in REFS}
for i in ids:
    v = judge[i]; best = E(max(v.values()))
    if not CUT < best < 1 - CUT:
        continue
    p = pos[i]
    kind.append(p["kind"]); who.append(p["who"]); rating.append(p["rating"] or 0); game.append(p["game"])
    own.append(best - E(v[p["move"]]))
    for h in REFS:
        ref[h].append(best - E(v[her[h][i]]))
kind, who, rating, own = np.array(kind), np.array(who), np.array(rating, float), np.array(own)
game = np.unique(game, return_inverse=True)[1]
ref = {h: np.array(a) for h, a in ref.items()}
print(f"{len(own)} positions; centipawn scale {SCALE:.0f}")


def boot(mask, stat, n=300):
    """Bootstrap by game."""
    idx = np.flatnonzero(mask)
    order = idx[np.argsort(game[idx], kind="stable")]
    parts = np.split(order, np.flatnonzero(np.diff(game[order])) + 1)
    return np.array([stat(np.concatenate([parts[j] for j in rng.integers(len(parts), size=len(parts))])) for _ in range(n)])


def curve(mask, r, n=300):
    """q(R) = a + b (R - 2400)/100, by matching group totals: solves sum of own - exp(q) ref = 0 with weights 1 and R."""
    def solve(s):
        t = (rating[s] - 2400) / 100
        w = np.vstack([np.ones(len(s)), t])
        ab = np.array([np.log(own[s].sum() / r[s].sum()), -0.1])
        for _ in range(30):
            m = np.exp(ab[0] + ab[1] * t) * r[s]
            g = w @ (own[s] - m); J = (w * m) @ w.T
            step = np.linalg.solve(J, g); ab = ab + step
            if abs(step).max() < 1e-9: break
        return ab
    s = np.flatnonzero(mask)
    return solve(s), boot(mask, solve, n)


out = {}
for h in REFS:
    r = ref[h]
    print(f"\n=== reference {h}: loss per move on all positions {r.mean():.4f}")
    print("group            n     own    ref     q")
    for k in ("human", "old"):
        for b in sorted(set(who[kind == k])):
            m = (kind == k) & (who == b)
            print(f"{k:6s}{b:>6s} {m.sum():6d}  {own[m].mean():.4f} {r[m].mean():.4f} {np.log(own[m].mean() / r[m].mean()):+.3f}")
    ab, bs = curve(kind == "human", r)
    R0 = lambda c, q=0.0: 2400 + 100 * (q - c[0]) / c[1]
    rs = np.array([R0(c) for c in bs])
    print(f"human curve q = {ab[0]:+.3f} {ab[1]:+.3f}/100;  {h} = {R0(ab):.0f}  (se {rs.std():.0f})")
    out[h] = dict(rating=R0(ab), se=float(rs.std()), curve=ab.tolist())
    if (kind == "old").sum() > 1000:
        ao, bo = curve(kind == "old", r)
        d = [R0(c, o[0] + o[1] * x) - (2400 + 100 * x) for c, o in zip(bs, bo) for x in (1.0,)]
        for x in (0, 1, 2):
            print(f"  1993-2003 player of {2400 + 100 * x} plays like a 2025-26 player of {R0(ab, ao[0] + ao[1] * x):.0f}")
        out[h]["old_curve"] = ao.tolist(); out[h]["drift_2500"] = [R0(ab, ao[0] + ao[1]) - 2500, float(np.std(d))]
    out[h]["machines"] = {}
    for w in sorted(set(who[kind == "machine"])):
        m = (kind == "machine") & (who == w)
        q = lambda s: np.log(own[s].sum() / r[s].sum())
        qs = boot(m, q)
        est = R0(ab, q(np.flatnonzero(m))); es = np.array([R0(c, z) for c, z in zip(bs, qs)])
        out[h]["machines"][w] = [est, float(es.std())]
        print(f"  {w:16s} n {m.sum():4d}  own {own[m].mean():.4f} ref {r[m].mean():.4f}  human-curve rating {est:.0f} (se {es.std():.0f})")
(D / "analysis.json").write_text(json.dumps(out, indent=1))
