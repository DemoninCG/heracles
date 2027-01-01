"""Audit per-miss prices against timings from independent 68000 replays."""

import argparse
from collections import defaultdict
import gzip
import sys

from router import HERE,SRC,OUT,EXE,NET,np,json,read,write,file_hash,subprocess

GUEST=HERE.parent/"revisit"
TRACE=HERE/"prices.jsonl.gz"
CLOCK=123728


def events():
    sys.path.insert(0,str(GUEST))
    from check_guest import workload
    by_cap=defaultdict(list)
    for part,i,cap,lines,expected in workload("suite"):
        fen=None
        j=0
        moves=[]
        first=True
        for line in lines:
            if line.startswith("+"):
                moves.append(line[1:])
                continue
            if not line.startswith("?"):
                moves=[]
                first=True
                fen=line.lstrip("!")
                if line.startswith("!"):
                    continue
            assert fen
            by_cap[cap].append(((part,i,j),("new\n" if first else "")+fen+"\t"+" ".join(moves)+"\n"))
            first=False
            j+=1
    results={}
    for cap,commands in by_cap.items():
        target=OUT/"events.dat"
        p=subprocess.run([EXE,NET,str(cap),"play","H",target],input="".join(t for _,t in commands)+"quit\n",
                         text=True,stdout=subprocess.PIPE,check=True)
        rows=[json.loads(v)for v in p.stdout.splitlines()if v!="ready"]
        trace=np.memmap(target,dtype="<i4",mode="r").reshape(-1,11)
        offset=0
        for (key,_),row in zip(commands,rows,strict=True):
            n=row[6]
            visits=trace[offset:offset+n]
            phase,_,h,q,a,b=visits[:,:6].T
            assert (visits[:,6]==row[-1]).all()
            q=q.astype(bool)
            buy=q&((b!=a+1)|((h-b>=-48)&(h-b<48)))
            assert int(q.sum())==row[7]
            counts=[np.bincount(phase[mask].clip(0,24),minlength=25).tolist()
                    for mask in (np.ones(n,dtype=bool),q,buy)]
            results[key]=[row[:4],counts]
            offset+=n
        assert offset==len(trace)
        del visits,phase,_,h,q,a,b,trace
        target.unlink()
    return results


def collect():
    with gzip.open(SRC/"baseline-suite.json.gz","rt")as f:
        baseline=json.load(f)
    original=read(GUEST/"tag-jit-suite.jsonl.gz")[1:]
    obs=events()
    assert len(obs)==len(original)==299
    rows=[]
    for part,i,j,move,score,depth,count,_,__ in original:
        identity=(part,i,j)
        result,hist=obs[identity]
        assert result==[move,score,depth,count]
        t=baseline["ticks"][f"{part}/{i}"][j]
        rows.append(dict(key=identity,answer=result,hist=hist,ticks=t))
    assert sum(r["ticks"]for r in rows)==1393027
    return [dict(exe=file_hash(EXE),control=baseline["disk"],clocks=CLOCK),*rows]


def observations(rows,model,index):
    raw=read(GUEST/f"{model}Cost-jit-suite.jsonl.gz")
    cost,visits,phase=[],[],[]
    for r,z in zip(rows,raw[1:],strict=True):
        assert list(r["key"])==z[:3] and r["answer"]==z[3:7]
        a=np.array(r["hist"][index])
        assert z[8]==a.sum(),(model,r["key"],z[8],a.sum())
        cost.append((z[7]-r["ticks"])*CLOCK)
        visits.append(a.sum())
        phase.append(a@np.arange(len(a)))
    return np.array(cost),np.array(visits),np.array(phase)


def fit(c,n,p):
    keep=n>0
    x=np.column_stack((n,p))[keep]/np.sqrt(n[keep,None])
    y=c[keep]/np.sqrt(n[keep])
    slope=np.linalg.lstsq(x,y,rcond=None)[0]
    mean=c.sum()/n.sum()
    print("constant",round(mean,2),"intercept, slope",np.round(slope,3).tolist())
    return np.array([[mean,0.],slope])


def compare(rows,model,index,coeff):
    c,n,p=observations(rows,model,index)
    base=sum(r["ticks"]for r in rows)*CLOCK
    hrate=20748433/(base/CLOCK)*60
    predicted=coeff@np.array([n,p])
    print(model,"calls",n.sum(),"added ticks",int(c.sum()/CLOCK))
    for label,t in zip(("constant","phase"),predicted,strict=True):
        print(label,"predicted",round(t.sum()/CLOCK,1),"relative error %",
              round(100*(t.sum()/c.sum()-1),3),"sum absolute error / added %",
              round(100*np.abs(t-c).sum()/c.sum(),3),"predicted counts/s",round(hrate/(1+t.sum()/base),3))
    print("actual discard rate",round(hrate/(1+c.sum()/base),3),
          "actual changed",read(GUEST/f"{model}-jit-suite.jsonl.gz")[0]["total"]["cps"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",action="store_true")
    a=p.parse_args()
    if a.run:
        if TRACE.exists():
            p.error("Trace exists")
        result=collect()
        observations(result[1:],"AllGuard",0)
        observations(result[1:],"FirstGuard",1)
        write(TRACE,result)
    header,*rows=read(TRACE)
    for model in ("AllRisk","AllGuard"):
        coeff=fit(*observations(rows,model,0))
        compare(rows,model,0,coeff)
    compare(rows,"FirstGuard",1,coeff)
    if (GUEST/"Band48GuardCost-jit-suite.jsonl.gz").exists():
        compare(rows,"Band48Guard",2,coeff)
