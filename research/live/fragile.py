"""Attribution of divergence from the ±1 cp controls, and the value of choice."""

import argparse
from collections import Counter
import os

import numpy as np

from blind import PLAYS,REF,PREVIOUS,CASES
from live_build import build,OUT
from run import HERE,read,write,execute
from results import fmt,vote

EXE=OUT/("fragile.exe"if os.name=="nt"else "fragile")
ARCHIVE=HERE/"dev-fragile-16384.jsonl.gz"
NAMES=[f"n1_{i}"for i in range(8)]


def check(data,played):
    for r,b in zip(data,played,strict=True):
        assert r["id"]==b["id"]
        for k in ["H",*NAMES]:
            assert r[k]["result"][:4]==b[k][:4]
            assert [v[2]for v in r[k]["steps"]]==list(range(1,len(r[k]["steps"])+1))


def summarize(data,cases):
    groups=[r["cluster"]for r in cases]
    rows=[]
    for i,r in enumerate(data):
        h=r["H"]
        for k in NAMES:
            v=r[k]
            a,b=h["result"],v["result"]
            steps=list(zip(h["steps"],v["steps"]))
            if not steps:
                raise ValueError(i)
            la,lb=steps[-1]
            early=any(x[0]!=y[0]for x,y in steps[:-1])
            diff=v["different"]
            at=v.get("at")
            rows.append([i,a[0]!=b[0],abs(a[1]-b[1]),a[2]!=b[2],
                         abs(la[1]-lb[1]),la[0]!=lb[0],early,early and la[0]==lb[0],
                         diff,int(at is not None),at[0]if at else 0,
                         int(bool(at and at[2]<16384)),int(bool(at and at[3][2])),
                         int(bool(at and at[4][2])),int(bool(at and at[3][0]!=at[4][0])),
                         int(bool(at and at[3][7]!=at[4][7])),v["window"]])
    a=np.array(rows)
    assert len(a)==8*len(groups)
    print("all records",len(a),"frequency of move, depth, same-depth move, rejoined")
    for k in [1,3,5,7]:
        print(k,fmt(a[:,k].reshape(-1,8).mean(1)*100,groups))
    for k in (2,4):
        print(k,"absolute score difference quantiles",np.percentile(a[:,k],[25,50,75,90,95,99,100]))
        print("beyond one",fmt((a[:,k]>1).reshape(-1,8).mean(1)*100,groups))
    print("no paired divergence",sum(a[:,9]==0),"identical full length",sum(a[:,8]==16385),
          "score differences >1 with same 16k trace",sum((a[:,8]==16385)&(a[:,2]>1)))
    b=a[a[:,9]>0]
    print("first different call",np.percentile(b[:,8],[0,10,25,50,75,90,100]),
          "baseline iteration",dict(sorted(Counter(b[:,10].tolist()).items())))
    print("baseline completed attempt, H Q, other Q, depth differs, root lead changed, earlier window difference",
          *b[:,11:16].sum(0),sum(b[:,16]>0))
    for i in (84,373):
        print(i,"H",data[i]["H"]["steps"])
        for k in NAMES:
            v=data[i][k]
            print(k,v["different"],v["at"][0],v["result"][:4],v["steps"][-2:])


def alternatives(cases,data):
    group=[r["cluster"]for r in cases]
    grades=read(REF)
    twice=read(HERE/"dev-trace-16384.jsonl.gz")
    gt=read(HERE/"dev-trace-16384-grades.jsonl.gz")
    tables=[r["scores"]|q["scores"]for r,q in zip(grades,gt)]
    options={k:[]for k in ("H","double","random","score","depth","oracle","plurality")}
    for i,r in enumerate(data):
        choices=[r[k]["result"] for k in NAMES]
        options["H"].append({r["H"]["result"][0]:1})
        options["double"].append({twice[i]["twice"][0]:1})
        counts=Counter(v[0]for v in choices)
        options["random"].append({m:n/8 for m,n in counts.items()})
        top=[m for m,n in counts.items() if n==max(counts.values())]
        options["plurality"].append({m:1/len(top)for m in top})
        for tag,j in (("score",1),("depth",2),("oracle",-1)):
            mass=Counter()
            for x,y in zip(choices[::2],choices[1::2]):
                quality=lambda c: c[j] if j>=0 else tables[i][c[0]]["S"][4]
                a,b=quality(x),quality(y)
                mass[x[0]]+=.25 if a>b else .125 if a==b else 0.
                mass[y[0]]+=.25 if a<b else .125 if a==b else 0.
            assert sum(mass.values())==1.
            options[tag].append(mass)
    def points(i,l,r):
        gain=net=0
        for x,px in l.items():
            for y,py in r.items():
                if not px*py or x==y:
                    continue
                a,b=tables[i][x],tables[i][y]
                gain+=px*py*(a["S"][4]-b["S"][4])/20
                ds=[a[k][0]-b[k][0]for k in "PRV"]
                net+=px*py*100*(int(sum(d>=20 for d in ds)>=2)-int(sum(d<=-20 for d in ds)>=2))
        return gain,net
    for tag in ("random","score","depth","oracle","plurality"):
        for ref in ("H","double","random"):
            if tag==ref:
                continue
            values=np.array([points(i,l,r) for i,(l,r)in enumerate(zip(options[tag],options[ref]))])
            print(tag,ref,fmt(values[:,0],group),fmt(values[:,1],group))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",action="store_true")
    a=p.parse_args()
    rows,played=read(CASES),read(PLAYS)
    if a.run:
        if ARCHIVE.exists():
            p.error("Trace exists")
        build(EXE)
        result=execute(rows,[16384,"fragile"],1,EXE)
        check(result,played)
        write(ARCHIVE,result)
    data=read(ARCHIVE)
    check(data,played)
    summarize(data,rows)
    alternatives(rows,data)
