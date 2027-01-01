"""Further development books from older weeks, since dev.jsonl.gz is spent.

    python -I -B research/search37/book2.py          # dev2, TWIC 1498-1537
    python -I -B research/search37/book2.py dev3     # TWIC 1458-1497, for the last round

The rules of book.py with one change. Families of reserved books (`final`, live's
`second` and `confirm`) stay excluded whole, but a family that only development
games have played may return with other positions: never the same eight-ply
position or start, never one of any earlier book. The zips are read in place.
"""

from concurrent.futures import ProcessPoolExecutor
import gzip
import hashlib
import io
import json
from pathlib import Path
import random
import site
import sys
import time
from urllib.request import Request, urlopen
from zipfile import ZipFile

sys.path.append(site.getusersitepackages())     # -I leaves it out
import chess
import chess.pgn

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ZIPS = HERE / "build/twic"
NAME = sys.argv[1] if len(sys.argv) > 1 else "dev2"
WEEKS = {"dev2": range(1498, 1538), "dev3": range(1458, 1498)}[NAME]       # book.py used 1538-1577
SEED = {"dev2": 20261231, "dev3": 20261232}[NAME]


def canonical(board):
    w = board if board.turn else board.mirror()
    if chess.square_file(w.king(chess.WHITE)) >= 4:
        w = w.transform(chess.flip_horizontal)
    return w.board_fen()


def fetch(no):
    folder = ZIPS / str(no)
    path = folder / f"twic{no}g.zip"
    if not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        request = Request(f"https://theweekinchess.com/zips/{path.name}",
                          headers={"User-Agent": "Mozilla/5.0 (compatible; pgn-reader)", "Accept": "application/zip, */*"})
        with urlopen(request, timeout=60) as r:
            path.write_bytes(r.read())
        time.sleep(1)
    return path


def week(no):
    out = []
    with ZipFile(fetch(no)) as z:
        name, = [n for n in z.namelist() if n.lower().endswith(".pgn")]
        assert z.getinfo(name).file_size < 100_000_000
        text = io.StringIO(z.read(name).decode("latin1"))
    index = 0
    while g := chess.pgn.read_game(text):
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


def marks(moves):
    b, out = chess.Board(), {}
    for i, m in enumerate(moves, 1):
        b.push_uci(m)
        if i in (6, 8):
            out[i] = canonical(b)
    return out[6], out[8]


def main():
    for no in WEEKS:
        fetch(no)
    print("fetched", len(WEEKS), "weeks", flush=True)
    with ProcessPoolExecutor(2) as pool:
        games = [r for part in pool.map(week, WEEKS) for r in part]
    print(len(games), "eligible games", flush=True)
    reserved, played, eight, roots = set(), set(), set(), set()
    for name in ("smoke", "screen", "second", "confirm"):
        for r in rows(ROOT / f"research/live/matches/{name}.jsonl.gz"):
            six, e = marks(r["moves"])
            (reserved if name in ("second", "confirm") else played).add(six)
            eight.add(e)
            roots.add(canonical(chess.Board(r["fen"])))
    for name in ("final", "dev") if NAME == "dev2" else ("final", "dev", "dev2"):
        for r in rows(HERE / f"{name}.jsonl.gz"):
            (reserved if name == "final" else played).add(r["six"])
            eight.add(r["eight"])
            roots.add(r["root"])
    roots |= {canonical(chess.Board(r["fen"])) for r in rows(ROOT / "research/referee/starts.jsonl.gz")}
    rng = random.Random(SEED)
    rng.shuffle(games)
    groups = {}
    for r in games:
        g = groups.setdefault(r["six"], [])
        if r["six"] in reserved or len(g) == 4 or r["eight"] in eight or r["root"] in roots:
            continue
        g.append(r)
        eight.add(r["eight"])
        roots.add(r["root"])
    pool = [g for g in groups.values() if g]
    rng.shuffle(pool)
    out = [dict(cluster=family, **r) for family, g in enumerate(pool) for r in g]
    rng.shuffle(out)
    fresh = {r["six"] for r in out}-played
    text = "".join(json.dumps(dict(id=i, **r))+"\n" for i, r in enumerate(out))
    with gzip.open(HERE / f"{NAME}.jsonl.gz", "xt") as f:
        f.write(text)
    manifest = json.loads((HERE / "book.json").read_text())
    manifest[NAME] = dict(starts=len(out), families=len(pool), unplayed_families=len(fresh),
                            sha256=hashlib.sha256(text.encode()).hexdigest())
    (HERE / "book.json").write_text(json.dumps(manifest, indent=2)+"\n")
    print(json.dumps(manifest[NAME], indent=2))


if __name__ == "__main__":
    main()
