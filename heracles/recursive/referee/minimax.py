"""R25: exact two-judge synthesis under a single hard price limit."""
from itertools import product
import hashlib

import numpy as np

from local import (FAMILIES, HERE, MASKS, MODEL, OUT, SAMPLE, Trials, VALUES, code,
                   digest, fit_machine, load, save, scope, start)

RULES=OUT/"rules.json"
STRUCTURES=("curve","history","state","HS","HK")


def disputes(split):
    old=SAMPLE/(split+".json.gz")
    probes=load(OUT/old.name)
    assert probes["source"]==digest(old)
    pos=[]
    beta=[]
    levels=[]
    n=0
    for leg,row in zip(load(old)["rows"],probes["rows"],strict=True):
        assert leg[:3]==row[:3]
        selected=iter(row[-1])
        for e in leg[-1]:
            if e[19] or e[20]:
                trial=next(selected)
                assert e[0]==trial[0]
                pos.append(n)
                beta.append(e[13])
                levels.append(trial[-1])
            n+=1
        assert next(selected,None) is None
    return np.array(pos),np.array(beta),np.asarray(levels,dtype=np.int64)


def collect():
    data=Trials("fit")
    ix,beta,visits=disputes("fit")
    assert (data.w==1).all()
    # Use only P and U and only the first two horizons. Differences
    # on the omitted sites are zero for every possible judge.
    votes=(visits[:,:2,[1,4],0]>=beta[:,None,None]).sum(axis=1)-1
    _,h,s,k=data.fields
    address=((4*h+s)*4+k)*4+data.cap-1
    cells=np.zeros((256,3,33),dtype=np.int64)
    for j,v in enumerate(VALUES):
        a=data.reduce(v)
        gain=data.cut[1,ix,a[ix]]-data.old[1,ix]
        np.add.at(cells[:,:2,j],address[ix],votes*gain[:,None])
        work=data.cost[1,data.ix,a]-data.initial[1]
        np.add.at(cells[:,2,j],address,work)
    assert not cells[:,:,0].any()
    return cells.reshape(64,4,3,33)


def frontier(rows):
    """For each P,U keep cheapest/first, then strip dominated points.

    Sweep by decreasing P then U. A Fenwick tree supplies minimum work
    so far among points with at least the current U.
    """
    cheapest={}
    for p,u,w,index in rows:
        key=p,u
        if key not in cheapest or (w,index)<cheapest[key]:
            cheapest[key]=w,index
    ranks={u:i for i,u in enumerate(sorted({u for _,u in cheapest},reverse=True),1)}
    mins=[float("inf")]*(1+len(ranks))
    kept=[]
    for p,u in sorted(cheapest,reverse=True):
        w,index=cheapest[p,u]
        i=ranks[u]
        while i and mins[i]>w:
            i-=i&-i
        if i:
            continue
        kept.append((p,u,w,index))
        i=ranks[u]
        while i<len(mins):
            mins[i]=min(mins[i],w)
            i+=i&-i
    return kept


def robust(cells):
    prev=[(0,0,0,0)]
    for col in cells.reshape(-1,3,33).tolist():
        choices=frontier(zip(*col,range(33),strict=True))
        prev=frontier((p+a,u+b,w+c,i*33+j) for p,u,w,i in prev for a,b,c,j in choices)
    def order(x):
        p,u,w,i=x
        return (-min(p,u),-p-u,w,i)
    p,u,w,i=min((x for x in prev if x[2]<=0),key=order)
    indices=[]
    for _ in range(cells.size//99):
        i,j=divmod(i,33)
        indices.append(j)
    assert not i and min(p,u)>=0
    return p,u,w,indices[::-1]


def solve(joint):
    previous=load(MODEL)
    menus={}
    policies={}
    fields=np.indices((4,4,4)).reshape(3,-1)
    for kind in STRUCTURES:
        size=FAMILIES[kind]
        names=[task+"-"+kind for task in ("PS","US","RS")]
        for name in names:
            menus[name]=[]
        for mask in product(MASKS,repeat=2) if kind in ("HS","HK") else [()]:
            addr=code(kind,mask,None,*fields)
            cells=np.zeros((size,4,3,33),dtype=np.int64)
            np.add.at(cells,addr,joint)
            for i,name in enumerate(names):
                if i<2:
                    g,w,seq,width=fit_machine(cells[:,:,[i,2]])
                    if i==0:
                        old=previous["menu"][name][len(menus[name])]
                        assert old==[g,w,list(mask),seq,width]
                else:
                    p,u,w,seq=robust(cells)
                total=cells.reshape(-1,3,33)[np.arange(size*4),:,seq].sum(0).tolist()
                assert w==total[2]<=0
                assert (g==total[i] if i<2 else [p,u]==total[:2])
                menus[name].append([*total,list(mask),seq])
        for i,name in enumerate(names):
            def order(row):
                p,u,w,m,seq=row
                gain=(row[i],) if i<2 else (min(p,u),p+u)
                return (*[-x for x in gain],w,m,seq)
            p,u,w,m,seq=min(menus[name],key=order)
            table=VALUES[seq].reshape(size,4).tolist()
            policies[name]=dict(family=kind,masks=m,readout=table,P=p,U=u,extra=w)
            if i==0:
                ref=previous["programs"][name]
                assert (m,table)==(ref["masks"],ref["readout"])
            print(name,p,u,w,m,table,flush=True)
    return dict(menu=menus,programs=policies,cells=hashlib.sha256(joint.astype("<i8").tobytes()).hexdigest())


if __name__=="__main__":
    locks=start()
    assert not RULES.exists()
    result=solve(collect())
    locks.update({p.name:digest(p) for p in (HERE/"minimax.py",MODEL,OUT/"fit.json.gz")})
    save(RULES,dict(group=scope(),inputs=locks,**result))
