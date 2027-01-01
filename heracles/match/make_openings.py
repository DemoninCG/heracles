#!/usr/bin/env python3
"""Build a balanced 6-ply opening book (FENs) for SPRT self-play."""

import csv
import io
import os
import random
import chess
import chess.pgn

TSV_PATH = os.environ.get("LICHESS_OPENINGS", "/home/corban/chessmaster/eval/data/lichess_openings.tsv")
OUT_PATH = os.path.join(os.path.dirname(__file__), "openings_6ply.fen")

def main():
    seen = set()
    fens = []
    with open(TSV_PATH, "r", encoding="utf-8-sig") as f:
        r = csv.DictReader(f, delimiter="\t")
        for row in r:
            pgn = row.get("pgn", "").strip()
            if not pgn:
                continue
            game = chess.pgn.read_game(io.StringIO(pgn))
            if not game:
                continue
            board = game.board()
            moves = list(game.mainline_moves())
            if len(moves) < 6:
                continue
            for m in moves[:6]:
                board.push(m)
            if board.is_game_over():
                continue
            # Filter out obvious material imbalances (gambits > 1 pawn down)
            mat = 0
            vals = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
            for pt, v in vals.items():
                mat += v * (len(board.pieces(pt, chess.WHITE)) - len(board.pieces(pt, chess.BLACK)))
            if abs(mat) > 1:
                continue
            fen = board.fen()
            key = " ".join(fen.split()[:4])
            if key not in seen:
                seen.add(key)
                fens.append(fen)

    rng = random.Random(42)
    rng.shuffle(fens)
    fens = fens[:300]
    with open(OUT_PATH, "w") as out:
        for fen in fens:
            out.write(fen + "\n")
    print(f"Wrote {len(fens)} balanced 6-ply openings to {OUT_PATH}")

if __name__ == "__main__":
    main()
