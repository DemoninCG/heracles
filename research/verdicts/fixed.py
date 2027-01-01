"""Verify the ±1 cp bound on every replayed tactical question and noise seed."""

import argparse
import os

from settle import HERE,OUT,RESULT,TYPES,run,read,write,cases,key,path,np

ARCH=HERE/"fixed-noise.jsonl.gz"
EXE=OUT/("fixed.exe" if os.name=="nt" else "fixed")


def check(data):
    old=read(RESULT)
    changes=[]
    for r,z in zip(data,old,strict=True):
        assert r["key"]==z["key"] and r["calls"]==z["calls"] and r["static"]==z["static"]
        v=np.array(r["values"])
        assert v.shape==(10,len(TYPES)+8)
        assert np.array_equal(v[:,:len(TYPES)],z["values"])
        changes.append(v[:,len(TYPES):]-v[:,0:1])
    x=np.array(changes)
    assert abs(x).max()<=1
    print("fixed score changes",x.shape,x.size,"nonzero",np.count_nonzero(x),"max",abs(x).max())
    records={r["key"]:np.array(r["values"]) for r in data}
    scores=[]
    for root,_,_,a,b in cases():
        pair=[]
        for e in (a,b):
            v=records[key(root["past"]+path(e))]
            pair.append(v*(1-2*(len(path(e))%2)))
        scores.append(pair[0]-pair[1])
    y=np.array(scores)
    for col in (0,4,9):
        ref=y[:,col,0,None]
        alt=y[:,col,len(TYPES):]
        changed=np.sign(ref)!=np.sign(alt)
        assert np.all((abs(ref)<=2)|~changed)
        print("column",col,"changes incl ties",changed.sum(),"of",changed.size,
              "strict reversals",np.sum(ref*alt<0))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",action="store_true")
    a=p.parse_args()
    if a.run:
        if ARCH.exists():
            p.error("Archive exists")
        rows=run(EXE,"fixed")
        check(rows)
        write(ARCH,rows)
    else:
        check(read(ARCH))
