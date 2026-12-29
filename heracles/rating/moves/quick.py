"""Quick rating of a Heracles version: points lost per move, compared with what a 2400-rated human would lose there.

The human side is measured once (`fit`): a model of the expected loss of a player rated R in each position,
log loss = g(position) + b (R - 2400)/100, fitted to the moves of FIDE-rated players in 2025-26 broadcasts, judged by Stockfish 19.
`baseline.jsonl` keeps, for every undecided position, the FEN, the 2400 player's expected loss, the values of all moves judged so
far, and the losses of 3.3 and 3.6. `rate` then needs only the new version's own moves, plus a value for each move not seen before.

  python quick.py fit DIR                             DIR: positions.jsonl, moves.jsonl, judge.jsonl of the full run
  python quick.py rate NAME DISK [--n 10000] [--workers 12]
  python quick.py check                               precision, from the stored moves of 3.3 and 3.6

The number is on the raw move-quality scale. Machines and humans err differently, so it needs the correction in README.md before
it is quoted as a FIDE rating; differences between versions need none.
"""
import argparse, collections, json, multiprocessing as mp, sys
from pathlib import Path
import chess
import numpy as np
from scipy.optimize import minimize

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
BASE, META = HERE / "baseline.jsonl", HERE / "baseline.json"
NODES, CUT = 200000, .05
load = lambda f: [json.loads(l) for l in open(f)]


def expect(cp, scale):
    return 1 / (1 + np.exp(-np.clip(np.asarray(cp, float), -3000, 3000) / scale))


def features(fen, best):
    b = chess.Board(fen); n = b.legal_moves.count(); e = abs(best - .5)
    piece = sum(len(b.pieces(p, c)) * v for p, v in ((2, 3), (3, 3), (4, 5), (5, 9)) for c in (True, False))
    return [1, e, e * e, np.log(n), np.log(n) ** 2, b.is_check(), piece / 40, (piece / 40) ** 2, sum(1 for _ in b.generate_legal_captures()) / 5,
            b.fullmove_number / 40]


def fit(d):
    pos = {r["id"]: r for r in load(d / "positions.jsonl") if r["kind"] == "human"}
    J = {r["id"]: r["values"] for r in load(d / "judge.jsonl") if r["id"] in pos}
    her = collections.defaultdict(dict)
    for r in load(d / "moves.jsonl"):
        her[r["engine"]][r["id"]] = r["move"]
    ids = [i for i in pos if i in J]
    s = [i for i in ids if pos[i]["rating"] >= 2300 and abs(pos[i]["opp"] - pos[i]["rating"]) < 100]
    x = np.array([max(J[i].values()) for i in s], float).clip(-1500, 1500); y = np.array([pos[i]["score"] for i in s], float)
    nll = lambda t: np.sum(y * np.logaddexp(0, -(x / t[0] + t[1])) + (1 - y) * np.logaddexp(0, x / t[0] + t[1]))
    scale = float(minimize(nll, [150, 0], method="Nelder-Mead").x[0])
    best = {i: float(expect(max(J[i].values()), scale)) for i in ids}
    ids = [i for i in ids if CUT < best[i] < 1 - CUT]
    X = np.array([features(pos[i]["fen"], best[i]) for i in ids], float)
    t = np.array([(pos[i]["rating"] - 2400) / 100 for i in ids]); own = np.array([best[i] - expect(J[i][pos[i]["move"]], scale) for i in ids])
    Z = np.c_[X, t]; w = np.zeros(Z.shape[1]); w[0], ridge = np.log(own.mean()), np.r_[0, np.full(Z.shape[1] - 2, 1e-3), 0]
    for _ in range(100):                                       # Poisson score equations: totals match along every column
        m = np.exp(Z @ w); step = np.linalg.solve((Z.T * m) @ Z + np.diag(ridge), Z.T @ (own - m) - ridge * w); w += step
        if abs(step).max() < 1e-10:
            break
    B = np.exp(X @ w[:-1])
    game = np.unique([pos[i]["game"] for i in ids], return_inverse=True)[1]
    r = (own - np.exp(Z @ w)); A = np.linalg.inv((Z.T * np.exp(Z @ w)) @ Z); S = np.zeros((game.max() + 1, Z.shape[1])); np.add.at(S, game, Z * r[:, None])
    se = np.sqrt(np.diag(A @ (S.T @ S) @ A))
    with open(BASE, "w") as f:
        for k, i in enumerate(ids):
            v = J[i]
            f.write(json.dumps(dict(id=i, fen=pos[i]["fen"], base=round(float(B[k]), 6), values=v,
                                    **{h: round(float(best[i] - expect(v[her[h][i]], scale)), 6) for h in ("h33", "h36")})) + "\n")
    META.write_text(json.dumps(dict(scale=scale, slope=float(w[-1]), slope_se=float(se[-1]), positions=len(ids), nodes=NODES, judge="Stockfish 19"), indent=1))
    print(f"{len(ids)} positions, centipawn scale {scale:.0f}, slope {w[-1]:+.4f}+-{se[-1]:.4f} per 100 points; mean loss human {own.mean():.4f}, 2400 baseline {B.mean():.4f}")


def rating(loss, base, slope):
    return 2400 + 100 * np.log(loss.sum(-1) / base.sum(-1)) / slope


def summary(name, L, B, R, slope, rng=np.random.default_rng(1), n=1000):
    """R: losses of the stored versions on the same positions."""
    k = rng.integers(len(B), size=(n, len(B)))
    print(f"{name}: {rating(L, B, slope):.0f} +- {rating(L[k], B[k], slope).std():.0f} on {len(B)} positions; {1000 * (B - L).mean():+.1f} points per 1000 moves against a 2400 player")
    for h, x in R.items():
        d = lambda a, b: 100 * np.log(a.sum(-1) / b.sum(-1)) / slope
        print(f"   against {h}: {d(L, x):+.0f} +- {d(L[k], x[k]).std():.0f}")


def table(n=None):
    rows = load(BASE)[:n]
    return rows, json.loads(META.read_text()), np.array([r["base"] for r in rows]), {h: np.array([r[h] for r in rows]) for h in ("h33", "h36")}


def check():
    for n in (2500, 5000, 10000, None):
        rows, m, B, R = table(n)
        summary("3.3", R["h33"], B, {}, m["slope"]); summary("3.6", R["h36"], B, {"3.3": R["h33"]}, m["slope"])


def rate(name, disk, n, workers):
    import judge, play
    rows, m, B, R = table(n)
    jobs = [(name, [(r["id"], r["fen"]) for r in rows[k:k + 20]]) for k in range(0, len(rows), 20)]
    with mp.Pool(workers, play.init, ({name: disk},)) as pool:
        mv = {x[0]: x[2] for res in pool.imap_unordered(play.work, jobs) for x in res}
    new = [(r["id"], r["fen"], mv[r["id"]]) for r in rows if mv[r["id"]] not in r["values"]]
    with mp.Pool(workers, judge.init, (m["nodes"],)) as pool:
        got = dict(pool.imap_unordered(judge_one, new, chunksize=4))
    print(f"{len(rows)} moves, {len(new)} not judged before")
    L = []
    for r in rows:
        v = r["values"]; b = expect(max(v.values()), m["scale"])
        L.append(max(0., float(b - expect(v.get(mv[r["id"]], got.get(r["id"])), m["scale"]))))
    out = HERE / "quick"; out.mkdir(exist_ok=True)
    (out / f"{name}.json").write_text(json.dumps(dict(moves=mv, new_values=got)))
    summary(name, np.array(L), B, R, m["slope"])


def judge_one(job):
    import judge
    i, fen, move = job
    return i, judge.value(fen, move)[1]


if __name__ == "__main__":
    a = argparse.ArgumentParser(); s = a.add_subparsers(dest="do", required=True)
    s.add_parser("fit").add_argument("dir", type=Path); s.add_parser("check")
    r = s.add_parser("rate"); r.add_argument("name"); r.add_argument("disk"); r.add_argument("--n", type=int, default=10000); r.add_argument("--workers", type=int, default=12)
    o = a.parse_args()
    fit(o.dir) if o.do == "fit" else check() if o.do == "check" else rate(o.name, o.disk, o.n, o.workers)
