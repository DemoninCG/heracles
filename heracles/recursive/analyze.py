"""R01/02 diagnostic accounting. Decisions share histories; cluster on both legs."""
from collections import Counter
import sys

import numpy as np
from scipy.stats import t

from fit import predict
from lab import DATA, HERE, SPLITS, digest, load, save
from price import label, utility
from propose import records
from replay import MODELS, UNIQUE
from signals import Batch, GRID


def cluster(delta,keys,split):
    x=np.asarray(delta,dtype=float)
    pair=np.asarray(keys)-SPLITS[split].start
    n=len(SPLITS[split])
    assert pair.min()>=0 and pair.max()<n
    mu=float(x.mean())
    residual=np.bincount(pair,x-mu,minlength=n)
    se=float(np.sqrt(n/(n-1)*np.dot(residual,residual))/len(x))
    d=float(se*t.ppf(.975,n-1))
    return dict(n=len(x),pp=100*mu,ci=[100*(mu-d),100*(mu+d)],
                wins10=int((x>=.10-1e-12).sum()),losses10=int((x<=-.10+1e-12).sum()))


def moves(b):
    a=load(DATA/(b.split+"-all.json.gz"))
    assert a["models"]==digest(MODELS) and a["arms"]==list(UNIQUE)
    assert [v[0] for v in a["rows"]]==[r[4] for r in b.all]
    return {k:[v[i][0] for v in a["rows"]] for i,k in enumerate(a["arms"],1)}


def review(b):
    jobs=[]
    for r,m in zip(b.all,moves(b)["raw"],strict=True):
        if m!=r[4][0]:
            jobs.extend(["moves "+r[3]+" "+s for s in (m,r[4][0])])
    label("review",jobs,9,"pat")


def delta(r,m,prices):
    if m==r[4][0]:
        return 0.
    return utility(prices,r[3],m)-utility(prices,r[3],r[4][0])


def diagnose(b):
    paired=[r for r in b.rows if len(r)>13]
    def flips(r):
        return [int(any(m[0]!=r[4][0] for m in v)) for v in ((r[12][0],r[12][6]),r[14:])]
    matched=np.array([flips(r) for r in paired])
    leverage=cluster(matched[:,0]-matched[:,1],[r[0] for r in paired],b.split)
    trace=dict(turns=len(b.all),traceable=len(b.rows),matched=len(paired),
        sites=Counter(r[7][4] for r in b.rows),target_control=matched.sum(0).tolist(),excess=leverage,
        changed=int(b.changed.any(1).sum()),flips=b.changed.sum(0).tolist(),
        deep_disagree=sum(r[4][0]!=r[5][0] for r in b.rows),
        any_deep_repair=int((b.deep.max(1)>0).sum()),any_deep_break=int((b.deep.min(1)<0).sum()),
        uniform_pp=(100*b.y.mean(0)).tolist(),
        same_switch=sum(r[12][0][0]==r[12][6][0]!=r[4][0] for r in b.rows),
        oracle=cluster(b.y.max(1),b.pair,b.split),worst=cluster(b.y.min(1),b.pair,b.split))
    return trace


def summary(b):
    s=b.split
    trace=diagnose(b)
    rec=dict(trace=trace,local={},adoption={},transfer={})
    keys=[r[0] for r in b.all]
    mask=np.array([len(r)>7 for r in b.all])
    orig=np.array([r[4][0] for r in b.all])
    deep=np.array([r[5][0] for r in b.all])
    if s!="fit":
        choices=moves(b)
        prices=b.prices | load(DATA/(s+"-more.json.gz"))["values"]
        shifts={}
    for k,p in UNIQUE.items():
        d=predict(b,p)
        if k!="ridge":
            ids=abs(d[:,None]-GRID).argmin(1)
            assert np.array_equal(d,GRID[ids])
            idx=np.arange(len(ids))
            local=b.y[idx,ids]
            changed=b.changed[idx,ids]
            rec["local"][k]=dict(**cluster(local,b.pair,s),edits=int((d!=0).sum()),
                  changes=int(changed.sum()),mean_abs=float(abs(d).mean()),
                  agreement=int(b.deep[idx,ids].sum()))
        if s=="fit":
            continue
        submitted=np.array(choices[k])
        different=orig!=submitted
        y=np.array([delta(r,m,prices) for r,m in zip(b.all,submitted,strict=True)])
        shifts[k]=y
        rec["adoption"][k]=dict(**cluster(y,keys,s),changes=int(different.sum()),
              gained=int((different & (deep==submitted)).sum()),
              lost=int((different & (deep==orig)).sum()),
              third=int((different & (deep!=orig) & (deep!=submitted)).sum()))
        if k=="ridge":
            continue
        same=np.array([m==r[12][i][0] for r,m,i in zip(b.rows,submitted[mask],ids,strict=True)])
        survives=changed & same
        rec["transfer"][k]=dict(local=int(changed.sum()),retained=int(survives.sum()),
             undone=int((changed & ~different[mask]).sum()),
             other=int((changed & ~same & different[mask]).sum()),
             unexpected=int((~changed & different[mask]).sum()),opaque=int(different[~mask].sum()),
             local_good=int((local>=.10-1e-12).sum()),
             retained_good=int((survives & (local>=.10-1e-12)).sum()),
             local_bad=int((local<=-.10+1e-12).sum()),
             retained_bad=int((survives & (local<=-.10+1e-12)).sum()),
             local_pp_complete=100*float(local.sum())/len(keys),
             retained_pp_complete=100*float(local[survives].sum())/len(keys),
             new_pp_complete=100*float(y.sum()-local[survives].sum())/len(keys))
        r=rec["transfer"][k]
        assert r["local"]==r["retained"]+r["undone"]+r["other"]
        assert int(different.sum())==r["retained"]+r["other"]+r["unexpected"]+r["opaque"]
    if s!="fit":
        rec["vs"]=dict()
        for k in ("raw-pair","flat","single","ridge","random","point","self"):
            rec["vs"][k]=dict(**cluster(shifts["raw"]-shifts[k],keys,s),
                     moves=sum(m!=n for m,n in zip(choices["raw"],choices[k],strict=True)))
    if s=="check":
        pat=load(DATA/"review.json.gz")["values"]
        z=np.array([delta(r,m,pat) for r,m in zip(b.all,choices["raw"],strict=True)])
        rec["review"]=dict(**cluster(z,keys,s),opposed=int((z*shifts["raw"]<0).sum()))
        rec["overlap"]={}
        for early in ("fit","tune"):
            r=Batch(early)
            fens={" ".join(x[8].split()[:4]) for x in r.rows}
            history={x[3] for x in r.all}
            rec["overlap"][early]=dict(prefix=sum(v[3] in history for v in b.all),
                       leaves=sum(" ".join(v[8].split()[:4]) in fens for v in b.rows))
    return rec


def models():
    attempts=[]
    routes={}
    for name in ("authors","authors-reissue","routes"):
        for k,j,r in records(name):
            attempts.append(r)
            if name=="routes":
                routes[k]=j["ids"].get(r.get("text"))
    return dict(calls=len(attempts),errors=sum("error" in r for r in attempts),
        bytes=sum(r["input_bytes"] for r in attempts),seconds=round(sum(r["seconds"] for r in attempts),3),
        routers=routes,reported_usd=sum(r.get("usd") or 0 for r in attempts))


if __name__=="__main__":
    for arg in sys.argv[1:]:
        if arg=="review":
            review(Batch("check"))
            continue
        result=summary(Batch(arg))
        result.update(script=digest(HERE/"analyze.py"),models=models())
        save(DATA/(arg+"-summary.json"),result)
        print(arg,result["trace"])
        if arg!="fit":
            print(result["adoption"]["raw"],result["transfer"]["raw"],result.get("review"))
