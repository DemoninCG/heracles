#!/usr/bin/env python3
"""D43. Matched, cyclic-clock games of G and SprintAD against 3.2."""
import argparse
import gzip
import json
import multiprocessing as mp
from pathlib import Path
import sys
import time
from unittest.mock import patch

import benchmark as old
from benchmark import (MAXPLUS_DEFAULT, OUT, PILOT, ROM_DEFAULT, SEED, SIZE,
                       chess, digest, load, order, pairs, parity, save)
from history import HERE

LOCK = PILOT/"tempo.md"
DATA = PILOT/"tempo"
PANEL = DATA/"panel.json"
ARCHIVE = "32a88f4a4157640917e86a48e02cfd876d678ba04807e33d560d052c3d035384"
ARMS = dict(G="d40-G",R=old.REFERENCE)
RECORD = dict(G=PILOT/"threshold/G.json",R=old.RECORD["R"])
DRAW = 321243


def pins():
    assert digest(LOCK)=="219f411a3d2d2f3b265e1b2be7b2630a44f7b518c16366089f8ba38173fb8913"
    assert digest(old.PANEL)=="964ffa23f92ae151498ad0f2a8cb25fd2cde4b122d3171c2dd24779addf8d1b1"
    assert digest(PILOT/"threshold/result.json")=="7c768ce6259f2e11d945350fc516e1946ca525c28aeca25d84847afb27f7e514"
    assert digest(PILOT/"wake/result.json")=="7c2d3279d9b7a821375ce989ac45125f92ff3975276aaebd6b4d6b2056d311c5"
    files = [LOCK,Path(__file__),HERE/"benchmark.py",old.PANEL,PILOT/"threshold/result.json",
             PILOT/"wake/result.json",PILOT/"threshold/G-audit.json",PILOT/"clock-control.json",
             *RECORD.values(),*old.sources()]
    return {str(f.relative_to(old.HOME)):digest(f) for f in files}


def sample(archive):
    used,hashes = old.exclude()
    for row in old.panel():
        used.update(old.prefix(row["moves"])[1])
    hashes["D29"] = digest(old.PANEL)
    n = len(used)
    # Reuse exactly the D29 sampling order, exclusions supplied as data.
    with patch.multiple(old,ARCHIVE=ARCHIVE,DRAW=DRAW,LOCK=LOCK,exclude=lambda:(used,hashes)):
        d = old.sample(archive)
    assert n==d["excluded_keys"]==load(old.PANEL)["excluded_keys"]+3*SIZE
    return dict(d,inputs=pins())


def panel():
    p = load(PANEL)
    assert p["inputs"]==pins() and p["excluded"]==load(old.PANEL)["excluded"]|{"D29":digest(old.PANEL)}
    assert p["excluded_keys"]==load(old.PANEL)["excluded_keys"]+3*SIZE
    prev = {k for row in old.panel() for k in old.prefix(row["moves"])[1]}
    with patch.multiple(old,ARCHIVE=ARCHIVE,DRAW=DRAW,LOCK=LOCK,PANEL=PANEL):
        rows = old.panel()
    assert all(not prev.intersection(old.prefix(r["moves"])[1]) for r in rows)
    return rows


def settings(arm):
    return dict(old.settings("R"),run="d43-"+arm,engines=[ARMS[arm],"S"])


def preflight():
    from threshold_build import checked
    from threshold_result import result
    old.check_inputs()
    saved = load(PILOT/"threshold/result.json")
    assert result()==saved and saved["retain"] and saved["development"]==ARMS["G"]
    src,b = checked("G")
    assert src==OUT/ARMS["G"] and b==load(RECORD["G"])
    for arm,name in ARMS.items():
        rec = load(RECORD[arm])
        assert digest(OUT/name/"uci")==rec["uci"]
        assert digest(OUT/name/"mac.dsk")==rec["disk"]
    assert pairs.PERIOD==432000 and not pairs.WORKERS


def run(arm):
    rows = panel()
    preflight()
    args = argparse.Namespace(**settings(arm))
    base = OUT/"pairs"/args.run
    base.mkdir(exist_ok=False,parents=True)
    colors,indices = order()
    jobs = [(i,rows[i],colors[i],args) for i in indices]
    files = [Path(ROM_DEFAULT),Path(MAXPLUS_DEFAULT),PANEL]
    for player in args.engines:
        files.extend([OUT/player/"mac.dsk",OUT/player/"manifest.json"])
    manifest = dict(args=vars(args),seed=SEED,order=indices,chess=chess.__version__,
                    inputs=pins(),files={str(f):digest(f) for f in files})
    save(base/"manifest.json",manifest)
    t0 = time.monotonic()
    with mp.Pool(args.workers) as pool:
        for row in pool.imap_unordered(pairs.pair,jobs):
            save(base/f"{row['idx']:04d}.json",row)
    t1 = time.monotonic()
    parity.check(args.run,args.workers,[0,1],None)
    assert load(base/"parity-01.json")==[] and pins()==manifest["inputs"]
    assert all(digest(Path(k))==h for k,h in manifest["files"].items())
    records = [load(base/f"{i:04d}.json") for i in range(SIZE)]
    ledger = DATA/f"{arm}.json.gz"
    with ledger.open("xb") as f:
        f.write(gzip.compress(json.dumps(records,separators=(",",":")).encode(),mtime=0))
    bill = dict(manifest=manifest,ledger=digest(ledger),game_seconds=round(t1-t0,3),
                replay_seconds=round(time.monotonic()-t1,3),mismatches=load(base/"parity-01.json"),
                host_replayed=sum(len(g["turns"]) for r in records for g in r["games"]))
    save(DATA/f"{arm}.bill",bill)
    print(arm,bill["host_replayed"],"searches;",bill["game_seconds"],"+",bill["replay_seconds"],"s")


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("enable assertions")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["sample",*ARMS])
    p.add_argument("archive",nargs="?",type=Path)
    a = p.parse_args()
    if a.action=="sample":
        d = sample(a.archive)
        if PANEL.exists():
            assert load(PANEL)==d
        else:
            DATA.mkdir(exist_ok=False)
            save(PANEL,d)
        print(len(panel()),"of",d["games"],d["skips"],digest(PANEL))
    else:
        run(a.action)
