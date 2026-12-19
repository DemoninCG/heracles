"""Recompute R04 diagnostics and opening-cluster intervals from archived forks."""
import sys

import numpy as np
from scipy.stats import t

from common import OUT, ROOT, digest, lab, load, pins, save
import depth
import grade
from price import read


def interval(values,keys):
    x=np.asarray(values,float)
    i=np.asarray(keys)
    n=len(x)
    assert len(i)==n
    k=len(set(i))
    mean=float(np.mean(x))
    sums=np.bincount(i,weights=x-mean)
    se=np.linalg.norm(sums)*np.sqrt(k/(k-1))/n
    r=float(t.ppf(.975,k-1)*se)
    return dict(n=n,groups=k,pp=100*mean,ci=[100*(mean-r),100*(mean+r)])


def difference(s,old,new,prices):
    if old==new:
        return 0.
    return prices["moves "+s+" "+old][1]-prices["moves "+s+" "+new][1]


def agreement(split):
    prices=load(lab.DATA/(split+"-price.json.gz"))["values"]
    assert all(v[-1]!="bound" for v in prices.values())
    leaf=load(lab.DATA/"fit-leaf.json.gz")["values"]
    y,keys,same,direction=[],[],[],[]
    categories=[]
    for r in read(split):
        if len(r)==7:
            continue
        keys.append(r[0])
        b,d=r[4][0],r[5][0]
        moves=[a[0] for a in r[12]]
        row=[difference(r[3],b,m,prices) for m in moves]
        y.append(row)
        same.append(moves[0]==moves[6])
        if split=="fit":
            direction.append(np.sign(leaf[r[8]][0]-r[7][7]))
        for m,z in zip(moves,row,strict=True):
            if m!=b:
                categories.append((r[0],0 if m==d else 1 if d==b else 2,z))
    y=np.array(y)
    a,b=y[:,0],y[:,6]
    valid=(a!=0)|(b!=0)
    def corr(test):
        return dict(n=int(test.sum()),corr=float(np.corrcoef(a[test],b[test])[0,1]))
    rec=dict(ever=corr(valid),distinct=corr(valid & ~np.array(same)))
    if direction:
        rec["ties"]=int(np.sum(np.array(direction)==0))
        rec["toward_minus_away"]={str(j):interval((y[:,3+k]-y[:,3-k])*direction,keys)
                                   for k,j in enumerate([4,16,48],1)}
    keys,cats,v=map(np.array,zip(*categories))
    means=[]
    for k,name in enumerate(("to","away","third")):
        rec[name]=interval(v[cats==k],keys[cats==k])
        means.append(rec[name]["pp"]/100)
    return rec,np.array(means),cats,v


def measure(keys,values,changed):
    z=np.array(values)
    return dict(**interval(z,keys),changed=int(sum(changed)),positive=int((z>0).sum()),
                negative=int((z<0).sum()),sd_pp=float(100*z.std(ddof=1)),
                required_002=int(np.ceil((1.96*100*z.std(ddof=1)/.02)**2)))


def price_test():
    a,means,_,_=agreement("fit")
    b,_,categories,observed=agreement("tune")
    pred=means[categories]
    r2=float(1-((observed-pred)**2).sum()/((observed-observed.mean())**2).sum())
    res=dict(fit=a,tune=b,tune_explained=r2,first={},jitter={})
    fill=load(grade.FILL)
    assert sorted(fill["values"])==grade.missing()
    prices=grade.old() | fill["values"]
    assert all(v[-1]!="bound" for v in prices.values())
    for name,f in grade.GAMES.items():
        opts=list(grade.first(f))
        both=res["first"][name]={}
        for color,sel in [("white",0),("black",1),("all",None)]:
            subset=[r for r in opts if sel is None or r[1]==sel]
            both[color]=measure([r[0] for r in subset],
                                [difference(s,u,v,prices) for _,_,s,u,v in subset],
                                [u!=v for _,_,_,u,v in subset])
    arms=list(grade.tune())
    for group,subset in [("all",arms),("traced",[(r,m) for r,m in arms if len(r)>7])]:
        tab=res["jitter"][group]={}
        keys=[r[0] for r,_ in subset]
        for arm in ["1408","1472","1600","1664","flat","raw"]+(["one"] if group=="traced" else []):
            values=[difference(r[3],r[4][0],m[arm],prices) for r,m in subset]
            changed=[r[4][0]!=m[arm] for r,m in subset]
            tab[arm]=measure(keys,values,changed)
            tab[arm].update(to=sum(m[arm]==r[5][0]!=r[4][0] for r,m in subset),
                            away=sum(m[arm]!=r[5][0]==r[4][0] for r,m in subset))
        for other in ("flat","1664"):
            tab["raw-"+other]=interval([difference(r[3],m[other],m["raw"],prices) for r,m in subset],keys)
    return res


def budget_test():
    rows=load(OUT/"depth.json.gz")["rows"]
    depth.verify(rows)
    out={}
    common=[r for r in rows if all(len(a)==13 for a in r[3])]
    def changed(a,idx):
        return int(any(a[i][0]!=a[0][0] for i in idx))
    for j,k in enumerate([1536,24576,98304]):
        matched=[r for r in rows if len(r[3][j])==13]
        rec=out[str(k)]={}
        for name,subset in [("all",rows),("matched",matched),("common",common)]:
            v=[r[3][j] for r in subset]
            keys=[r[0] for r in subset]
            slots={"less":[2],"more":[3],"flat":[4]}
            if name!="all":
                slots.update(target=[6,9],control=[11,12],small=[7,8],minus4=[7],plus4=[8])
            tab=rec[name]=dict(n=len(v),traced=sum(len(a)>5 for a in v),
                               depth=float(np.median([a[0][2] for a in v])))
            for key,idx in slots.items():
                tab[key]=sum(changed(a,idx) for a in v)
            if name!="all":
                tab["excess"]=interval([changed(a,[6,9])-changed(a,[11,12]) for a in v],keys)
            if j and name=="common":
                tab["delta"]={key:interval([changed(r[3][j],idx)-changed(r[3][0],idx) for r in common],keys)
                              for key,idx in slots.items()}
    return out


if __name__=="__main__":
    pins()
    for arg in sys.argv[1:]:
        path=OUT/(arg+"-stats.json")
        result={"proxy":price_test,"depth":budget_test}[arg]()
        if path.exists():
            assert result==load(path)
            print(arg,"reproduced")
        else:
            save(path,result)
            if arg=="proxy":
                print(result["fit"],"r2",result["tune_explained"],result["first"])
            else:
                print([(k,r["all"],r["matched"]) for k,r in result.items()])
