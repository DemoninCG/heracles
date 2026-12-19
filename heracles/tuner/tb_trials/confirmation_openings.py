#!/usr/bin/env python3
"""Generate the disjoint opening cohorts for the host WDL confirmation match."""

import argparse
import csv
import io
from pathlib import Path
import random

import chess
import chess.pgn


def fen_key(board):
    return tuple(board.fen().split()[:4])


def select_openings(lichess, excluded, seed):
    seen = {fen_key(chess.Board(fen)) for fen in excluded.read_text().splitlines() if fen}
    result = []
    with lichess.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source, delimiter="\t"):
            game = chess.pgn.read_game(io.StringIO(row["pgn"]))
            if game.errors or not 8 <= len(list(game.mainline_moves())) <= 24:
                continue
            board = game.end().board()
            key = fen_key(board)
            if key in seen or board.is_game_over():
                continue
            seen.add(key)
            result.append((board.fen(), row["eco"]))
    random.Random(seed).shuffle(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lichess", type=Path, required=True)
    parser.add_argument("--exclude", type=Path,
                        default=Path(__file__).resolve().parents[2] / "match/openings_6ply.fen")
    parser.add_argument("--seed", type=int, default=627243)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    openings = select_openings(args.lichess, args.exclude, args.seed)
    midpoint = len(openings) // 2
    args.out.mkdir(parents=True, exist_ok=True)
    for name, cohort in (("confirm1200", openings[:midpoint]), ("confirm4800", openings[midpoint:])):
        (args.out / f"{name}.fen").write_text("".join(fen + "\n" for fen, _ in cohort))
        print(f"{name}: {len(cohort)} pairs")


if __name__ == "__main__":
    main()
