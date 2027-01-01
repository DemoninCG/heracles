"""Check the examples in this directory using the shipped bitbase and match log."""

import gzip
import hashlib
from itertools import combinations, product
import json
from pathlib import Path
import re

import chess


ENGINE = Path(__file__).resolve().parents[2] / "heracles"
EVIDENCE = ENGINE / "review/measurement/v35/speed/final33/evidence"


def read_bitbase():
    text = (ENGINE / "engine/kpk_data.h").read_text(encoding="utf-8")

    def table(name, size):
        body = text.split("KPK_" + name + "[", 1)[1].split("=", 1)[1].split(";", 1)[0]
        values = bytes(int(v, 0) for v in re.findall(r"0x[\da-fA-F]+|\d+", body))
        assert len(values) == size
        return values

    files = table("FILES", 256)
    pages = table("PAWN", 80 * 6)
    kings = table("KINGS", 237 * 4)
    masks = table("MASK", 243 * 4)

    # As in probe_kpk, after normalizing to a white pawn on files a-d.
    def lookup(black_to_move, wk, bk, pawn):
        group = files[64 * (pawn % 8) + 8 * (wk % 8) + bk % 8]
        page = pages[6 * group + pawn // 8 - 1]
        row = kings[4 * page + 2 * black_to_move + wk // 32]
        return bool(masks[4 * row + (wk // 8) % 4] & (1 << (bk // 8)))

    # Check the indexing against the *uncompressed* bitbase digest in the header.
    pawns = [sq for sq in range(8, 56) if sq % 8 < 4]
    raw = bytearray(24576)
    for i, args in enumerate(product((0, 1), range(64), range(64), pawns)):
        if lookup(*args):
            raw[i // 8] |= 1 << (i % 8)
    assert hashlib.sha256(raw).hexdigest() == (
        "275c86ebe53e04b2654b3f2d7bbadb7daa7ead63b7861cc70bbac10666422db6"
    )
    return lookup


def children(board):
    for move in board.legal_moves:
        child = board.copy(stack=False)
        child.push(move)
        yield board.san(move), child


def endings():
    lookup = read_bitbase()

    def wins(board):
        assert board.is_valid() and board.occupied == board.kings | board.pawns
        if not board.pawns:
            return False
        pawn, = board.pieces(chess.PAWN, chess.WHITE)
        assert pawn % 8 < 4
        return lookup(board.turn == chess.BLACK, board.king(chess.WHITE),
                      board.king(chess.BLACK), pawn)

    def winning_moves(board):
        assert board.turn == chess.WHITE
        return {move for move, child in children(board) if wins(child)}

    def followups(board, first):
        child = dict(children(board))[first]
        replies = {reply: winning_moves(after) for reply, after in children(child)}
        assert replies and all(replies.values())
        return replies

    boards = {
        "c3": chess.Board("8/8/K7/8/8/P1k5/8/8 w - - 0 1"),
        "d5": chess.Board("8/8/K7/3k4/8/P7/8/8 w - - 0 1"),
        "e8": chess.Board("4k3/8/K7/8/8/P7/8/8 w - - 0 1"),
    }
    choices = {}
    for square, board in boards.items():
        assert wins(board) and board.king(chess.BLACK) == chess.parse_square(square)
        assert set(dict(children(board))) == {"Ka5", "Ka7", "Kb5", "Kb6", "Kb7", "a4"}
        choices[square] = winning_moves(board)
        print(board.fen(), "wins:", *sorted(choices[square]))
    assert not set.intersection(*choices.values())
    for left, right in combinations(boards, 2):
        first, = choices[left] & choices[right]
        both = []
        for square in (left, right):
            replies = followups(boards[square], first)
            common = set.intersection(*replies.values())
            print(square, first, "replies:", len(replies), "unconditional second:", *sorted(common))
            both.append(common)
        assert len(both[0]) == len(both[1]) == 1 and both[0].isdisjoint(both[1])

    paths = 0
    witnesses = {("c3", "Kb3"), ("d5", "Kd6")}
    for square, board in boards.items():
        first = "Kb7" if square[1] == "8" else "Kb5"
        assert first in choices[square]
        for reply, after in children(dict(children(board))[first]):
            second = "Kb6" if chess.square_rank(after.king(chess.BLACK)) == 5 else "a4"
            answers = winning_moves(after)
            assert second in answers
            if (square, reply) in witnesses:
                assert {"a4", "Kb6"} <= set(dict(children(after))) and answers == {second}
                witnesses.remove((square, reply))
            paths += 1
    assert not witnesses and paths == 16
    print("Two rank tests preserve the win on", paths, "reply paths")

    for fen, first, mistake in (
        ("8/6k1/8/7K/2P5/8/8/8 w - - 0 1", "Kg5", ("c5", "Kf6")),
        ("8/7k/8/7K/2P5/8/8/8 w - - 0 1", "c5", ("Kg5", "Kg7")),
    ):
        board = chess.Board(fen)
        assert set(dict(children(board))) == {"Kg4", "Kg5", "Kh4", "c5"}
        assert wins(board) and winning_moves(board) == {first}
        replies = followups(board, first)
        if first == "Kg5":
            assert replies["Kf8"] == {"Kf6"} and replies["Kf7"] == {"Kf5"}
        else:
            assert all("c6" in answers for answers in replies.values())
        for san in mistake:
            board.push_san(san)
        assert not wins(board)
        print(fen, "only win:", first, "replies:", len(replies))


def clocks():
    summary = json.loads((EVIDENCE / "clock.json").read_text(encoding="utf-8"))
    digest = hashlib.sha256()
    pairs = same = minute = three = prefix = large = close = 0
    turns = counts = ticks = debit = hard = hard_debit = 0
    first_counts = first_ticks = 0
    with gzip.open(EVIDENCE / "clock.jsonl.gz", "rb") as stream:
        header = next(stream)
        digest.update(header)
        assert json.loads(header)["period"] == 432000
        for line in stream:
            digest.update(line)
            row = json.loads(line)
            white, black = row["games"]  # color of 3.6 in each leg
            assert white["a_white"] and not black["a_white"]
            # match33.py: player, balance, moves done, move, depth, counts,
            # search ticks, debited ticks, score, hard stop.
            a, b = white["turns"], black["turns"]
            assert a[0][:3] == [0, 432000, 8] and b[0][:3] == [1, 432000, 8]
            pairs += 1
            first_counts += a[0][5]
            first_ticks += a[0][6]
            gap = abs(a[0][7] - b[0][7])
            if a[0][3] == b[0][3]:
                same += 1
                minute += gap >= 3600
                three += gap >= 10800
            if len(a) >= 3 and len(b) >= 3 and all(a[j][3] == b[j][3] for j in range(3)):
                prefix += 1
                total_a = a[0][7] + a[2][7]
                total_b = b[0][7] + b[2][7]
                if gap >= 10800:
                    large += 1
                    close += abs(total_a - total_b) <= 1800
                if row["line"] == 4:
                    board = chess.Board(row["fen"])
                    moves = [chess.Move.from_uci(t[3]) for t in a[:3]]
                    print("line 4:", row["fen"], board.variation_san(moves))
                    for leg, total in ((a, total_a), (b, total_b)):
                        print("depth, counts:", leg[0][4:6], "hard stops:", leg[0][9], leg[2][9])
                        print("White debits:", leg[0][7], "+", leg[2][7], "=", total)
            for game in row["games"]:
                for who, _, _, _, _, n, t, cost, _, stopped in game["turns"]:
                    if who == 0:
                        turns += 1
                        counts += n
                        ticks += t
                        debit += cost
                        hard += stopped
                        hard_debit += stopped * cost
    assert digest.hexdigest() == summary["ledger"]
    audit = summary["audit"][0]
    assert pairs == summary["pairs"]
    assert (turns, counts, ticks, debit, hard) == tuple(
        audit[key] for key in ("turns", "nodes", "ticks", "debit", "hard")
    )
    print("pairs, same first move, gap >= 60 s, gap >= 180 s:", pairs, same, minute, three)
    print("same first 3 plies, gap >= 180 s, then within 30 s:", prefix, large, close)
    print(f"3.6 counts/search second, White move 9: {60*first_counts/first_ticks:.2f}, "
          f"all turns: {60*counts/ticks:.2f}")
    print(f"3.6 hard stops: {hard}/{turns} turns, {hard_debit}/{debit} debited ticks")


if __name__ == "__main__":
    endings()
    clocks()
