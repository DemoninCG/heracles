"""Check the accessible cache-hit trigger and collect its actual inputs."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import shutil
import subprocess

import numpy as np

from compile import HERE, EXE, OUT, LIVE
from run import NET, NET_HASH, prefix, read, write

READOUT = HERE.parent/"readout"
DEV = HERE/"dev-requests-16384.jsonl.gz"
DTYPE = np.dtype([("x","<i2",16),("pc","u1",64)])
NAMES = ("id node iteration depth ply alpha beta phase side clock material old "
         "h s hflip sflip").split()


def ask(policy,text,cap=16384,exe=EXE):
    r=subprocess.run([exe, NET,str(cap),"measure",policy],input=text,
                     text=True,stdout=subprocess.PIPE,check=True)
    return list(map(json.loads,r.stdout.splitlines()))


def run(rows):
    text="".join(map(prefix,rows))
    data={k:ask(k,text) for k in ("H","tag","plus32","miss")}
    return [dict(id=r["id"],**{k:v[i] for k,v in data.items()})for i,r in enumerate(rows)]


def report(data):
    roles=read(LIVE/"dev-roles-16384.jsonl.gz")
    for r,v in zip(data,roles,strict=True):
        assert r["id"]==v["id"]
        assert r["H"][:4]==r["tag"][:4]==v["r0"][:4]
        assert r["tag"][11]==v["r0"][16] and r["tag"][10]==v["r0"][12]
        assert r["miss"][4]==r["miss"][6]
    for k in ("tag","plus32","miss"):
        a=np.array([r[k][6:] for r in data])
        m=a.sum(0)
        print(k,"changes",sum(r[k][0]!=r["H"][0]for r in data),
              "visits, distinct, from Q, Q distinct, all Q-M reads, distinct Q-M",
              np.round(a.mean(0),2),"precision, coverage",
              np.round([m[2]/m[0],m[3]/m[1],m[2]/m[4],m[3]/m[5]],4))


def collect(split,workers):
    data=read(READOUT/"data"/(split+".jsonl.gz"))
    ref=read(READOUT/"data"/(split+"-searches.jsonl.gz"))
    dest=OUT/(split+".visits")
    report=HERE/(split+"-visits.jsonl.gz")
    if dest.exists() or report.exists():
        raise FileExistsError(split)

    def batch(start):
        rows=data[start:start+256]
        file=OUT/(split+f"-{start}.part")
        text="".join(f"{r['id']}\t{prefix(r)}"for r in rows)
        p=subprocess.run([EXE,NET,"16384","gather",file],input=text,text=True,
                         stdout=subprocess.PIPE,check=True)
        turns=list(map(json.loads,p.stdout.splitlines()))
        assert len(turns)==len(rows)
        assert sum(r[6] for r in turns)*DTYPE.itemsize==file.stat().st_size
        for turn,case in zip(turns,rows):
            s=ref[case["id"]]
            assert turn[1:4]==[s[5],s[4],s[1]] and turn[4]==2*turn[6]
        return file,turns

    responses=[]
    with ThreadPoolExecutor(workers)as pool, dest.with_suffix(".tmp").open("wb")as fout:
        for path,turns in pool.map(batch,range(0,len(data),256)):
            with path.open("rb")as source:
                shutil.copyfileobj(source,fout)
            path.unlink()
            responses.extend(turns)
    dest.with_suffix(".tmp").rename(dest)
    records=np.memmap(dest,dtype=DTYPE,mode="r")
    x=dict(zip(NAMES,records["x"].T,strict=True))
    assert np.all(x["id"][1:]>=x["id"][:-1]) and np.all(x["alpha"]+1==x["beta"])
    assert np.array_equal(np.bincount(x["id"],minlength=len(responses)),[r[6]for r in responses])
    mat=np.array([0,94,338,353,518,981,0,0,0,-94,-338,-353,-518,-981,0,0])
    phase=np.tile([0,0,1,1,2,4,0,0],2)
    for pos in range(0,len(records),8192):
        part=slice(pos,pos+8192)
        pcs=records["pc"][part]
        assert np.array_equal(mat[pcs].sum(1)*(1-2*x["side"][part]),x["material"][part])
        assert np.array_equal(phase[pcs].sum(1),x["phase"][part])
    with dest.open("rb")as stream:
        sha=hashlib.file_digest(stream,"sha256").hexdigest()
    meta=dict(split=split,sha=sha,visits=len(records),q=int((x["old"]&1).sum()),
              distinct=int(((x["old"]&4)==0).sum()),rows=len(responses))
    print(meta,flush=True)
    write(report,[meta,*responses])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",action="store_true")
    p.add_argument("--collect",nargs="+",choices=("fit","valid","measure"))
    p.add_argument("-j",type=int,default=1)
    args=p.parse_args()
    if args.collect or args.run:
        assert hashlib.sha256(NET.read_bytes()).hexdigest()==NET_HASH
        print("exe",hashlib.sha256(EXE.read_bytes()).hexdigest(),flush=True)
    if args.run:
        if DEV.exists():
            p.error("Archive exists")
        rows=run(read(LIVE/"dev.jsonl.gz"))
        report(rows)
        write(DEV,rows)
    else:
        if DEV.exists():
            report(read(DEV))
    for s in args.collect or []:
        collect(s,args.j)
