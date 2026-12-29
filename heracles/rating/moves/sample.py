"""Sample middlegame/endgame positions, each with the move its owner really played.

Three sources, one JSONL row per position:
  human    classical games of FIDE-rated players, Lichess broadcasts 2025-26 (FIDE ID and rating on both sides)
  old      the same from PGN Mentor's event and player files, 1993-2003 (the man-machine years): used to measure era drift
  machine  the dedicated computers' own games (chessmaster's records and the 3.3 anchor run) at their rated levels

Positions start at move 16, past most opening preparation, and are chosen without looking at the move played or at
anything after it. At most PER_GAME positions per player per game.

  python -I sample.py OUT.jsonl BROADCAST_ZIP_DIR OLD_ZIP_DIR
"""
import collections, glob, io, json, random, re, sys, zipfile
import chess, chess.pgn

SEED, PER_GAME, FIRST_PLY, LAST_PLY = 20261229, 3, 30, 160
BINS = [(lo, lo + 100) for lo in range(2000, 2700, 100)] + [(2700, 2900)]
PER_BIN, PER_OLD_BIN, PER_MACHINE = 2400, 1500, 900
CLASSICAL = re.compile(r"^\D*(90|100|110|120|5400|40/90|40/100|40/5400|2x90)\b")
ANCHORS = ["arb:sargon25-L4", "savant", "const", "const36", "supercon", "fexcelp", "cforteb", "cexpert", "sfortea",
           "amsterd", "dallas32", "diablo68", "fdes2265", "alm32", "risc2500", "montreux", "port32t"]
CM = "/home/corban/chessmaster/eval/runs/anchor_rr_chess/games/*.json"
H33 = "/home/corban/heracles/heracles/match/rr_runs_v33/games/*.json"
EVAL = re.compile(r"\[%eval (#?-?[\d.]+)")


def bin_of(r):
    return next((lo for lo, hi in BINS if lo <= r < hi), None)


def headers(text):
    return dict(re.findall(r'^\[(\w+) "(.*)"\]', text, re.M))


def games_in(path):
    z = zipfile.ZipFile(path)
    for name in z.namelist():
        if not name.lower().endswith(".pgn"):
            continue
        buf = []
        moves = False
        for raw in z.open(name):
            line = raw.decode("utf-8", "replace") if name.startswith("lichess") else raw.decode("latin-1")
            if line.startswith("[") and moves:
                yield "".join(buf)
                buf, moves = [], False
            buf.append(line)
            if line.strip() and not line.startswith("["):
                moves = True
        if buf:
            yield "".join(buf)


def positions(text, side_wanted, rng, k):
    """Up to k positions of the wanted side; pre-move evals (if the PGN has them) skip already decided positions."""
    g = chess.pgn.read_game(io.StringIO(text))
    if g is None or g.errors:
        return []
    board, prev, out = g.board(), None, []
    for ply, node in enumerate(g.mainline()):
        if FIRST_PLY <= ply < LAST_PLY and board.turn == side_wanted and board.legal_moves.count() > 1 \
                and (prev is None or abs(prev) < 5.0):
            out.append((ply, board.fen(), node.move.uci()))
        board.push(node.move)
        m = EVAL.search(node.comment or "")
        prev = None if not m else (99.0 if m[1].startswith("#") else float(m[1]))
    return rng.sample(out, min(k, len(out)))


def human(paths, kind, per_bin, rng):
    heads = collections.defaultdict(list)
    for p in paths:
        for text in games_in(p):
            h = headers(text)
            try:
                w, b = int(h.get("WhiteElo", 0)), int(h.get("BlackElo", 0))
            except ValueError:
                continue
            if h.get("Result") not in ("1-0", "0-1", "1/2-1/2") or not (1900 <= w < 2900 and 1900 <= b < 2900):
                continue
            if h.get("Variant", "Standard") != "Standard" or "FEN" in h:
                continue
            if kind == "human":
                if not (h.get("WhiteFideId") and h.get("BlackFideId") and CLASSICAL.match(h.get("TimeControl", ""))):
                    continue
            elif re.search(r"rapid|blitz|blind|active|simul|k\.?o\.?\b|advanced|comp|corr|15m|25m|30m", h.get("Event", "") + h.get("Site", ""), re.I):
                continue
            for side, r, o in ((True, w, b), (False, b, w)):
                if bin_of(r) is not None:
                    heads[bin_of(r)].append((text, side, r, o, h["Result"], h.get("Date", "")[:4]))
    rows = []
    for lo in sorted(heads):
        pool = heads[lo]
        rng.shuffle(pool)
        k = PER_GAME if len(pool) < 3 * per_bin else 1
        n = 0
        for i, (text, side, r, o, res, year) in enumerate(pool):
            if n >= per_bin:
                break
            for ply, fen, mv in positions(text, side, rng, k):
                rows.append(dict(kind=kind, who=str(lo), rating=r, opp=o, game=f"{kind}{lo}-{i}", ply=ply, fen=fen, move=mv,
                                 score={"1-0": 1.0, "0-1": 0.0}.get(res, 0.5) if side else {"1-0": 0.0, "0-1": 1.0}.get(res, 0.5), year=year))
                n += 1
        print(kind, lo, "player-games", len(pool), "positions", n, flush=True)
    return rows


def machine(rng):
    pool = collections.defaultdict(list)
    for p in sorted(glob.glob(CM) + glob.glob(H33)):
        r = json.load(open(p))
        if not isinstance(r, dict):
            continue
        board = chess.Board()
        try:
            mv = r.get("moves") or []
            fens = []
            for u in mv:
                fens.append((board.fen(), u, board.turn, board.legal_moves.count()))
                board.push_uci(u)
        except ValueError:
            continue
        for side, who in ((True, r.get("white")), (False, r.get("black"))):
            if who in ANCHORS:
                own = [(i, f, u) for i, (f, u, t, n) in enumerate(fens) if t == side and n > 1 and FIRST_PLY <= i < LAST_PLY]
                if own:
                    pool[who].append((p.rsplit("/", 1)[-1][:-5], own))
    rows = []
    for who in ANCHORS:
        rng.shuffle(pool[who])
        n, k = 0, PER_GAME if len(pool[who]) * PER_GAME >= PER_MACHINE else 6
        for gid, own in pool[who]:
            if n >= PER_MACHINE:
                break
            for ply, fen, mv in rng.sample(own, min(k, len(own))):
                rows.append(dict(kind="machine", who=who, rating=None, opp=None, game=gid, ply=ply, fen=fen, move=mv, score=None, year=None))
                n += 1
        print("machine", who, "games", len(pool[who]), "positions", n, flush=True)
    return rows


def main():
    out, bc, tw = sys.argv[1:4]
    rng = random.Random(SEED)
    rows = human(sorted(glob.glob(bc + "/*.zip")), "human", PER_BIN, rng)
    rows += human(sorted(glob.glob(tw + "/*.zip")), "old", PER_OLD_BIN, rng) if glob.glob(tw + "/*.zip") else []
    rows += machine(rng)
    rng.shuffle(rows)
    with open(out, "w") as f:
        for i, r in enumerate(rows):
            f.write(json.dumps(dict(id=i, **r)) + "\n")
    print(len(rows), "positions")


if __name__ == "__main__":
    main()
