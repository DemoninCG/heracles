#!/usr/bin/env python3
"""Collect <=5-man endgame positions from Heracles host self-play, labelled by Syzygy WDL.

Usage:
  ./collect_selfplay_positions.py --games 50 --nodes 800 --out results/selfplay_g50_n800.json
"""

import argparse
import json
import os
import random
import subprocess
import time

import chess
import chess.syzygy

TB_PATH = os.environ.get("SYZYGY_PATH", "/home/corban/syzygy/3-4-5-wdl")
HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.abspath(os.path.join(HERE, "../../engine/heracles_uci"))
if os.name == "nt":
    ENGINE += ".exe"
OPENINGS = os.path.abspath(os.path.join(HERE, "../../match/openings_6ply.fen"))


def norm_wdl(v):
    return 1 if v == 2 else (-1 if v == -2 else 0)


class Engine:
    def __init__(self, path):
        self.p = subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.p.stdin.write("uci\nisready\n")
        self.p.stdin.flush()
        while self.p.stdout.readline().strip() != "readyok":
            pass

    def close(self):
        try:
            self.p.stdin.write("quit\n"); self.p.stdin.flush(); self.p.wait(timeout=5)
        except Exception:
            self.p.kill()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=20)
    ap.add_argument("--nodes", type=int, default=800)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--skip-openings", type=int, default=0,
                    help="Skip this many openings after shuffling, for a held-out batch")
    ap.add_argument("--max-plies", type=int, default=220)
    ap.add_argument("--out", default=os.path.join(HERE, "results/selfplay.json"))
    args = ap.parse_args()

    rng = random.Random(args.seed)
    openings = [l.strip() for l in open(OPENINGS) if l.strip()]
    rng.shuffle(openings)
    if not 0 <= args.skip_openings < len(openings):
        ap.error("--skip-openings must leave at least one opening")
    openings = openings[args.skip_openings:]
    if args.skip_openings and args.games > len(openings):
        ap.error("--games exceeds the number of held-out openings")
    tb = chess.syzygy.open_tablebase(TB_PATH)
    eng = Engine(ENGINE)
    rows = []
    t0 = time.time()
    games_with_rows = 0
    for gi in range(args.games):
        start_fen = openings[gi % len(openings)]
        board = chess.Board(start_fen)
        # Reset root for position moves: keep full stack starting from start_fen by
        # rebuilding from the initial FEN each time, easier to use board.fen() directly.
        got_this_game = 0
        for ply in range(args.max_plies):
            if board.is_game_over(claim_draw=True):
                break
            if len(board.piece_map()) <= 5:
                try:
                    w = tb.probe_wdl(board)
                    rows.append({"fen": board.fen(), "wdl": w, "ply": ply,
                                 "game": gi, "start_fen": start_fen})
                    got_this_game += 1
                except Exception:
                    pass
                if got_this_game >= 40:
                    break
            # Use explicit position command with current FEN (sufficient for bestmove).
            p = eng.p
            p.stdin.write(f"position fen {board.fen()}\ngo nodes {args.nodes}\n")
            p.stdin.flush()
            best = None
            while True:
                line = p.stdout.readline()
                if not line:
                    raise RuntimeError("engine died")
                if line.startswith("bestmove"):
                    best = line.split()[1]
                    break
            try:
                mv = chess.Move.from_uci(best)
                if mv not in board.legal_moves:
                    break
            except Exception:
                break
            board.push(mv)
        if got_this_game:
            games_with_rows += 1
        if (gi + 1) % 10 == 0 or gi + 1 == args.games:
            print(f"[{gi+1}/{args.games}] rows={len(rows)} games_with_endgames={games_with_rows} "
                  f"elapsed={time.time()-t0:.1f}s", flush=True)
    eng.close()
    tb.close()
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    json.dump({"args": vars(args), "rows": rows}, open(args.out, "w"))
    print(f"Saved {args.out}: {len(rows)} positions from {games_with_rows}/{args.games} games")


if __name__ == "__main__":
    main()
