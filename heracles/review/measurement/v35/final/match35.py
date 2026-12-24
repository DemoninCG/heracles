#!/usr/bin/env python3
"""Heracles 3.5 vs Released Heracles 3.3 — 1,200-Pair (2,400-Game) Cyclic 40/2 Max Plus Match.

Exact audited methodology matching `heracles/review/measurement/v34/final/match34.py`:
  - 1,200 completely untouched, unique, white-to-move move-9 openings from `Mac-later`:
      BLOCKS = ((29368, 29600), (30624, 31000), (32624, 33000), (34484, 34700))
      (232 + 376 + 376 + 216 = 1,200 pairs = 2,400 games, zero overlap with any prior match!)
  - Cyclic 40 moves in 2 hours (PERIOD = 432,000 ticks at 60 Hz), fresh guest boot per leg,
    Max Plus `--core jit --clock-scale 0.95`, no book, no pondering, no score adjudication.
  - Per-disk TT verification: 1,048,576 B (1.0 MiB) for Heracles 3.5, 2,097,152 B (2.0 MiB) for 3.3.
  - Logs every single turn (`rem, done, move, depth, nodes, ticks, debit, value, stopped`),
    reconstructs every clock balance & legal move via `clock.review`, replays ALL 2,400 games
    through both host C `probe` binaries via `stops.play`, and exports `Heracles-3.5-vs-3.3.pgn`!
"""
import argparse
from collections import Counter
from contextlib import closing
import gzip
import hashlib
import json
import math
import multiprocessing as mp
from pathlib import Path
import struct
import subprocess as sp
import sys
from unittest.mock import patch

import chess
import chess.pgn

LAB = Path("/home/corban/heracles/heracles")
OUT = LAB / "build/v35/final"
EVID = LAB / "review/measurement/v35/final/evidence"

sys.path.insert(0, str(LAB / "review/measurement/v34"))
import lab  # noqa: E402
from v34 import bench, clock, stops  # noqa: E402
sys.path.insert(0, str(LAB / "trials"))
from decks import key  # noqa: E402

RT = clock.rt_match
DISKS = (OUT / "Heracles-3.5.dsk", lab.RELEASE / "mac.dsk")
PROBES = (OUT / "probe", lab.OUT / "base/probe")
EXPECTED_TT = {DISKS[0]: 1048576, DISKS[1]: 2097152}
STOCK_33_SHA = "1177d087c6a21ac1c3c4bd6ae21aacea798bf28c066339ebd17f3b87886f32fe"
BLOCKS = ((29368, 29600), (30624, 31000), (32624, 33000), (34484, 34700))
TAG = "Heracles-3.5-vs-3.3"

PERFT_GUEST = [
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", 3, 8902),
    ("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 3, 97862),
    ("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", 3, 2812),
]


def digest(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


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
    prior = json.loads((LAB / "review/measurement/v34/evidence/openings.json").read_text())
    panels = json.loads((LAB / "review/measurement/w2/evidence/panels.json").read_text())
    assert prior["book"] == panels["book"] == digest(lab.BOOK) and not prior["overlap"]
    lines = {i: fens[i] for lo, hi in BLOCKS for i in range(lo, hi)}
    for deck in panels["decks"].values():
        assert lines.keys().isdisjoint(range(*deck["lines"]))
    for lo34, hi34 in ((28768, 29368), (32024, 32624)):
        assert lines.keys().isdisjoint(range(lo34, hi34))
    counts = Counter(key(chess.Board(f)) for f in fens)
    selected = {key(chess.Board(f)) for f in lines.values()}
    assert len(counts) == prior["unique"] and len(lines) == len(selected) == 1200
    assert all(counts[k] == 1 for k in selected)
    assert all(f.split()[1] == "w" and f.split()[-1] == "9" for f in lines.values())
    design = json.loads((LAB / "discovery/pilot/lanes/design.json").read_text())
    assert selected.isdisjoint(roots(design["lines"]))
    for _, _, suite, _ in bench.guest.check.suites():
        assert selected.isdisjoint(roots(suite))
    sha = hashlib.sha256("\n".join(lines.values()).encode()).hexdigest()
    return lines, sha


def recorded_pair_v35(task):
    """Exact copy of clock.recorded_pair with per-disk EXPECTED_TT (1 MiB for 3.5, 2 MiB for 3.3)."""
    _, fen, disks = task
    turns = []

    class Observer(RT.Guest):
        def start(self, fen_s):
            self.mac = clock.mac_driver.HeraclesMacWorker(str(self.disk), core="jit")
            want_tt = EXPECTED_TT[Path(self.disk)]
            assert self.mac.tt_bytes == want_tt, (self.disk, self.mac.tt_bytes, want_tt)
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


def pins(sha: str) -> dict:
    eng = json.loads((EVID / "engine.json").read_text())
    d35_sha, d33_sha = digest(DISKS[0]), digest(DISKS[1])
    assert d35_sha == eng["disk"] and d33_sha == STOCK_33_SHA
    p35_sha, p33_sha = digest(PROBES[0]), digest(PROBES[1])
    assert p35_sha == eng["probe"]
    offsets = [clock.context_offset(d) for d in DISKS]
    assert offsets[0] == eng["context_offset"]
    return dict(
        name=TAG,
        engine=digest(EVID / "engine.json"),
        disks=[d35_sha, d33_sha],
        probes=[p35_sha, p33_sha],
        expected_tt=[EXPECTED_TT[DISKS[0]], EXPECTED_TT[DISKS[1]]],
        context_offsets=offsets,
        starts=sha,
        blocks=BLOCKS,
        period=RT.PERIOD,
        sprt=None,
        chess=chess.__version__,
        rom=digest(clock.mac_driver.ROM_DEFAULT),
        maxplus=digest(clock.mac_driver.MAXPLUS_DEFAULT),
        harness=digest(RT.__file__),
        driver=digest(clock.mac_driver.__file__),
        clock=digest(clock.__file__),
        period_rules=digest(clock.pairs.__file__),
        book=digest(lab.BOOK),
    )


def check_disks():
    output = sp.check_output([str(OUT / "uci"), "perft"], text=True, stderr=sp.STDOUT)
    assert "11/11 passed" in output, output
    for core in ("jit", "interp"):
        with closing(clock.mac_driver.HeraclesMacWorker(str(DISKS[0]), core=core)) as w:
            assert w.tt_bytes == EXPECTED_TT[DISKS[0]]
            for fen, depth, expected in PERFT_GUEST:
                w.set_fen(fen)
                assert w.perft(depth)[0] == expected
        print(f"  [{core:6s}] 3.5 boot, 1.0 MiB TT, and 3/3 guest perfts passed", flush=True)


def run_block(lo: int, hi: int, lines: dict) -> dict:
    path = OUT / f"clock-{lo}.jsonl"
    header = dict(name=TAG, disks=list(map(str, DISKS)), sha256=[digest(DISKS[0]), STOCK_33_SHA],
                  lines=[lo, hi], period=432000, sprt=None)
    if path.exists():
        with path.open() as f:
            assert json.loads(next(f)) == header
    if not path.exists() or len(RT.rows_of(path)) != hi - lo:
        with patch.object(RT, "pair", recorded_pair_v35):
            RT.run(TAG, *DISKS, lo, hi, path)
    rows = RT.rows_of(path)
    assert sorted(rows) == list(range(lo, hi))
    assert len(path.read_bytes().splitlines()) == 1 + hi - lo
    for i, row in rows.items():
        assert row["fen"] == lines[i] and [g["a_white"] for g in row["games"]] == [True, False]
        assert sum(g["a_score"] for g in row["games"]) == 2 * row["y"]
    return rows


def replay(rows):
    tasks = ((row["line"], row["fen"], game, i, probe) for row in rows
             for game in row["games"] for i, probe in enumerate(PROBES))
    turns, games = [0, 0], [0, 0]
    with mp.Pool(12) as pool:
        for who, count in pool.imap_unordered(stops.play, tasks):
            turns[who] += count
            games[who] += 1
    assert games == [2 * len(rows), 2 * len(rows)]
    return turns


def export_pgn(rows, pgn_path: Path):
    with pgn_path.open("w") as fh:
        for row in rows:
            for g in row["games"]:
                game = chess.pgn.Game()
                game.headers["Event"] = "Heracles 3.5 vs 3.3 Cyclic 40/2 (Max Plus 68000)"
                game.headers["Site"] = "Max Plus (Mac Plus 7.8336 MHz, clock-scale 0.95)"
                game.headers["Round"] = f"{row['line']}.{'1' if g['a_white'] else '2'}"
                game.headers["White"] = "Heracles 3.5" if g["a_white"] else "Heracles 3.3"
                game.headers["Black"] = "Heracles 3.3" if g["a_white"] else "Heracles 3.5"
                game.headers["SetUp"] = "1"
                game.headers["FEN"] = row["fen"]
                a_sc = g["a_score"]
                w_sc = a_sc if g["a_white"] else (1.0 - a_sc)
                game.headers["Result"] = "1-0" if w_sc == 1.0 else ("0-1" if w_sc == 0.0 else "1/2-1/2")
                game.headers["Termination"] = g["end"]
                b = chess.Board(row["fen"])
                node = game
                for t in g["turns"]:
                    mv = chess.Move.from_uci(t[3])
                    node = node.add_variation(mv)
                    b.push(mv)
                print(game, file=fh)
                print(file=fh)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="Verify 1 pair end-to-end incl. Observer + host C replay")
    args = ap.parse_args()

    lines, sha = panel()
    config = pins(sha)
    if args.dry_run:
        print("DRY RUN: checking disks + 1 pair + clock.review + host C replay...", flush=True)
        check_disks()
        line0 = BLOCKS[0][0]
        row = recorded_pair_v35((line0, lines[line0], DISKS))
        aud = clock.review([row])
        turns = replay([row])
        assert turns == [r["turns"] for r in aud], (turns, aud)
        print(f"DRY RUN PASSED! line={line0} y={row['y']} ends={[g['end'] for g in row['games']]} "
              f"plies={[g['plies'] for g in row['games']]} turns={turns} audit={aud}", flush=True)
        return

    assert lab.guarded() == "mguard.py" and RT.PERIOD == 432000
    (EVID / "pins.json").write_text(json.dumps(config, indent=2) + "\n")
    check_disks()
    print(f"Pinned {TAG}: {len(lines)} pairs, starts_sha={sha[:16]}...", flush=True)

    records = {}
    for lo, hi in BLOCKS:
        records.update(run_block(lo, hi, lines))
    assert records.keys() == lines.keys() and pins(sha) == config
    rows = [records[k] for k in lines]

    path = OUT / "clock.jsonl"
    raw = "".join(json.dumps(rec) + "\n" for rec in [config, *rows]).encode()
    path.write_bytes(raw)
    result = RT.score(path)
    scores = Counter(g["a_score"] for row in rows for g in row["games"])
    w_scores = Counter(g["a_score"] for row in rows for g in row["games"] if g["a_white"])
    b_scores = Counter(g["a_score"] for row in rows for g in row["games"] if not g["a_white"])
    result.update(
        wdl=[scores[s] for s in (1, 0.5, 0)],
        white_wdl=[w_scores[s] for s in (1, 0.5, 0)],
        black_wdl=[b_scores[s] for s in (1, 0.5, 0)],
        ledger=digest(path),
        pins=digest(EVID / "pins.json"),
        audit=clock.review(rows),
    )
    assert result["pairs"] == 1200 and sum(scores.values()) == 2400
    print("Clock and legality audit complete:", json.dumps(result), flush=True)

    turns = replay(rows)
    assert turns == [r["turns"] for r in result["audit"]] and pins(sha) == config
    assert digest(path) == result["ledger"]
    result["passed"] = result["ci95"][0] > 0 and not ({"ILLEGAL", "FLAG"} & result["ends"].keys())

    (EVID / "clock.jsonl.gz").write_bytes(gzip.compress(raw, mtime=0))
    (EVID / "stops.json").write_text(json.dumps(dict(turns=turns, probes=config["probes"], ledger=result["ledger"]), indent=2) + "\n")
    (EVID / "clock.json").write_text(json.dumps(result, indent=2) + "\n")
    export_pgn(rows, OUT / "Heracles-3.5-vs-3.3.pgn")
    print(f"ALL DONE! Host C replay matched {turns} turns, confirmed={result['passed']}, Elo={result['elo']} {result['ci95']}", flush=True)


if __name__ == "__main__":
    main()
