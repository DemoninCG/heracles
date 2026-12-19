#!/usr/bin/env python3
"""D17. New public starts, frozen tournament driver and an independent clock replay."""
import argparse
import gzip
import json
import multiprocessing as mp
from pathlib import Path
import random
import sys
import time

import chess
from history import HERE, MAXPLUS_DEFAULT, ROM_DEFAULT
from build import HOME, OUT, digest
from decks import games, key
import pairs
import parity
from round import save
from score import load
from timing import identity

PILOT = HERE/"pilot"
PANEL = PILOT/"clock-panel.json"
REFERENCE = "d03-ref"
CANDIDATE = "d16-all"
SEED = 321217


def exclude():
    """Access only the public development panels."""
    keys, hashes = set(), {}
    for which in ("train","dev","stress","price","mac","host","clock"):
        path = OUT/"decks"/(which+".jsonl")
        hashes[which] = digest(path)
        for r in pairs.deck(which):
            keys.update((r["family"],key(chess.Board(r["opening"])),key(chess.Board(r["fen"]))))
    cohort = PILOT/"cohort.json"
    hashes["D13"] = digest(cohort)
    spent = set()
    for row in load(cohort)["rows"]:
        spent.add(row["game"])
        b = chess.Board()
        for u in row["moves"][:10]:
            b.push_uci(u)
        keys.update((row["family"],key(b),key(chess.Board(row["fen"]))))
    return keys, spent, hashes


def panel(archive, target):
    used, spent, hashes = exclude()
    assert digest(archive)==load(PILOT/"cohort.json")["archive"]
    pool = list(enumerate(games([archive])))
    random.Random(321231).shuffle(pool)
    clusters, rows = set(), []
    for i,moves in pool:
        if i in spent or len(moves)<26:
            continue
        b = chess.Board()
        prefix = []
        for ply,m in enumerate(moves[:10],1):
            b.push(m)
            if ply in (6,8,10):
                prefix.append(key(b))
        cluster,family,opening = prefix
        if cluster in clusters or used.intersection([family,opening]) or b.is_game_over(claim_draw=True):
            continue
        clusters.add(cluster)
        used.update([family,opening])
        rows.append(dict(game=i,cluster=cluster,family=family,moves=[m.uci() for m in moves[:10]]))
        if len(rows)==80:
            break
    assert len(rows)==len(clusters)==80
    save(target,dict(seed=321231,chess=chess.__version__,archive=digest(archive),excluded=hashes,
                     lock=digest(PILOT/"clock.md"),rows=rows))


def run(block):
    control = block=="control"
    config = load(PANEL)
    assert config["lock"]==digest(PILOT/"clock.md") and config["chess"]==chess.__version__
    rows = config["rows"][:16] if control else config["rows"][16:]
    assert len(rows)==(16 if control else 64)
    if not control:
        assert load(PILOT/"clock-control.json")["symmetric"]
        assert load(PILOT/"combined-result.json")["pass"]
    engines = [REFERENCE if control else CANDIDATE, REFERENCE]
    for name in set(engines):
        rec = load(PILOT/("ref-jit.json" if name==REFERENCE else "combined.json"))
        assert all(rec[k]==v for k,v in identity(name).items())
    assert pairs.limits(pairs.PERIOD,5)==(11672,23344)
    assert pairs.debit(10,39,10,pairs.PERIOD)==0
    assert pairs.debit(10,39,9,pairs.PERIOD)==432001
    args = argparse.Namespace(run="d17-"+block,engines=engines,period=pairs.PERIOD,
                              workers=6,nodes=None)
    path = OUT/"pairs"/args.run
    path.mkdir(exist_ok=False,parents=True)
    rng = random.Random(SEED)
    jobs = [(i,r,rng.randrange(2),args) for i,r in enumerate(rows)]
    rng.shuffle(jobs)
    files = [PANEL,Path(__file__),Path(ROM_DEFAULT),Path(MAXPLUS_DEFAULT),HOME/"match/mac_driver.py"]
    files += [HOME/"trials"/f for f in ("pairs.py","analyze.py","measure.py","probe.c","parity.py")]
    files += [OUT/k/"mac.dsk" for k in engines]
    manifest = dict(args=vars(args),seed=SEED,order=[j[0] for j in jobs],chess=chess.__version__,
                    files={str(f):digest(f) for f in files})
    save(path/"manifest.json",manifest)
    t0 = time.monotonic()
    with mp.Pool(args.workers) as pool:
        for row in pool.imap_unordered(pairs.pair,jobs):
            save(path/f"{row['idx']:04d}.json",row)
    t1 = time.monotonic()
    assert all(digest(Path(k))==h for k,h in manifest["files"].items())
    parity.check(args.run,args.workers,[0,1],None)
    assert load(path/"parity-01.json")==[]
    # Archive every turn for portable, offline referee and debit replay.
    records = [load(path/f"{i:04d}.json") for i in range(len(rows))]
    raw = json.dumps(records,separators=(",",":")).encode()
    ledger = PILOT/f"clock-{block}.json.gz"
    with ledger.open("xb") as f:
        f.write(gzip.compress(raw,mtime=0))
    info = dict(manifest=manifest,ledger=digest(ledger),game_seconds=round(t1-t0,3),
                replay_seconds=round(time.monotonic()-t1,3),
                host_replayed=sum(len(g["turns"]) for r in records for g in r["games"]))
    save(PILOT/f"clock-{block}.bill",info)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    if sys.argv[1]=="sample":
        panel(Path(sys.argv[2]),Path(sys.argv[3]) if len(sys.argv)>3 else PANEL)
    elif sys.argv[1] in ("control","match"):
        run(sys.argv[1])
    else:
        raise SystemExit("expected sample ARCHIVE [OUTPUT], control or match")
