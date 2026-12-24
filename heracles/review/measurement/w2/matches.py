"""Paired I1 transfer and two-seed adjacent-width trials. See plan.md."""
import json
import multiprocessing as mp
import os
import sys
import time

from wide import I1, OUT, V34, digest, guarded, lab, load, prepare, save
from v34 import games

DECKS = {"transfer": (98304, 20000, 20768), "screen": (16384, 21000, 21512),
         "confirm": (98304, 22000, 23024), "w112": (98304, 29600, 30624),
         "w128": (98304, 31000, 32024)}
COMPARISONS = ((80, 64), (96, 80), (96, 64))


def players(width):
    paths = []
    for seed in (1, 2):
        net = f"W{width}_s{seed}"
        name = prepare(net, "loop" if net == "W64_s2" else "host")
        folder = OUT/name
        gate = load(folder/"gate.json")
        assert gate["identical"] and gate["uci"] == digest(folder/"uci")
        paths.append(folder/"uci")
    return paths


def run(stage, test, base, a, b, workers):
    nodes, lo, hi = DECKS[stage]
    name = f"{stage}-{test}-{base}"
    dest = OUT/name
    dest.mkdir(exist_ok=True)
    book = digest(lab.BOOK)
    assert book == load(V34/"gate.json")["book"] and games.match.SYZYGY.is_dir()
    pins = dict(book=book, engines={exe.parent.name: digest(exe) for exe in a+b},
                match=digest(games.match.__file__), pair=digest(games.__file__),
                design=[test, base, nodes, lo, hi], seats=[[x.parent.name for x in side] for side in (a, b)])
    config, ledger = dest/"design.json", dest/"pairs.jsonl"
    if not config.exists():
        assert not ledger.exists()
        save(config, pins)
    assert load(config) == pins
    rows = list(map(json.loads, ledger.read_text().splitlines())) if ledger.exists() else []
    assert len(rows) <= hi-lo and [r[0] for r in rows] == list(range(lo, lo+len(rows)))
    start = lo+len(rows)
    todo = [(i, fen, a[i % len(a)], b[(i//2) % len(b)], nodes)
            for i, fen in enumerate(lab.book(start, hi), start)]
    tic, parent = time.monotonic(), os.getppid()
    if todo:
        with mp.Pool(workers) as pool, ledger.open("a", buffering=1) as out:
            first, second = pool.map(games.pair, [todo[0]]*2)
            assert first == second
            for i, row in enumerate(pool.imap(games.pair, todo), 1):
                assert os.getppid() == parent and row[0] == start+i-1
                assert all(g[2] not in ("flag", "illegal") for g in row[1:])
                print(json.dumps(row), file=out)
                if i % 128 == 0:
                    print(name, i, "/", len(todo), round(time.monotonic()-tic), "s", flush=True)
    result = games.analyze(ledger, pins["design"])
    result.update(pins, ledger=digest(ledger))
    if len(a) == len(b) == 2:
        rows = list(map(json.loads, ledger.read_text().splitlines()))
        split = {}
        for s in range(4):
            penta = [0]*5
            for line, u, v in rows:
                if line % 4 == s:
                    penta[int(2*(u[0]+v[0]))] += 1
            assert sum(penta) == (hi-lo)//4
            elo, low, high, _ = games.elo_ci(penta)
            split[f"{1+s%2}:{1+s//2}"] = dict(penta=penta, elo=round(elo, 2), ci95=[round(low, 2), round(high, 2)])
        result["seeds"] = split
    save(dest/"result.json", result)
    print(name, result["wdl"], result["elo"], result["ci95"], flush=True)
    return result


def transfer(workers):
    assert guarded() == "mguard.py"
    new = OUT/"W64_s2-loop"
    old = lab.OUT/"integrated"
    gate = load(new/"gate.json")
    assert gate["identical"] and gate["searches"] == 199
    assert gate["uci"] == digest(new/"uci") and I1["uci"] == digest(old/"uci")
    return run("transfer", "H64", "I1", [new/"uci"], [old/"uci"], workers)


def widths(workers, screen_only=False):
    assert guarded() == "mguard.py"
    binaries = {h: players(h) for h in (64, 80, 96)}
    from archive import ledger, models
    models(binaries)
    screens = {}
    for a, b in COMPARISONS:
        screens[a, b] = run("screen", f"H{a}", f"H{b}", binaries[a], binaries[b], workers)
        ledger(f"screen-H{a}-H{b}")
    if screen_only:
        return
    for a, b in COMPARISONS:
        price = 12*(a-b)//16
        if screens[a, b]["ci95"][1] <= price:
            print("Stopped at screen:", a, b, flush=True)
            if a-b == 16:
                break
            continue
        result = run("confirm", f"H{a}", f"H{b}", binaries[a], binaries[b], workers)
        ledger(f"confirm-H{a}-H{b}")
        if a-b == 16 and result["elo"] < price:
            print("Stopped at 98k:", a, b, flush=True)
            break


if __name__ == "__main__":
    workers = int(sys.argv[2]) if len(sys.argv) == 3 else 12
    assert 1 <= workers <= 12
    if sys.argv[1] == "screens":
        widths(workers, screen_only=True)
    else:
        {"transfer": transfer, "widths": widths}[sys.argv[1]](workers)
