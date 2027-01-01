"""Check color reversal, work budgets and one real release vs Simple pair."""
from contextlib import nullcontext
from pathlib import Path
import sys
from unittest.mock import Mock, patch

import chess

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "heracles/match"))
import node_match


def check_budgets(fresh):
    # Fool's mate, starting both before and after White's first move.
    line = ["f2f3", "e7e5", "g2g4", "d8h4"]
    board = chess.Board()
    board.push_uci(line[0])
    openings = [chess.STARTING_FEN, board.fen()]
    players = (Mock(), Mock())
    budgets = dict(zip(players, (192, 640)))

    def scripted(player, fen, moves, nodes):
        if nodes != budgets[player]:
            raise AssertionError("Player's budget changed with color")
        return line[openings.index(fen) + len(moves)]

    with patch.object(node_match, "engine_pair", return_value=nullcontext(players)), \
            patch.object(node_match, "ready"), patch.object(node_match, "bestmove", scripted):
        pairs = node_match.worker(("A", "B", openings, 192, 640, fresh, True))
    for i, pair in enumerate(pairs):
        if (pair["scores"] != (i, 1-i) or pair["moves"] != [line[i:], line[i:]] or
                pair["terminations"] != ("CHECKMATE", "CHECKMATE")):
            raise AssertionError(pair)


def check_control():
    release = ROOT / "heracles/engine" / ("heracles_uci" + node_match.SIMPLE.suffix)
    fen = (ROOT / "heracles/match/openings_6ply.fen").read_text().splitlines()[0]
    pair, = node_match.worker((release, node_match.SIMPLE, [fen], 2048, 2048, True, True))
    if (pair["moves"][0] != pair["moves"][1] or sum(pair["scores"]) != 1 or
            "illegal_move" in pair["terminations"]):
        raise AssertionError(pair)


if __name__ == "__main__":
    check_budgets(False)
    check_budgets(True)
    check_control()
    print("Paired match: budgets, colors, scores and release move agreement passed")
