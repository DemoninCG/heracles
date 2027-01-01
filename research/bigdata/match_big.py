"""Color-reversed paired match runner for play_big.exe vs Heracles 3.6 Simple (H) on `screen`
(or any book), supporting BOTH equal-count and budget.py-priced 68000 node budgets, with
cluster-aware 95% Elo CIs identical to research/rootwise/match.py.

Usage:
    python research/bigdata/match_big.py NAME model.bignet ALL --cap 16384 --n 256 -j 4
    python research/bigdata/match_big.py NAME model.bignet MAIN:1:0.5 --cap 16384 --other 22000 --n 256 -j 4
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import math
from pathlib import Path
import subprocess
import time

import chess
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"
EXE = BIG / "build/play_big.exe"
OUT_DIR = BIG / "matches"
BELOW_NORMAL = 0x4000


def load_starts(name: str):
    if name in ("screen", "second", "confirm"):
        with gzip.open(ROOT / f"research/live/matches/{name}.jsonl.gz", "rt") as f:
            rows = [json.loads(s) for s in f]
        return [(r["fen"], str(r["cluster"])) for r in rows]
    lines = [s.strip() for s in Path(name).read_text().splitlines() if s.strip()]
    return [(s, str(i)) for i, s in enumerate(lines)]


def spawn(exe_path: Path, model: str, cap: int, policy: str, base_plut: str = None):
    cmd = [str(exe_path), model, str(cap), policy]
    if base_plut is not None:
        cmd.append(base_plut)
    p = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        text=True, bufsize=1, creationflags=BELOW_NORMAL,
    )
    assert p.stdout.readline().strip() == "ready"
    return p


def ask(p, line: str):
    p.stdin.write(line + "\n")
    p.stdin.flush()
    out = p.stdout.readline()
    if not out:
        raise RuntimeError(f"Engine died on: {line}")
    return out.strip()


def play_game(fen: str, players, chall_white: bool):
    board = chess.Board(fen)
    line = []
    turns = []
    first = board.turn
    for p in players:
        assert ask(p, "new") == "ready"
    while True:
        end = board.outcome(claim_draw=True)
        if end:
            mine = end.winner is not None and (end.winner == first) == chall_white
            return [1 if end.winner is None else 2 * int(mine), end.termination.name, turns]
        if len(line) >= 400:
            return [1, "cap", turns]
        who = 0 if (board.turn == first) == chall_white else 1
        ans = json.loads(ask(players[who], fen + ("\t" + " ".join(line) if line else "")))
        board.push_uci(ans[0])
        line.append(ans[0])
        turns.append(ans)


def cluster_ci(scores, clusters):
    x = np.asarray(scores, float)
    _, c = np.unique(clusters, return_inverse=True)
    t = np.bincount(c, x - x.mean())
    k = len(t)
    se = math.sqrt(float(t @ t) * k / (k - 1)) / len(x) if k > 1 else float("nan")
    return float(x.mean()), float(x.mean() - 1.96 * se), float(x.mean() + 1.96 * se)


def elo(p: float) -> float:
    p = max(min(p, 1.0 - 1e-6), 1e-6)
    return 400.0 * math.log10(p / (1.0 - p))


def run_worker(chunk, exe_a, model_a, cap_a, pol_a, model_b, cap_b, pol_b, base_a=None):
    pa = spawn(exe_a, model_a, cap_a, pol_a, base_a)
    pb = spawn(EXE, model_b, cap_b, pol_b)
    out = []
    try:
        for idx, fen in chunk:
            g0 = play_game(fen, (pa, pb), True)
            g1 = play_game(fen, (pa, pb), False)
            out.append({"id": idx, "games": [g0, g1]})
    finally:
        for p in (pa, pb):
            try:
                p.stdin.write("quit\n")
                p.stdin.flush()
            except Exception:
                pass
            p.terminate()
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("name")
    p.add_argument("model")
    p.add_argument("policy", help="ALL or MAIN:1:0.5 or H")
    p.add_argument("--cap", type=int, default=16384, help="Challenger node cap")
    p.add_argument("--other", type=int, default=None, help="Baseline H3.6 node cap (default = cap)")
    p.add_argument("--book", default="screen")
    p.add_argument("--first", type=int, default=0)
    p.add_argument("--n", type=int, default=256)
    p.add_argument("-j", type=int, default=4)
    p.add_argument("--exe", type=Path, default=EXE)
    p.add_argument("--base", default=None, help="Optional base .plut model for play_stack_*.exe")
    a = p.parse_args()

    other_cap = a.other if a.other is not None else a.cap
    book = load_starts(a.book)
    items = [(i, book[i][0]) for i in range(a.first, min(a.first + a.n, len(book)))]
    chunks = [items[k::a.j] for k in range(a.j)]
    chunks = [c for c in chunks if c]

    t0 = time.perf_counter()
    with ThreadPoolExecutor(len(chunks)) as pool:
        parts = list(pool.map(
            lambda ch: run_worker(ch, a.exe, a.model, a.cap, a.policy, "none", other_cap, "H", a.base),
            chunks,
        ))
    rows = sorted([r for part in parts for r in part], key=lambda r: r["id"])
    dt = time.perf_counter() - t0

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / f"{a.name}.jsonl.gz"
    hdr = {
        "name": a.name, "model": a.model, "policy": a.policy,
        "cap": a.cap, "other": other_cap, "book": a.book, "seconds": round(dt, 1),
    }
    with gzip.open(out_path, "wt") as f:
        f.write(json.dumps(hdr) + "\n")
        for r in rows:
            f.write(json.dumps(r) + "\n")

    pairs = [sum(g[0] for g in r["games"]) / 4.0 for r in rows]
    games = [g for r in rows for g in r["games"]]
    w = Counter(g[0] for g in games)
    m, lo, hi = cluster_ci(pairs, [book[r["id"]][1] for r in rows])
    mine = [t for r in rows for k, g in enumerate(r["games"]) for t in g[2][k::2]]
    other = [t for r in rows for k, g in enumerate(r["games"]) for t in g[2][1 - k::2]]
    d_a = float(np.mean([t[2] for t in mine]))
    d_b = float(np.mean([t[2] for t in other]))
    c_a = float(np.mean([t[4] for t in mine]))
    print(f"{a.name:24s} {a.policy}@{a.cap} v H@{other_cap} | +{w[2]} ={w[1]} -{w[0]} | "
          f"{100*m:5.2f}% [{100*lo:5.2f}, {100*hi:5.2f}] | "
          f"{elo(m):+6.1f} [{elo(lo):+6.1f}, {elo(hi):+6.1f}] | "
          f"depth {d_a:.2f}/{d_b:.2f} | calls {c_a:.0f} | {dt:.0f}s")


if __name__ == "__main__":
    main()
