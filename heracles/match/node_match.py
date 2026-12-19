#!/usr/bin/env python3
"""Fixed-node host match between two Heracles UCI builds.

Equal nodes isolate changes in search decisions from speed differences between builds.
Each opening is played twice with colours swapped; the interval is calculated over opening pairs.

Usage: node_match.py ENGINE_A ENGINE_B --nodes 90000 [--openings FILE] [--workers 4] [--max-pairs N]
"""
import argparse, json, math, multiprocessing as mp, os, subprocess
from contextlib import contextmanager, nullcontext
import chess

def start(path):
    p = subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True, bufsize=1)
    p.stdin.write("uci\nisready\n"); p.stdin.flush()
    ready(p)
    return p

def ready(p):
    for line in p.stdout:
        if line.strip() == "readyok":
            return
    raise RuntimeError(f"{p.args[0]} exited before readyok")

def bestmove(p, fen, moves, nodes):
    cmd = f"position fen {fen}" + (" moves " + " ".join(moves) if moves else "")
    p.stdin.write(f"{cmd}\ngo nodes {nodes}\n"); p.stdin.flush()
    while True:
        ln = p.stdout.readline()
        if not ln:
            raise RuntimeError(f"{p.args[0]} exited without a bestmove for {fen}")
        if ln.startswith("bestmove"):
            return ln.split()[1]

def play(engines, fen, nodes, max_plies=400):
    """Return the score for engines[0], which plays the side to move, and the termination."""
    board = chess.Board(fen)
    first = board.turn
    for e in engines:
        e.stdin.write("ucinewgame\nisready\n"); e.stdin.flush()
        ready(e)
    moves = []
    while True:
        outcome = board.outcome(claim_draw=True)
        if outcome:
            return (0.5 if outcome.winner is None else float(first == outcome.winner),
                    outcome.termination.name)
        if len(moves) == max_plies:
            return 0.5, "ply_cap"
        e = engines[0] if board.turn == first else engines[1]
        mv = bestmove(e, fen, moves, nodes)
        try:
            m = chess.Move.from_uci(mv)
            if m not in board.legal_moves:
                raise ValueError
        except Exception:
            return float(board.turn != first), "illegal_move"
        board.push(m); moves.append(mv)

@contextmanager
def engine_pair(a_path, b_path):
    A, B = start(a_path), start(b_path)
    try:
        yield A, B
    finally:
        for e in (A, B):
            if e.poll() is None:
                e.stdin.write("quit\n"); e.stdin.flush(); e.wait()

def worker(args):
    a_path, b_path, fens, nodes, fresh_games = args
    out = []
    with (nullcontext() if fresh_games else engine_pair(a_path, b_path)) as engines:
        for fen in fens:
            if fresh_games:
                with engine_pair(a_path, b_path) as pair:
                    s1, end1 = play(pair, fen, nodes)
                with engine_pair(a_path, b_path) as pair:
                    s2, end2 = play(pair[::-1], fen, nodes)
            else:
                s1, end1 = play(engines, fen, nodes)
                s2, end2 = play(engines[::-1], fen, nodes)
            out.append({"fen": fen, "scores": (s1, 1.0 - s2), "terminations": (end1, end2)})
    return out

def elo(score):
    score = min(max(score, 1e-6), 1 - 1e-6)
    return -400 * math.log10(1 / score - 1)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a"); ap.add_argument("b")
    ap.add_argument("--nodes", type=int, default=90000)
    ap.add_argument("--openings", default=os.path.join(os.path.dirname(__file__), "openings_6ply.fen"))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--max-pairs", type=int, default=0)
    ap.add_argument("--fresh-games", action="store_true",
                    help="Restart engines each game, including their evaluation caches")
    ap.add_argument("--results", help="Save each opening pair, with termination reasons, as JSON")
    a = ap.parse_args()
    fens = [l.strip() for l in open(a.openings) if l.strip()]
    if a.max_pairs:
        fens = fens[:a.max_pairs]
    chunks = [(a.a, a.b, fens[i::a.workers], a.nodes, a.fresh_games) for i in range(a.workers)]
    with mp.Pool(a.workers) as pool:
        pairs = [p for chunk in pool.map(worker, chunks) for p in chunk]
    if not pairs:
        ap.error("opening list contains no starts")
    games = [s for p in pairs for s in p["scores"]]
    w = sum(1 for s in games if s == 1.0); l = sum(1 for s in games if s == 0.0); d = len(games) - w - l
    # Pentanomial: per-pair sums in {0, .5, 1, 1.5, 2}
    ps = [sum(p["scores"]) for p in pairs]
    n = len(ps); mean = sum(ps) / (2 * n)
    var = sum((s / 2 - mean) ** 2 for s in ps) / max(1, n - 1)
    se = math.sqrt(var / n)
    e = elo(mean); lo = elo(max(mean - 1.96 * se, 1e-6)); hi = elo(min(mean + 1.96 * se, 1 - 1e-6))
    penta = [sum(1 for s in ps if s == k / 2) for k in range(5)]
    if a.results:
        with open(a.results, "w") as output:
            json.dump({"args": vars(a), "elo": e, "ci95": (lo, hi),
                       "wdl": (w, d, l), "pentanomial": penta, "pairs": pairs}, output)
    print(f"{os.path.basename(os.path.dirname(a.a))} vs {os.path.basename(os.path.dirname(a.b))} @ {a.nodes} nodes: "
          f"{len(games)} games +{w} ={d} -{l}  score {mean*100:.1f}%  Elo {e:+.1f} [{lo:+.1f}, {hi:+.1f}] (95%, pentanomial {penta})")
    for reason in ("ply_cap", "illegal_move"):
        count = sum(p["terminations"].count(reason) for p in pairs)
        if count:
            print(f"  {reason}: {count}")

if __name__ == "__main__":
    main()
