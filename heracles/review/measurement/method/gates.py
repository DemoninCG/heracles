"""Exactness gates for the switchboard engine (PROPOSAL.md step 0; F1 plan).

G0  all switches off, default head      == heracles_uci         (search lines)
G1  one re-check switch on              == its -DRC_<NAME> build (search lines)
G2  theta5000 through options           == heracles_tune + theta (search lines)
G3  HeadFile H                          == heracles_uci with H compiled in;
                                           HeadFile X == the compiled default
G4  D1 replay: 44 recorded descent games (G8 or K90T8 vs X, 16k and 98k),
    one long-lived engine pair, reconfigured and reset between games
    == every recorded move (also shows reconfiguration leaves no residue)

"Search lines" = every info line (depth, score, nodes, pv; not nps/time) and
the bestmove for 160 positions at 16,384 nodes and 40 at 100,000, searched in
sequence without ucinewgame, so caches evolve identically in both builds.

Use: python -B ../throughput/mguard.py 100 gates.tsv python -B gates.py gates.json
"""
import json
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent/"throughput"))
from common import (DESCENT, ENGINE_DIR, SWITCH, SWITCHES, UCI, book, digest, guarded,  # noqa: E402
                    heads, load_gz, theta, write_head)
from integer import export  # noqa: E402

SRCS = "board.c movegen.c nnue.c eval.c tt.c book.c search.c uci.c".split()
FLAGS = ["-O3", "-Wall", "-Wextra", "-std=c99", "-I."]


def build(src, dest, *defs):
    sp.run(["gcc", *FLAGS, *defs, "-o", str(dest), *SRCS], cwd=src, check=True)
    return dest


def positions():
    """80 book starts (lines 24000-24079) and 80 positions from D1 games."""
    out = ["position fen "+f for f in book(24000, 24080)]
    for rec in load_gz(DESCENT/"mid.json.gz")["matches"][:40]:
        game = rec[4][0]
        moves = rec[3]+[t[0] for t in game[2]]
        for k in (10, 50):
            if len(rec[3])+k < len(moves):
                out.append("position startpos moves "+" ".join(moves[:len(rec[3])+k]))
    return out[:160]


def sequence(exe, setup, pos):
    e = UCI(exe)
    for c in setup:
        e.send(c)
    pre = e.ready()
    res = [e.search(p, 16384) for p in pos] + [e.search(p, 100000) for p in pos[::4]]
    e.close()
    return pre, res


def same(name, a, b):
    ok = a[1] == b[1] and not [s for s in a[0]+b[0] if "error" in s or "unknown" in s]
    first = next((i for i, (x, y) in enumerate(zip(a[1], b[1])) if x != y), None)
    print(f"{name}: {'identical' if ok else 'DIFFERS at search %s' % first}", flush=True)
    return dict(gate=name, identical=ok, searches=len(a[1]), first_difference=first)


def replay(games, folder, tables):
    """G4: one engine pair for all games; full reset and new heads per game."""
    files = {}
    for k, h in tables.items():
        files[k] = folder/f"{k}.txt"
        write_head(h, files[k])
    pair = [UCI(SWITCH), UCI(SWITCH)]
    checked = mismatched = 0
    first = None
    for gi, (arms, moves, game, n) in enumerate(games):
        for e, arm in zip(pair, arms):
            e.send(f"setoption name HeadFile value {files[arm]}")
            e.send("ucinewgame")
            e.ready()
        played = list(moves)
        for ply, turn in enumerate(game[2]):
            e = pair[(len(moves)+ply) % 2]   # pair[0] plays white
            _, mv = e.search("position startpos moves "+" ".join(played), n)
            checked += 1
            if mv != turn[0]:
                mismatched += 1
                first = first or (gi, ply, mv, turn[0])
                break
            played.append(mv)
    for e in pair:
        e.close()
    ok = mismatched == 0
    print(f"G4 D1 replay: {len(games)} games, {checked} moves, "
          f"{'all identical' if ok else 'MISMATCH %s' % (first,)}", flush=True)
    return dict(gate="G4", identical=ok, games=len(games), moves=checked, first_difference=first)


def d1_games():
    out = []
    for name, count in (("mid.json.gz", 10), ("calib-mid.json.gz", 10),
                        ("deep.json.gz", 1), ("calib-deep.json.gz", 1)):
        d = load_gz(DESCENT/name)
        for rec in d["matches"][:count]:
            k, x, _, moves, pair = rec
            for colours, game in zip(((k, x), (x, k)), pair):
                out.append((colours, moves, game, d["count"]))
    return out


def main(dest):
    assert not dest.exists()
    guard = guarded()
    tic = time.monotonic()
    tables = heads()
    pos = positions()
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        src = tmp/"engine"
        shutil.copytree(ENGINE_DIR, src, ignore=shutil.ignore_patterns("*.o", "heracles_*", "rc_*"))
        base = build(src, tmp/"heracles_uci")
        switch = sequence(SWITCH, [], pos)
        results.append(same("G0 all off", switch, sequence(base, [], pos)))
        for s in SWITCHES:
            rc = build(src, tmp/f"rc_{s}", f"-DRC_{s}")
            results.append(same(f"G1 {s}", sequence(SWITCH, [f"setoption name SW_{s} value 1"], pos),
                                sequence(rc, [], pos)))
        tune = build(src, tmp/"heracles_tune", "-DHERACLES_TUNE")
        opts = [f"setoption name {k} value {v}" for k, v in theta().items()]
        results.append(same("G2 theta5000", sequence(SWITCH, opts, pos), sequence(tune, opts, pos)))
        sums = {}
        for k, h in tables.items():
            path = tmp/f"{k}.txt"
            write_head(h, path)
            hdir = tmp/f"engine-{k}"
            shutil.copytree(src, hdir)
            text = (hdir/"nnue_data.h").read_text()
            (hdir/"nnue_data.h").write_text(export(text, h[:, 1:].ravel(), h[:, 0]))
            exe = build(hdir, tmp/f"head_{k}")
            got = sequence(SWITCH, [f"setoption name HeadFile value {path}"], pos)
            sums[k] = next(re.search(r"head ([0-9a-f]{8})", s)[1] for s in got[0] if "head" in s)
            results.append(same(f"G3 head {k}", got, sequence(exe, [], pos)))
        default = UCI(SWITCH)
        default.send("swinfo")
        sums["default"] = re.search(r"head ([0-9a-f]{8})", default.ready()[-1])[1]
        default.close()
        assert sums["X"] == sums["default"], sums
        assert len({sums[k] for k in tables}) == len(tables), sums
        results.append(replay(d1_games(), tmp, tables))
    passed = all(r["identical"] for r in results)
    dest.write_text(json.dumps(dict(passed=passed, guard=guard, switch_sha256=digest(SWITCH),
                                    head_checksums=sums, seconds=round(time.monotonic()-tic),
                                    results=results), indent=1)+"\n")
    print("ALL GATES PASSED" if passed else "GATES FAILED", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
