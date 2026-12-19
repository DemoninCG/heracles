"""R17. Constrained discrete synthesis over both the state update and the caller."""
import hashlib
import sys

import numpy as np
from scipy.stats import t

from depth_io import HERE, OLD, OUT, c_of, digest, lab, load, pins, save, scope
from automata import VALUES, execute, pool, symbols, transitions

MODELS=OUT/"policies.json"


class Sweeps:
    def __init__(self,split):
        path=OLD/(split+".json.gz")
        if split!="deployed":
            self.words=load(path)["words"]
        trace=load(OUT/(split+".json.gz"))
        if split=="deployed":
            self.words=trace["words"]
        else:
            assert digest(path)==trace["prior"]
        self.legs=len(trace["rows"])
        self.groups=sorted({r[0] for r in trace["rows"]})
        self.pairs=np.array([r[0] for r in trace["rows"] for _ in r[-1]])
        events=[v for r in trace["rows"] for v in r[-1]]
        self.n=len(events)
        self.v=np.arange(self.n)
        self.idx,self.h,self.r,self.cap=np.array([v[1:5] for v in events],dtype=np.int64).T
        self.c=np.array([c_of(w) for w in self.words])[self.idx]
        self.dispute=np.zeros(self.n,dtype=bool)
        self.judge=np.zeros((self.n,2),dtype=bool)
        self.work=np.zeros((self.n,5),dtype=np.int64)
        self.cut=np.zeros_like(self.work,dtype=bool)
        self.retry=np.zeros_like(self.cut)
        for i,v in enumerate(events):
            beta=v[10]
            end=11+3*(v[4]+1)
            if len(v)>end:
                self.dispute[i]=True
                self.judge[i]=v[-5]>=beta,v[-2]>=beta
            for k,j in enumerate(range(11,end,3)):
                self.work[i,k]=v[j+2]
                self.cut[i,k]=v[j+1]>=beta
                self.retry[i,k]=k!=0 and v[j]>=beta
        assert self.n==trace["stats"]["selected"] and self.dispute.sum()==trace["stats"]["disputed"]
        self.vote=(self.judge.sum(1)-1)*self.dispute
        self.base=self.reduce(0)
        self.at=self.cut[self.v,self.base].astype(np.int64)
        self.cost=self.work[self.v,self.base]
        self.teacher=load(OLD/"machines.json")["models"]["action"]

    def reduce(self,value):
        return np.clip(self.r-(self.h+4*value)//2048,0,self.cap)

    def collect(self):
        # Costs are signed differences vs X01, split by queried depth.
        keys={}
        ids=[]
        for i in self.idx:
            w=symbols(self.words[i])
            ids.append(keys.setdefault(w,len(keys)))
        grouped=np.zeros((len(keys),4,2,len(VALUES)),dtype=np.int64)
        by=np.array(ids),self.cap-1
        for j,v in enumerate(VALUES):
            action=self.reduce(v)
            gain=(self.cut[self.v,action]-self.at)*self.vote
            work=self.work[self.v,action]-self.cost
            np.add.at(grouped[:,:,0,j],by,gain)
            np.add.at(grouped[:,:,1,j],by,work)
        # R15's prefix-merging routine does exact integer sums via BLAS.
        assert self.n<2**53 and int(self.work.max(1).sum())<2**53
        assert not np.any(grouped[:,:,:,0])
        programs=transitions()
        sums=pool(keys,grouped.reshape(len(keys),-1),programs)
        cells=sums.reshape(len(programs),4,4,2,len(VALUES))
        return programs,cells[:,[0,2,3]],grouped.sum(0),len(keys)

    def actions(self,name,p):
        if name=="X":
            return self.base
        if name=="dense":
            return self.reduce(self.c)
        if name=="byte":
            x=np.array([self.teacher["decode"][execute(w,self.teacher["steps"])] for w in self.words])
            return self.reduce(x[self.idx])
        if name=="hit":
            return self.reduce(np.array(p["readout"])[self.cap-1])
        symbol=np.array([execute(w,p["steps"]) for w in self.words])[self.idx]
        x=np.array(p["readout"])[symbol,self.cap-1]
        return self.reduce(x)

    def results(self,action):
        cut=self.cut[self.v,action]
        work=self.work[self.v,action]
        gain=(cut-self.at)*self.vote
        base=self.at.astype(bool)
        arbiters=[]
        for ref in self.judge.T:
            a=(base!=ref)&self.dispute
            b=(cut!=ref)&self.dispute
            arbiters.append(dict(miss=int((b&ref).sum()),false=int((b&~ref).sum()),
                                  fixed=int((a&~b).sum()),broken=int((~a&b).sum())))
        assert 2*gain.sum()==sum(v["fixed"]-v["broken"] for v in arbiters)
        profile=dict(smaller=int((action<self.base).sum()),larger=int((action>self.base).sum()),
                     work=int(work.sum()),retries=int(self.retry[self.v,action].sum()),
                     found=int((cut&~base).sum()),lost=int((base&~cut).sum()),
                     net=int(gain.sum()),judges=arbiters)
        def groups(x):
            return np.bincount(self.pairs,weights=x,minlength=max(self.groups)+1)[self.groups].astype(np.int64)
        return profile,np.stack([groups(x) for x in (gain,work,np.ones(self.n))])


def frontier(rows):
    """Pairs (net corrections, (extra work, lexicographic code)), greatest net first."""
    best={}
    for gain,cost,code in rows:
        if gain not in best or (cost,code)<best[gain]:
            best[gain]=cost,code
    points=[]
    for gain in sorted(best,reverse=True):
        cost,code=best[gain]
        if not points or cost<points[-1][1]:
            points.append((gain,cost,code))
    return points


def fit_machine(cells):
    prev=[(0,0,0)]
    for gain,cost in cells.reshape(-1,2,len(VALUES)).tolist():
        ways=frontier(zip(gain,cost,range(len(VALUES)),strict=True))
        prev=frontier((g+a,w+b,33*i+j) for g,w,i in prev for a,b,j in ways)
    g,w,code=next(x for x in prev if x[1]<=0)
    indices=[]
    for _ in range(cells.size//66):
        code,v=divmod(code,33)
        indices.append(v)
    assert not code and g>=0
    return [g,w,indices[::-1],len(prev)]


def train():
    locks=pins()
    d=Sweeps("fit")
    machines,blocks,hit,strings=d.collect()
    scores=[fit_machine(cells) for cells in blocks]
    def best(ids):
        return min(ids,key=lambda i:(-scores[i][0],scores[i][1],i))
    def describe(i):
        gain,delta,seq,_=scores[i]
        a,b,c=VALUES[seq].reshape(3,4).tolist()
        return dict(id=i,net=gain,delta=delta,steps=machines[i].tolist(),readout=[a,[0]*4,b,c])
    g,w,seq,width=fit_machine(hit)
    programs=dict(joint=describe(best(range(3680))),frozen=describe(d.teacher["id"]),
                  last=describe(best(range(3680,3686))),
                  hit=dict(net=g,delta=w,readout=VALUES[seq].tolist()))
    for name,p in programs.items():
        r,_=d.results(d.actions(name,p))
        assert r["net"]==p["net"] and r["work"]-d.cost.sum()==p["delta"]<=0
        print(name,p,flush=True)
    full=OUT/"fronts.json.gz"
    save(full,dict(strings=strings,optima=scores,hit=[g,w,seq,width],
                   cells=hashlib.sha256(blocks.astype("<i8").tobytes()).hexdigest()))
    save(MODELS,dict(inputs=locks|{p.name:digest(p) for p in (OUT/"fit.json.gz",full,
                     HERE/"budget.py",OLD/"machines.json")},group=scope(),programs=programs))


def ratio(x,y,scale):
    q=float(x.sum())/float(y.sum())
    m=len(y)
    rad=float(t.ppf(.975,m-1)*np.linalg.norm(x-q*y)*np.sqrt(m/(m-1))/y.sum())
    return [scale*v for v in (q,q-rad,q+rad)]


def score(split):
    pins()
    d=Sweeps(split)
    policies=load(MODELS)
    assert policies["inputs"]["budget.py"]==digest(HERE/"budget.py")
    table={}
    groups={}
    menu=dict(X=None,dense=None,byte=None,**policies["programs"])
    if split=="deployed":
        menu={k:menu[k] for k in ("X","joint")}
    for k,p in menu.items():
        table[k],groups[k]=d.results(d.actions(k,p))
        print(split,k,table[k],flush=True)
    contrasts={}
    for k in ("X","frozen","last","hit","dense","byte"):
        if k not in menu:
            continue
        gain,work,n=groups["joint"]
        g,w,m=groups[k]
        assert np.array_equal(n,m)
        contrasts[k]=dict(net=ratio(gain-g,n,10000),work=ratio(work-w,w,100))
    print(split,contrasts,flush=True)
    save(OUT/(split+"-score.json"),dict(source=digest(OUT/(split+".json.gz")),policies=digest(MODELS),
            group=scope(),queries=d.n,pairs=len(d.groups),forks=d.legs,disputes=int(d.dispute.sum()),
            split_vote=int((d.judge[:,0]!=d.judge[:,1]).sum()),table=table,contrasts=contrasts))


if __name__=="__main__":
    for arg in sys.argv[1:]:
        if arg=="train":
            train()
        else:
            assert arg in lab.SPLITS
            score(arg)
