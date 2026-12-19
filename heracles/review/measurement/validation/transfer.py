"""M6: test the frozen M4 directions at 98,304 counts throughout the game."""
from pathlib import Path
import random
import sys
import tempfile
import time

import chess

from arena import MENU, OPENINGS, compile_menu, opening_key
from audit import board, game
from games import HERE, check, digest, load, play, preflight, save

CAP = 98304
FAMILIES = ("bias", "consensus", "gain", "split")


def fixtures(pins):
    ids = list(range(3328))
    random.Random(321940).shuffle(ids)
    assert digest(OPENINGS) == pins[OPENINGS.name]
    openings = load(OPENINGS)["rows"]
    seen = set()
    for i in ids[:1088]:
        moves = openings[i]["moves"]
        assert len(moves) == 10
        for j in (6, 8, 10):
            k = opening_key(board(moves[:j]))
            assert k == openings[i]["keys"][j//2-3] and k not in seen
            seen.add(k)
    assert len(seen) == 3264
    return [(i, openings[i]["moves"]) for i in ids[1024:1088]]


def collect(dest):
    assert not dest.exists()
    pins = preflight("M6.md")
    forecasts = HERE/"forecasts.json.gz"
    for f in (forecasts, MENU, HERE/"arena.py", HERE/"audit.py", HERE/"screen.py", Path(__file__),
              HERE/"ranking.json", HERE.parents[2]/"trials/probe.c"):
        pins[f.name] = digest(f)
    assert pins[forecasts.name] == "06d9a1246e3c5058864b343f252c6e7b1d7e507988c4a2a4afd8a40ac3333999"
    ref = load(forecasts)
    for k in ("arena.py", "games.py", "manifest.json", "host.c", "probe.c", MENU.name):
        assert pins[k] == ref["pins"][k]
    starts = fixtures(ref["pins"])
    arms = load(MENU)["arms"]
    del arms["X"]
    assert sorted(arms) == [k+s for k in FAMILIES for s in "+-"]
    tic = time.monotonic()
    matches, replayed = [], 0
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        seats, probes, hashes = compile_menu(Path(tmp), arms, True)
        assert all(ref["builds"][k] == v for k, v in hashes.items())
        for j, (idx, moves) in enumerate(starts):
            family = FAMILIES[j//16]
            a, b = family+"+", family+"-"
            pair = []
            for w, z in ((a, b), (b, a)):
                g = play((seats[w][0], seats[z][1]), moves, CAP)
                if j % 16 == 0:
                    for side, k in enumerate((w, z)):
                        replayed += check(moves, g, CAP, side, probes[k])
                pair.append(g)
            matches.append([a, b, idx, moves, pair])
    seconds = round(time.monotonic()-tic, 2)
    turns = sum(game(moves, g, CAP) for a, b, idx, moves, pair in matches for g in pair)
    save(dest, dict(pins=pins, builds=hashes, chess=chess.__version__, cap=CAP,
                    matches=matches, replayed=replayed, audited=turns, seconds=seconds))


if __name__ == "__main__":
    collect(Path(sys.argv[1]))
