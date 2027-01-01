"""Rescore the independent-engine pairs with selected complete networks."""

import argparse
import json
import subprocess
import sys

from rescore import EXE,ROOT,HERE,OUT,START,build,restore,read,load,np,fmt
sys.path.insert(0,str(HERE.parent/"verdicts"))
from sample import cases,histories,key,path

VERDICTS=HERE.parent/"verdicts"


def observed(names):
    positions=histories()
    target=OUT/"external.dat"
    inp="".join(f"{i}\t{' '.join(v)}\n" for i,v in enumerate(positions.values()))
    result=subprocess.run([EXE,"positions",target,START,*[restore(k)for k in names[1:]]],
                          input=inp,text=True,stdout=subprocess.PIPE,check=True)
    observed=np.fromfile(target,dtype="<i2").reshape(len(positions),len(names),3)
    old={r["key"]:r for r in read(VERDICTS/"settle.jsonl.gz")}
    for k,row in zip(positions,observed,strict=True):
        assert row[0,0]==old[k]["values"][0][0] and row[0,1]==old[k]["values"][9][0]
    counts=list(map(int,result.stdout.split()))
    assert counts[0]==len(positions)
    return observed,counts


def report(scores,names,counts):
    labels={k:{r["key"]:r["scores"]["12"][0] for r in read(VERDICTS/f"{k}.jsonl.gz")}for k in "RV"}
    table=dict(zip(histories(),scores,strict=True))
    assert len(table)==2472
    ratings,groups=[],[]
    for r,cell,n,a,b in cases():
        ka,kb=(key(r["past"]+path(e)) for e in (a,b))
        x,y=(labels[k][ka]-labels[k][kb] for k in "RV")
        if min(abs(x),abs(y))<20 or (x<0)!=(y<0):
            continue
        # Teacher grades are White POV. Here each controller value is local.
        va,vb=(table[k][:,:2].astype(int)*(1 if (len(r["past"])+len(path(e)))%2==0 else -1)
               for k,e in ((ka,a),(kb,b)))
        ratings.append(50*(1+np.sign(va-vb)*np.sign(x)))
        groups.append(r["cluster"])
    ratings=np.array(ratings)
    assert len(ratings)==1151
    assert ratings[:,0,0].sum()==76300
    print("Independent decisions",len(ratings),"families",len(set(groups)))
    for i,name in enumerate(names):
        print(name,"static and tactical",np.round(ratings[:,i].mean(0),3),
              "over H",fmt(ratings[:,i,1]-ratings[:,0,1],groups),
              "active",round(counts[3+i]/counts[2],2),"changed",int(scores[:,i,2].sum()))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build",action="store_true")
    p.add_argument("--run",action="store_true")
    p.add_argument("--tag",default="static")
    a=p.parse_args()
    if a.build:
        build()
    names=load(a.tag+"-measure")[1]["names"]
    dest=HERE/(a.tag+"-external.npz")
    if a.run:
        if dest.exists():
            p.error("External results exist")
        values,counts=observed(names)
        report(values,names,counts)
        with dest.open("xb")as f:
            np.savez_compressed(f,values=values,names=names,counts=counts)
    else:
        with np.load(dest,allow_pickle=False)as f:
            assert names==f["names"].tolist()
            report(f["values"],names,f["counts"])
