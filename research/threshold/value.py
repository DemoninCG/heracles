"""Estimate and measure the value of buying a board graph under a bit loss."""

import argparse
from pathlib import Path
import sys

from learn_bits import HERE,SOURCE,examples,fields,read,np
from results import fmt
sys.path.insert(0,str(HERE.parent/"revisit"))
from contact import Graph,saved,DTYPE

EVIDENCE=HERE/"value.npz"
LABELS=("H","S","A")
GROUPS=("distance","gap","board")
LEVELS=(.125,.25,.5,.75)


def cells(d):
    x=fields(d)
    h=x["h"].astype(np.int32)
    gap=h-x["beta"]
    signed=(gap+160)//16
    quant=lambda a:((a>>7)+4).clip(0,7)
    phase=x["phase"]
    bucket=(phase>=10).astype(int)+(phase>=13)+(phase>=19)
    state=64*bucket+8*quant(h)+quant(x["material"]-h)
    return dict(distance=abs(gap),gap=signed,board=21*state+signed)


def graph_scores(d):
    x=fields(d)
    models=saved()[1:3]
    predictions=[]
    graph=Graph()
    for i in range(0,len(d),8192):
        ix=slice(i,i+8192)
        s=np.zeros(len(d[ix]),dtype=DTYPE)
        s["pc"]=d[ix]["board"]
        for j,k in [(7,"phase"),(8,"side"),(10,"material"),(12,"h")]:
            s["x"][:,j]=x[k][ix]
        predictions.append(graph.predict(s,models))
    return x["h"][:,None].astype(np.int32)+np.concatenate(predictions)


def benefits(d):
    x=fields(d)
    h=x["h"]>=x["beta"]
    a=x["s"]>=x["beta"]
    ch=x["ch"].astype(bool)
    cs=x["cs"].astype(bool)
    y=a|cs
    loss=lambda p:np.column_stack(((p|ch)!=y,(p|cs)!=y,p!=a)).astype(np.int8)
    correct=loss(h)
    return {k:correct-loss(v>=x["beta"]) for k,v in zip(("Risk","Guard"),graph_scores(d).T)}


def order(d,benefit):
    index=cells(d)
    result={}
    for model,values in benefit.items():
        for pos,tag in enumerate(LABELS):
            base=index["gap"]
            count=np.bincount(base,minlength=21)
            pooled=np.bincount(base,values[:,pos],minlength=21)/np.maximum(1,count)
            for kind,n in (("distance",161),("gap",21),("board",21*256)):
                if kind=="distance" and pos:
                    continue
                key=index[kind]
                mass=np.bincount(key,minlength=n)
                score=np.bincount(key,values[:,pos],minlength=n)
                if kind=="distance":
                    rank=n-np.arange(n)
                elif kind=="gap":
                    rank=pooled
                else:
                    rank=(score+128*pooled[np.arange(n)%21])/(mass+128)
                ids=np.argsort(-rank,kind="stable")
                counts=np.cumsum(mass[ids])
                for target in LEVELS:
                    admit=(counts<=target*len(key))&(rank[ids]>0)
                    bought=np.zeros(n,dtype=np.uint8)
                    bought[ids[admit]]=1
                    result[f"{model}-{kind}-{tag}-{int(1000*target)}"]=bought
    return result


def observations(split):
    all_=examples(split)
    d=all_[fields(all_)["hit"]==0]
    return d,benefits(d)


def apply(d,benefit,policies):
    index=cells(d)
    x=fields(d)
    rows=x["id"]
    def record(active,gain):
        return np.stack([np.bincount(rows,v,minlength=512)for v in
                         (active,*[active*col for col in gain.T])]).astype(np.int32)
    result={}
    for model,gains in benefit.items():
        result[model+"-all"]=record(np.ones(len(d)),gains)
        result[model+"-hindsight"]=record(gains[:,0]>0,gains)
    for key,mask in policies.items():
        model,kind,*_=key.split("-")
        result[key]=record(mask[index[kind]],benefit[model])
    return result


def generate():
    data,impact=observations("fit")
    policies=order(data,impact)
    print("Fitting records",len(data),flush=True)
    del data,impact
    stored={"policy-"+k:v for k,v in policies.items()}
    for split in ("valid","measure"):
        data,impact=observations(split)
        results=apply(data,impact,policies)
        print(split,len(data),"records",len(results),"comparisons",flush=True)
        stored.update({split+"-"+k:v for k,v in results.items()})
    with EVIDENCE.open("xb")as f:
        np.savez_compressed(f,**stored)


def report(split):
    clusters=[r["cluster"]for r in read(SOURCE/f"{split}.jsonl.gz")]
    with np.load(EVIDENCE,allow_pickle=False)as f:
        tables={k[len(split)+1:]:f[k]for k in f.files if k.startswith(split+"-")}
    print(split,"buy %, gain per 100 over H with H/S descendants or raw static; with H minus uniform")
    for k,values in tables.items():
        model=k.split("-")[0]
        n,full=tables[model+"-all"][:2]
        price,g=values[:2]
        scale=price.sum()/n.sum()
        always=full.sum()/n.sum()
        mean=g.sum()/n.sum()
        diff=mean-scale*always
        z=g-mean*n-scale*(full-always*n)-always*(price-scale*n)
        assert np.isclose(z.sum(),0)
        print(f"{k:25}",*np.round(100*values.sum(1)/n.sum(),3),
              fmt(100*(diff+z/n.mean()),clusters))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",action="store_true")
    p.add_argument("--valid",action="store_true")
    a=p.parse_args()
    if a.run:
        if EVIDENCE.exists():
            p.error("Value tables exist")
        generate()
    report("valid"if a.valid else "measure")
