"""Cache values by history. No games or candidate-specific fitting here."""
from pathlib import Path
import sys
import tempfile
from time import monotonic

import chess
import chess.engine

from searches import (EXTRA, HERE, OLD, PANEL, cap, compile_seats, digest, inputs,
                      load, save, setup)
from games import choose, players
from screen import board
from collect import ENGINES, grade

TURNS = HERE/"turns.json.gz"


def value(s, history, n):
    s.start_player()
    for m in history.split():
        s.play_uci(m.encode())
    return choose(s, n)


def tasks(rows, turns, roots):
    keys = {}
    for i, row in enumerate(rows):
        h = row[2]
        choices = {roots[h][0]}
        for records in turns.values():
            for arm in records.values():
                turn = arm[i]
                choices.add(turn[0])
                choices.update(t[0] for t in turn[4:])
        if len(choices) > 1:
            for m in sorted(choices):
                key = h+" "+m
                end = board(key.split()).outcome(claim_draw=True)
                keys[key] = None if not end else (.5 if end.winner is None else
                                                    int(end.winner == (len(h.split()) % 2 == 0)))
    return keys


def native(dest, badge, rows, turns):
    seconds = {}
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        s = players(Path(tmp))[0]
        tic = monotonic()
        roots = {h: value(s, h, 16384) for h in dict.fromkeys(r[2] for r in rows)}
        seconds["roots"] = monotonic()-tic
        keys = tasks(rows, turns, roots)
        print(len(keys), "non-unanimous children", flush=True)
        prices = {}
        for n in (512, 4096, 16384):
            tic = monotonic()
            # Store child-side cp, mover expectation and work as in M4.
            prices[str(n)] = cache = {}
            for key, rule in keys.items():
                if rule is not None:
                    cache[key] = [None, rule, 0, 0, "rule"]
                else:
                    _, cp, depth, nodes = value(s, key, n)
                    cache[key] = [cp, 1/(1+10**(cp/628)), depth, nodes, "logistic"]
            seconds[str(n)] = monotonic()-tic
            print(n, seconds[str(n)], flush=True)
        save(dest, dict(pins=badge, roots=roots, prices=prices, seconds=seconds))


def external(dest, badge, keys, who):
    depth = {"sf": 9, "pat": 8}[who]
    badge[who] = digest(ENGINES[who])
    version = load(OLD.parents[2]/"trials/golden/matches.json")["teachers"]["versions"]
    assert version[who] == badge[who]
    prices, seconds = {}, {}
    tic = monotonic()
    with chess.engine.SimpleEngine.popen_uci(str(ENGINES[who]), timeout=300) as engine:
        engine.configure({"Threads": 1, "Hash": 8, **({"UCI_ShowWDL": True} if who == "sf" else {})})
        for k, histories in keys.items():
            prices[k] = {h: grade(engine, h, who, depth) for h in histories}
            seconds[k] = monotonic()-tic
            tic = monotonic()
    save(dest, dict(pins=badge, depth=depth, seconds=seconds, **prices))


def exam(dest, badge, menu, rows, book):
    # Two related positions with a difficult distinction fixed *before*
    # asking any contestant. Neither the fork nor the tag depends on it.
    tests = {}
    for row, turn in zip(rows, load(TURNS)["turns"]["flash"]["X"], strict=True):
        h = row[2]
        a, b = book["roots"][h][0], turn[0]
        if a != b:
            keys = [h+" "+m for m in (a, b)]
            if all(book["prices"]["512"][key][0] is not None for key in keys):
                tests[h] = keys
    print(len(tests), "fixed forks", flush=True)
    menu.update(load(OLD/"menu.json.gz")["arms"])
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        seats, builds = compile_seats(Path(tmp))
        assert builds == load(TURNS)["builds"]
        scores, seconds = {}, {}
        for k in (*menu, *EXTRA):
            tic = monotonic()
            s = setup(seats, menu, k)
            scores[k] = {key: value(s, key, cap(k, 512)) for pair in tests.values() for key in pair}
            seconds[k] = monotonic()-tic
        for key, t in scores["X"].items():
            p = book["prices"]["512"][key]
            assert t[1:] == [p[0], p[2], p[3]]
    save(dest, dict(pins=badge, tests=tests, scores=scores, seconds=seconds))


if __name__ == "__main__":
    stage, out = sys.argv[1], Path(sys.argv[2])
    assert not out.exists()
    locks, arms = inputs(TURNS, OLD/"forecasts.json.gz", Path(__file__), HERE.parent/"collect.py")
    data = load(TURNS)
    assert data["pins"].items() <= locks.items()
    panel = load(PANEL)["forecast"]
    if stage == "native":
        native(out, locks, panel, data["turns"])
    else:
        file = HERE/"native.json.gz"
        ledger = load(file)
        assert ledger["pins"] == locks
        locks[file.name] = digest(file)
        if stage == "exam":
            exam(out, locks, arms, panel, ledger)
        else:
            sets = {"roots": ledger["roots"], "prices": ledger["prices"]["16384"]}
            external(out, locks, sets, stage)
