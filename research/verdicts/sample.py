"""Freeze matched live questions and recover distinct legal histories."""

import argparse
import hashlib
import os
from pathlib import Path
import sys

import numpy as np
import chess

HERE=Path(__file__).resolve().parent
OUT=HERE/"build"
LIVE=HERE.parent/"live"
sys.path.insert(0,str(LIVE))
from live_build import build
from run import execute,read,write
from grade import board_after,key

EXE=OUT/("pairs.exe" if os.name=="nt" else "pairs")
SAMPLE=HERE/"sample.jsonl.gz"
ROOTS=LIVE/"dev.jsonl.gz"


def path(e):
    return [v[4]for v in e["path"]if v[4]]


def cases():
    roots=read(ROOTS)
    for row,root in zip(read(SAMPLE),roots,strict=True):
        assert row["id"]==root["id"]
        for group,cell in enumerate(row["cells"]):
            if not cell[0]:
                continue
            n,a,b=cell
            yield root,group,n,a,b


def histories():
    return {key(r["past"]+path(v)):r["past"]+path(v)
            for r,_,_,a,b in cases()for v in (a,b)}


def check(rows):
    base=read(LIVE/"dev-trace-16384.jsonl.gz")
    roots=read(ROOTS)
    turns=[0]*4
    avail=[0]*4
    keys=set()
    aliases=0
    for r,root,z in zip(rows,roots,base,strict=True):
        assert r["id"]==z["id"]==root["id"] and r["H"][:4]==z["H"][:4]
        for k,cell in enumerate(r["cells"]):
            if not cell[0]:
                assert len(cell)==1
                continue
            n,a,b=cell
            turns[k]+=1
            avail[k]+=n
            assert a["k"]==b["k"] and path(a)[0]!=path(b)[0]
            assert ((len(path(a))^len(path(b)))&1)==k//2
            assert ((a["h"]>=a["k"])!=(b["h"]>=b["k"]))==bool(k&1)
            for e in (a,b):
                line=root["past"]+path(e)
                keys.add(key(line))
                fen=board_after(line)
                assert fen.is_valid() and not fen.is_check()
                assert fen.fen(en_passant="fen").split()[:3]==e["fen"].split()[:3]
                assert fen.halfmove_clock==e["clock"]
                assert abs(e["h"]-e["k"])<=160
                assert e["path"][-1][1]==len(path(e))
                assert e["path"][-1][3]==1 and e["path"][0][0]==z["done"][0]
                aliases+=e["h"]!=e["fresh"]
    print("cells: available",avail,"sampled",turns,"distinct histories",len(keys),
          "changed on cold evaluation",aliases)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",action="store_true")
    a=p.parse_args()
    if a.run:
        if SAMPLE.exists():
            p.error("Sample exists")
        OUT.mkdir(exist_ok=True)
        build(EXE)
        print(hashlib.sha256(EXE.read_bytes()).hexdigest(),flush=True)
        data=execute(read(ROOTS),["pairs"],1,EXE)
        check(data)
        write(SAMPLE,data)
    else:
        check(read(SAMPLE))
