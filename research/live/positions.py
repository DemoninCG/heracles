"""Freeze unscreened human turns from pinned TWIC main lines."""

from collections import Counter, defaultdict
import gzip
import hashlib
import io
import json
from pathlib import Path
import random
from urllib.request import Request, urlopen
from zipfile import ZipFile

import chess
import chess.pgn


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ARCHIVES = {
    1586: "8d1ace23a0f844c780555f01ea34e6be626f1e66721f9f3a8aecc47265c2c879",
    1587: "55e425ed00efad9ead8714956c7496289d099d1f29e5f6aed5db9b002f8c8558",
    1588: "ac2859c4a750a3e4c6854fce71a59906c695d128203962b343bcd3df2f6b2683",
}
SIZES = {"pilot": 64, "dev": 512, "test": 1024}


def read(path):
    with gzip.open(path, "rt", encoding="ascii") as stream:
        return list(map(json.loads, stream))


def write(path, rows):
    content = "".join(json.dumps(r, separators=(",", ":"), allow_nan=False) + "\n" for r in rows)
    data = content.encode("ascii")
    with path.open("xb") as stream:
        stream.write(gzip.compress(data, mtime=0))
    print(path.name, len(rows), "records, uncompressed SHA-256", hashlib.sha256(data).hexdigest(), flush=True)


def canonical(board):
    w = board if board.turn else board.mirror()
    if chess.square_file(w.king(chess.WHITE)) >= 4:
        w = w.transform(chess.flip_horizontal)
    return w.board_fen()


def previous():
    path = ROOT / "heracles/review/measurement/v35/speed/final33/evidence/clock.jsonl.gz"
    with gzip.open(path, "rb") as f:
        next(f)
        used = {canonical(chess.Board(json.loads(line)["fen"])) for line in f}
    for row in read(HERE.parent / "continuations/cases.jsonl.gz"):
        b = chess.Board(row["start"])
        for move in row["past"]:
            b.push_uci(move)
        used.add(canonical(b))
    return used


def games(issue, expected):
    path = HERE / "build" / f"twic{issue}g.zip"
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        request = Request(f"https://theweekinchess.com/zips/{path.name}", headers={
            "User-Agent": "Heracles chess research (game positions)", "Accept": "application/zip, */*"})
        with urlopen(request, timeout=45) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"Unexpected TWIC {issue} archive")
        path.write_bytes(data)
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Wrong archive: {path}")
    with ZipFile(path) as z, io.TextIOWrapper(z.open(f"twic{issue}.pgn"), encoding="latin1") as f:
        n = 0
        while game := chess.pgn.read_game(f):
            n += 1
            if game.errors or game.board().fen() != chess.STARTING_FEN:
                continue
            moves = list(game.mainline_moves())
            if len(moves) >= 26:
                yield n, moves


def draw():
    rng = random.Random(2026122701)
    used = previous()
    families = set()
    groups = defaultdict(list)
    counts = Counter()
    for issue, expected in ARCHIVES.items():
        for number, moves in games(issue, expected):
            b = chess.Board()
            for m in moves[:6]:
                b.push(m)
            group = canonical(b)
            if len(groups[group]) >= 4:
                continue
            for m in moves[6:8]:
                b.push(m)
            family = canonical(b)
            if family in families:
                continue
            for ply in rng.sample(range(16, min(160, len(moves))), min(24, len(moves)-16)):
                pos = b.copy()
                for m in moves[8:ply]:
                    pos.push(m)
                key = canonical(pos)
                if key in used or pos.legal_moves.count() < 2 or pos.is_game_over(claim_draw=True):
                    continue
                groups[group].append(dict(game=[issue, number], past=[m.uci() for m in moves[:ply]],
                                          fen=pos.fen()))
                used.add(key)
                families.add(family)
                counts[issue] += 1
                break
        print("Eligible:", counts, flush=True)
    keys = list(groups)
    rng.shuffle(keys)
    pool = [(i, groups[k]) for i, k in enumerate(keys) if groups[k]]
    if sum(map(len, groups.values())) < sum(SIZES.values()) + 12:
        raise ValueError("Insufficient distinct histories")
    for label, size in SIZES.items():
        rows = []
        while len(rows) < size:
            group, chunk = pool.pop()
            rows.extend(dict(cluster=group, **r) for r in chunk[:size-len(rows)])
        rng.shuffle(rows)
        data = [dict(id=i, **r) for i, r in enumerate(rows)]
        print(label, "clusters", len({r['cluster'] for r in data}))
        write(HERE / (label + ".jsonl.gz"), data)


if __name__ == "__main__":
    draw()
