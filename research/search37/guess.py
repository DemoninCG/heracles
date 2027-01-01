"""How often would Heracles' pondering guess be right against people rated 2600 or more?

    python -I -B research/search37/guess.py sample          # Lichess broadcasts with clocks, no engine involved
    python -B research/search37/guess.py play C2 -j 1       # resumes
    python -B research/search37/guess.py show

Heracles takes the chair of the 2600+ player's opponent in a real classical game. On
four turns in a row it searches its own move with its tables kept, 163,840 counts a
turn, as in play. The first turn only warms the tables. On the others the reply it
expects is written down before the real game goes on, exactly as search.c picks the
move to ponder on.

  same move   its own choice was the move really played, so the player's real reply
              answers its guess directly. These positions may be easier than most.
  any move    all turns: a second, cold engine is shown the move really played and
              searches the player's position with 96,000 counts, less than the main
              search gives its best move. Its choice stands in for the guess. A
              further 96,000 give its second choice.

The time the player really took for the reply comes from the clock readings. A game
is classical when its first reading is at least 75 minutes.
"""

import argparse
import gzip
import io
import json
from pathlib import Path
import random
import re
import site
import sys
from zipfile import ZipFile

if sys.flags.isolated:
    sys.path.append(site.getusersitepackages())
import chess
import chess.pgn

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
GAMES = HERE / "quality/guess-games.jsonl"
FIRST, TURNS, WANT = 16, 4, 800


def texts():
    for p in sorted((HERE / "build/broadcast").rglob("*.zip")):
        with ZipFile(p) as z:
            name, = [n for n in z.namelist() if n.endswith(".pgn")]
            yield p.stem, z.read(name).decode("utf8", "replace")


def thinking(clocks):
    """Seconds taken for each ply, or None. The increment is the largest rise ever seen, rounded up to a usual one."""
    out, rises = [None]*len(clocks), []
    for i in range(2, len(clocks)):
        if clocks[i] is not None and clocks[i-2] is not None and 0 < clocks[i]-clocks[i-2] <= 31:
            rises.append(clocks[i]-clocks[i-2])
    add = next(v for v in (0, 5, 10, 15, 30, 31) if v >= max(rises, default=0))
    for i in range(2, len(clocks)):
        if clocks[i] is not None and clocks[i-2] is not None and clocks[i]-clocks[i-2] <= add:
            out[i] = clocks[i-2]-clocks[i]+add          # a jump at the time control leaves None
    return out, add


def sample():
    rng, found = random.Random(2720), []
    for source, text in texts():
        for part in re.split(r"(?m)^(?=\[Event )", text):
            head = dict(re.findall(r'(?m)^\[(\w+) "(.*)"\]', part))
            elo = {c: int(head[c+"Elo"]) if head.get(c+"Elo", "").isdigit() else 0 for c in ("White", "Black")}
            first = re.search(r"%clk (\d+):(\d+):(\d+)", part)
            if max(elo.values()) < 2600 or not first or int(first[1])*60+int(first[2]) < 75 or "FEN" in head or head.get("Variant", "Standard") != "Standard":
                continue
            found.append((source, head, elo, part))
    found.sort(key=lambda f: f[1].get("GameURL", "")+f[1].get("White", ""))
    rng.shuffle(found)
    out, seen = [], set()
    for source, head, elo, part in found:
        key = head.get("White"), head.get("Black"), head.get("Date")
        if key in seen:
            continue
        seen.add(key)
        g = chess.pgn.read_game(io.StringIO(part))
        nodes = list(g.mainline())
        moves, clocks = [n.move.uci() for n in nodes], [n.clock() for n in nodes]
        them = rng.choice([c for c in ("White", "Black") if elo[c] >= 2600])
        seat = 1 if them == "White" else 0          # parity of the plies at which Heracles is to move
        starts = [p for p in range(FIRST, len(moves)-2*TURNS+1) if p % 2 == seat]
        if g.errors or not starts:
            continue
        think, add = thinking(clocks)
        out.append(dict(id=len(out), source=source, event=head.get("BroadcastName"), date=head.get("Date"), player=head[them], elo=elo[them],
                        control=head.get("TimeControl"), first=clocks[0], add=add, start=rng.choice(starts), moves=moves, think=think))
        if len(out) == WANT:
            break
    GAMES.parent.mkdir(exist_ok=True)
    GAMES.write_text("".join(json.dumps(r)+"\n" for r in out), encoding="utf8")
    print(len(found), "classical games with a player of 2600 or more;", len(out), "drawn;", len({r["player"] for r in out}), "players;",
          sum(r["elo"] >= 2700 for r in out), "games by players of 2700 or more")
    own = [t for r in out for i, t in enumerate(r["think"]) if t is not None and i >= FIRST and i % 2 != r["start"] % 2]
    own.sort()
    print(f"their time from move 9 on: mean {sum(own)/len(own):.0f} s, median {own[len(own)//2]:.0f}, 10% {own[len(own)//10]:.0f}, 90% {own[len(own)*9//10]:.0f}, longest {own[-1]:.0f}")
    print("increments found:", {a: sum(r["add"] == a for r in out) for a in (0, 5, 10, 15, 30, 31)})


def games():
    return [json.loads(s) for s in GAMES.read_text(encoding="utf8").splitlines()]


def play(names, workers):
    import factorial
    from match import Engine, defaults
    from quality import spread
    builds = {"3.6": ("reply-x1", {"rc": 0}), "C2": ("reply-wise4t", factorial.C2)}

    class Two:
        def __init__(self, name):
            exe, setting = builds[name]
            exe = factorial.program(exe)
            self.warm, self.cold = Engine(163840, exe), Engine(96000, exe)
            for e in (self.warm, self.cold):
                e.settle(setting, defaults(exe))

        def close(self):
            self.warm.close()
            self.cold.close()

    def answer(e, g):
        b = chess.Board()
        for m in g["moves"][:g["start"]]:
            b.push_uci(m)
        fen, line, rows = b.fen(), [], []
        e.warm.ask("new")
        for t in range(TURNS):
            played, reply = g["moves"][g["start"]+2*t:g["start"]+2*t+2]
            a = json.loads(e.warm.ask(fen+("\t"+" ".join(line) if line else "")))
            b.push_uci(played)
            e.cold.ask("new")
            if t:
                c = json.loads(e.cold.ask(b.fen()))
                many = b.legal_moves.count() > 1
                d = json.loads(e.cold.ask(f"skip {c[0]} {b.fen()}")) if many else ["-", -32000]
                rows.append([a[0] == played, a[5], c[0], reply, b.legal_moves.count(), len(b.piece_map()), d[0], c[1], d[1], g["think"][g["start"]+2*t+1]])
            b.push_uci(reply)
            line += [played, reply]
        return [g["id"], rows]
    for n in names:
        path = HERE / f"quality/guess-{n}.txt"
        done = {json.loads(s)[0] for s in path.read_text().splitlines()} if path.exists() else set()
        spread([g for g in games() if g["id"] not in done], workers, lambda: Two(n), answer, path, n)


def show(names):
    import numpy as np
    G = {g["id"]: g for g in games()}
    rng = np.random.default_rng(1)
    for n in names:
        rows = [json.loads(s) for s in (HERE / f"quality/guess-{n}.txt").read_text().splitlines()]
        print(f"{n}: {len(rows)} games, {sum(len(r[1]) for r in rows)} guesses")

        def rate(pick, hit, text, some=rows):
            t = np.array([[sum(hit(x) for x in r[1] if pick(x)), sum(bool(pick(x)) for x in r[1])] for r in some], float)
            k = rng.integers(len(t), size=(4000, len(t)))
            s = t[k].sum(1)
            print(f"  {text:58s} {t[:, 0].sum()/t[:, 1].sum():.3f} +- {(s[:, 0]/s[:, 1]).std():.3f}  ({t[:, 1].sum():.0f})")
        guess, stand = lambda x: x[1] == x[3], lambda x: x[2] == x[3]
        rate(lambda x: x[0], guess, "same move, the guess itself")
        rate(lambda x: x[0], stand, "same move, the stand-in")
        rate(lambda x: not x[0], stand, "different move, the stand-in")
        rate(lambda x: True, stand, "any move, the stand-in")
        rate(lambda x: True, lambda x: x[6] == x[3], "any move, its second choice")
        rate(lambda x: True, stand, "  players of 2700 or more", [r for r in rows if G[r[0]]["elo"] >= 2700])
        rate(lambda x: x[5] > 20, stand, "  more than 20 pieces and pawns left")
        rate(lambda x: x[5] <= 20, stand, "  20 or fewer")
        print(f"  its own choice was the move played: {np.mean([x[0] for r in rows for x in r[1]]):.3f}; no guess in the table: {np.mean([x[1] == '-' for r in rows for x in r[1]]):.3f}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("mode", choices=("sample", "play", "show"))
    p.add_argument("names", nargs="*", default=["C2"])
    p.add_argument("-j", type=int, default=1)
    a = p.parse_args()
    if a.mode != "sample":
        sys.path.insert(0, str(HERE))
    sample() if a.mode == "sample" else play(a.names, a.j) if a.mode == "play" else show(a.names)
