"""Fixed-reader pilot only. One action per sampled writer. No training or games."""
from collections import defaultdict
import gzip
import json
import subprocess
import argparse
from frozen import OUT, R, HERE, SRC, FLAGS


def judge(requests,source):
    exe=OUT/"judge.exe"
    subprocess.run(["gcc","-std=gnu11",*FLAGS,"-I",SRC/"engine",HERE/"judge.c",
                    "-static","-Wl,--stack,33554432","-o",exe],check=True)
    result=subprocess.run([exe],input="".join(f"{d} {fen}\n" for d,fen in requests),
                          capture_output=True,text=True,check=True)
    answers=result.stdout.splitlines()
    assert len(answers)==len(requests)
    labels=dict(zip(requests,answers))
    source.with_suffix(".labels").write_text(result.stdout)
    print("Unique cold searches",len(labels),"counts",sum(int(s.split()[-1]) for s in answers),flush=True)
    return labels


def grade(first,n,fit=False):
    source=OUT/f"route-65-{first}-{n}.tsv"
    rows=[]
    with gzip.open(R/"referee/starts.jsonl.gz","rt") as f:
        families={r["id"]:r["cluster"] for r in map(json.loads,f) if first<=r["id"]<first+n}
    for line in source.read_text().splitlines():
        nums,fen=line.rsplit("\t",1)
        g,w,d,flag,error,same,depth,alpha,beta,raw,total,cut,*delta=map(int,nums.split("\t"))
        assert len(delta)==6 and (total>=cut)!=(total+sum(delta)>=cut)
        rows.append((g,w,d,flag,error,same,depth,beta,total,cut,delta,fen))
    requests=dict.fromkeys((max(5,r[6]+3),r[-1]) for r in rows)
    if fit:
        labels=dict(zip(requests,source.with_suffix(".labels").read_text().splitlines(),strict=True))
    else:
        labels=judge(requests,source)
    contexts=[[m.bit_count() for m in range(64)] for _ in range(8)]
    scored=[]
    for g,w,d,flag,error,same,depth,beta,total,cut,delta,fen in rows:
        x,y,_=labels[max(5,depth+3),fen].split()
        if x=="x" or (int(x)>=beta)!=(int(y)>=beta): continue
        truth=int(x)>=beta
        # Bit j means skip j, compare the shifted sum with the true dynamic cutoff.
        scores=[int((total+sum(v for j,v in enumerate(delta) if m>>j&1)>=cut)!=truth) for m in range(64)]
        assert scores[0]+scores[-1]==1
        if not same:
            context=4*(flag==2)+2*(d>1)+(abs(error)>=64)
            contexts[context]=[x+y for x,y in zip(contexts[context],scores)]
        scored.append((families[first+(g-1)//2],(g,w),same,depth,scores))
    if fit:
        return [c.index(min(c)) for c in contexts]
    print("Resolved",len(scored),"unresolved",len(rows)-len(scored))
    for name,filterfn in [("all",lambda r:True),("different",lambda r:not r[2]),("same",lambda r:r[2]),
                          ("Q",lambda r:not r[3]),("RFP",lambda r:r[3])]:
        part=[r for r in scored if filterfn(r)]
        writers=defaultdict(lambda:[0]*64)
        for _,key,_,_,scores in part:
            writers[key]=[x+y for x,y in zip(writers[key],scores)]
        errors=[sum(c[m] for c in writers.values()) for m in range(64)]
        oracle=sum(min(c) for c in writers.values())
        mixed=sum(c[-1]>0 and c[0]>0 for c in writers.values())
        print(name,len(part),"families",len({r[0] for r in part}),"writers",len(writers),
              "mixed",mixed,"errors apply/skip/best-fixed/one-subset",errors[0],errors[63],min(errors),oracle,
              "fixed skip mask",errors.index(min(errors)))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--first",type=int,default=0)
    p.add_argument("--n",type=int,default=4)
    a=p.parse_args()
    grade(a.first,a.n)
