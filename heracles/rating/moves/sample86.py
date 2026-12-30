"""Positions of FIDE-rated players from 1985-87, chosen exactly as sample.py chooses 1993-2003: same files (PGN Mentor), same events left out,
same moves, at most three positions per player and game. A game found in several files counts once.   python -I sample86.py OUT.jsonl OLD_DIR [check]"""
import collections, glob, json, random, re, sys
sys.path.insert(0, "/home/corban/heracles/heracles/rating/moves")
import sample as S
Y0, Y1 = 1985, 1987; NEED = {2200: 2400, 2300: 2400, 2400: 2400, 2500: 2400, 2600: 1800, 2700: 300}
FAST = re.compile(r"rapid|blitz|blind|active|simul|k\.?o\.?\b|advanced|comp|corr|15m|25m|30m", re.I)


def texts(d):
    for p in sorted(glob.glob(d + "/*")):
        if p.endswith(".zip"): yield from S.games_in(p)
        elif p.endswith(".pgn"): yield from ("[Event " + t for t in open(p, encoding="latin-1").read().split("[Event ")[1:])


def pool(d):
    seen, heads = set(), collections.defaultdict(list)
    for t in texts(d):
        h = S.headers(t); y = h.get("Date", "")[:4]
        if not (y.isdigit() and Y0 <= int(y) <= Y1) or h.get("Result") not in ("1-0", "0-1", "1/2-1/2") or "FEN" in h: continue
        try: w, b = int(h.get("WhiteElo", 0)), int(h.get("BlackElo", 0))
        except ValueError: continue
        if not (1900 <= w < 2900 and 1900 <= b < 2900) or FAST.search(h.get("Event", "") + h.get("Site", "")): continue
        k = (h["White"][:5].lower(), h["Black"][:5].lower(), re.sub(r"\s|\d+\.", "", t.split("]")[-1])[:120])
        if k in seen: continue
        seen.add(k)
        for side, r, o in ((True, w, b), (False, b, w)):
            if S.bin_of(r) in NEED: heads[S.bin_of(r)].append((t, side, r, o, h["Result"], y, h["White" if side else "Black"]))
    return heads, len(seen)


if __name__ == "__main__":
    heads, n = pool(sys.argv[2]); print(n, "games", {b: (len(v), len({x[6][:7] for x in v})) for b, v in sorted(heads.items())}, "(player-games, players)")
    if "check" in sys.argv:
        sys.path.insert(0, "/home/corban/heracles/heracles/rating/uscf/ocr"); import fide_old
        L = {y: {re.sub(r"[^a-z,]", "", r[0].lower())[:12]: r[3] for r in fide_old.load(y)} for y in ("198501", "198507", "198601", "198607", "198701", "198707")}; d = collections.Counter(); m = 0
        for v in heads.values():
            for t, side, r, o, res, y, nm in v:
                q = [L[y + s].get(re.sub(r"[^a-z,]", "", nm.lower())[:12]) for s in ("01", "07")]
                if any(q): m += 1; d[min((abs(r - x) for x in q if x))] += 1
        print("found on that year's lists", m, "same rating", d[0], "within 25", sum(c for k, c in d.items() if k <= 25)); sys.exit()
    rng = random.Random(20261230); rows = []
    for lo in sorted(heads):
        p = heads[lo]; rng.shuffle(p); c = 0
        for i, (t, side, r, o, res, y, nm) in enumerate(p):
            if c >= NEED[lo]: break
            for ply, fen, mv in S.positions(t, side, rng, S.PER_GAME):
                rows.append(dict(kind="y86", who=str(lo), rating=r, opp=o, game=f"y86{lo}-{i}", ply=ply, fen=fen, move=mv, score={"1-0": 1., "0-1": 0.}.get(res, .5) if side else {"1-0": 0., "0-1": 1.}.get(res, .5), year=y, player=nm)); c += 1
        print(lo, c)
    rng.shuffle(rows)
    with open(sys.argv[1], "w") as f:
        for i, r in enumerate(rows): f.write(json.dumps(dict(id=100000 + i, **r)) + "\n")
    print(len(rows), "positions")
