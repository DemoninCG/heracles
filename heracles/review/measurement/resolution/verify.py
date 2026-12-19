"""Read-only replay of the M7 and M8 ledgers under the research guard."""
from collections import Counter
from pathlib import Path
import sys

import chess
import numpy as np

from panel import HERE, allocation, digest, load, pins, save
from searches import MODES, PANEL, cap
from screen import board, probe


def replay(moves, g, budgets):
    points, reason, turns = g
    assert len(moves) == 10 and len(turns) <= 400
    b = board(moves)
    for i, (m, cp, depth, n) in enumerate(turns):
        assert not b.outcome(claim_draw=True)
        assert 0 < n <= budgets[i % 2] and b.push_uci(m)
    end = b.outcome(claim_draw=True)
    if not end:
        assert reason == "CAP" and len(turns) == 400 and points == .5
    else:
        assert reason == end.termination.name
        assert points == (.5 if end.winner is None else int(end.winner))
    return len(turns)


def audit():
    badge = pins(HERE/"forecast.json.gz", HERE/"short.json.gz", HERE/"deep.json.gz", Path(__file__))
    f = load(HERE/"forecast.json.gz")
    assert all(digest(HERE/k) == v for k, v in f["pins"].items())
    ids, starts = allocation()
    panel = load(PANEL)
    assert ids[1088:2048] == [r[0] for r in (panel["fit"]+panel["forecast"])[::2]]
    records = load(HERE/"turns.json.gz")["turns"]
    labels = load(HERE/"native.json.gz")
    probes, children = 0, 0
    for i, (idx, _, h, *_) in enumerate(panel["forecast"]):
        b = board(h.split())
        assert h.split()[:10] == starts[idx]["moves"] and not b.outcome(claim_draw=True)
        for mode, (n, warm) in MODES.items():
            if i % 11 == 0:
                assert probe(h, n, bool(warm)) == records[mode]["X"][i][:4]
                probes += 1
            for k, turns in records[mode].items():
                t = turns[i]
                assert 0 < t[3] <= cap(k, n) and b.parse_uci(t[0])
                for m, _ in t[4:]:
                    assert b.parse_uci(m)
        if i % 11 == 0:
            assert probe(h, 16384) == labels["roots"][h]
            probes += 1
    # Recompute primary native gaps directly, independent of the vector reducer.
    for mode in ("cold", "warm"):
        p = labels["prices"]["16384"]
        for k in records[mode]:
            total = 0.
            for i, row in enumerate(panel["forecast"]):
                a, b = (records[mode][name][i][0] for name in (k, "X"))
                if a != b:
                    total += p[row[2]+" "+a][1]-p[row[2]+" "+b][1]
            assert abs(100*total/1280-f["methods"][mode+".16384"]["values"][k]) < 1e-10
    for i, (key, (cp, val, depth, n, kind)) in enumerate(p.items()):
        if kind == "rule":
            b = board(key.split())
            end = b.outcome(claim_draw=True)
            assert end and val == (.5 if end.winner is None else int(end.winner != b.turn))
        else:
            assert val == 1/(1+10**(cp/628))
            if i % 19 == 0:
                assert probe(key, 16384)[1:] == [cp, depth, n]
                children += 1
    # Verify that the stored instant grades actually follow from the weights.
    film = load(HERE/"film.json.gz")
    arms = load(HERE/"directions.json.gz")["arms"]
    for k, a in arms.items():
        delta = np.array(a["head"])-arms["X"]["head"]
        values = np.array(film["weights"])@delta.ravel()
        np.testing.assert_allclose(values, [f["methods"][m]["values"][k] for m in film["grades"]],
                                   atol=1e-8)
    totals = {}
    for stage, lo, hi in (("short", 2048, 3264), ("deep", 3264, 3328)):
        ledger = load(HERE/(stage+".json.gz"))
        assert ledger["pins"]["forecast.json.gz"] == badge["forecast.json.gz"]
        totals[stage] = Counter()
        for j, (a, b, idx, moves, pair) in enumerate(ledger["matches"], lo):
            assert ids[j] == idx and moves == starts[idx]["moves"]
            for g, colors in zip(pair, ((a, b), (b, a)), strict=True):
                budgets = [cap(k, ledger["count"]) for k in colors]
                totals[stage]["turns"] += replay(moves, g, budgets)
                totals[stage]["games"] += 1
        assert j+1 == hi
    print(totals, probes, children)
    return dict(pins=badge, totals=totals, root_replays=probes, child_replays=children)


if __name__ == "__main__":
    save(Path(sys.argv[1]), audit())
