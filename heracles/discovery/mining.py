#!/usr/bin/env python3
"""Rebuild D13's public mining cohort. No outcome or analysis input."""
import json
from pathlib import Path
import random
import sys

import chess
from census import HERE, OUT, digest
from decks import games, key
from round import save

SEED = 321230
PILOT = HERE / "pilot"


def sample(archive, target):
    assert digest(archive) == "b7c783988f6158fbe398d21b60b4a9e662c8f3366d513b5d5011c650a1d754b8"
    used, excluded = set(), {}
    for split in ("train", "dev"):
        path = OUT / "decks" / (split + ".jsonl")
        excluded[split] = digest(path)
        for row in map(json.loads, path.read_text().splitlines()):
            used.update([row["family"], key(chess.Board(row["opening"])), key(chess.Board(row["fen"]))])

    pool = list(enumerate(games([archive])))
    rng = random.Random(SEED)
    rng.shuffle(pool)
    rows = []
    for game, moves in pool:
        if len(moves) < 26:
            continue
        b = chess.Board()
        opening = []
        for i, move in enumerate(moves[:10], 1):
            b.push(move)
            if i in (6, 8, 10):
                opening.append(key(b))
        if used.intersection(opening[1:]):
            continue
        choices = []
        for ply, move in enumerate(moves[10:-1], 11):
            b.push(move)
            if ply < 12 or b.legal_moves.count() < 2 or b.is_game_over(claim_draw=True):
                continue
            ident = key(b)
            if ident not in used:
                choices.append((ply, ident, b.fen()))
        if not choices:
            continue
        ply, ident, fen = rng.choice(choices)
        used.update([*opening[1:], ident])
        rows.append(dict(game=game, eligible=len(choices), warm=bool(len(rows)%2),
                         cluster=opening[0], family=opening[1], fen=fen,
                         moves=[m.uci() for m in moves[:ply]]))
        if len(rows) == 400:
            break
    assert len(rows) == len({r["family"] for r in rows}) == 400
    print("games", len(pool), "roots", len(rows), "clusters", len({r["cluster"] for r in rows}))
    save(target, dict(archive=digest(archive), excluded=excluded, chess=chess.__version__,
                      lock=digest(PILOT/"ticket.md"), seed=SEED, games=len(pool), rows=rows))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    sample(Path(sys.argv[1]), Path(sys.argv[2]))
