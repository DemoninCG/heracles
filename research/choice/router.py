"""Fit small gates offline. Emit frozen single or multiple evaluator policies."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

for key in ("OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","OMP_NUM_THREADS"):
    os.environ[key]="1"
import numpy as np

HERE=Path(__file__).resolve().parent
LIVE=HERE.parent/"live"
OUT=HERE/"build"
SRC=HERE.parent/"readout"
EXE=OUT/("choose.exe" if os.name=="nt"else "choose")
sys.path.insert(0,str(SRC))
from collect import TYPE,fields,groups,file_hash,NET,NET_HASH,read,write
from live_build import SIMPLE,ENGINE,PREVIOUS,replace

NBOARD=2048
NGAP=18
GATES=HERE/"gates.npz"
RULES=("always","q","board","qboard","context","near","random","qrandom","oracle","early","late")
PRICES=dict(H=0,R=25,G=33,S=512)
SEED=2026122713


def build():
    OUT.mkdir(exist_ok=True)
    src=(SIMPLE/"search.c").read_text()
    src=replace(src,"turn.nodes % 64 == 0 && turn.nodes >= turn.limit",
                "32u*turn.nodes + bill.extra >= 32u*turn.limit")
    src=replace(src,"    return eval_position(b);\n}",
                """    request=(Window){true,alpha,beta};
    int result=eval_position(b);
    request.q=false;
    return result;
}""")
    (OUT/"search.inc").write_text(src)
    objs=[]
    for path in (HERE/"choose.c",SIMPLE/"history.c",ENGINE/"movegen.c",ENGINE/"board.c",ENGINE/"nnue.c"):
        obj=OUT/(path.stem+".o")
        subprocess.run([os.getenv("CC","gcc"),"-O3","-march=native","-fwrapv","-std=c11",
                        "-Wall","-Wextra","-DHERACLES_V33","-DC3=3","-DQ_MARGIN=31","-I",OUT,
                        "-I",SIMPLE,"-I",ENGINE,"-c",path,"-o",obj],check=True)
        objs.append(obj)
    opts=["-static","-Wl,--stack,33554432"] if os.name=="nt"else []
    subprocess.run([os.getenv("CXX","g++"),*opts,*objs,*sorted(PREVIOUS.glob("sf_*.o")),
                    "-o",EXE,"-lpthread"],check=True)
    print(EXE,file_hash(EXE),flush=True)


def inputs(split):
    path=SRC/"build"/(split+".dat")
    assert file_hash(path)==json.loads((SRC/f"data/{split}-labels.json").read_text())["sha256"]
    d=np.memmap(path,dtype=TYPE,mode="r")
    x=fields(d)
    phase=groups(x)
    h=x["h"].astype(int)
    def quant(v):
        return ((v>>6)+8).clip(0,15)
    index=256*phase+16*quant(h)+quant(x["material"]-h)
    q=x["writerQ"].astype(bool)
    wide=(x["alpha"].astype(int)+1!=x["beta"])
    gap=(((h-x["beta"])>>4)+9).clip(0,17)
    flip=(h>=x["beta"])!=(x["s"]>=x["beta"])
    delta=(x["s"]-h).clip(-192,192)*(1-2*x["side"])
    ids=x["id"]
    centers=np.bincount(ids,delta)/np.maximum(1,np.bincount(ids))
    target=(delta-centers[ids])**2
    return dict(index=index,phase=phase,q=q,wide=wide,gap=gap,flip=flip,target=target,ids=ids)


def rank_cells(ids,reward,n,prior):
    mass=np.bincount(ids,minlength=n)
    score=(np.bincount(ids,reward,minlength=n)+128*prior)/(mass+128)
    order=np.argsort(-score,kind="stable")
    return order,np.cumsum(mass[order])


def prefix(order,count,max_count):
    use=np.zeros(len(order),dtype=np.uint8)
    use[order[count<=max_count]]=1
    return use


def fit():
    x=inputs("fit")
    index,q,wide=x["index"],x["q"],x["wide"]
    result={}
    for name,mask in (("board",np.ones(len(q),bool)),("qboard",q)):
        phase=x["phase"][mask]
        reward=x["target"][mask]
        prior=np.bincount(phase,reward,minlength=8)/np.maximum(1,np.bincount(phase,minlength=8))
        order,count=rank_cells(index[mask],reward,NBOARD,np.repeat(prior,256))
        for k in (25,50):
            result[name+str(k)]=prefix(order,count,k*len(q)//100)
    mask=q&~wide
    gap=x["gap"][mask]
    flip=x["flip"][mask]
    prior=np.bincount(gap,flip,minlength=NGAP)/np.maximum(1,np.bincount(gap,minlength=NGAP))
    order,count=rank_cells(index[mask]*NGAP+gap,flip,NBOARD*NGAP,np.tile(prior,NBOARD))
    for k in (25,50):
        result["context"+str(k)]=prefix(order,count,k*len(q)//100-int((q&wide).sum()))
        result["qrandom"+str(k)]=np.array([round(65536*(k*len(q)/100)/q.sum())],dtype="<u2")
    return result


def check(split,gates):
    x=inputs(split)
    index,q,wide=x["index"],x["q"],x["wide"]
    print(split,len(q),"Q",q.sum(),"open Q",int((q&wide).sum()))
    for key,policy in gates.items():
        if key.startswith("qrandom"):
            print(key,"conditional rate",float(policy[0])/65536)
            continue
        if key.startswith("context"):
            buy=q&(wide|policy[NGAP*index+x["gap"]].astype(bool))
        else:
            buy=policy[index].astype(bool)
            if key.startswith("q"):
                buy&=q
        changed=x["flip"]&q&~wide
        print(f"{key:12} % purchases, captured within-turn error, captured Q flips",
              *(round(float(v)*100,3)for v in (buy.mean(),x["target"][buy].sum()/x["target"].sum(),
                                                (changed&buy).sum()/changed.sum())))


def payload(model,rule,level=25,price=None,free=False,null=False):
    table=b""
    r=RULES.index(rule)
    ident="HRGS".index(model)
    rate=0
    if rule in ("board","qboard","context","qrandom"):
        with np.load(GATES,allow_pickle=False)as f:
            data=f[rule+str(level)]
        if rule=="qrandom":
            rate=int(data[0])
        else:
            table=data.tobytes()
            assert len(table)==NBOARD*(NGAP if rule=="context"else 1)
    if rule=="random":
        rate=round(65536*level/100)
    assert not model=="H" or rule=="always"
    price=PRICES[model] if price is None else price
    gate=int(rule!="always")
    if free:
        gate=price=0
    graph=b""
    if model in ("G","R"):
        graph=(HERE.parent/"revisit/models"/("Guard.bin"if model=="G"else"Risk.bin")).read_bytes()
    if null:
        assert model=="R" and not free
        graph=bytes(len(graph))
    return struct.pack("<8I",0x20261227,ident,r,price,gate,rate,len(table),SEED)+table+graph


def export(name,**options):
    OUT.mkdir(exist_ok=True)
    path=OUT/(name+".choice")
    blob=payload(**options)
    if path.exists():
        assert path.read_bytes()==blob
    else:
        with path.open("xb")as f:
            f.write(blob)
    return path


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build",action="store_true")
    p.add_argument("--fit",action="store_true")
    p.add_argument("--recheck",action="store_true")
    a=p.parse_args()
    if a.build:
        build()
    if a.fit:
        if GATES.exists():
            p.error("Archive exists")
        tables=fit()
        with GATES.open("xb")as f:
            np.savez_compressed(f,**tables)
    if a.recheck:
        with np.load(GATES,allow_pickle=False)as f:
            gates=dict(f)
        for split in ("fit","valid","measure"):
            check(split,gates)
