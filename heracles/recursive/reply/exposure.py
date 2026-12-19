"""Describe the fixed-history interventions. No outcomes, engine rankings or Elo."""
from collections import Counter

import numpy as np
from scipy.stats import t

from base import OUT, ROOT, digest, load, save


def ratio(a,b,keys):
    """Percent change in total counts. Cluster the ratio linearization on openings."""
    x,y=np.asarray(a),np.asarray(b)
    r=x.sum()/y.sum()
    g=len(set(keys))
    errors=np.bincount(keys,weights=x-r*y)
    spread=t.ppf(.975,g-1)*np.linalg.norm(errors)*np.sqrt(g/(g-1))/y.sum()
    return dict(percent=float(100*(r-1)),ci=[float(100*(r-spread-1)),float(100*(r+spread-1))])


def analyze(d,idx):
    keys=d["keys"]
    groups=[r[0] for r in d["rows"]]
    rows=[r[3][idx] for r in d["rows"]]
    out={}
    for col,k in enumerate(keys):
        stats=[]
        for turn in range(3 if col<6 else 1):
            v=[r[col][turn] for r in rows]
            base=[r[0][turn] for r in rows]
            def work(x):
                return [s[4] or s[3] for s in x]
            names=["nodes","d8","reads","duels","swaps","tested","less","more","checked","stale","writes"]
            totals={n:sum(a[j] for a in v) for j,n in enumerate(names,3)}
            stats.append(dict(n=len(v),used=sum(bool(a[7]+a[9]+a[10]) for a in v),
                              moved=sum(a[0]!=b[0] for a,b in zip(v,base)),
                              changed=sum(a[:4]!=b[:4] for a,b in zip(v,base)),
                              depth=sum(a[2] for a in v)/len(v),reached=sum(bool(a[4]) for a in v),
                              work8=sum(work(v)),vsX=ratio(work(v),work(base),groups),**totals))
        entry=dict(turns=stats)
        if 0<col<6:
            cases=Counter()
            for r in rows:
                old=r[0][2][0]
                full,past,now=[v[0] for v in r[col][2:]]
                if old!=full:
                    cases["moves"]+=1
                    cases["past"]+=int(past==full)
                    cases["now"]+=int(now==full)
                    cases["both"]+=int(past==now==full)
                    cases["neither"]+=int(past!=full and now!=full)
                    cases["third_past"]+=int(past not in (old,full))
                    cases["third_now"]+=int(now not in (old,full))
                elif past!=old or now!=old:
                    cases["hidden"]+=1
            entry["carry"]=dict(cases)
        if k in ("both","joint_both"):
            a=1 if k=="both" else 4
            def compare(turn):
                changes=Counter()
                for r in rows:
                    old,order,reduce,full=[r[i][turn][0] for i in (0,a,2,col)]
                    if full!=old:
                        changes["moves"]+=1
                        changes["order"]+=int(order==full)
                        changes["reduce"]+=int(reduce==full)
                        changes["both"]+=int(order==reduce==full)
                        changes["neither"]+=int(order!=full and reduce!=full)
                    elif order!=old or reduce!=old:
                        changes["hidden"]+=1
                return dict(changes)
            entry["joint"]=[compare(i) for i in range(3)]
        out[k]=entry
    return out


if __name__=="__main__":
    d=load(OUT/"turns.json.gz")
    keys=d["keys"]
    s={str(n):analyze(d,i) for i,n in enumerate((16384,98304))}
    for cap,result in s.items():
        for k,x in result.items():
            a=x["turns"][0]
            print(cap,k,a["n"],a["used"],a["moved"],a["swaps"],a["less"]+a["more"],
                  round(a["vsX"]["percent"],2),x.get("carry",""))
    save(OUT/"exposure.json",dict(source=digest(OUT/"turns.json.gz"),
         script=digest(ROOT/"exposure.py"),budgets=s))
