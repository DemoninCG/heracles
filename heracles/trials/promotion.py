#!/usr/bin/env python3
"""Bounded chess promotion-event falsifier on the original 11 stress cases."""
import json

import chess
from build import HOME, OUT

VALUES = (0, 1, 3, 3, 5, 9, 0)


def mat(b, attacker):
    return sum(VALUES[p.piece_type] * (1 if p.color == attacker else -1)
               for p in b.piece_map().values())


class Unknown(Exception):
    pass


class Trial:
    def __init__(self, b):
        self.states = 0
        self.attacker = not b.turn
        self.floor = mat(b, self.attacker) + 5
        self.pawns = b.pieces(chess.PAWN, self.attacker) & chess.SquareSet(
            chess.BB_RANK_6 | chess.BB_RANK_7 if self.attacker else chess.BB_RANK_2 | chess.BB_RANK_3)

    def test(self, b, move):
        b.push_uci(move)
        try:
            return any(self.visit(b, pawn, 3, True, False) for pawn in self.pawns
                       if b.piece_at(pawn) == chess.Piece(chess.PAWN, self.attacker))
        except Unknown:
            return None
        finally:
            b.pop()

    def visit(self, b, pawn, left, can_remove, promoted):
        if self.states >= 1000:
            raise Unknown
        self.states += 1
        outcome = b.outcome(claim_draw=True)
        if outcome:
            return outcome.winner == self.attacker
        attack = b.turn == self.attacker
        if attack and (promoted or not left):
            return promoted and mat(b, self.attacker) >= self.floor
        moves = list(b.legal_moves)
        if attack:
            moves.sort(key=lambda m: (m.from_square == pawn, m.promotion or 0, b.gives_check(m)), reverse=True)
        else:
            moves.sort(key=lambda m: (m.to_square == pawn, b.is_capture(m)), reverse=True)
        for m in moves:
            named = attack and m.from_square == pawn and b.piece_type_at(pawn) == chess.PAWN
            # One discretionary capture of a blocker or a defender of a
            # promotion-path square. A checking move does not spend it.
            remove = attack and not named and not b.gives_check(m)
            if remove:
                if pawn is None or not can_remove or not b.is_capture(m):
                    continue
                step = 8 if self.attacker else -8
                path = range(pawn + step, 64 if step > 0 else -1, step)
                if m.to_square not in path and not any(s in b.attacks(m.to_square) for s in path):
                    continue
            b.push(m)
            try:
                following = m.to_square if named else pawn
                if not attack and pawn is not None and b.piece_at(pawn) != chess.Piece(chess.PAWN, self.attacker):
                    following = None
                win = self.visit(b, following, left - int(attack),
                                 can_remove and not remove, promoted or (named and bool(m.promotion)))
            finally:
                b.pop()
            if win == attack:
                return attack
        return not attack


def main():
    trials = []
    for i, line in enumerate((HOME/"match/style_v32_analysis/results.jsonl").read_text().splitlines()):
        row = json.loads(line)
        b = chess.Board(row["fen"])
        if abs(row["her_score"]) >= 350 or len(b.piece_map()) <= 5 or (row["sf"].get("wdl_loss_pp") or 0) < 10:
            continue
        trial = Trial(b)
        if not trial.pawns:
            continue
        played = trial.test(b, row["her_move"])
        alternative = trial.test(b, row["sf"]["best_move"])
        trials.append((i, played, alternative, trial.states))
    assert len(trials) == 11
    print(trials, "separations", sum(a is True and b is False for _,a,b,_ in trials))
    (OUT / "promotion.json").write_text(json.dumps(trials))


if __name__ == "__main__":
    main()
