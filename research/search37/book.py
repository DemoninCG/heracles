"""Draw match openings that no Heracles study has played, split by six-ply family.

    python -B research/search37/book.py

Rules of live/openings.py: 16 plies from master games, no engine in the
sampler, at most four starts per six-ply family, no two from one eight-ply
position, material within a pawn. Families of every earlier book are left out
whole. `final` is set aside first; its families appear nowhere else.
"""

from concurrent.futures import ProcessPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import random
import sys

import chess
import chess.pgn

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WEEKS = range(1538, 1578)       # live used 1578-1585
FINAL = 2048


def canonical(board):
    """live/positions.py: side to move as White, its king on files a-d."""
    w = board if board.turn else board.mirror()
    if chess.square_file(w.king(chess.WHITE)) >= 4:
        w = w.transform(chess.flip_horizontal)
    return w.board_fen()


def week(no):
    out = []
    with open(ROOT / f"research/envelope/build/pgn/twic{no}.pgn", encoding="latin1") as f:
        index = 0
        while g := chess.pgn.read_game(f):
            index += 1
            moves = list(g.mainline_moves())
            if g.errors or g.board().fen() != chess.STARTING_FEN or len(moves) < 26:
                continue
            b, marks = chess.Board(), []
            for i, m in enumerate(moves[:16], 1):
                b.push(m)
                if i in (6, 8):
                    marks.append(canonical(b))
            if b.legal_moves.count() < 2 or b.is_game_over(claim_draw=True):
                continue
            if abs(sum(v*(len(b.pieces(t, 1))-len(b.pieces(t, 0))) for t, v in enumerate([1, 3, 3, 5, 9], 1))) > 1:
                continue
            out.append(dict(game=[no, index], six=marks[0], eight=marks[1], root=canonical(b), fen=b.fen(),
                            moves=[m.uci() for m in moves[:16]]))
    return out


def rows(path):
    with gzip.open(path, "rt") as f:
        return [json.loads(s) for s in f]


def main():
    with ProcessPoolExecutor(5) as pool:
        games = [r for part in pool.map(week, WEEKS) for r in part]
    print(len(games), "eligible games", flush=True)
    by_root = {}
    for r in games:
        by_root.setdefault(r["root"], r["six"])
    used, roots = set(), set()
    for name in ("smoke", "screen", "second", "confirm"):
        for r in rows(ROOT / f"research/live/matches/{name}.jsonl.gz"):
            b = chess.Board()
            for m in r["moves"][:6]:
                b.push_uci(m)
            used.add(canonical(b))
            roots.add(canonical(chess.Board(r["fen"])))
    missing = 0
    for r in rows(ROOT / "research/referee/starts.jsonl.gz"):
        root = canonical(chess.Board(r["fen"]))
        roots.add(root)
        missing += root not in by_root
        used.add(by_root.get(root))
    # Any game whose start equals an earlier start gives away that start's family too.
    used |= {r["six"] for r in games if r["root"] in roots}
    print(len(used), "families already played;", missing, "referee starts not found again")
    rng = random.Random(20261230)
    rng.shuffle(games)
    groups, eight = {}, set()
    for r in games:
        g = groups.setdefault(r["six"], [])
        if r["six"] in used or len(g) == 4 or r["eight"] in eight or r["root"] in roots:
            continue
        g.append(r)
        eight.add(r["eight"])
        roots.add(r["root"])
    pool = [g for g in groups.values() if g]
    rng.shuffle(pool)
    print(sum(map(len, pool)), "starts in", len(pool), "families")
    sets, name, manifest = {"final": [], "dev": []}, "final", {}
    for family, g in enumerate(pool):
        if name == "final" and len(sets["final"]) >= FINAL:
            name = "dev"
        sets[name] += [dict(cluster=family, **r) for r in g]
    for name, out in sets.items():
        rng.shuffle(out)
        text = "".join(json.dumps(dict(id=i, **r))+"\n" for i, r in enumerate(out))
        with gzip.open(HERE / f"{name}.jsonl.gz", "xt") as f:
            f.write(text)
        manifest[name] = dict(starts=len(out), families=len({r["cluster"] for r in out}),
                              sha256=hashlib.sha256(text.encode()).hexdigest())
    overlap = {r["six"] for r in sets["final"]} & {r["six"] for r in sets["dev"]}
    assert not overlap and not ({r["six"] for s in sets.values() for r in s} & used)
    (HERE / "book.json").write_text(json.dumps(manifest, indent=2)+"\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
