#!/usr/bin/env python3
"""Freeze separate game families for the architecture campaign. No engine selection."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import random
import zipfile

import chess
import chess.pgn

HOME = Path(__file__).resolve().parents[1]
SEED = 321217
SIZES = dict(train=2000, dev=400, stress=100, clock=16, price=160,
             host=96, mac=96, blind=2000, primary=1500, secondary=300)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def key(b):
    # Include the transformer's symmetries. Ignore EP, rights and clocks for
    # *exclusion*, not for replay. One retained start per eight-ply family.
    w = b if b.turn else b.mirror()
    if chess.square_file(w.king(chess.WHITE)) >= 4:
        w = w.transform(chess.flip_horizontal)
    return w.board_fen()


def games(zips):
    for path in zips:
        with zipfile.ZipFile(path) as z:
            for name in z.namelist():
                if not name.lower().endswith(".pgn"):
                    continue
                with io.TextIOWrapper(z.open(name), encoding="latin1") as stream:
                    while game := chess.pgn.read_game(stream):
                        if not game.errors and game.board().fen() == chess.STARTING_FEN:
                            yield list(game.mainline_moves())


def sample(moves, rng, used, stress):
    if len(moves) < 26:
        return
    b = chess.Board()
    keys = []
    for i, move in enumerate(moves[:10], 1):
        b.push(move)
        if i in (6, 8, 10):
            k = key(b)
            if k in used:
                return
            keys.append(k)
    # Avoid biasing a test toward decisive games. No evaluation/adjudication.
    if b.is_game_over(claim_draw=True):
        return
    uci = [m.uci() for m in moves]
    for i in rng.sample(range(12, len(moves)), min(24, len(moves) - 12)):
        p = b.copy()
        for move in moves[10:i]:
            p.push(move)
        if p.legal_moves.count() < 2 or p.is_game_over(claim_draw=True):
            continue
        if stress and not (p.is_check() or p.pawns & (chess.BB_RANK_2 & p.occupied_co[0] |
                                                     chess.BB_RANK_7 & p.occupied_co[1])):
            continue
        root = key(p)
        if root in used:
            continue
        return dict(moves=uci[:i], fen=p.fen(), opening=b.fen(),
                    cluster=keys[0], family=keys[1]), [*keys[1:], root]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    ap.add_argument("pgn_zips", type=Path, nargs="+")
    ap.add_argument("--exclude", type=Path, nargs="*", default=[])
    args = ap.parse_args()
    # Shuffling the assignments before streaming is important: date/event
    # mustn't determine the experiment. Do not inspect the blind files.
    rng = random.Random(SEED)
    assignments = [k for k, n in SIZES.items() for _ in range(n)]
    rng.shuffle(assignments)
    excluded = [HOME / "match/openings_6ply.fen", *args.exclude]
    used = {key(chess.Board(line)) for f in excluded for line in f.read_text().splitlines() if line}
    for f in (HOME / "tuner/tb_trials/results").glob("wdl_bound_*.json"):
        for row in json.loads(f.read_text()).get("pairs", []):
            used.add(key(chess.Board(row["fen"])))
    decks = {s: [] for s in SIZES}
    for moves in games(sorted(args.pgn_zips)):
        name = assignments[-1]
        result = sample(moves, rng, used, name == "stress")
        if not result:
            continue
        row, keys = result
        used.update(keys)
        decks[name].append(row)
        assignments.pop()
        if not assignments:
            break
    if assignments:
        raise SystemExit(f"Need {len(assignments)} more independent starts")
    args.out.mkdir(parents=True, exist_ok=False)
    manifest = dict(seed=SEED, sizes=SIZES, chess=chess.__version__,
                    inputs={p.name: digest(p) for p in [*excluded, *args.pgn_zips]}, decks={})
    for name, rows in decks.items():
        path = args.out / (name + ".jsonl")
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
        manifest["decks"][name] = digest(path)
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(SIZES, digest(args.out / "manifest.json"))


if __name__ == "__main__":
    main()
