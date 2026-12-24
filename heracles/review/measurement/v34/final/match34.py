"""Play both reserved blocks as a single fixed 3.4 vs 3.3 cyclic 40/2 test."""
from collections import Counter
from contextlib import closing
import gzip
import hashlib
import json
import multiprocessing as mp
import subprocess as sp
import sys
from unittest.mock import patch

import chess

from engine34 import DATA, DISK, HERE, LAB, NAME, ORIGINAL, STOCK, digest, freeze, load

sys.path.insert(0, str(HERE.parent))
import lab
from v34 import bench, clock, stops
from decks import key

RT = clock.rt_match
OUT = lab.OUT/"final"
DISKS = (OUT/"Heracles-3.4.dsk", lab.RELEASE/"mac.dsk")
PROBES = (OUT/"probe", lab.OUT/"base/probe")
BLOCKS = ((28768, 29368), (32024, 32624))
TAG = "Heracles-3.4-vs-3.3"


def roots(lines):
    for line in lines:
        if line.startswith("+"):
            board.push_uci(line[1:])
            continue
        if not line.startswith("?"):
            board = chess.Board(line.lstrip("!"))
        if not line.startswith("!"):
            yield key(board)


def panel():
    fens = lab.book(0, 34700)
    prior = load(HERE.parent/"evidence/openings.json")
    panels = load(HERE.parents[1]/"w2/evidence/panels.json")
    assert prior["book"] == panels["book"] == digest(lab.BOOK) and not prior["overlap"]
    lines = {i: fens[i] for lo, hi in BLOCKS for i in range(lo, hi)}
    for deck in panels["decks"].values():
        assert lines.keys().isdisjoint(range(*deck["lines"]))
    counts = Counter(key(chess.Board(f)) for f in fens)
    selected = {key(chess.Board(f)) for f in lines.values()}
    assert len(counts) == prior["unique"] and len(lines) == len(selected) == 1200
    assert all(counts[k] == 1 for k in selected)
    assert all(f.split()[1] == "w" and f.split()[-1] == "9" for f in lines.values())
    design = load(LAB/"discovery/pilot/lanes/design.json")
    assert selected.isdisjoint(roots(design["lines"]))
    for _, _, suite, _ in bench.guest.check.suites():
        assert selected.isdisjoint(roots(suite))
    sha = hashlib.sha256("\n".join(lines.values()).encode()).hexdigest()
    assert sha == "21212fe653a24b215713559653f9393f1dd9022cf492dbcaca4d999cb833061b"
    return lines, sha


def pins(sha):
    engine = load(DATA/"engine.json")
    n1 = LAB/"soft/next/evidence"/(NAME+".json")
    assert digest(n1) == engine["qualification"]
    ref = load(n1)
    assert ref["passes"] and ref["jit"]["disk"] == engine["parent"] == ORIGINAL
    assert ref["runtime"]["eval_bytes"] == 262144 and ref["memory"]["tt"] == 2097152
    assert ref["memory"]["free_heap"] > 120*1024 and min(ref["jit"]["remaining"].values()) > 0
    assert max(ref["startup"].values()) <= 2400 and engine["free"] == 512
    assert engine["disk"] == digest(lab.OUT/"final-rebuild/Heracles-3.4.dsk") == DISK
    assert engine["patch"] == digest(DATA/"engine.patch.gz")
    old = load(HERE.parent/"evidence/R3.json")
    base = load(HERE.parent/"evidence/gate.json")["base"]
    hashes = [digest(d) for d in DISKS]
    assert hashes == [DISK, STOCK] and STOCK == old["disks"][1]
    assert [bench.application(d.parent) for d in DISKS] == [engine["application"], base["application"]]
    assert [digest(d.parent/"uci") for d in DISKS] == [engine["uci"], base["uci"]]
    assert digest(lab.OUT/"base/uci") == base["uci"]
    probes = [digest(p) for p in PROBES]
    assert probes == [engine["host"], load(HERE.parent/"evidence/R3-stops.json")["probes"][1]]
    cfg = dict(rom=digest(clock.mac_driver.ROM_DEFAULT), maxplus=digest(clock.mac_driver.MAXPLUS_DEFAULT),
               harness=digest(RT.__file__), driver=digest(clock.mac_driver.__file__),
               clock=digest(clock.__file__), period_rules=digest(clock.pairs.__file__), book=digest(lab.BOOK))
    assert all(old[k] == v for k, v in cfg.items())
    offsets = [clock.context_offset(d) for d in DISKS]
    assert offsets == [601492, old["context_offsets"][1]]
    return dict(name=TAG, engine=digest(DATA/"engine.json"), plan=digest(HERE/"plan.md"),
                disks=hashes, probes=probes, context_offsets=offsets, starts=sha, blocks=BLOCKS,
                period=RT.PERIOD, sprt=None, chess=chess.__version__, **cfg)


def check_disk():
    ref = load(LAB/"soft/next/evidence"/(NAME+".json"))
    output = sp.check_output([OUT/"uci", "perft"], text=True, stderr=sp.STDOUT)
    assert "11/11 passed" in output, output
    for core in ("jit", "interp"):
        with closing(clock.mac_driver.HeraclesMacWorker(str(DISKS[0]), core=core)) as worker:
            assert worker.tt_bytes == 2097152
            for fen, depth, expected in ref["memory"]["guest_perft"]:
                worker.set_fen(fen)
                assert worker.perft(depth)[0] == expected
        print(core, "3.4 boot, TT and perfts passed", flush=True)


def block(lo, hi, lines):
    path = OUT/f"clock-{lo}.jsonl"
    header = dict(name=TAG, disks=list(map(str, DISKS)), sha256=[DISK, STOCK], lines=[lo, hi],
                  period=432000, sprt=None)
    if path.exists():
        with path.open() as f:
            assert json.loads(next(f)) == header
    if not path.exists() or len(RT.rows_of(path)) != hi-lo:
        with patch.object(RT, "pair", clock.recorded_pair):
            RT.run(TAG, *DISKS, lo, hi, path)
    rows = RT.rows_of(path)
    assert sorted(rows) == list(range(lo, hi))
    assert len(path.read_bytes().splitlines()) == 1+hi-lo
    for i, row in rows.items():
        assert row["fen"] == lines[i] and [g["a_white"] for g in row["games"]] == [True, False]
        assert sum(g["a_score"] for g in row["games"]) == 2*row["y"]
    return rows


def replay(rows):
    tasks = ((row["line"], row["fen"], game, i, probe) for row in rows
             for game in row["games"] for i, probe in enumerate(PROBES))
    turns, games = [0, 0], [0, 0]
    with mp.Pool(12) as pool:
        for who, count in pool.imap_unordered(stops.play, tasks):
            turns[who] += count
            games[who] += 1
    assert games == [2400, 2400]
    return turns


def main():
    assert lab.guarded() == "mguard.py" and RT.PERIOD == 432000
    lines, sha = panel()
    config = pins(sha)
    freeze(DATA/"pins.json", config)
    check_disk()
    print("Pinned", TAG, config["disks"], len(lines), "pairs", sha, flush=True)
    records = {}
    for lo, hi in BLOCKS:
        records.update(block(lo, hi, lines))
    assert records.keys() == lines.keys() and pins(sha) == config
    rows = [records[k] for k in lines]
    path = OUT/"clock.jsonl"
    raw = "".join(json.dumps(record)+"\n" for record in [config, *rows]).encode()
    freeze(path, raw)
    result = RT.score(path)
    scores = Counter(g["a_score"] for row in rows for g in row["games"])
    result.update(wdl=[scores[s] for s in (1, .5, 0)], ledger=digest(path), pins=digest(DATA/"pins.json"),
                  audit=clock.review(rows))
    assert result["pairs"] == 1200 and scores.total() == 2400
    print("Clock and legality audit complete:", result, flush=True)
    turns = replay(rows)
    assert turns == [r["turns"] for r in result["audit"]] and pins(sha) == config
    assert digest(path) == result["ledger"]
    result["passed"] = result["ci95"][0] > 0 and not ({"ILLEGAL", "FLAG"} & result["ends"].keys())
    freeze(DATA/"clock.jsonl.gz", gzip.compress(raw, mtime=0))
    freeze(DATA/"stops.json", dict(turns=turns, probes=config["probes"], ledger=result["ledger"]))
    freeze(DATA/"clock.json", result)
    print("Host stops matched:", turns, "confirmed gain:", result["passed"], flush=True)


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit("usage: python -B match34.py")
    main()
