"""R20–21. Cross the level receiving credit, the price and the wiring."""
from itertools import product
import hashlib

import numpy as np

from paths import DEPTH, HERE, OLD, OUT, PRIOR, digest, load, save, scope
from limit import gentle
from automata import VALUES, execute
from budget import fit_machine, ratio

PLAN="cb1de60286718ed4e54d774d9fb5a286f95b5120b1e73b2db59a26e1a32683dc"
FAMILIES={"curve":1,"seen":2,"history":4,"state":4,"K":4,"HS":4,"HK":4}
MASKS=range(2,16,2)
NAMES=("child_net","parent_net","child_work","suffix_work")
MODEL=OUT/"models.json"


def code(which,masks,seen,h,s,k):
    if which=="curve":
        return h*0
    if which in ("HS","HK"):
        a,b=masks
        return 2*((a>>h)&1)+((b>>(s if which=="HS" else k))&1)
    return dict(seen=seen,history=h,state=s,K=k)[which]


class Trials:
    def __init__(self,split):
        path=OUT/(split+".json.gz")
        data=load(path)
        assert data["history"]==digest(OLD/path.name)
        words=load(OLD/path.name)["words"]
        self.joint=load(PRIOR/"policies.json")["programs"]["joint"]
        self.groups=sorted({r[0] for r in data["rows"]})
        self.pair=np.array([row[0] for row in data["rows"] for _ in row[-1]])
        rows=[e for r in data["rows"] for e in r[-1]]
        n=len(rows)
        self.ix=np.arange(n)
        self.w=np.array([256 if e[1]>=64 else 1 for e in rows])
        idx,self.h,self.r,self.cap=np.array([e[4:8] for e in rows]).T
        self.base=self.reduce(0)
        h=np.searchsorted([0,1,144],self.h,side="right")
        states=np.array([execute(w,self.joint["steps"]) for w in words]+[1])
        self.fields=((idx>=0).astype(int),h,states[idx],np.minimum(3,self.base))
        self.cut=np.zeros((2,n,5),dtype=np.int64)
        self.cost=np.zeros_like(self.cut)
        self.judges=np.zeros((2,n,2),dtype=bool)
        self.retry=np.zeros((n,5),dtype=bool)
        for i,row in enumerate(rows):
            beta=row[13]
            for j,(first,final,c,_,score,total,_) in enumerate(row[18]):
                self.cut[:,i,j]=(final>=beta,score>=beta)
                self.cost[:,i,j]=(c,total)
                self.retry[i,j]=j!=0 and first>=beta
            for k,refs in enumerate(row[19:]):
                if refs:
                    self.judges[k,i]=refs[0]>=beta,refs[2]>=beta
        self.old=self.cut[:,self.ix,self.base]
        self.initial=self.cost[:,self.ix,self.base]
        self.vote=self.judges.sum(2)-1  # nondisputed sites have identical cuts, hence zero delta
        assert int(self.cost.max())*int(self.w.sum())<2**53

    def reduce(self,v):
        return np.clip(self.r-(self.h+4*v)//2048,0,self.cap)

    def action(self,name,model):
        if name=="X":
            return self.base
        if name=="R17":
            return self.reduce(np.array(self.joint["readout"])[self.fields[2],self.cap-1])
        addr=code(model["family"],model["masks"],*self.fields)
        return self.reduce(np.array(model["readout"])[addr,self.cap-1])

    def totals(self):
        # All 33 actions on every joint address. Aggregate once, then remap.
        dims=(2,4,4,4,4)
        order=np.ravel_multi_index((*self.fields,self.cap-1),dims)
        cells=np.empty((np.prod(dims),4,len(VALUES)),dtype=np.int64)
        for j,v in enumerate(VALUES):
            a=self.reduce(v)
            score=(self.cut[:,self.ix,a]-self.old)*self.vote
            work=self.cost[:,self.ix,a]-self.initial
            for i,x in enumerate((*score,*work)):
                cells[:,i,j]=np.bincount(order,weights=self.w*x,minlength=len(cells))
        assert not cells[:,:,0].any()
        return cells.reshape(-1,4,4,len(VALUES))

    def measure(self,a):
        cuts=self.cut[:,self.ix,a]
        work=self.cost[:,self.ix,a]
        delta=cuts-self.old
        gain=delta*self.vote
        def total(v):
            return int((v*self.w).sum())
        judges={}
        for i,side in enumerate(("child","parent")):
            horizons=[]
            for vote in self.judges[i].T:
                fixed=total((delta[i]!=0)&(cuts[i]==vote))
                broken=total((delta[i]!=0)&(cuts[i]!=vote))
                horizons.append([fixed,broken])
            assert sum(x-y for x,y in horizons)==2*total(gain[i])
            judges[side]=dict(found=total(delta[i]>0),lost=total(delta[i]<0),votes=horizons)
        table=dict(zip(NAMES,map(total,(*gain,*work))))
        table.update(less=total(a<self.base),more=total(a>self.base),retries=total(self.retry[self.ix,a]),
                     both=total((delta[0]!=0)&(delta[1]!=0)),**judges)
        def grouped(v):
            return np.bincount(self.pair,weights=v*self.w,minlength=max(self.groups)+1)[self.groups].astype(np.int64)
        grouped_metrics=np.array([grouped(v) for v in (*gain,*work,np.ones(len(a)))])
        breakdown={}
        for group,field in (("seen",self.fields[0]),("depth",self.cap+2)):
            breakdown[group]=[[int(k),total(field==k),
                *(total((field==k)*v) for v in (*gain,*(work-self.initial)))] for k in np.unique(field)]
        return table,grouped_metrics,breakdown


def fit(data):
    joint=data.totals()
    fields=np.indices((2,4,4,4)).reshape(4,-1)
    programs={}
    menu={}
    for task,(g,w) in {"CC":(0,2),"CS":(0,3),"PS":(1,3)}.items():
        for family,size in FAMILIES.items():
            if task!="PS" and family in ("K","HS","HK"):
                continue
            name=task+"-"+family
            menu[name]=[]
            for masks in (product(MASKS,repeat=2) if family in ("HS","HK") else [()]):
                addresses=code(family,masks,*fields)
                costs=np.zeros((size,4,2,len(VALUES)),dtype=np.int64)
                np.add.at(costs,addresses,joint[:,:,[g,w]])
                gain,work,seq,width=fit_machine(costs)
                menu[name].append([gain,work,list(masks),seq,width])
            g0,w0,masks,seq,width=min(menu[name],key=lambda x:(-x[0],x[1],x[2]))
            programs[name]=dict(family=family,masks=masks,readout=VALUES[seq].reshape(size,4).tolist(),
                                net=g0,extra=w0,width=width)
            measured=data.measure(data.action(name,programs[name]))[0]
            assert measured[NAMES[g]]==g0 and g0>=0
            assert measured[NAMES[w]]-int(data.initial[w-2]@data.w)==w0<=0
            print(name,g0,w0,masks,programs[name]["readout"],flush=True)
    return programs,menu,hashlib.sha256(joint.astype("<i8").tobytes()).hexdigest()


def contrasts(programs):
    yield from ((name,"X") for name in ["R17",*programs])
    for family in ("curve","seen","history","state"):
        yield "CS-"+family,"CC-"+family
        yield "PS-"+family,"CS-"+family
    for kind in ("CS","PS"):
        for base in ("curve","history","seen"):
            yield kind+"-state",kind+"-"+base
    yield "PS-HS","PS-HK"
    for name,extra in (("PS-HS","state"),("PS-HK","K")):
        for base in (extra,"history","curve"):
            yield name,"PS-"+base


def score(data,split,programs):
    table,groups,details={},{},{}
    for name,p in dict(X=None,R17=None,**programs).items():
        table[name],groups[name],details[name]=data.measure(data.action(name,p))
    tests={}
    for a,b in contrasts(programs):
        x,y=groups[a],groups[b]
        tests[a+"/"+b]={name:ratio(x[i]-y[i],y[4] if i<2 else y[i],10000 if i<2 else 100)
                        for i,name in enumerate(NAMES)}
    print(split,[(k,*(v[name] for name in NAMES)) for k,v in table.items()],flush=True)
    save(OUT/(split+"-score.json"),dict(group=scope(),models=digest(MODEL),
         source=digest(OUT/(split+".json.gz")),pairs=len(data.groups),weight=int(data.w.sum()),
         table=table,contrasts=tests,detail=details))


if __name__=="__main__":
    locks=gentle()
    assert digest(HERE/"R21.md")==PLAN
    training=Trials("fit")
    programs,menu,cells=fit(training)
    locks.update({p.name:digest(p) for p in (HERE/"R21.md",HERE/"fit.py",DEPTH/"budget.py",
                                              OUT/"fit.json.gz",PRIOR/"policies.json")})
    save(MODEL,dict(inputs=locks,group=scope(),programs=programs,menu=menu,cells=cells))
    score(training,"fit",programs)
    del training
    for split in ("tune","check"):
        score(Trials(split),split,programs)
