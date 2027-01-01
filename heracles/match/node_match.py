#!/usr/bin/env python3
"""Fixed-work host match between two UCI players. B defaults to Heracles 3.6 Simple.

Equal nodes isolate decision changes when both players count work the same way.
Each opening is played twice with colours swapped; the interval is calculated over opening pairs.

Usage: node_match.py ENGINE_A [ENGINE_B] --nodes 90000 [--nodes-b N] [--max-pairs N]
"""
import argparse, json, math, multiprocessing as mp, os, subprocess
from contextlib import contextmanager, nullcontext
from pathlib import Path
import chess

SIMPLE = (Path(__file__).resolve().parents[2] / "research/simple/build" /
          ("simple.exe" if os.name == "nt" else "simple"))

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

def play(engines, fen, nodes, max_plies=400, *, other_nodes=None, moves=None):
    """Return the score for engines[0], which plays the side to move, and the termination."""
    board = chess.Board(fen)
    first = board.turn
    for e in engines:
        e.stdin.write("ucinewgame\nisready\n"); e.stdin.flush()
        ready(e)
    if moves is None:
        moves = []
    while True:
        outcome = board.outcome(claim_draw=True)
        if outcome:
            return (0.5 if outcome.winner is None else float(first == outcome.winner),
                    outcome.termination.name)
        if len(moves) == max_plies:
            return 0.5, "ply_cap"
        on_move = board.turn == first
        e = engines[0] if on_move else engines[1]
        budget = nodes if on_move or other_nodes is None else other_nodes
        mv = bestmove(e, fen, moves, budget)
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
    a_path, b_path, fens, nodes_a, nodes_b, fresh_games, record = args
    out = []
    with (nullcontext() if fresh_games else engine_pair(a_path, b_path)) as engines:
        for fen in fens:
            moves = [[], []]
            with (engine_pair(a_path, b_path) if fresh_games else nullcontext(engines)) as pair:
                s1, end1 = play(pair, fen, nodes_a, other_nodes=nodes_b, moves=moves[0])
            with (engine_pair(a_path, b_path) if fresh_games else nullcontext(engines)) as pair:
                s2, end2 = play(pair[::-1], fen, nodes_b, other_nodes=nodes_a, moves=moves[1])
            result = {"fen": fen, "scores": (s1, 1.0 - s2), "terminations": (end1, end2)}
            if record:
                result["moves"] = moves
            out.append(result)
    return out

def elo(score):
    score = min(max(score, 1e-6), 1 - 1e-6)
    return -400 * math.log10(1 / score - 1)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a", help="Candidate UCI executable")
    ap.add_argument("b", nargs="?", help="Opponent (default: Heracles 3.6 Simple, built with make simple)")
    ap.add_argument("--nodes", type=int, default=90000, help="Work per move for both engines (default: 90000)")
    ap.add_argument("--nodes-b", type=int, help="Override B's work per move in both colors")
    ap.add_argument("--openings", default=os.path.join(os.path.dirname(__file__), "openings_6ply.fen"))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--max-pairs", type=int, default=0)
    ap.add_argument("--fresh-games", action="store_true",
                    help="Restart engines each game, including their evaluation caches")
    ap.add_argument("--results", help="Save each opening pair, moves and termination reasons as JSON")
    a = ap.parse_args()
    if not a.b:
        if not SIMPLE.is_file():
            ap.error("build the default opponent with 'make simple' or supply engine B")
        a.b = str(SIMPLE)
    if a.nodes_b is None:
        a.nodes_b = a.nodes
    if not (0 < a.nodes <= 0xffffffc0 and 0 < a.nodes_b <= 0xffffffc0):
        ap.error("node budgets must be positive and fit a 32-bit count rounded up to 64")
    if a.workers < 1 or a.max_pairs < 0:
        ap.error("workers must be positive and max-pairs nonnegative")
    fens = [l.strip() for l in open(a.openings) if l.strip()]
    if a.max_pairs:
        fens = fens[:a.max_pairs]
    chunks = [(a.a, a.b, fens[i::a.workers], a.nodes, a.nodes_b, a.fresh_games, bool(a.results))
              for i in range(a.workers) if i < len(fens)]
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
    budget = str(a.nodes) if a.nodes == a.nodes_b else f"{a.nodes} vs {a.nodes_b}"
    print(f"{a.a} vs {a.b} @ {budget} nodes: "
          f"{len(games)} games +{w} ={d} -{l}  score {mean*100:.1f}%  Elo {e:+.1f} [{lo:+.1f}, {hi:+.1f}] (95%, pentanomial {penta})")
    for reason in ("ply_cap", "illegal_move"):
        count = sum(p["terminations"].count(reason) for p in pairs)
        if count:
            print(f"  {reason}: {count}")

if __name__ == "__main__":
    main()
