"""Draw 512 match starts by live/openings.py's rules from weeks it did not use.

    python -B research/referee/starts.py

No start, and no 3-move opening family, comes from the live study's screen,
second or confirm sets. `second` and `confirm` stay unspent.
"""

from collections import defaultdict
import gzip
import json
import random
import sys

import chess
import chess.pgn

from make import HERE, ROOT

sys.path.append(str(ROOT / "research/live"))
from positions import canonical  # noqa: E402

WEEKS = range(1570, 1578)       # live used 1578-1585


def main():
    used, roots = set(), set()
    for name in ("smoke", "screen", "second", "confirm"):
        with gzip.open(ROOT / f"research/live/matches/{name}.jsonl.gz", "rt") as f:
            for r in map(json.loads, f):
                b = chess.Board()
                for m in r["moves"][:6]:
                    b.push_uci(m)
                used.add(canonical(b))
                roots.add(canonical(chess.Board(r["fen"])))
    groups, eight = defaultdict(list), set()
    for week in WEEKS:
        with open(ROOT / f"research/envelope/build/pgn/twic{week}.pgn", encoding="latin1") as f:
            while g := chess.pgn.read_game(f):
                moves = list(g.mainline_moves())
                if g.errors or g.board().fen() != chess.STARTING_FEN or len(moves) < 26:
                    continue
                b = chess.Board()
                for m in moves[:6]:
                    b.push(m)
                cluster = canonical(b)
                if cluster in used or len(groups[cluster]) >= 4:
                    continue
                for m in moves[6:8]:
                    b.push(m)
                family = canonical(b)
                if family in eight:
                    continue
                for m in moves[8:16]:
                    b.push(m)
                root = canonical(b)
                if root in roots or b.legal_moves.count() < 2 or b.is_game_over(claim_draw=True):
                    continue
                if abs(sum(v*(len(b.pieces(t, 1))-len(b.pieces(t, 0))) for t, v in enumerate([1, 3, 3, 5, 9], 1))) > 1:
                    continue
                groups[cluster].append(b.fen())
                roots.add(root)
                eight.add(family)
        print(week, sum(map(len, groups.values())), "starts", len(groups), "families", flush=True)
    rng = random.Random(20261229)
    pool = [(i, fens) for i, fens in enumerate(groups.values()) if fens]
    rng.shuffle(pool)
    rows = [dict(cluster=i, fen=fen) for i, fens in pool for fen in fens][:512]
    assert len(rows) == 512
    rng.shuffle(rows)
    with gzip.open(HERE / "starts.jsonl.gz", "xt") as f:
        for i, r in enumerate(rows):
            f.write(json.dumps(dict(id=i, **r))+"\n")
    print(len(rows), "starts in", len({r["cluster"] for r in rows}), "families")


if __name__ == "__main__":
    main()
