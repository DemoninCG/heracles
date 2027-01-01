"""Select fresh 8-move host match openings with no chess engine in the sampler."""

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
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

from positions import HERE, canonical, previous, read, write


ISSUES = tuple(range(1578, 1586))
NAMES = {"smoke": 12, "screen": 256, "second": 512, "confirm": 1024}


def fetch(issue):
    path = HERE / "build" / f"twic{issue}g.zip"
    if not path.exists():
        request = Request(f"https://theweekinchess.com/zips/{path.name}",
                          headers={"User-Agent": "Heracles chess research (game positions)",
                                   "Accept":"application/zip, */*"})
        with urlopen(request, timeout=45) as r:
            data = r.read()
        with ZipFile(io.BytesIO(data)) as z:
            assert z.namelist() == [f"twic{issue}.pgn"]
        path.write_bytes(data)
    return path


def exclusion():
    roots, families = previous(), set()
    for label in ("pilot","dev","test"):
        for r in read(HERE / (label+".jsonl.gz")):
            b = chess.Board()
            for m in r["past"][:6]:
                b.push_uci(m)
            families.add(canonical(b))
            roots.add(canonical(chess.Board(r["fen"])))
    return roots, families


def main():
    output = HERE / "matches"
    output.mkdir(exist_ok=True)
    (HERE/"build").mkdir(exist_ok=True)
    if (output / "manifest.json").exists():
        raise SystemExit("Opening manifest already exists")
    roots, excluded = exclusion()
    groups, eight, hashes, counts = defaultdict(list), set(), {}, Counter()
    with ThreadPoolExecutor(2) as pool:
        paths = list(pool.map(fetch, ISSUES))
    for issue, path in zip(ISSUES, paths, strict=True):
        hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        with ZipFile(path) as z, io.TextIOWrapper(z.open(f"twic{issue}.pgn"), encoding="latin1") as f:
            no = 0
            while g := chess.pgn.read_game(f):
                no += 1
                if g.errors or g.board().fen() != chess.STARTING_FEN:
                    continue
                moves = list(g.mainline_moves())
                if len(moves) < 26:
                    continue
                b = chess.Board()
                for m in moves[:6]:
                    b.push(m)
                cluster = canonical(b)
                if cluster in excluded or len(groups[cluster]) >= 4:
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
                diff = sum(value*(len(b.pieces(pt,1))-len(b.pieces(pt,0)))
                           for pt, value in enumerate([1,3,3,5,9],1))
                if abs(diff) > 1:
                    continue
                groups[cluster].append(dict(game=[issue,no], fen=b.fen(), moves=[m.uci() for m in moves[:16]]))
                roots.add(root)
                eight.add(family)
                counts[issue] += 1
        print(issue, counts[issue], hashes[path.name], flush=True)
    rng = random.Random(2026122703)
    pool = [(i, rows) for i, rows in enumerate(groups.values()) if rows]
    rng.shuffle(pool)
    print("eligible", sum(counts.values()), "families", len(pool))
    if sum(counts.values()) < sum(NAMES.values()) + 12:
        raise ValueError("Need additional weeks")
    sets = {}
    for label, count in NAMES.items():
        rows = []
        while len(rows) < count:
            group, items = pool.pop()
            rows.extend(dict(cluster=group,**r) for r in items[:count-len(rows)])
        rng.shuffle(rows)
        target = output / f"{label}.jsonl.gz"
        write(target, [dict(id=i, **r) for i, r in enumerate(rows)])
        sets[label] = dict(count=count, clusters=len({r["cluster"] for r in rows}),
                           sha256=hashlib.sha256(gzip.decompress(target.read_bytes())).hexdigest())
    with (output/"manifest.json").open("x") as f:
        json.dump(dict(sources=hashes, eligible=sum(counts.values()), sets=sets), f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
