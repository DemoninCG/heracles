"""Read-only verification of the stored game ledgers. Use caller/guard.py."""
from itertools import combinations
from pathlib import Path
import random
import tempfile

from arena import compile_menu
from games import HERE, load, preflight
from screen import board, probe, screen
from decks import key


def game(moves, recorded, cap=4096):
    white, reason, turns = recorded
    b = board(moves)
    assert len(turns) <= 400
    for m, score, depth, nodes in turns:
        assert not b.outcome(claim_draw=True) and 0 < nodes <= cap
        assert b.push_uci(m)
    end = b.outcome(claim_draw=True)
    if end is None:
        assert (reason, white, len(turns)) == ("CAP", .5, 400)
    else:
        assert end.termination.name == reason
        assert white == (.5 if end.winner is None else int(end.winner))
    return len(turns)


def audit():
    preflight("M4.md")
    cont = load(HERE/"continuations.json.gz")
    assert cont["cap"] == 4096
    m3 = sum(game(p.split(), g) for p, g in cont["games"].items())
    print("M3:", len(cont["games"]), "games,", m3, "turns", flush=True)
    f = load(HERE/"forecasts.json.gz")
    t = load(HERE/"tournament.json.gz")
    ids = list(range(3328))
    random.Random(321940).shuffle(ids)
    assert ids[:448] == [r[0] for r in f["roots"]]
    assert ids[448:1024] == [r[2] for r in t["matches"]]
    assert t["cap"] == f["cap"] == 4096
    arms = sorted(t["controls"])
    assert sorted(load(HERE/"menu.json.gz")["arms"]) == arms
    assert [(a, b) for a, b, *_ in t["matches"]] == [p for p in combinations(arms, 2) for _ in range(16)]
    seen = set()

    def opening(moves):
        for j in (6, 8, 10):
            k = key(board(moves[:j]))
            assert k not in seen
            seen.add(k)

    children = set()
    for idx, leg, history, cells in f["roots"]:
        opening(history.split())
        assert sorted(cells) == arms
        b = board(history.split())
        assert not b.outcome(claim_draw=True)
        assert probe(history, 4096, warm=True) == cells["X"]
        choices = {v[0] for v in cells.values()}
        for m in choices:
            assert b.parse_uci(m)
            if len(choices) > 1:
                children.add(history+" "+m)
    for prices in f["prices"].values():
        assert children == prices.keys()
        assert all(0 <= v[1] <= 1 for v in prices.values())
    for history, (s, p, d, n, tag) in f["prices"]["native"].items():
        if tag == "rule":
            outcome = board(history.split()).outcome(claim_draw=True)
            assert outcome is not None
            continue
        assert probe(history, 16384)[1:] == [s, d, n]
        assert p == 1/(1+10**(s/628))
    print("M4: matched", len(f["roots"]), "X decisions and", len(children), "native prices", flush=True)
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        test = "gain-"
        out = Path(tmp)/"screen.json.gz"
        _, probes, _ = compile_menu(Path(tmp), {test: load(HERE/"menu.json.gz")["arms"][test]}, True)
        screen(probes[test], out)
        assert load(out)["matches"] == [test]
    m4 = 0
    for a, b, idx, moves, pair in t["matches"]:
        assert len(moves) == 10 and len(pair) == 2
        opening(moves)
        m4 += sum(game(moves, g) for g in pair)
    assert len(seen) == 3072
    print("M4:", len(t["matches"])*2, "games,", m4, "turns,", len(seen), "distinct keys")


if __name__ == "__main__":
    audit()
