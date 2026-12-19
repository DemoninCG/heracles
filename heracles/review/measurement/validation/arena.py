"""M4: force a disjoint panel, publish predictions, then play a round robin."""
from itertools import combinations
from pathlib import Path
import gzip
import json
import random
import shutil
import subprocess as sp
import sys
import tempfile
import time

import chess
import chess.engine
import numpy as np

from games import (CONTROL, HERE, PROBE, SOURCE, check, choose, digest, load, play,
                   players, preflight, push, save, start)
from ranking import forecasts

sys.path.insert(0, str(HERE.parent))
from collect import ENGINES, grade
from decks import key as opening_key
from integer import export

CAP = 4096
MENU = HERE/"menu.json.gz"
OPENINGS = CONTROL/"evidence/openings.json.gz"
ARCHIVE = CONTROL/"evidence/fresh-L.jsonl.gz"
STANDALONE = HERE.parents[2]/"trials/probe.c"


def allocation():
    assert digest(OPENINGS) == "b2cf479380d0bd3b402158c8c25658957a60c8bb502fb469eeea04bae74ad6dc"
    assert digest(ARCHIVE) == "ba9e3f431641fd695f18df62b4816d2d5d4fb0b558692481d22fc023ead20ee3"
    openings = load(OPENINGS)["rows"]
    rng = random.Random(321940)
    ids = list(range(3328))
    rng.shuffle(ids)
    seen = set()
    for i in ids[:1024]:
        b = chess.Board()
        for j, m in enumerate(openings[i]["moves"], 1):
            assert b.push_uci(m)
            if j in (6, 8, 10):
                key = opening_key(b)
                assert key == openings[i]["keys"][j//2-3] and key not in seen
                seen.add(key)
    assert len(seen) == 3072
    with gzip.open(ARCHIVE) as stream:
        wanted = set(ids[:448])
        past = {i: json.loads(line) for i, line in enumerate(stream) if i in wanted}
    panel = []
    for i in ids[:448]:
        assert past[i]["idx"] == i and past[i]["prefix"] == openings[i]["moves"]
        leg = rng.randrange(2)
        turns = past[i]["games"][leg]["turns"]
        moves = past[i]["prefix"] + [t[0] for t in turns[:rng.randrange(len(turns))]]
        panel.append((i, leg, moves))
    return panel, [[i, openings[i]["moves"]] for i in ids[448:1024]]


def compile_menu(folder, arms, standalone):
    text = (SOURCE/"nnue_data.h").read_text()
    seats, probes, hashes = {}, {}, {}
    for k, v in sorted(arms.items()):
        d = folder/k
        d.mkdir()
        p = np.array(v["head"])
        for f in ("engine_unity.c", "nnue.c"):
            shutil.copyfile(SOURCE/f, d/f)
        (d/"nnue_data.h").write_text(export(text, p[:, 1:], p[:, 0]))
        seats[k] = players(d, includes=("-I", str(d)))
        hashes[k] = digest(d/"white.so")
        if k == "X":
            probes[k] = PROBE
        elif standalone:
            probes[k] = d/"probe"
            sp.run(["gcc", "-O3", "-std=c99", "-DRELEASE_PROBE", "-I", str(d),
                    "-I", str(SOURCE), str(STANDALONE), "-o", str(probes[k])], check=True)
    assert len(set(hashes.values())) == len(arms)
    return seats, probes, hashes


def submissions(panel, seats):
    roots, tasks = [], set()
    warm = 0
    for i, leg, moves in panel:
        cells = {}
        for k, (seat, _) in seats.items():
            first = max(10+(len(moves) % 2), len(moves)-4)
            b = start([seat], moves[:first])
            for j in range(first, len(moves)):
                if (len(moves)-j) % 2 == 0:
                    move = choose(seat, CAP)
                    assert b.parse_uci(move[0])
                    warm += move[3]
                push(b, [seat], moves[j])
            cells[k] = choose(seat, CAP)
            assert b.parse_uci(cells[k][0])
        prefix = " ".join(moves)
        choices = {v[0] for v in cells.values()}
        if len(choices) > 1:
            tasks.update(prefix+" "+m for m in choices)
        roots.append([i, leg, prefix, cells])
    return roots, sorted(tasks), warm


def native(seat, key):
    b = start([seat], key.split())
    done = b.outcome(claim_draw=True)
    if done:
        u = .5 if done.winner is None else int(done.winner != b.turn)
        return [None, u, 0, 0, "rule"]
    m, cp, depth, count = choose(seat, 16384)
    assert b.parse_uci(m)
    return [cp, 1/(1+10**(cp/628)), depth, count, "logistic"]


def predict(folder, out, pins, arms, panel):
    start_time = time.monotonic()
    seats, _, hashes = compile_menu(folder, arms, False)
    seconds = {"build": round(time.monotonic()-start_time, 2)}
    start_time = time.monotonic()
    roots, tasks, warm = submissions(panel, seats)
    seconds["panel"] = round(time.monotonic()-start_time, 2)
    print(len(roots), "positions,", len(tasks), "distinct children per judge", flush=True)
    start_time = time.monotonic()
    prices = {"native": {m: native(seats["X"][0], m) for m in tasks}}
    seconds["native"] = round(time.monotonic()-start_time, 2)
    for who, depth in (("sf", 15), ("pat", 12)):
        start_time = time.monotonic()
        with chess.engine.SimpleEngine.popen_uci(str(ENGINES[who]), timeout=300) as engine:
            engine.configure({"Threads": 1, "Hash": 8, **({"UCI_ShowWDL": True} if who == "sf" else {})})
            prices[who] = {m: grade(engine, m, who, depth) for m in tasks}
        seconds[who] = round(time.monotonic()-start_time, 2)
    save(out, dict(pins=pins, builds=hashes, cap=CAP, seconds=seconds, warm_nodes=warm,
                   chess=chess.__version__, roots=roots, prices=prices, scores=forecasts(arms, roots, prices)))


def tournament(folder, out, pins, arms, fixtures, predictions):
    frozen = digest(predictions)
    panel = load(predictions)
    assert panel["pins"] == pins and panel["cap"] == CAP
    assert panel["scores"] == forecasts(arms, panel["roots"], panel["prices"])
    tic = time.monotonic()
    seats, probes, hashes = compile_menu(folder, arms, True)
    assert hashes == panel["builds"]
    controls, matches, replayed = {}, [], 0
    for k, (a, b) in seats.items():
        moves = panel["roots"][0][2].split()[:10]
        g = play((a, b), moves, CAP)
        assert play((b, a), moves, CAP) == g
        controls[k] = g
    for index, (a, b) in enumerate(combinations(sorted(arms), 2)):
        for j in range(16):
            idx, moves = fixtures[index*16+j]
            pair = []
            for w, z in ((a, b), (b, a)):
                g = play((seats[w][0], seats[z][1]), moves, CAP)
                if j == 0:
                    for color, k in enumerate((w, z)):
                        replayed += check(moves, g, CAP, color, probes[k])
                pair.append(g)
            matches.append([a, b, idx, moves, pair])
    assert digest(predictions) == frozen
    save(out, dict(pins=pins, predictions=frozen, cap=CAP, controls=controls, matches=matches,
                   replayed=replayed, seconds=round(time.monotonic()-tic, 2)))


def run(stage, predictions, games):
    pins = preflight("M4.md")
    for file in (Path(__file__), HERE/"ranking.py", MENU, OPENINGS, ARCHIVE, STANDALONE,
                 HERE.parent/"collect.py", STANDALONE.parent/"integer.py"):
        pins[file.name] = digest(file)
    menu = load(MENU)
    for key in ("M4.md", "manifest.json", "games.py"):
        assert menu["pins"][key] == pins[key]
    versions = load(STANDALONE.parent/"golden/matches.json")["teachers"]["versions"]
    for who in ("sf", "pat"):
        pins[who] = digest(ENGINES[who])
        assert pins[who] == versions[who]
    panel, fixtures = allocation()
    assert stage in ("predict", "play", "both") and not games.exists()
    if stage in ("predict", "both"):
        assert not predictions.exists()
        with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
            predict(Path(tmp), predictions, pins, menu["arms"], panel)
    if stage in ("play", "both"):
        with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
            tournament(Path(tmp), games, pins, menu["arms"], fixtures, predictions)


if __name__ == "__main__":
    run(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))
