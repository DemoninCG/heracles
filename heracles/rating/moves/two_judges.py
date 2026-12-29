"""Does Heracles' move-quality rating depend on the judge? Same positions, same moves, two judges.

Stockfish 19 labelled part of the training data of Heracles' network, so it may share Heracles' mistakes and overlook them.
Stockfish 10 (hand-written evaluation) had no part in it. Both judges' ratings are bootstrapped on the same resampled games.

  python two_judges.py DIR JUDGE_A.jsonl JUDGE_B.jsonl      DIR holds positions.jsonl and moves.jsonl
"""
import collections, json, sys
import numpy as np
from scipy.optimize import minimize

D, FILES = sys.argv[1], sys.argv[2:4]
load = lambda f: map(json.loads, open(f))
pos = {r["id"]: r for r in load(D + "/positions.jsonl")}
her = collections.defaultdict(dict)
for r in load(D + "/moves.jsonl"):
    her[r["engine"]][r["id"]] = r["move"]
J = [{r["id"]: r["values"] for r in load(f)} for f in FILES]
ids = np.array(sorted(set(J[0]) & set(J[1])))
kind = np.array([pos[i]["kind"] for i in ids]); rating = np.array([pos[i]["rating"] or 0 for i in ids], float)
game = np.unique([pos[i]["game"] for i in ids], return_inverse=True)[1]


def table(j):
    v = [j[i] for i in ids]
    best = np.array([max(x.values()) for x in v], float)
    s = np.flatnonzero((kind == "human") & (rating >= 2300) & (abs(np.array([pos[i]["opp"] or 0 for i in ids]) - rating) < 100))
    x, y = best[s].clip(-1500, 1500), np.array([pos[ids[i]]["score"] for i in s], float)
    f = lambda t: np.sum(y * np.logaddexp(0, -(x / t[0] + t[1])) + (1 - y) * np.logaddexp(0, x / t[0] + t[1]))
    c = minimize(f, [200, 0], method="Nelder-Mead").x[0]
    E = lambda cp: 1 / (1 + np.exp(-np.clip(cp, -3000, 3000) / c))
    b = E(best)
    loss = {n: b - E(np.array([x[m[i]] for x, i in zip(v, ids)], float)) for n, m in
            (("own", {i: pos[i]["move"] for i in ids}), ("h33", her["h33"]), ("h36", her["h36"]))}
    return c, (b > .05) & (b < .95), loss


T = [table(j) for j in J]
ok = T[0][1] & T[1][1]
print(len(ids), "positions,", ok.sum(), "undecided for both; centipawn scales", [round(t[0]) for t in T])


def rate(s, own, ref):
    t = (rating[s] - 2400) / 100; w = np.vstack([np.ones(len(s)), t]); ab = np.array([np.log(own[s].sum() / ref[s].sum()), -.1])
    for _ in range(40):
        m = np.exp(ab @ w) * ref[s]; step = np.linalg.solve((w * m) @ w.T, w @ (own[s] - m)); ab = ab + step
        if abs(step).max() < 1e-9:
            break
    return 2400 - 100 * ab[0] / ab[1]


rng = np.random.default_rng(1)
for k in ("human", "old"):
    idx = np.flatnonzero(ok & (kind == k)); o = idx[np.argsort(game[idx], kind="stable")]
    parts = np.split(o, np.flatnonzero(np.diff(game[o])) + 1)
    f = lambda s: np.array([[rate(s, t[2]["own"], t[2][h]) for h in ("h33", "h36")] for t in T])
    p = f(idx); b = np.array([f(np.concatenate([parts[j] for j in rng.integers(len(parts), size=len(parts))])) for _ in range(400)])
    print(f"\n{k}: {len(idx)} positions")
    for n, x, s in zip(FILES, p, b.std(0)):
        print(f"  {n.rsplit('/', 1)[-1]:18s} h33 {x[0]:.0f}+-{s[0]:.0f}  h36 {x[1]:.0f}+-{s[1]:.0f}  gain {x[1] - x[0]:.0f}")
    d, e = p[1] - p[0], (b[:, 1] - b[:, 0])
    print(f"  second minus first: h33 {d[0]:+.0f}+-{e[:, 0].std():.0f}  h36 {d[1]:+.0f}+-{e[:, 1].std():.0f}  gain {d[1] - d[0]:+.0f}+-{(e[:, 1] - e[:, 0]).std():.0f}")
    for h in ("own", "h33", "h36"):
        print(f"  loss per move, {h}: " + "  ".join(f"{t[2][h][idx].mean():.4f}" for t in T))
