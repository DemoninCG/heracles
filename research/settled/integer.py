"""Run exact discrete updates and independently verify an example sweep."""

import os
for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"):
    os.environ[k]="1"
import argparse
import gzip
import json
from pathlib import Path
import subprocess
import sys
import time

import numpy as np

from collect import ROOT,HERE,OUT,table,digest,read
sys.path.insert(0,str(HERE.parent/"lanes"))
import complete
from model import validated

SEED=2026122711
SAMPLE=np.dtype([("group","<i2"),("sigma","<i2"),("side","<i2",2),("head","<i2",2),
                 ("base","<i2",2),("mat","<i2",2),("weight","<f4"),("delta","<f4",2),
                 ("pc","u1",(2,64))])
assert SAMPLE.itemsize==160
PHASE=np.array([0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7])
SOLVER=OUT/("integer.exe" if os.name=="nt"else "integer")
START=complete.OUT/"identity.net"
ORDER=OUT/"order.bin"
LOSSES={"abs":(1,0),"pair":(.25,1)}
METHODS=("direct","leaf","credit")
PENALTIES=(0,2,4)
PLAYERS=HERE/"models"


def build():
    OUT.mkdir(exist_ok=True)
    if not START.exists():
        complete.OUT.mkdir(exist_ok=True)
        complete.write(START,complete.original())
    subprocess.run([os.getenv("CC","gcc"),"-O3","-march=native","-ffp-contract=off","-std=c11",
                    "-Wall","-Wextra",HERE/"integer.c","-o",SOLVER,"-lm"],check=True)
    rng=np.random.default_rng(SEED)
    order=np.array([[i,*rng.permutation(768)]for i in rng.permutation(112)],dtype="<u2")
    order.tofile(ORDER)


def eligible(d):
    ok=(d["root"]["kind"]==0)&(d["hl"]["kind"]==0)&(d["sl"]["kind"]==0)
    return ok.reshape(-1,2).all(1)


def samples(d,roots,method):
    use=eligible(d)
    ids=np.flatnonzero(use)
    selected="root" if method=="direct" else "hl"
    from_rows=np.array([r["cluster"]for r in roots])
    group=from_rows[d["id"][2*ids]]
    assert group.max()<=32767
    sort=np.argsort(group,kind="stable")
    index=(ids[sort,None]*2+[0,1]).ravel()
    part=d[selected][index]
    pairs=np.empty(len(ids),dtype=SAMPLE)
    pairs["group"]=group[sort]
    pairs["head"]=PHASE[part["phase"].clip(0,24)].reshape(-1,2)
    pairs["side"]=part["side"].reshape(-1,2)
    pairs["sigma"]=1-2*(pairs["side"][:,0]^pairs["side"][:,1])
    pairs["mat"]=part["mat"].reshape(-1,2)
    pairs["base"]=part["h"].reshape(-1,2)
    pairs["weight"]=1/(1+(d["beta"][index[::2]].astype(float)/300)**2)
    pairs["pc"]=part["pc"].reshape(-1,2,64)
    if method in ("direct","leaf"):
        goal=part["s"]
    elif method=="credit":
        goal=d["returned_s"][index]*(1-2*(part["depth"]&1))
    else:
        raise ValueError(method)
    diff=goal.astype(float)-part["h"]
    head=pairs["head"].ravel()
    offset=np.bincount(head,diff.clip(-128,128),minlength=8)/np.maximum(np.bincount(head,minlength=8),1)
    pairs["delta"]=(diff-offset[head]).clip(-128,128).reshape(-1,2)
    return pairs,offset


def solve(source,loss,z,base):
    log=base.with_suffix(".log")
    dest=base.with_suffix(".net")
    count=source.stat().st_size//SAMPLE.itemsize
    a,p=LOSSES[loss]
    t=time.monotonic()
    process=subprocess.run([SOLVER,START,ORDER,source,str(count),str(a),str(p),str(z),log,dest],
                           text=True,stdout=subprocess.PIPE,check=True)
    edits,initial,final,gain=map(float,process.stdout.split())
    print(base.name,"pairs",count,"edits",int(edits),"loss fraction",round(final/initial,6),
          "seconds",round(time.monotonic()-t,1),flush=True)
    return dict(name=base.name,pairs=count,edits=int(edits),initial=initial,final=final,
                gain=gain,sha=digest(dest),log=digest(log))


def model_path(name):
    return OUT/(name+".net")


def archive(info):
    name=info["name"]
    b,t,(bias,w)=complete.read(model_path(name))
    b0,t0,(bias0,old)=complete.read(START)
    assert np.array_equal(b,b0) and np.array_equal(t,t0) and np.array_equal(bias,bias0)
    assert np.abs(w-old).max()<=1
    _,_,folds=validated(b,t,(bias,w))
    info["folds"]=folds
    data=gzip.compress((w-old).astype("i1").tobytes(),mtime=0)
    target=PLAYERS/(name+".gz")
    if target.exists():
        assert target.read_bytes()==data
    else:
        with target.open("xb")as f:
            f.write(data)
    note=PLAYERS/(name+".json")
    if note.exists():
        assert json.loads(note.read_text())["sha"]==info["sha"]
    else:
        note.write_text(json.dumps(info,indent=2)+"\n")


def restore(name):
    info=json.loads((PLAYERS/(name+".json")).read_text())
    dest=model_path(name)
    if not dest.exists():
        b,t,(bias,w)=complete.original()
        change=np.frombuffer(gzip.decompress((PLAYERS/(name+".gz")).read_bytes()),dtype="i1")
        complete.write(dest,(b,t,(bias,w+change.reshape(w.shape))))
    assert digest(dest)==info["sha"]
    return dest


def verify(x,base,loss,z):
    """Independent, slow NumPy replay of all accepted changes on a small fit."""
    b,t,(bias,w)=complete.read(START)
    n=len(x)
    features=np.zeros((n,4,768),dtype=np.int32)
    heads=np.repeat(2*x["head"],2,axis=1)+[0,1,0,1]
    for i,r in enumerate(x):
        for j in range(4):
            pos=r["pc"][j//2]
            side=int(r["side"][j//2])^(j&1)
            king=int(np.flatnonzero(pos==6+8*side)[0])
            flip=56*side + 7*bool(king&4)
            for square in np.flatnonzero(pos):
                p=int(pos[square])^(8*side)
                features[i,j,((p&7)-1+6*(p>>3))*64+(square^flip)]=1
    src=w.reshape(768,112)
    raw=bias+features@src
    word=lambda a: t[heads[:,:,None],np.arange(112),a.clip(0,127)]
    original=word(raw).sum(-1).reshape(n,2,2).sum(2)
    assert np.array_equal(((original+b[x["head"]])>>4)+x["mat"],x["base"])
    a,p=LOSSES[loss]
    def f(e):
        return x["weight"]*(a*(e**2).sum(1)+p*(e[:,0]-x["sigma"]*e[:,1])**2)
    logs=base.with_suffix(".log").read_text().splitlines()
    err=-16*x["delta"].astype(float)
    for line in logs:
        lane,code,step,g,norm=map(float,line.split())
        lane,code,step=int(lane),int(code),int(step)
        before=f(err)
        q=raw[:,:,lane]
        add=features[:,:,code]*step
        delta=t[heads,lane,(q+add).clip(0,127)]-t[heads,lane,q.clip(0,127)]
        err+=delta.reshape(n,2,2).sum(2)
        gain=np.bincount(x["group"],before-f(err))
        assert np.isclose(gain.sum(),g,rtol=1e-7,atol=1e-5)
        assert np.isclose(np.linalg.norm(gain),norm,rtol=1e-7,atol=1e-5)
        assert g>z*norm
        raw[:,:,lane]+=add
        src[code,lane]+=step
    output=complete.read(base.with_suffix(".net"))[2][1]
    assert np.array_equal(w,output) and np.array_equal(raw,bias+features@output.reshape(768,112))
    print("Independent replay",len(logs),"commits;",loss,z,flush=True)


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build",action="store_true")
    parser.add_argument("--trial",action="store_true")
    parser.add_argument("--fit",nargs="+",choices=METHODS)
    parser.add_argument("--partial",action="store_true")
    args=parser.parse_args()
    if args.build:
        build()
    PLAYERS.mkdir(exist_ok=True)
    labels=args.fit or []
    d=table("fit")
    roots=read(ROOT/"fit.jsonl.gz")
    if args.trial:
        small,_=samples(d[:512],roots,"credit")
        x=small[::4].copy()
        trial=OUT/"toy"
        x.tofile(OUT/"toy.bin")
        for loss,z in (("abs",0),("pair",0),("pair",2)):
            solve(OUT/"toy.bin",loss,z,trial)
            verify(x,trial,loss,z)
    for method in labels:
        source=OUT/(method+".bin")
        arr,offset=samples(d,roots,method)
        if args.partial:
            arr=arr[::8].copy()
        arr.tofile(source)
        del arr
        for loss in LOSSES:
            for z in PENALTIES:
                name=method+loss+str(z)
                if args.partial:
                    solve(source,loss,z,OUT/"trial")
                    return
                if (PLAYERS/(name+".json")).exists():
                    restore(name)
                    continue
                info=solve(source,loss,z,OUT/name)
                info.update(offset=offset.tolist(),method=method,loss=loss,z=z,
                            seed=SEED,original=digest(START),order=digest(ORDER),data=digest(source))
                archive(info)


if __name__=="__main__":
    main()
