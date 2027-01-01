"""Construct, test, fit and quantize the occupied-contact models."""

import os
for key in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"):
    os.environ[key]="1"
import argparse
from collections import Counter
import ctypes as ct
import hashlib
import json
from pathlib import Path
import subprocess
import time

import chess
import numpy as np
from scipy.linalg import solve

from probe import HERE, OUT, NAMES, DTYPE, read, write
from results import fmt

MODELS=("Scale","Risk","Guard","Activity","Squares","Edges")
RIDGES=(100,1000,10000)
LIB=OUT/("contacts.dll" if os.name=="nt" else "contacts.so")
PLAYERS=HERE/"models"
MEASURE=HERE/"contact-measure.jsonl.gz"
PHASE=np.array([0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7])


def build():
    OUT.mkdir(exist_ok=True)
    subprocess.run([os.environ.get("CC","gcc"),"-march=native","-O3","-fwrapv","-std=c11",
                    "-Wall","-Wextra","-fPIC","-shared",HERE/"contact.c","-o",LIB],check=True)


def data(split):
    info=read(HERE/f"{split}-visits.jsonl.gz")[0]
    path=OUT/(split+".visits")
    with path.open("rb")as f:
        assert hashlib.file_digest(f,"sha256").hexdigest()==info["sha"]
    d=np.memmap(path,mode="r",dtype=DTYPE)
    assert len(d)==info["visits"]
    return d


def inputs(d):
    return dict(zip(NAMES,d["x"].T,strict=True))


def labels(d):
    x=inputs(d)
    y=(x["s"].astype(float)-x["h"]).clip(-192,192)
    w=1/(1+(x["h"].astype(float)/300)**2)
    w/=w.mean()
    return w,y


class Graph:
    def __init__(self):
        self.lib=ct.CDLL(str(LIB))
        void,int32=ct.c_void_p,ct.c_int
        for k,signature,ret in (("setup",[void],None),("expose",[void,void,int32],int32),
                                ("gram",[int32]+[void]*6,None),
                                ("predict",[int32,void,int32,void,void,int32,void],None)):
            fun=getattr(self.lib,k)
            fun.argtypes,fun.restype=signature,ret
        self.limits=np.zeros(6,dtype="<i4")
        self.lib.setup(self.limits.ctypes.data)
        self.n=int(self.limits[-1])
        assert self.n==5394

    def features(self,row,limit):
        out=np.zeros(384,dtype="<u2")
        d=np.ascontiguousarray(row,dtype=DTYPE)
        assert len(d)==1
        size=self.lib.expose(d.ctypes.data,out.ctypes.data,int(limit))
        assert 0<=size<=len(out)
        return out[:size]

    def equations(self,d):
        assert d.dtype==DTYPE and d.flags.c_contiguous
        A=np.zeros((self.n,self.n))
        rhs=np.zeros(self.n)
        stats=np.zeros(5,dtype="<u8")
        w,y=labels(d)
        self.lib.gram(len(d),*[a.ctypes.data for a in (d,w,y,A,rhs,stats)])
        return A+A.T,rhs,stats

    def predict(self,d,models,flip=False):
        assert d.dtype==DTYPE and d.flags.c_contiguous
        matrix=np.zeros((len(models),self.n),dtype="<i2")
        limits=np.array([len(m)for m in models],dtype="<i4")
        assert set(limits)<=set(self.limits)
        for i,m in enumerate(models):
            matrix[i,:len(m)]=m
        out=np.empty((len(d),len(models)),dtype="<i2")
        self.lib.predict(len(d),d.ctypes.data,len(models),matrix.ctypes.data,limits.ctypes.data,
                         int(flip),out.ctypes.data)
        return out


def direct(row,limit):
    """Independent combinatorial definition, using python-chess on 64 squares."""
    b=chess.Board(None)
    side=not bool(row["x"][8])
    for sq,p in enumerate(row["pc"]):
        if p:
            b.set_piece_at(sq,chess.Piece(int(p)&7,int(p)<8))
    b.turn=side
    assert b.is_valid()
    codes={s:p.piece_type+8*(p.color!=side)for s,p in b.piece_map().items()}
    values=[0,1,3,3,5,9,20]
    def facts(color,s):
        types={b.piece_type_at(j)for j in b.attackers(color,s)}
        if not types:
            return 0,0
        low=min(values[t]for t in types)
        return [0,1,3,5,9,20].index(low)+5*(len(types)>1),low
    terms=[]
    best=[0,0]
    for sq,pc in b.piece_map().items():
        o=pc.color
        rel=codes[sq]
        typ=pc.piece_type
        d,_=facts(o,sq)
        a,price=facts(not o,sq)
        if a and typ!=chess.KING:
            i=int(o==side)
            best[i]=max(best[i],values[typ]-(price if d else 0))
        if d or a:
            terms.append(224+rel*121+11*a+d)
        reachable=list(b.attacks(sq))
        if typ==chess.KING:
            zone=sum(b.is_attacked_by(not o,u)for u in reachable)
            exits=sum(not b.is_attacked_by(not o,u) and b.color_at(u)!=o for u in reachable)
            terms.append(2672+81*(o!=side)+9*zone+exits)
        elif typ!=chess.PAWN:
            terms.append(2160+32*rel+sum(b.color_at(u)!=o for u in reachable))
        f,r=chess.square_file(sq),chess.square_rank(sq)
        terms.append(2834+32*rel+4*(r if side else 7-r)+min(f,7-f))
        for u in reachable:
            if u in codes:
                rank=chess.square_rank(u)
                terms.append(3346+128*rel+8*codes[u]+(rank if side else 7-rank))
    terms.append(24+100*(row["x"][7]>6)+best[0]*10+best[1])
    return [int(j) for j in terms if j<limit]


def check(graph):
    rng=np.random.default_rng(27122026)
    pool=data("fit")
    d=np.asarray(pool[rng.choice(len(pool),size=256,replace=False)])
    X=np.zeros((len(d),graph.n))
    for i,r in enumerate(d):
        for limit in graph.limits:
            ids=graph.features(d[i:i+1],limit)
            assert Counter(ids)==Counter(direct(r,limit)),(i,limit)
        off=3*PHASE[min(int(r["x"][7]),24)]
        X[i,off:off+3]=[1,r["x"][12]/256,r["x"][10]/256]
        np.add.at(X[i],ids,1)
    w,y=labels(d)
    A,rhs,stats=graph.equations(d)
    assert np.allclose(X.T@(w*y),rhs)
    for i in range(6):
        vec=rng.normal(size=graph.n)
        assert np.allclose(X.T@(w*(X@vec)),A@vec)
    # Validate quantized combination, including the intermediate shift.
    models=[rng.integers(-63,64,size=j,dtype=np.int16)for j in graph.limits]
    z=graph.predict(d,models)
    for j,t in enumerate(models):
        reference=np.floor((np.floor(X[:,:len(t)]@t+.5)+8)/16).clip(-192,192)
        assert np.array_equal(reference,z[:,j])
    print("256 checked positions with all six designs; normal equations and integer predictions agree",
          stats.tolist(),flush=True)


def equations(graph):
    cache=OUT/"contacts-gram.npz"
    tag=hashlib.sha256((HERE/"contact.h").read_bytes()+(HERE/"contact.c").read_bytes()
                       +(HERE/"fit-visits.jsonl.gz").read_bytes()).hexdigest()
    if cache.exists():
        with np.load(cache,allow_pickle=False)as f:
            assert f["tag"]==tag
            return f["A"],f["rhs"],f["stats"]
    start=time.monotonic()
    d=data("fit")
    A,rhs,stats=graph.equations(d)
    print("formed normal equations",round(time.monotonic()-start,1),"s; means",stats/len(d),flush=True)
    with cache.with_suffix(".tmp").open("wb")as f:
        np.savez(f,A=A,rhs=rhs,stats=stats,tag=tag)
    cache.with_suffix(".tmp").replace(cache)
    return A,rhs,stats


def solve_group(A,rhs,limit,penalty):
    use=np.flatnonzero(np.diag(A)[:limit]>0)
    M=A[np.ix_(use,use)]
    M[np.diag_indices(len(M))]+=np.where(use<24,penalty/32,penalty)
    sol=solve(M,rhs[use],assume_a="pos",check_finite=False)
    assert np.linalg.norm(M@sol-rhs[use])<1e-9*np.linalg.norm(rhs[use])
    weights=np.zeros(limit,dtype="<i2")
    assert np.max(abs(sol))<2047
    weights[use]=np.rint(16*sol).astype("<i2")
    return weights,len(use)


def train(graph):
    A,rhs,stats=equations(graph)
    valid=data("valid")
    w,y=labels(valid)
    all_models=[]
    grids=[]
    for limit,name in zip(graph.limits,MODELS,strict=True):
        params=[]
        for lam in RIDGES:
            t,n=solve_group(A,rhs,limit,lam)
            params.append(t)
        scores=graph.predict(valid,params)
        losses=np.average((scores-y[:,None])**2,axis=0,weights=w)
        best=min(range(len(params)),key=lambda i:(losses[i],-RIDGES[i]))
        chosen=params[best]
        all_models.append(chosen)
        grids.append(dict(name=name,n=int(limit),seen=n,nonzero=int(np.count_nonzero(chosen)),
                          validation=losses.tolist(),lambda_=RIDGES[best],
                          sha=hashlib.sha256(chosen.tobytes()).hexdigest()))
        print(name,n,losses,RIDGES[best],flush=True)
    PLAYERS.mkdir(exist_ok=True)
    for record,t in zip(grids,all_models,strict=True):
        path=PLAYERS/(record["name"]+".bin")
        if path.exists():
            assert path.read_bytes()==t.tobytes()
        else:
            with path.open("xb")as f:
                f.write(t.tobytes())
    meta=dict(stats=stats.tolist(),ridges=RIDGES,models=grids,
              validation_H=float(np.average(y**2,weights=w)))
    with (PLAYERS/"fit.json").open("x")as f:
        json.dump(meta,f,indent=2)
        f.write("\n")
    return all_models


def saved():
    info=json.loads((PLAYERS/"fit.json").read_text())
    out=[]
    for k,v in zip(MODELS,info["models"],strict=True):
        raw=(PLAYERS/(k+".bin")).read_bytes()
        assert v["name"]==k and hashlib.sha256(raw).hexdigest()==v["sha"]
        out.append(np.frombuffer(raw,dtype="<i2"))
    return out


def evaluate(graph,models):
    d=data("measure")
    x=inputs(d)
    w,y=labels(d)
    h=x["h"].astype(float)
    true=x["s"].astype(float)
    pred=graph.predict(d,models).astype(float)
    alt=graph.predict(d,models,True).astype(float)
    names=["H",*MODELS]
    candidates=[np.zeros(len(d)),*pred.T]
    for i,k in enumerate(MODELS):
        names.extend([k+"Even",k+"Odd"])
        candidates.extend([.5*(pred[:,i]+alt[:,i]),.5*(pred[:,i]-alt[:,i])])
    beta=x["beta"].astype(float)
    second=beta+x["depth"]*99
    shallow=x["depth"]<=6
    aggregate=lambda v:np.bincount(x["id"],v,minlength=512)
    mass=aggregate(w)
    metrics=[]
    for f in candidates:
        e=(f-y)*(1-2*x["side"])
        mse=aggregate(w*e**2)
        centered=mse-aggregate(w*e)**2/np.maximum(mass,1e-20)
        mismatch=lambda t:(h+f>=t)!=(true>=t)
        metrics.append(np.array([mse,centered,aggregate(mismatch(beta)),aggregate(shallow&mismatch(second)),
                                 aggregate(f**2)]))
    denom=np.array([mass,mass,aggregate(np.ones(len(d))),aggregate(shallow),aggregate(np.ones(len(d)))])
    records=np.transpose(metrics,(2,1,0))
    return [dict(names=names,metrics=["mse","within","wrongBeta","wrongRFP","meanSquareChange"]),
            *[dict(id=i,den=m.tolist(),nums=t.tolist())
              for i,(m,t) in enumerate(zip(denom.T,records,strict=True))]]


def report(evidence):
    keys,*rows=evidence
    cases=read(HERE.parent/"readout/data/measure.jsonl.gz")
    assert all(r["id"]==c["id"]for r,c in zip(rows,cases,strict=True))
    group=[x["cluster"]for x in cases]
    den=np.array([r["den"]for r in rows])
    nums=np.array([r["nums"]for r in rows])
    avg=nums.sum(0)/den.sum(0)[:,None]
    print("mean square, within, percent wrong at beta and reverse futility, RMS change")
    for i,k in enumerate(keys["names"]):
        values=avg[:,i].copy()
        values[2:4]*=100
        values[4]=np.sqrt(values[4])
        print(k,*np.round(values,3))
    for i in range(1,7):
        for j in sorted(set([0,i-1])):
            delta=avg[:,j]-avg[:,i]
            influence=((nums[:,:,j]-nums[:,:,i])-den*delta)/den.mean(0)+delta
            print(keys["names"][i],"over",keys["names"][j],"MSE reductions, within, RFP pp",
                  fmt(influence[:,0],group),fmt(influence[:,1],group),fmt(influence[:,3]*100,group))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check",action="store_true")
    p.add_argument("--fit",action="store_true")
    p.add_argument("--measure",action="store_true")
    args=p.parse_args()
    if args.check:
        build()
        check(Graph())
    if args.fit:
        if (PLAYERS/"fit.json").exists():
            p.error("Models exist")
        train(Graph())
    if args.measure:
        if MEASURE.exists():
            p.error("Evaluation exists")
        write(MEASURE,evaluate(Graph(),saved()))
    if MEASURE.exists():
        report(read(MEASURE))
