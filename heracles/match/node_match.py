#!/usr/bin/env python3
"""Fixed-node host match between two heracles_uci builds (review/stockfish-labels branch).

For nets with identical architecture, equal nodes == equal time on the 68000, so this is a cheap,
contention-free proxy for an equal-time Max Plus SPRT. Each opening is played twice with colours
swapped; results are reported per game and as pentanomial pair statistics.

Usage: node_match.py ENGINE_A ENGINE_B --nodes 90000 [--openings FILE] [--workers 4] [--max-pairs N]
"""
import argparse, math, multiprocessing as mp, os, subprocess, sys
import chess

def start(path):
    p = subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True, bufsize=1)
    p.stdin.write("uci\nisready\n"); p.stdin.flush()
    while p.stdout.readline().strip() != "readyok":
        pass
    return p

def bestmove(p, fen, moves, nodes):
    cmd = f"position fen {fen}" + (" moves " + " ".join(moves) if moves else "")
    p.stdin.write(f"{cmd}\ngo nodes {nodes}\n"); p.stdin.flush()
    while True:
        ln = p.stdout.readline()
        if not ln:
            return None
        if ln.startswith("bestmove"):
            return ln.split()[1]

def play(engines, fen, nodes, max_plies=400):
    """engines[0] plays the side to move in fen. Returns score for engines[0] (1, 0.5, 0)."""
    board = chess.Board(fen)
    first = board.turn
    for e in engines:
        e.stdin.write("ucinewgame\nisready\n"); e.stdin.flush()
        while e.stdout.readline().strip() != "readyok":
            pass
    moves = []
    while not board.is_game_over(claim_draw=True) and len(moves) < max_plies:
        e = engines[0] if board.turn == first else engines[1]
        mv = bestmove(e, fen, moves, nodes)
        try:
            m = chess.Move.from_uci(mv)
            if m not in board.legal_moves:
                raise ValueError
        except Exception:
            return 0.0 if board.turn == first else 1.0  # illegal move loses
        board.push(m); moves.append(mv)
    res = board.result(claim_draw=True)
    if res == "1-0":
        return 1.0 if first == chess.WHITE else 0.0
    if res == "0-1":
        return 1.0 if first == chess.BLACK else 0.0
    return 0.5

def worker(args):
    a_path, b_path, fens, nodes = args
    A, B = start(a_path), start(b_path)
    out = []
    for fen in fens:
        s1 = play([A, B], fen, nodes)          # A moves first
        s2 = 1.0 - play([B, A], fen, nodes)    # B moves first
        out.append((s1, s2))
    for e in (A, B):
        e.stdin.write("quit\n"); e.stdin.flush(); e.wait()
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
    a = ap.parse_args()
    fens = [l.strip() for l in open(a.openings) if l.strip()]
    if a.max_pairs:
        fens = fens[:a.max_pairs]
    chunks = [(a.a, a.b, fens[i::a.workers], a.nodes) for i in range(a.workers)]
    with mp.Pool(a.workers) as pool:
        pairs = [p for chunk in pool.map(worker, chunks) for p in chunk]
    games = [s for p in pairs for s in p]
    w = sum(1 for s in games if s == 1.0); l = sum(1 for s in games if s == 0.0); d = len(games) - w - l
    # Pentanomial: per-pair sums in {0, .5, 1, 1.5, 2}
    ps = [x + y for x, y in pairs]
    n = len(ps); mean = sum(ps) / (2 * n)
    var = sum((s / 2 - mean) ** 2 for s in ps) / n
    se = math.sqrt(var / n)
    e = elo(mean); lo = elo(max(mean - 1.96 * se, 1e-6)); hi = elo(min(mean + 1.96 * se, 1 - 1e-6))
    penta = [sum(1 for s in ps if s == k / 2) for k in range(5)]
    print(f"{os.path.basename(os.path.dirname(a.a))} vs {os.path.basename(os.path.dirname(a.b))} @ {a.nodes} nodes: "
          f"{len(games)} games +{w} ={d} -{l}  score {mean*100:.1f}%  Elo {e:+.1f} [{lo:+.1f}, {hi:+.1f}] (95%, pentanomial {penta})")

if __name__ == "__main__":
    main()
