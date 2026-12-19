"""Play the locked, disjoint M8 schedule, with fresh state every leg."""
from collections import Counter
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
from time import monotonic

import chess

from searches import (ABLATE, EXTRA, HERE, OLD, PANEL, cap, compile_seats, digest,
                      forced, inputs, load, save, setup, source)
from games import PROBE, SOURCE, check, choose, push, start
from integer import export
from panel import allocation
from screen import probe

STANDALONE = OLD.parents[2]/"trials/probe.c"
FORECAST = HERE/"forecast.json.gz"


def schedule(stage, arms):
    names = sorted(k[:-1] for k in arms if k.endswith("+"))
    assert len(names) == 8
    if stage == "short":
        return [(k, "X", 48) for k in sorted(arms) if k != "X"] + [
            (k+"+", k+"-", 32) for k in names] + [(k, "X", 48) for k in EXTRA]
    assert stage == "deep"
    return [(k+"+", k+"-", 8) for k in names]


def independent(folder, k, arms):
    if k == "X" or k in ("half", "more"):
        return PROBE
    d = folder/("probe-"+k)
    d.mkdir()
    source(d, k)
    if k not in ABLATE:
        import numpy as np
        p = np.array(arms[k]["head"])
        shutil.copyfile(SOURCE/"nnue.c", d/"nnue.c")
        text = export((SOURCE/"nnue_data.h").read_text(), p[:, 1:], p[:, 0])
        (d/"nnue_data.h").write_text(text)
    sp.run(["gcc", "-O3", "-std=c99", "-DRELEASE_PROBE", "-I", str(d),
            "-I", str(SOURCE), str(STANDALONE), "-o", str(d/"probe")], check=True)
    return d/"probe"


def play(seats, moves, caps):
    b = start(seats, moves)
    turns = []
    while True:
        end = b.outcome(claim_draw=True)
        if end:
            return [.5 if end.winner is None else int(end.winner), end.termination.name, turns]
        if len(turns) == 400:
            return [.5, "CAP", turns]
        side = int(not b.turn)
        t = choose(seats[side], caps[side])
        assert 0 < t[3] <= caps[side]
        push(b, seats, t[0])
        turns.append(t)


def parity(seats, arms, probes):
    sample = load(PANEL)["forecast"]
    recorded = load(HERE/"turns.json.gz")["turns"]
    checks = 0
    for k in (*arms, *EXTRA):
        for mode, n, warm in (("flash", 512, 0), ("cold", 2048, 0), ("warm", 4096, 2)):
            for i in range(0, len(sample), 128):
                h = sample[i][2]
                x = probe(h, cap(k, n), bool(warm), probes[k])
                assert x == recorded[mode][k][i][:4]
                for seat in (0, 1):
                    s = setup(seats, arms, k, seat)
                    r, _ = forced(s, [m.encode() for m in h.split()], cap(k, n), warm)
                    assert r == recorded[mode][k][i]
                checks += 1
    return checks


def run(folder, stage, dest):
    assert not dest.exists()
    badge, arms = inputs(STANDALONE, HERE/"M8.md", Path(__file__), FORECAST)
    lock = load(FORECAST)
    assert all(digest(HERE/k) == v for k, v in lock["pins"].items())
    assert lock[stage] == [list(x) for x in schedule(stage, arms)]
    ids, starts = allocation()
    lo, hi, n = (2048, 3264, 2048) if stage == "short" else (3264, 3328, 98304)
    tic = monotonic()
    seats, builds = compile_seats(folder)
    assert builds == load(HERE/"turns.json.gz")["builds"]
    players = sorted(set(k for a, b, _ in lock[stage] for k in (a, b)))
    probes = {k: independent(folder, k, arms) for k in players}
    parity_checks = 0
    if stage == "short":
        parity_checks = parity(seats, arms, probes)
        witness = starts[ids[1408]]["moves"]
        for k in players:
            pair = tuple(setup(seats, arms, k, seat) for seat in (0, 1))
            limits = (cap(k, n),)*2
            assert play(pair, witness, limits) == play(pair[::-1], witness, limits)
    print(stage, "standalone and reset checks passed", flush=True)
    prep = monotonic()-tic
    replayed = 0
    matches, seconds = [], 0
    for a, b, count in lock[stage]:
        for j in range(count):
            i = ids[lo+len(matches)]
            moves = starts[i]["moves"]
            pair = []
            for colors in ((a, b), (b, a)):
                t0 = monotonic()
                live = [setup(seats, arms, k, c) for c, k in enumerate(colors)]
                limits = [cap(k, n) for k in colors]
                g = play(live, moves, limits)
                seconds += monotonic()-t0
                if j == 0:
                    for c, k in enumerate(colors):
                        replayed += check(moves, g, limits[c], c, probes[k])
                pair.append(g)
            matches.append([a, b, i, moves, pair])
    assert len(matches) == hi-lo and digest(FORECAST) == badge[FORECAST.name]
    print("game seconds", seconds, "endings", Counter(g[1] for *_, p in matches for g in p))
    save(dest, dict(stage=stage, pins=badge, builds=builds, chess=chess.__version__,
                    count=n, replayed=replayed, parity=parity_checks, matches=matches,
                    preparation=prep, seconds=seconds, total=monotonic()-tic))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        run(Path(tmp), sys.argv[1], Path(sys.argv[2]))
