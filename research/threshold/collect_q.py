"""Record and independently verify H and S tactical answers on sampled Q calls."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
OUT=HERE/"build"
LIVE=HERE.parent/"live"
SOURCE=HERE.parent/"readout/data"
sys.path.insert(0,str(LIVE))
from live_build import build
from run import NET, NET_HASH, prefix, read, write

EXE=OUT/("collect.exe" if os.name=="nt" else "collect")
TYPE=np.dtype([("x","<i2",20),("board","u1",64)])
COLUMNS=("id node iteration ply phase side beta h fresh s material previous "
         "ch cs nh ns observed hit tactical aux").split()


def fields(d):
    return dict(zip(COLUMNS,d["x"].T,strict=True))


def path(split):
    return OUT/f"{split}.q"


def record(split):
    return HERE/f"{split}-q.jsonl.gz"


def digest(f):
    with f.open("rb")as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def examples(split):
    header=read(record(split))[0]
    f=path(split)
    assert digest(f)==header["sha256"]
    d=np.memmap(f,dtype=TYPE,mode="r")
    assert len(d)==header["count"]
    return d


def validate(split,records):
    d=np.memmap(path(split),mode="r",dtype=TYPE)
    x=fields(d)
    assert np.array_equal(np.bincount(x["id"],minlength=len(records)),[r[2]for r in records])
    assert np.all(x["phase"]>6) and np.all(abs(x["beta"])<=2000) and np.all(abs(x["h"]-x["beta"])<=160)
    for k in ("ch","cs","hit","tactical","aux"):
        assert np.all((x[k]==0)|(x[k]==1))
    assert np.all(x["id"][1:]>=x["id"][:-1])
    old=read(SOURCE/f"{split}-searches.jsonl.gz")
    for row,r in zip(records,old,strict=True):
        assert row[0]==r[0] and row[4:]==[r[5],r[4],r[1]]
    value=np.array([0,94,338,353,518,981,0,0,0,-94,-338,-353,-518,-981,0,0])
    for i in range(0,len(d),8192):
        sel=slice(i,i+8192)
        b=d["board"][sel]
        assert np.array_equal(value[b].sum(1)*(1-2*x["side"][sel]),x["material"][sel])
        prev=x["previous"][sel].astype(np.uint16)
        sq=(prev>>8)&0x77
        moved=b[np.arange(len(b)),(sq&7)+((sq>>4)*8)]
        assert np.all((prev==0)|((moved>0)&((moved>>3)!=x["side"][sel])))
    return dict(split=split,sha256=digest(path(split)),count=len(d),n=len(records),
                offers=sum(r[1]for r in records),aliases=int(sum(x["fresh"]!=x["h"])))


def observe(split,recreate=False):
    if path(split).exists()or (record(split).exists()and not recreate):
        raise FileExistsError(split)
    roots=read(SOURCE/(split+".jsonl.gz"))
    log=[]
    with path(split).with_suffix(".tmp").open("wb")as target:
        for i in range(0,len(roots),256):
            rows=roots[i:i+256]
            payload="".join(f"{r['id']}\t{prefix(r)}"for r in rows)
            temp=OUT/f"{split}-shard.dat"
            p=subprocess.run([EXE,NET,"threshold",temp],input=payload,stdout=subprocess.PIPE,
                             text=True,check=True)
            played=list(map(json.loads,p.stdout.splitlines()))
            assert [r[0]for r in played]==[r["id"]for r in rows]
            assert temp.stat().st_size==TYPE.itemsize*sum(v[2]for v in played)
            with temp.open("rb")as source:
                shutil.copyfileobj(source,target)
            log.extend(played)
            temp.unlink()
    path(split).with_suffix(".tmp").replace(path(split))
    meta=validate(split,log)
    result=[meta,*log]
    if recreate:
        assert result==read(record(split))
    else:
        write(record(split),result)
    print(meta,flush=True)


def summary(split):
    d=examples(split)
    x=fields(d)
    ah=x["h"]>=x["beta"]
    a=x["s"]>=x["beta"]
    yh=ah|x["ch"].astype(bool)
    y=a|x["cs"].astype(bool)
    flags=8*ah+4*a+2*x["ch"]+x["cs"]
    print(split,"bitmask 8=AH 4=AS 2=CH 1=CS",np.bincount(flags,minlength=16).tolist())
    print("AH/AS conflicts",sum(ah!=a),"YH/YS",sum(yh!=y),
          "C_H, C_S",int(x["ch"].sum()),int(x["cs"].sum()),"shadow nodes",int(x["nh"].sum()),int(x["ns"].sum()))
    print("live H vs isolated H disagreements",sum((x["observed"]!=-31000)&
          ((x["observed"]>=x["beta"])!=yh)),"unfinished",sum(x["observed"]==-31000))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build",action="store_true")
    p.add_argument("--run",action="store_true")
    p.add_argument("--recreate",action="store_true")
    p.add_argument("splits",nargs="+",choices=("fit","valid","measure"))
    a=p.parse_args()
    OUT.mkdir(exist_ok=True)
    if a.build:
        build(EXE)
    if a.run or a.recreate:
        assert digest(NET)==NET_HASH
        print("executable",digest(EXE),flush=True)
    for split in a.splits:
        if a.run or a.recreate:
            observe(split,a.recreate)
        summary(split)
