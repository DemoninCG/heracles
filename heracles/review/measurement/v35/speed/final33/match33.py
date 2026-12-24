#!/usr/bin/env python3
"""The 3.6 candidate vs released Heracles 3.3: 1,200 reversed pairs at cyclic 40/2 on Max Plus.

A copy of v36/match36.py (the planned 3.6 vs 3.5 release match) with 3.3 as the opponent, as the owner asked on 2026-12-24;
3.3's disk and probe are those of 3.5's release match (v35/final/match35.py). Same protocol: fresh guest boot per leg,
`--core jit --clock-scale 0.95`, 432,000 ticks per 40 moves, play from move 9 with eight moves counted, no book, pondering,
tablebases or adjudication; every turn logged, clock and legality audited, every game replayed through both host probes.

Starts: the first 1,200 lines in [0, 3000) passing the 3.5 match's start checks; no 3.6 experiment used these lines.

  python -B match33.py --dry-run      one pair end to end
  python -B match33.py                (under mguard)
"""
import argparse
from collections import Counter
from contextlib import closing
import gzip
import hashlib
import json
import multiprocessing as mp
from pathlib import Path
import struct
import subprocess as sp
import sys
from unittest.mock import patch

import chess
import chess.pgn

LAB = Path("/home/corban/heracles/heracles")
OUT = LAB / "build/fast35/final33"
EVID = LAB / "review/measurement/v35/speed/final33/evidence"

sys.path.insert(0, str(LAB / "review/measurement/v34"))
import lab  # noqa: E402
from v34 import bench, clock, stops  # noqa: E402
sys.path.insert(0, str(LAB / "trials"))
from decks import key  # noqa: E402

RT = clock.rt_match
DISKS = (OUT / "mac.dsk", lab.RELEASE / "mac.dsk")
PROBES = (OUT / "probe", lab.OUT / "base/probe")
EXPECTED_TT = {DISKS[0]: 1048576, DISKS[1]: 2097152}
V33_DISK_SHA = "1177d087c6a21ac1c3c4bd6ae21aacea798bf28c066339ebd17f3b87886f32fe"
V33_PROBE_SHA = "26be151777097448091e7b538809614919bc89d83b19b0d09b1d0cc85b9398f6"      # both as pinned by 3.5's release match
TAG = "Heracles-3.6-candidate-vs-3.3"
SPAN = (0, 3000)
N = 1200
WORKERS = int(__import__("os").environ.get("WORKERS", 6))   # rt_match.run() hardcodes Pool(12); the result does not depend on it
_Pool = mp.Pool


def limited_pool(_=None, *args, **kw):
    return _Pool(WORKERS, *args, **kw)

PERFT_GUEST = [
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", 3, 8902),
    ("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 3, 97862),
    ("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", 3, 2812),
]


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def roots(lines):
    board = None
    for line in lines:
        if line.startswith("+"):
            board.push_uci(line[1:])
            continue
        if not line.startswith("?"):
            board = chess.Board(line.lstrip("!"))
        if not line.startswith("!"):
            yield key(board)


def panel():
    """The first N eligible lines in SPAN, as contiguous blocks."""
    fens = lab.book(0, 34700)
    prior = json.loads((LAB / "review/measurement/v34/evidence/openings.json").read_text())
    panels = json.loads((LAB / "review/measurement/w2/evidence/panels.json").read_text())
    assert prior["book"] == panels["book"] == digest(lab.BOOK) and not prior["overlap"]
    decks = [range(*d["lines"]) for d in panels["decks"].values()]
    decks += [range(28768, 29368), range(32024, 32624)]           # 3.4 release blocks
    for lo, hi in ((29368, 29600), (30624, 31000), (32624, 33000), (34484, 34700)):
        decks.append(range(lo, hi))                               # 3.5 release blocks
    counts = Counter(key(chess.Board(f)) for f in fens)
    bad = set(roots(json.loads((LAB / "discovery/pilot/lanes/design.json").read_text())["lines"]))
    for _, _, suite, _ in bench.guest.check.suites():
        bad |= set(roots(suite))
    chosen = []
    for i in range(*SPAN):
        f = fens[i]
        k = key(chess.Board(f))
        if any(i in d for d in decks) or counts[k] != 1 or k in bad:
            continue
        if f.split()[1] != "w" or f.split()[-1] != "9":
            continue
        chosen.append(i)
        if len(chosen) == N:
            break
    assert len(chosen) == N
    lines = {i: fens[i] for i in chosen}
    blocks, start = [], chosen[0]
    for a, b in zip(chosen, chosen[1:] + [None]):
        if b != a + 1:
            blocks.append((start, a + 1))
            start = b
    sha = hashlib.sha256("\n".join(lines.values()).encode()).hexdigest()
    return lines, blocks, sha


def recorded_pair(task):
    """match35.recorded_pair with this match's disks."""
    _, fen, disks = task
    turns = []

    class Observer(RT.Guest):
        def start(self, fen_s):
            self.mac = clock.mac_driver.HeraclesMacWorker(str(self.disk), core="jit")
            assert self.mac.tt_bytes == EXPECTED_TT[Path(self.disk)], (self.disk, self.mac.tt_bytes)
            self.mac.reset_snapshot()
            self.mac.new_game()
            self.mac.set_fen(fen_s)

        def search(self, rem, done):
            r = super().search(rem, done)
            addr = self.mac.mb_addr
            value = int.from_bytes(self.mac._peek_bytes(addr + 0x28, 4), "big", signed=True)
            ctx = self.mac._peek_bytes(addr + clock.context_offset(Path(self.disk)), 44)
            depth, soft, hard, limit, book, _, _, _, _, nodes, stopped = struct.unpack(">11I", ctx)
            assert (soft, hard) == clock.pairs.limits(rem, done) and depth == limit == book == 0
            assert nodes == (r["nodes"] & ~63) and stopped in (0, 1)
            assert not stopped or (nodes == r["nodes"] and r["ticks"] >= hard)
            turns.append([disks.index(self.disk), rem, done, r["move"], r["depth"],
                          r["nodes"], r["ticks"], r["debit"], value, stopped])
            return r

    with patch.object(RT, "Guest", Observer):
        row = clock.original_pair(task)
    row["fen"] = fen
    for g in row["games"]:
        n = g["plies"] + int(g["end"] in ("ILLEGAL", "FLAG"))
        g["turns"], turns = turns[:n], turns[n:]
    assert not turns
    return row


def pins(sha, blocks):
    eng = json.loads((EVID / "engine.json").read_text())
    assert digest(DISKS[0]) == eng["disk"] and digest(DISKS[1]) == V33_DISK_SHA
    assert digest(PROBES[0]) == eng["probe"] and digest(PROBES[1]) == V33_PROBE_SHA
    offsets = [clock.context_offset(d) for d in DISKS]
    assert offsets[0] == eng["context_offset"]
    return dict(name=TAG, engine=digest(EVID / "engine.json"), disks=[eng["disk"], V33_DISK_SHA],
                probes=[eng["probe"], V33_PROBE_SHA], expected_tt=[1048576, 2097152],
                context_offsets=offsets, starts=sha, blocks=blocks, period=RT.PERIOD, sprt=None,
                chess=chess.__version__, rom=digest(clock.mac_driver.ROM_DEFAULT),
                maxplus=digest(clock.mac_driver.MAXPLUS_DEFAULT), harness=digest(RT.__file__),
                driver=digest(clock.mac_driver.__file__), clock=digest(clock.__file__),
                period_rules=digest(clock.pairs.__file__), book=digest(lab.BOOK))


def check_disks():
    for d in DISKS:
        for core in ("jit", "interp"):
            with closing(clock.mac_driver.HeraclesMacWorker(str(d), core=core)) as w:
                assert w.tt_bytes == EXPECTED_TT[d]
                for fen, depth, n in PERFT_GUEST:
                    w.set_fen(fen)
                    assert w.perft(depth)[0] == n
    print("  both disks: hash table size and 3/3 guest perfts on jit and interp", flush=True)


def run_block(lo, hi, lines):
    path = OUT / f"clock-{lo}.jsonl"
    header = dict(name=TAG, disks=list(map(str, DISKS)), sha256=[digest(DISKS[0]), V33_DISK_SHA],
                  lines=[lo, hi], period=432000, sprt=None)
    if path.exists():
        with path.open() as f:
            assert json.loads(next(f)) == header
    if not path.exists() or len(RT.rows_of(path)) != hi - lo:
        with patch.object(RT, "pair", recorded_pair), patch.object(RT.mp, "Pool", limited_pool):
            RT.run(TAG, *DISKS, lo, hi, path)
    rows = RT.rows_of(path)
    assert sorted(rows) == list(range(lo, hi))
    for i, row in rows.items():
        assert row["fen"] == lines[i] and [g["a_white"] for g in row["games"]] == [True, False]
        assert sum(g["a_score"] for g in row["games"]) == 2 * row["y"]
    return rows


def replay(rows):
    tasks = ((row["line"], row["fen"], game, i, probe) for row in rows
             for game in row["games"] for i, probe in enumerate(PROBES))
    turns, games = [0, 0], [0, 0]
    with _Pool(WORKERS) as pool:
        for who, count in pool.imap_unordered(stops.play, tasks):
            turns[who] += count
            games[who] += 1
    assert games == [2 * len(rows), 2 * len(rows)]
    return turns


def export_pgn(rows, path):
    with path.open("w") as fh:
        for row in rows:
            for g in row["games"]:
                game = chess.pgn.Game()
                game.headers["Event"] = "Heracles 3.6 candidate vs 3.3 Cyclic 40/2 (Max Plus 68000)"
                game.headers["Site"] = "Max Plus (Mac Plus 7.8336 MHz, clock-scale 0.95)"
                game.headers["Round"] = f"{row['line']}.{'1' if g['a_white'] else '2'}"
                game.headers["White"] = "Heracles 3.6 candidate" if g["a_white"] else "Heracles 3.3"
                game.headers["Black"] = "Heracles 3.3" if g["a_white"] else "Heracles 3.6 candidate"
                game.headers["SetUp"] = "1"
                game.headers["FEN"] = row["fen"]
                w = g["a_score"] if g["a_white"] else 1.0 - g["a_score"]
                game.headers["Result"] = "1-0" if w == 1.0 else ("0-1" if w == 0.0 else "1/2-1/2")
                game.headers["Termination"] = g["end"]
                node = game
                for t in g["turns"]:
                    node = node.add_variation(chess.Move.from_uci(t[3]))
                print(game, file=fh)
                print(file=fh)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    lines, blocks, sha = panel()
    config = pins(sha, blocks)
    if args.dry_run:
        check_disks()
        line0 = blocks[0][0]
        row = recorded_pair((line0, lines[line0], DISKS))
        aud = clock.review([row])
        turns = replay([row])
        assert turns == [r["turns"] for r in aud], (turns, aud)
        print(f"DRY RUN PASSED line={line0} y={row['y']} ends={[g['end'] for g in row['games']]} "
              f"plies={[g['plies'] for g in row['games']]} blocks={blocks}", flush=True)
        return
    assert lab.guarded() == "mguard.py" and RT.PERIOD == 432000
    EVID.mkdir(parents=True, exist_ok=True)
    (EVID / "pins.json").write_text(json.dumps(config, indent=2) + "\n")
    check_disks()
    records = {}
    for lo, hi in blocks:
        records.update(run_block(lo, hi, lines))
    assert records.keys() == lines.keys() and pins(sha, blocks) == config
    rows = [records[k] for k in lines]
    path = OUT / "clock.jsonl"
    raw = "".join(json.dumps(r) + "\n" for r in [config, *rows]).encode()
    path.write_bytes(raw)
    result = RT.score(path)
    scores = Counter(g["a_score"] for row in rows for g in row["games"])
    result.update(wdl=[scores[s] for s in (1, 0.5, 0)], ledger=digest(path),
                  pins=digest(EVID / "pins.json"), audit=clock.review(rows))
    assert result["pairs"] == N and sum(scores.values()) == 2 * N
    turns = replay(rows)
    assert turns == [r["turns"] for r in result["audit"]] and pins(sha, blocks) == config
    result["clean"] = not ({"ILLEGAL", "FLAG"} & result["ends"].keys())
    (EVID / "clock.jsonl.gz").write_bytes(gzip.compress(raw, mtime=0))
    (EVID / "stops.json").write_text(json.dumps(dict(turns=turns, probes=config["probes"], ledger=result["ledger"]), indent=2) + "\n")
    (EVID / "clock.json").write_text(json.dumps(result, indent=2) + "\n")
    export_pgn(rows, OUT / "Heracles-3.6-candidate-vs-3.3.pgn")
    print(f"DONE: replay matched {turns} turns; Elo {result['elo']} {result['ci95']}; clean={result['clean']}", flush=True)


if __name__ == "__main__":
    main()
