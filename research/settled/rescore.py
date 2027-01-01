"""Select integer fits by recomputing both members' four-ply tactical values."""

import argparse
from pathlib import Path
import subprocess
import json
import gzip
import time

from integer import (np,os,OUT,HERE,ROOT,PLAYERS,START,table,read,eligible,
                     restore,METHODS,LOSSES,PENALTIES,complete,digest)
from results import fmt

EXE=OUT/("rescore.exe" if os.name=="nt"else "rescore")


def build():
    engine=complete.ENGINE
    subprocess.run([os.getenv("CC","gcc"),"-O3","-march=native","-std=c11","-fwrapv","-Wall","-Wextra",
                    "-DHERACLES_V33","-DC3=3","-DQ_MARGIN=31","-I",HERE.parent/"simple","-I",engine,
                    HERE/"rescore.c",engine/"board.c",engine/"movegen.c",engine/"nnue.c","-o",EXE],check=True)


def solve(split,names,trial=False):
    paths=[START]+[complete.OUT/"test.net" if k=="test"else restore(k) for k in names]
    names=["H",*names]
    target=OUT/f"{split}-{'trial'if trial else 'pred'}.dat"
    data=table(split)
    roots=read(ROOT/(split+".jsonl.gz"))
    text="".join(f"{r['id']}\t{' '.join(r['past'])}\n"for r in roots)
    t=time.monotonic()
    p=subprocess.run([EXE,OUT/(split+".pairs"),target,*paths],input=text,stdout=subprocess.PIPE,
                     text=True,check=True)
    n,nodes,static,*active=map(int,p.stdout.split())
    ref=read(ROOT/f"{split}-searches.jsonl.gz")[0]
    assert n==len(data) and nodes==ref["calls"] and static==ref["neural"]
    print(split,n,nodes,static,"seconds",round(time.monotonic()-t,1),flush=True)
    values=np.fromfile(target,dtype="<i2").reshape(n,len(names),4)
    assert np.array_equal(values[:,0,0],data["root"]["h"])
    assert np.array_equal(values[:,0,2],data["returned_h"])
    meta=dict(names=names,sha=[digest(p)for p in paths],nodes=nodes,static=static,active=active)
    return values,meta


def metric(data,out,truth=None):
    # Each score at each original Q request is in that board's local units.
    orientation=1-2*(data["ply"].astype(int)&1)
    if truth is None:
        truth=data["returned_s"].astype(int)
    y=truth*orientation
    pref=np.sign(y[::2]-y[1::2])
    v=out[:,:,:3]*orientation[:,None,None]
    pred=np.sign(v[::2]-v[1::2])
    return 50*(1+pref[:,None,None]*pred),eligible(data)&(pref!=0)


def report(split,out,meta,truth=None):
    d=table(split)
    scores,keep=metric(d,out,truth)
    roots=read(ROOT/f"{split}.jsonl.gz")
    groups=np.array([r["cluster"]for r in roots])[d["id"][::2]]
    results=scores[keep].mean(0)
    print(split,int(keep.sum()),"untied eligible pairs",len(np.unique(groups[keep])),"families")
    print("raw, frozen H path, replayed, PP over H replay; changed paths %, value RMS, active")
    for j,k in enumerate(meta["names"]):
        changes=out[:,j,3].mean()
        rms=np.sqrt(np.mean((out[:,j,0].astype(float)-out[:,0,0])**2))
        diff=scores[keep,j,2]-scores[keep,0,2]
        print(f"{k:16}",*np.round(results[j],3),fmt(diff,groups[keep]),
              round(changes*100,2),round(float(rms),2),round(meta["active"][j]/meta["static"],2))
    return results[:,2]


def save(name,values,meta):
    path=HERE/f"{name}.npz"
    with path.open("xb")as f:
        np.savez_compressed(f,scores=values,info=json.dumps(meta))


def load(name):
    with np.load(HERE/f"{name}.npz",allow_pickle=False)as data:
        return data["scores"],json.loads(str(data["info"]))


def shortlist(families,values,meta):
    names=meta["names"]
    result=[]
    for label in families:
        group=[name for name in names if name[:-1]==label]
        assert len(group)==len(PENALTIES)
        result.append(max(group,key=lambda k:(values[names.index(k)],int(k[-1]))))
    return result


def review(families,tag,new):
    cases=[f+str(z) for f in families for z in PENALTIES]
    if new:
        save(tag+"-valid",*solve("valid",cases))
    valid,hdr=load(tag+"-valid")
    value=report("valid",valid,hdr)
    chosen=shortlist(families,value,hdr)
    print("chosen",chosen,flush=True)
    if new:
        save(tag+"-measure",*solve("measure",chosen))
    seen,meta=load(tag+"-measure")
    assert meta["names"]==["H",*chosen]
    report("measure",seen,meta)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build",action="store_true")
    p.add_argument("--trial",action="store_true")
    p.add_argument("--run",action="store_true")
    a=p.parse_args()
    if a.build:
        build()
    if a.trial:
        report("valid",*solve("valid",["test"],True))
    else:
        review([m+l for m in METHODS for l in LOSSES],"static",a.run)
