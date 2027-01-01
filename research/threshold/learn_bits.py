"""Fit threshold tables by exhaustive prefix sums and integer comparison trees."""

import os
for k in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS"):
    os.environ[k]="1"
import argparse
import hashlib
import json
import struct
import time

import numpy as np

from collect_q import HERE, OUT, SOURCE, fields, examples, read, write
from results import fmt

MODELS=HERE/"models"
STATS=HERE/"measurement.jsonl.gz"
TASKS="SIYF"
TABLES={"one":1,"state":1024,"move":14*1024}
PENALTIES=(0,4,25,100,400) # hundredths
SIZES=(64,256,1024)
SEED=2026122707


def features(data):
    x=fields(data)
    h=x["h"]
    m=x["material"]
    beta=x["beta"]
    prev=x["previous"].astype(np.uint16)
    side=x["side"]
    dest=((prev>>8)&119).astype(np.int16)
    rank=dest>>4
    file=dest&7
    fr=(prev&119).astype(np.int16)
    distance=np.maximum(abs(rank-(fr>>4)),abs(file-(fr&7)))
    j=np.arange(len(data))
    sq=data["board"]
    piece=(sq[j,rank*8+file]&7).astype(np.int16)
    piece[prev==0]=0
    cap=(prev>>15).astype(np.int16)
    # The prior mover was Black if the current player is White.
    flip=7*(1-side)
    oriented=np.where(prev,rank^flip,-1)
    origin=np.where(prev,(fr>>4)^flip,-1)
    folded=np.where(prev,np.minimum(file,7-file),-1)
    pawn=1+8*side
    r=rank-1+2*side
    threat=np.zeros(len(data),dtype=bool)
    for df in (-1,1):
        col=file+df
        q=r*8+col
        valid=(col>=0)&(col<8)&(r>=0)&(r<8)&(prev!=0)
        threat|=valid&(sq[j,q.clip(0,63)]==pawn)
    return np.column_stack([h,beta,m,h-beta,m-h,m-beta,x["phase"],cap,piece,origin,
                            oriented,folded,distance,threat]).astype("<i2",copy=False)


def design(features,kind):
    if kind=="one":
        return np.zeros(len(features),dtype=np.int16)
    phase=features[:,6]
    bucket=(phase>=10).astype(int)+(phase>=13)+(phase>=19)
    quant=lambda x:((x>>6)+8).clip(0,15)
    state=256*bucket+16*quant(features[:,0])+quant(features[:,4])
    if kind=="state":
        return state
    assert kind=="move"
    return state+1024*(features[:,8]+7*features[:,7])


def labels(data):
    x=fields(data)
    a=x["s"]>=x["beta"]
    y=a|x["cs"].astype(bool)
    all_=np.ones(len(a),dtype=bool)
    return {"S":(a,all_),"I":(a,x["cs"]==0),"Y":(y,all_),"F":(y,x["ch"]==0)}


def thresholds(features,kind,bits,use):
    n=TABLES[kind]
    rows=design(features,kind)[use].astype(np.int32)
    gap=features[use,3].astype(np.int32)
    assert gap.min()>=-160 and gap.max()<=160
    # Error at t+1 minus error at t. Error at -160 is a constant per row.
    step=np.bincount(rows*321+gap+160,2.*bits[use]-1,minlength=n*321)
    net=np.zeros((n,322),dtype=np.int64)
    net[:,1:]=np.cumsum(step.reshape(n,321),axis=1,dtype=np.int64)
    t=np.arange(-160,162)
    tie=2*abs(t)+(t>0)
    for penalty in PENALTIES:
        obj=(100*net+penalty*abs(t))*512+tie
        best=np.argmin(obj,axis=1)
        yield float(penalty)/100,t[best].astype("<i2")


def classify(f,kind,params):
    if kind in TABLES:
        return f[:,3]>=params[design(f,kind)]
    nodes=params.reshape(-1,4)
    answer=np.empty(len(f),dtype=bool)
    stack=[(0,np.arange(len(f)))]
    while stack:
        i,idx=stack.pop()
        j,t,l,r=nodes[i]
        if j<0:
            answer[idx]=bool(t)
            continue
        choose=f[idx,j]<=t
        stack.extend([(l,idx[choose]),(r,idx[~choose])])
    return answer


def trees(f,bits,use,validation):
    from sklearn.tree import DecisionTreeClassifier
    for n in SIZES:
        model=DecisionTreeClassifier(max_leaf_nodes=n,min_samples_leaf=128,criterion="gini",random_state=SEED)
        model.fit(f[use],bits[use])
        t=model.tree_
        nodes=np.column_stack((t.feature,np.floor(t.threshold),t.children_left,t.children_right)).astype("<i2")
        leaf=nodes[:,0]<0
        nodes[leaf,0]=-1
        nodes[leaf,1]=np.argmax(t.value[leaf,0,:],axis=1)
        assert np.array_equal(classify(validation,"tree",nodes),model.predict(validation))
        yield n,nodes.ravel()


def pack(kind,t):
    ident=("one","state","move","tree").index(kind)
    return struct.pack("<HH",ident,len(t))+t.astype("<i2").tobytes()


def unpack(blob):
    i,n=struct.unpack("<HH",blob[:4])
    t=np.frombuffer(blob[4:],dtype="<i2")
    assert n==len(t)
    return ("one","state","move","tree")[i],t


def fit():
    MODELS.mkdir(exist_ok=True)
    train,valid=examples("fit"),examples("valid")
    x,v=features(train),features(valid)
    y,z=labels(train),labels(valid)
    report={}
    start=time.monotonic()
    for task in TASKS:
        bits,use=y[task]
        aim,select=z[task]
        errors=lambda pred:int(((aim!=pred)&select).sum())
        for kind in (*TABLES,"tree"):
            grid=trees(x,bits,use,v)if kind=="tree"else thresholds(x,kind,bits,use)
            loss=[]
            params=[]
            for setting,w in grid:
                loss.append((setting,errors(classify(v,kind,w))))
                params.append(w)
            pick=min(range(len(params)),key=lambda i:(loss[i][1], i if kind=="tree" else -i))
            blob=pack(kind,params[pick])
            k=task+kind
            dest=MODELS/(k+".bits")
            if dest.exists():
                assert blob==dest.read_bytes()
            else:
                with dest.open("xb")as stream:
                    stream.write(blob)
            record=dict(bytes=len(blob),sha=hashlib.sha256(blob).hexdigest(),
                        candidates=loss,choice=loss[pick][0],eligible=int(select.sum()),
                        H=errors(v[:,3]>=0),errors=loss[pick][1])
            report[k]=record
            print(k,record["choice"],record["H"],"to",record["errors"],
                  "in",round(time.monotonic()-start,1),"s",flush=True)
    with (MODELS/"fit.json").open("x")as out:
        json.dump(report,out,indent=2)
        out.write("\n")


def parameters():
    report=json.loads((MODELS/"fit.json").read_text())
    for name,info in report.items():
        blob=(MODELS/(name+".bits")).read_bytes()
        assert hashlib.sha256(blob).hexdigest()==info["sha"]
        yield name,unpack(blob)


def evaluate():
    data=examples("measure")
    f=features(data)
    x=fields(data)
    h=x["h"]>=x["beta"]
    a=x["s"]>=x["beta"]
    ch=x["ch"].astype(bool)
    cs=x["cs"].astype(bool)
    y=a|cs
    rows=x["id"]
    def counts(mask):
        return np.bincount(rows,mask,minlength=512).astype(int)
    def score(b):
        veto=h&~b
        grant=~h&b
        assert np.array_equal((b|ch)!=y,(ch&~y)|(~ch&(b!=y)))
        assert np.array_equal((b|cs)!=y,~cs&(b!=a))
        return np.array([counts(mask)for mask in
                         (b!=a,(b|ch)!=y,(b|cs)!=y,b!=y,veto,veto&ch,grant,grant&ch)])
    results={"H":score(h),"teacher":score(a),"solved":score(y)}
    for name,(kind,t) in parameters():
        results[name]=score(classify(f,kind,t))
    n=counts(np.ones(len(h),dtype=bool))
    meta=dict(names=list(results),metrics=["stand","withH","withS","answered","veto","redundantVeto",
                                          "grant","redundantGrant"])
    values=np.array(list(results.values())).transpose(2,0,1)
    return [meta,*[dict(id=i,n=int(m),values=z.tolist())for i,(m,z)in enumerate(zip(n,values,strict=True))]]


def show(evidence):
    meta,*rows=evidence
    cases=read(SOURCE/"measure.jsonl.gz")
    assert all(c["id"]==r["id"]for r,c in zip(rows,cases,strict=True))
    group=[c["cluster"]for c in cases]
    n=np.array([r["n"]for r in rows])
    z=np.array([r["values"]for r in rows])
    means=z.sum(0)*100/n.sum()
    print(n.sum(),"questions. Percent",meta["metrics"],"then error reduction vs H with H descendants")
    for i,name in enumerate(meta["names"]):
        delta=means[0,1]-means[i,1]
        inf=(100*(z[:,0,1]-z[:,i,1])-delta*n)/n.mean()
        print(f"{name:8}",*np.round(means[i],3),fmt(delta+inf,group))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fit",action="store_true")
    p.add_argument("--measure",action="store_true")
    a=p.parse_args()
    if a.fit:
        if (MODELS/"fit.json").exists():
            p.error("Models exist")
        fit()
    if a.measure:
        if STATS.exists():
            p.error("Measurement exists")
        write(STATS,evaluate())
    if STATS.exists():
        show(read(STATS))
