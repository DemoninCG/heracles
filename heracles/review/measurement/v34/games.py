"""Fixed-size, paired host screens of two fixed builds. One ledger line per pair."""
from collections import Counter
from contextlib import closing
import json
import multiprocessing as mp
import os
from pathlib import Path
import sys
import time

from lab import BOOK, OUT, TUNE_DIR, book, digest, guarded, make

sys.path.insert(0, str(TUNE_DIR))
import match
from sprt import elo_ci

DESIGNS = {
    "C1": ("full", "base", 98304, 26000, 26768),
    "C3a": ("exactq", "full", 16384, 16000, 16384),
    "C3b": ("exactq", "base", 16384, 16000, 16384),
    "C3c": ("main", "full", 16384, 16000, 16384),
    "C3d": ("main", "base", 16384, 16000, 16384),
    "Q2": ("q32", "base", 98304, 16400, 16784),
    "C4": ("np", "fast", 16384, 15400, 15912),
    "N1a": ("refresh", "older", 16384, 14000, 14512),
    "N1b": ("older", "base", 16384, 14000, 14512),
    "N1c": ("refresh", "base", 16384, 14000, 14512),
    "N2a": ("taper", "older", 16384, 14000, 14512),
    "N2b": ("taper", "base", 16384, 14000, 14512),
    "N3a": ("pst", "base", 16384, 17000, 17512),
    "N3b": ("blend", "scale", 16384, 17000, 17512),
    "N3c": ("scale", "base", 16384, 17000, 17512),
    "N3d": ("blend", "base", 16384, 17000, 17512),
    "N4": ("big10", "base", 16384, 12000, 12512),
    "D-tuned": ("tuned", "base", 98304, 10100, 10612),
    **{"D-"+name: (name, "base", 98304, 11000, 11512)
       for name in ("older", "refresh", "taper", "big10", "blend", "scale", "pst", "main", "exactq", "np")},
}


def spec(design):
    if design == "I1":
        name = json.loads((OUT/"I1/choice.json").read_text())["player"]
        assert name and name != "base"
        return name, "base", 98304, 18500, 19268
    return DESIGNS[design]


def pair(args):
    line, fen, test, base, nodes = args
    legs = []
    for reverse in (False, True):
        # The fixed engine's ucinewgame does not clear the eval cache.
        with closing(match.Engine(test)) as a, closing(match.Engine(base)) as b:
            score, plies, why = match.play(b, a, fen, nodes) if reverse else match.play(a, b, fen, nodes)
            legs.append([1-score if reverse else score, plies, why])
    return [line, *legs]


def analyze(path, design):
    test, base, nodes, lo, hi = spec(design) if isinstance(design, str) else design
    rows = [json.loads(s) for s in path.read_text().splitlines()]
    assert sorted(r[0] for r in rows) == list(range(lo, hi))
    games = [g for _, *legs in rows for g in legs]
    penta = [0]*5
    for _, a, b in rows:
        penta[int(2*(a[0]+b[0]))] += 1
    elo, low, high, score = elo_ci(penta)
    return dict(test=test, base=base, nodes=nodes, lines=[lo, hi], pairs=len(rows),
                wdl=[sum(g[0] == s for g in games) for s in (1, .5, 0)], penta=penta,
                reasons=Counter(g[2] for g in games), plies=sum(g[1] for g in games),
                score=round(score, 5), elo=round(elo, 2), ci95=[round(low, 2), round(high, 2)])


def run(design):
    guarded()
    test, base, nodes, lo, hi = spec(design)
    gate = json.loads((OUT/"gate.json").read_text())
    assert gate["book"] == digest(BOOK) and match.SYZYGY.is_dir()
    for name in (test, base):
        if not (OUT/name).exists() and name in ("scale", "blend", "pst"):
            make(name, mac=False)
    pins = {name: digest(OUT/name/"uci") for name in (test, base)}
    for name, sha in pins.items():
        assert json.loads((OUT/name/"manifest.json").read_text())["uci"] == sha
        if name in gate:
            assert gate[name]["identical"] and gate[name]["uci"] == sha
    config = dict(book=gate["book"], engines=pins, design=spec(design), match=digest(Path(match.__file__)))
    folder = OUT/design
    folder.mkdir(exist_ok=True)
    pin = folder/"design.json"
    path = folder/"pairs.jsonl"
    if not pin.exists():
        pin.write_text(json.dumps(config, indent=2)+"\n")
    assert json.loads(pin.read_text()) == dict(config, design=list(config["design"]))
    done = [json.loads(s)[0] for s in path.read_text().splitlines()] if path.exists() else []
    assert done == list(range(lo, lo+len(done)))
    tasks = [(i, fen, OUT/test/"uci", OUT/base/"uci", nodes)
             for i, fen in enumerate(book(lo+len(done), hi), lo+len(done))]
    tic, monitor = time.monotonic(), os.getppid()
    with mp.Pool(12) as pool, path.open("a", buffering=1) as ledger:
        if tasks:
            a, b = pool.map(pair, [tasks[0]]*2)
            assert a == b
        for i, row in enumerate(pool.imap(pair, tasks), 1):
            assert os.getppid() == monitor
            print(json.dumps(row), file=ledger)
            if i % 128 == 0:
                print(design, i, "/", len(tasks), round(time.monotonic()-tic), "s", flush=True)
    result = analyze(path, design)
    result.update(config, ledger=digest(path))
    (folder/"result.json").write_text(json.dumps(result, indent=2)+"\n")
    print(result, flush=True)


if __name__ == "__main__":
    for design in sys.argv[1:]:
        run(design)
