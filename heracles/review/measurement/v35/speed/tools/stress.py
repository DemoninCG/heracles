"""stress.py DISK [-j N]: fresh searches aimed at the code the `swift` commits changed (quiet generator with pawns on rank six, castling in it,
kings next to enemies, moves that cannot come again, history updates) against the independent C source (out/oracle-s_x1/probe).
Positions come from 3.5's release games and from random play, seed fixed; each is searched with a new game, half of them again two moves later."""
import json, os, random, sys, time
from pathlib import Path
F = Path(__file__).resolve().parent; S = F.parents[1] / "review/measurement/v35/speed"; sys.path.insert(0, str(S))
os.environ["SUITES"] = str(F / "out/stress/suites.json")
import chess, chess.pgn
import lab
from oracle36 import traces

def feats(b):
    us, k = b.turn, b.king(b.turn); six, sev = (5, 6) if us else (2, 1); out = []
    r = [chess.square_rank(s) for s in b.pieces(chess.PAWN, us)]
    if six in r: out.append("six")
    if sev in r: out.append("seven")
    if six in r and sev in r: out.append("both")
    if any(b.is_castling(m) for m in b.legal_moves): out.append("castle")
    if b.attacks(k) & b.occupied_co[not us]: out.append("near")
    if b.is_check(): out.append("check")
    return out or ["plain"]

def build(per=1100):
    rng = random.Random(20261224); pool = {}; pgn = F.parent / "v35/final/Heracles-3.5-vs-3.3.pgn"
    def add(b, nxt):
        if b.is_game_over() or b.halfmove_clock > 80: return
        for f in feats(b): pool.setdefault(f, []).append((b.fen(), nxt))
    with pgn.open() as fh:
        for n in range(700):
            g = chess.pgn.read_game(fh)
            if g is None: break
            b = g.board(); ms = list(g.mainline_moves())
            for i, m in enumerate(ms):
                if rng.random() < .35: add(b, [x.uci() for x in ms[i:i + 2]] if i + 3 < len(ms) else [])
                b.push(m)
    for n in range(1500):                   # random play: odd material, exposed kings, many advanced pawns
        b = chess.Board()
        for i in range(rng.randrange(20, 140)):
            ms = list(b.legal_moves)
            if not ms: break
            p = [m for m in ms if b.piece_type_at(m.from_square) == chess.PAWN]
            m = rng.choice(p if p and rng.random() < .45 else ms)
            if i > 12 and rng.random() < .15: add(b, [])
            b.push(m)
    seen, suites = set(), []
    for f, xs in sorted(pool.items()):
        rng.shuffle(xs); got = []
        for x in xs:
            if x[0] not in seen: seen.add(x[0]); got.append(x)
            if len(got) == per: break
        for j, cap in enumerate((256, 1536, 6144)):
            lines = []
            for fen, nxt in got[j::3]:
                lines.append(fen)
                if nxt and rng.random() < .5: lines += ["+" + m for m in nxt] + ["?"]
            suites.append(dict(key=f"{f}-{cap}", nodes=cap, lines=lines, expected=[None] * sum(l[0] != "+" for l in lines)))
    return suites

if __name__ == "__main__":
    t = time.time(); disk = Path(sys.argv[1]); j = int(sys.argv[3]) if len(sys.argv) > 3 else 6; out = F / "out/stress"
    if not (out / "suites.json").exists():
        out.mkdir(exist_ok=True); s = build()
        for x, g in zip(s, traces(F / "out/oracle-s_x1/probe", s)): x["expected"] = g
        (out / "suites.json").write_text(json.dumps(s))
    keys = [x["key"] for x in lab.suites()]; rows = lab.run(disk, keys, "jit", j); s, tot = lab.summary(rows)
    for f in sorted({k.rsplit("-", 1)[0] for k in s}): print(f"  {f:8s} {sum(r['searches'] for k, r in s.items() if k.rsplit('-', 1)[0] == f):5d} searches exact")
    print(f"STRESS {tot['searches']} searches exact, {tot['nodes']:,} counts, {tot['ticks']:,} ticks [{time.time() - t:.0f}s]")
