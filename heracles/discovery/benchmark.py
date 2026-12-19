#!/usr/bin/env python3
"""D29: common-opponent development games with two frozen, exact builds."""
import argparse
from collections import Counter
import gzip
import json
import multiprocessing as mp
from pathlib import Path
import random
import sys
import time

from timed import (HOME, MAXPLUS_DEFAULT, OUT, PILOT, REFERENCE, ROM_DEFAULT, SEED,
                   chess, digest, games, identity, key, load, pairs, parity, save)
from history import git

LOCK = PILOT/"benchmark.md"
DATA = PILOT/"benchmark"
PANEL = DATA/"panel.json"
ARCHIVE = "15b2991a745976a6a01f474058001fc1a7c10ec43faf5b8cbb5bb88a213f9d50"
RELEASE = "cea59c16aad7e2df7e32fd193b2089cdab7d1d2b8cf9cefc78ddd4e83a3ce2da"
ARMS = dict(Q="d28-Q",R=REFERENCE)
RECORD = dict(Q=PILOT/"edges/Q.json",R=PILOT/"ref-jit.json")
DRAW = 321229
SIZE = 64


def prefix(moves):
    b = chess.Board()
    keys = []
    assert len(moves)>=10
    for i,m in enumerate(moves[:10],1):
        b.push_uci(m)
        if i in (6,8,10):
            keys.append(key(b))
    return b,keys


def exclude():
    seen,hashes = set(),{}
    def add(row):
        _,ks = prefix(row["moves"])
        assert ks[:2]==[row["cluster"],row["family"]]
        seen.update(ks)
        if "fen" in row:
            seen.add(key(chess.Board(row["fen"])))
    for k in ("train","dev","stress","price","mac","host","clock"):
        hashes[k] = digest(OUT/"decks"/(k+".jsonl"))
        for row in pairs.deck(k):
            add(row)
    for name,src in (("D13","cohort"),("D17","clock-panel"),("D18","calibration/panel"),
                     ("D25","recovery-fit/panel"),("D26","cash/panel")):
        path = PILOT/(src+".json")
        hashes[name] = digest(path)
        for row in load(path)["rows"]:
            add(row)
    assert hashes==load(PILOT/"cash/panel.json")["excluded"] | {"D26":digest(PILOT/"cash/panel.json")}
    return seen,hashes


def sample(archive):
    assert digest(archive)==ARCHIVE
    used,excluded = exclude()
    n = len(used)
    pool = list(enumerate(games([archive])))
    random.Random(DRAW).shuffle(pool)
    rows,skips = [],Counter()
    for index,game in pool:
        if len(game)<26:
            skips["short"] += 1
            continue
        moves = [m.uci() for m in game[:10]]
        b,ks = prefix(moves)
        if len(set(ks))!=3 or used.intersection(ks):
            skips["overlap"] += 1
            continue
        if b.is_game_over(claim_draw=True):
            skips["terminal"] += 1
            continue
        used.update(ks)
        rows.append(dict(game=index,moves=moves,cluster=ks[0],family=ks[1],opening=ks[2]))
        if len(rows)==SIZE:
            break
    assert len(rows)==SIZE and len(used)==n+3*SIZE
    return dict(seed=DRAW,archive=ARCHIVE,games=len(pool),excluded=excluded,excluded_keys=n,
                skips=skips,chess=chess.__version__,lock=digest(LOCK),script=digest(Path(__file__)),rows=rows)


def panel():
    d = load(PANEL)
    assert d["lock"]==digest(LOCK) and d["seed"]==DRAW and d["archive"]==ARCHIVE
    assert d["chess"]==chess.__version__ and d["script"]==digest(Path(__file__))
    assert len(d["rows"])==len(set(r["game"] for r in d["rows"]))==SIZE
    seen = set()
    for row in d["rows"]:
        b,ks = prefix(row["moves"])
        assert not b.is_game_over(claim_draw=True) and len(row["moves"])==10
        assert ks==[row["cluster"],row["family"],row["opening"]]
        assert not seen.intersection(ks) and len(set(ks))==3
        seen.update(ks)
    return d["rows"]


def order():
    rng = random.Random(SEED)
    colors = [rng.randrange(2) for _ in range(SIZE)]
    indices = list(range(SIZE))
    rng.shuffle(indices)
    return colors,indices


def settings(arm):
    return dict(run="d29-"+arm,engines=[ARMS[arm],"S"],period=432000,workers=6,nodes=None)


def sources():
    return [HOME/"match/mac_driver.py"]+[HOME/"trials"/p for p in
            ("analyze.py","pairs.py","measure.py","probe.c","parity.py","decks.py","grade.py")]


def check_inputs():
    from clock_score import summarize
    from edge_result import result
    decision = result()
    assert decision==load(PILOT/"edges/result.json") and decision["development"]==ARMS["Q"]
    for k,name in ARMS.items():
        rec = load(RECORD[k])
        assert all(rec[f]==v for f,v in identity(name).items())
    assert load(RECORD["Q"])["uci"]==load(RECORD["R"])["uci"]
    assert summarize("control")==load(PILOT/"clock-control.json")
    assert load(PILOT/"clock-control.json")["symmetric"]
    control = load(PILOT/"clock-control.bill")["manifest"]["files"]
    for p in [Path(ROM_DEFAULT),Path(MAXPLUS_DEFAULT),*sources()[:-2]]:
        assert [v for k,v in control.items() if Path(k).name==p.name]==[digest(p)]
    assert pairs.limits(432000,5)==(11672,23344)
    assert pairs.debit(10,39,10,432000)==0 and pairs.debit(10,39,9,432000)==432001
    src = OUT/"S"
    m = load(src/"manifest.json")
    assert m["flags"]==[] and m["revision"]=="be3baf421f195e95f06735389a8c5ca48971d24e"
    assert digest(src/"mac.dsk")==RELEASE and (src/"mac.dsk").stat().st_size==819200
    for path in (src/"heracles/engine").iterdir():
        assert path.read_bytes()==git("show",m["revision"]+":heracles/engine/"+path.name)


def run(arm):
    rows = panel()
    check_inputs()
    args = argparse.Namespace(**settings(arm))
    path = OUT/"pairs"/args.run
    path.mkdir(exist_ok=False,parents=True)
    colors,indices = order()
    jobs = [(i,rows[i],colors[i],args) for i in indices]
    files = [PANEL,LOCK,Path(__file__),Path(ROM_DEFAULT),Path(MAXPLUS_DEFAULT),*sources(),
             PILOT/"edges/result.json",PILOT/"clock-control.json",RECORD[arm]]
    for engine in args.engines:
        files.extend([OUT/engine/"mac.dsk",OUT/engine/"manifest.json"])
    manifest = dict(args=vars(args),seed=SEED,order=indices,chess=chess.__version__,
                    files={str(f):digest(f) for f in files})
    save(path/"manifest.json",manifest)
    t0 = time.monotonic()
    with mp.Pool(args.workers) as pool:
        for row in pool.imap_unordered(pairs.pair,jobs):
            save(path/f"{row['idx']:04d}.json",row)
    t1 = time.monotonic()
    parity.check(args.run,args.workers,[0,1],None)
    assert load(path/"parity-01.json")==[]
    assert all(digest(Path(k))==h for k,h in manifest["files"].items())
    records = [load(path/f"{i:04d}.json") for i in range(SIZE)]
    ledger = DATA/(arm+".json.gz")
    with ledger.open("xb") as f:
        f.write(gzip.compress(json.dumps(records,separators=(",",":")).encode(),mtime=0))
    bill = dict(manifest=manifest,ledger=digest(ledger),game_seconds=round(t1-t0,3),
                replay_seconds=round(time.monotonic()-t1,3),mismatches=load(path/"parity-01.json"),
                host_replayed=sum(len(g["turns"]) for r in records for g in r["games"]))
    save(DATA/(arm+".bill"),bill)
    print(arm,bill["host_replayed"],"searches;",bill["game_seconds"],"+",bill["replay_seconds"],"s")


if __name__=="__main__":
    if not __debug__:
        raise ValueError("enable assertions")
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
