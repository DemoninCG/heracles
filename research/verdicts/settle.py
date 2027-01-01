"""Rescore the paired decisions on exactly the same added tactical trees."""

import argparse
import json
import os
import subprocess
import chess

from sample import HERE, OUT, build, key, path, read, write, cases, histories, np
from live_build import NET
from compare import estimates, fmt, STUDENTS, READOUT

EXE=OUT/("settle.exe"if os.name=="nt"else "settle")
RESULT=HERE/"settle.jsonl.gz"
TYPES=("H","staticS","odd","bias32","C","raw","U","Scale","Risk","Guard","Edges")


def run(binary=EXE,mode="settle"):
    build(binary)
    dest=OUT/"tables.dat"
    with dest.open("wb")as f:
        for k in ("C","raw","U"):
            raw=(READOUT/"build"/f"{k}.lut").read_bytes()
            assert len(raw)==458768
            f.write(raw)
        for k in ("Scale","Risk","Guard","Edges"):
            raw=(HERE.parent/"revisit/models"/f"{k}.bin").read_bytes()
            f.write(raw.ljust(10788,b"\x00"))
    jobs=histories()
    text="".join(chess.STARTING_FEN+"\t"+" ".join(line)+"\n"for line in jobs.values())
    p=subprocess.run([binary,NET,mode,dest],input=text,text=True,stdout=subprocess.PIPE,check=True)
    return [dict(key=k,calls=n,static=m,values=v)for k,(n,m,*v)in zip(jobs,map(json.loads,p.stdout.splitlines()),strict=True)]


def scaled(rows):
    by_key={r["key"]:r for r in rows}
    extra={r["key"]:r["values"]for r in read(STUDENTS)}
    scores=[]
    for r,_,_,a,b in cases():
        pair=[]
        for e in (a,b):
            k=key(r["past"]+path(e))
            sign=1-2*(len(path(e))%2)
            v=sign*np.array(by_key[k]["values"]).reshape(2,5,len(TYPES))
            assert np.array_equal(v[0,0],v[1,0])
            original=dict(zip(TYPES,v[0,0]))
            assert original["H"]==e["h"] and original["staticS"]==e["s"]
            assert original["bias32"]==e["h"]+32*sign
            assert original["odd"]==e["h"]+int((e["s"]-e["h"]-e["sp"]+e["hp"])/2)
            for name in ("raw","U","Scale","Risk","Guard","Edges"):
                assert extra[k][name]==original[name],(k,name,extra[k][name],original[name])
            pair.append(v)
        scores.append(pair[0]-pair[1])
    return np.array(scores)


def report(rows):
    delta=scaled(rows)
    print(len(rows),"histories, total calls and eligible static",sum(r["calls"]for r in rows),
          sum(r["static"] for r in rows))
    diff,clusters,cell,unchanged=estimates()
    a,b=diff["R12"],diff["V12"]
    use=(np.sign(a)==np.sign(b))&(abs(a)>=20)&(abs(b)>=20)
    y=50*(1+np.sign(a)[:,None,None,None]*np.sign(delta))
    for k in (0,1):
        print("SEE",bool(k),"accuracy by horizon, contrast vs H after four and by unchanged/changed")
        for j,label in enumerate(TYPES):
            marginal=y[:,k,4,j]-y[:,k,4,0]
            print(label,np.round(y[use,k,:,j].mean(0),2),fmt(marginal[use],clusters[use]),
                  *[round(marginal[use&(unchanged==v)].mean(),2)for v in (True,False)])
    for j,label in enumerate(TYPES):
        m=(y[:,1,4,j]-y[:,1,4,0])-(y[:,1,0,j]-y[:,1,0,0])
        print("change of advantage over H",label,fmt(m[use],clusters[use]))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",action="store_true")
    a=p.parse_args()
    if a.run:
        if RESULT.exists():
            p.error("Evidence exists")
        records=run()
        report(records)
        write(RESULT,records)
    else:
        report(read(RESULT))
