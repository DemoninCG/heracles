"""R15. Exhaustive finite-state synthesis with optimal signed numerical readouts."""
from itertools import combinations_with_replacement, product
import sys

import numpy as np
from scipy.stats import t

from inputs import HERE, MODEL, OUT, c_of, digest, guard, load, save

GRID=[1,4,16,32,64,96,144,256,400,576,784,1024,1600,2400,4000,8000]
VALUES=np.array([0]+[-v for v in GRID]+GRID,dtype=np.int64)
PAIRS=np.array(list(combinations_with_replacement(range(16),2)))


def transitions():
    # Weak and strong transitions, including equality.
    def nested(sign):
        maps=[p for p in combinations_with_replacement(range(4),4)
              if sign*(p[1]-1)>0 and all(sign*(s-i)>=0 for i,s in enumerate(p))]
        return [(a,b) for a,b in product(maps,repeat=2)
                if all(sign*(y-x)>=0 for x,y in zip(a,b))]
    ages=[(1,1,1,k) for k in (1,2)]
    rec=[(*l,*w,a) for l,w,a in product(nested(-1),nested(1),ages)]
    last=[((0,)*4,(0,)*4,(i,)*4,(j,)*4,a)
          for i,j in combinations_with_replacement((2,3),2) for a in ages]
    assert len(rec)==3680 and len(last)==6
    return np.array(sorted(rec)+sorted(last),dtype=np.uint8)


def symbols(w):
    return bytes(4 if c=="." else 2*c.islower()+int(c.lower()>="c") for c in w)


def execute(word,table):
    s=1
    for op in symbols(word):
        s=table[op][s]
    return s


class Data:
    def __init__(self,split):
        d=load(OUT/(split+".json.gz"))
        self.n=d["total"]
        self.words=d["words"]
        self.pairs=sorted({r[0] for r in d["rows"]})
        self.forks=len(d["rows"])
        self.blank=sum(r[4] for r in d["rows"])
        self.den={p:0 for p in self.pairs}
        obs=[]
        for p,_,_,_,blank,rows in d["rows"]:
            self.den[p]+=blank+sum(v[-1] for v in rows)
            obs.extend((p,*v) for v in rows)
        self.p,self.i,self.h,self.r,self.cap,self.f=np.array(obs,dtype=np.int64).T
        assert self.f.sum()==d["nonempty"]==self.n-self.blank and sum(self.den.values())==self.n
        self.c=np.array(list(map(c_of,self.words)))[self.i]
        self.base=self.reduce(0)
        self.target=self.reduce(self.c)

    def reduce(self,c):
        return np.minimum(self.cap,np.maximum(0,self.r-((self.h+4*c)>>11)))

    def costs(self):
        # Equal words after depth binning follow exactly the same path, even
        # when the true C and the required action differ between observations.
        keys={}
        bins=[]
        for w in self.words:
            k=symbols(w)
            bins.append(keys.setdefault(k,len(keys)))
        ids=np.array(bins)[self.i]
        m=len(keys)
        score=np.zeros((m,len(VALUES)*2),dtype=np.int64)
        for i,x in enumerate(VALUES):
            np.add.at(score[:,i],ids,self.f*(self.reduce(x)!=self.target))
            np.add.at(score[:,len(VALUES)+i],ids,self.f*abs(x-self.c))
        assert score.max()<=self.n*16000<2**53
        return keys,score

    def measure(self,program):
        if program=="oracle":
            # Teacher-informed lower bound. Prefer the closest magnitude
            # among exact actions, otherwise the closest available value.
            best=np.full(len(self.i),10**9,dtype=np.int64)
            value=np.zeros_like(best)
            for x in VALUES:
                loss=(self.reduce(x)!=self.target)*20000+abs(x-self.c)
                value[loss<best]=x
                best=np.minimum(best,loss)
        elif program=="neutral":
            value=np.zeros_like(self.c)
        else:
            lookup=[program["decode"][execute(w,program["steps"])] for w in self.words]
            value=np.array(lookup)[self.i]
        result=self.reduce(value)
        changed=self.target!=self.base
        wrong=result!=self.target
        def count(mask):
            return int(self.f@mask)
        s=dict(errors=count(wrong),missed=count(changed&(result==self.base)),
               added=count(~changed&wrong),other=count(changed&wrong&(result!=self.base)),
               different=count(result!=self.base),abs_c=count(abs(value-self.c)))
        assert s["errors"]==s["missed"]+s["added"]+s["other"]
        per=np.bincount(self.p,weights=self.f*wrong,minlength=max(self.pairs)+1)
        return s,per[self.pairs].astype(np.int64)


def pool(keys,costs,programs):
    """Merge two prefixes exactly if every machine finishes in the same state."""
    totals=np.zeros((len(programs),4,costs.shape[1]),dtype=np.int64)
    pos=np.arange(len(programs))
    ordered=sorted(keys,key=keys.get)
    # The vector of states after a prefix is itself a state of a larger
    # machine. Build only its reachable part. A cache flush affects speed,
    # never the per-word costs or the enumeration order.
    def fresh():
        initial=bytes([1])*len(programs)
        return {initial:0},[np.frombuffer(initial,dtype=np.uint8)],{}
    seen,vectors,edges=fresh()
    for start in range(0,len(ordered),2048):
        chunk=ordered[start:start+2048]
        states=np.empty((len(chunk),len(pos)),dtype=np.uint8)
        for i,word in enumerate(chunk):
            if len(vectors)>16384:
                seen,vectors,edges=fresh()
            node=0
            for op in word:
                key=5*node+op
                if key not in edges:
                    result=programs[pos,op,vectors[node]].tobytes()
                    if result not in seen:
                        seen[result]=len(vectors)
                        vectors.append(np.frombuffer(result,dtype=np.uint8))
                    edges[key]=seen[result]
                node=edges[key]
            states[i]=vectors[node]
        block=costs[start:start+len(chunk)].astype(np.float64)
        # All operands and all *partial* sums are integers below 2^53.
        for state in range(4):
            sums=(states.T==state).astype(np.float64)@block
            totals[:,state]+=sums.astype(np.int64)
    assert np.all(totals.sum(1)==costs.sum(0))
    return totals


def decode(totals):
    a,b=PAIRS.T
    i=totals[:,0,1:17].argmin(1)
    j=(totals[:,2,17+a]+totals[:,3,17+b]).argmin(1)
    v=np.arange(len(totals))
    cost=(totals[v,0,i+1]+totals[v,1,0]+totals[v,2,a[j]+17]+totals[v,3,b[j]+17])
    code=np.stack((VALUES[i+1],np.zeros_like(i),VALUES[a[j]+17],VALUES[b[j]+17]),axis=1)
    return cost,code


def train():
    guard()
    d=Data("fit")
    machines=transitions()
    words,score=d.costs()
    totals=pool(words,score,machines)
    act,values=decode(totals[:,:,:33])
    numeric,means=decode(totals[:,:,33:])
    def program(i,dec):
        return dict(id=int(i),steps=machines[i].tolist(),decode=dec[i].tolist())
    index=act[:-6].argmin()
    memoryless=len(act)-6+act[-6:].argmin()
    raw=numeric[:-6].argmin()
    models=dict(action=program(index,values),last=program(memoryless,values),
                value=program(raw,means),recode=program(raw,values))
    for k,p in models.items():
        s,_=d.measure(p)
        assert s["abs_c" if k=="value" else "errors"]==(numeric if k=="value" else act)[p["id"]]
        print(k,p,s,flush=True)
    path=OUT/"optima.json.gz"
    save(path,dict(words=len(words),action=act.tolist(),value=numeric.tolist(),
                   decode=values.tolist(),median=means.tolist()))
    save(MODEL,dict(inputs={p.name:digest(p) for p in (HERE/"R15.md",HERE/"automata.py",
                    OUT/"fit.json.gz",path)},grid=GRID,models=models))


def score(split):
    guard()
    d=Data(split)
    m=load(MODEL)
    assert m["inputs"]["automata.py"]==digest(HERE/"automata.py")
    counts={}
    error={}
    for k,p in {**m["models"],"neutral":"neutral","oracle":"oracle"}.items():
        s,per=d.measure(p)
        counts[k]=s
        error[k]=per
        print(split,k,s,flush=True)
    n=len(d.pairs)
    contrasts={}
    for k in ("last","value","recode"):
        sums=error["action"]-error[k]
        avg=float(sums.sum())/d.n
        resid=sums-avg*np.array([d.den[p] for p in d.pairs])
        radius=float(t.ppf(.975,n-1)*np.linalg.norm(resid)*np.sqrt(n/(n-1))/d.n)
        contrasts[k]=[avg,avg-radius,avg+radius]
    print(split,d.forks,d.n,d.blank,n,contrasts,flush=True)
    save(OUT/(split+"-loss.json"),dict(model=digest(MODEL),trace=digest(OUT/(split+".json.gz")),
        queries=d.n,blank=d.blank,pairs=n,forks=d.forks,counts=counts,contrasts=contrasts))


if __name__=="__main__":
    for name in sys.argv[1:]:
        if name=="train":
            train()
        else:
            score(name)
