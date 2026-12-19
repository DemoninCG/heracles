"""R02. Fit finite counterfactual cost tables, grow reusable programs, refit FE."""
from itertools import combinations
import json
import random
import time

import numpy as np

from lab import DATA, HERE, digest, save
from reissue import completed
from signals import Batch, FACTS, GRID, PARAM, Q, VOCAB, lut, point_labels

ORDER = np.array([3,2,4,1,5,0,6])  # prefer zero, then smaller magnitude
REG = np.abs(GRID)*0.000016
PENALTY = np.array([.085,.050,.025,0,.025,.050,.085])


def choose(values, penalty):
    return ORDER[(values-penalty)[...,ORDER].argmax(-1)]


def group(addr,pay,n):
    return np.array([np.bincount(addr,weights=y,minlength=n) for y in pay.T]).T


def coordinate(cube, penalty):
    """64 inner addresses × 8 contexts × 7 returns. Each sweep solves
    the outer entries, then all 8 choices for *each* inner address.
    Penalize active outer cells; assigning one more inner address to an
    existing code pays no new penalty. Do not double count the penalty."""
    pair = choose(cube.sum(1),penalty)
    idx = np.arange(64)
    best = None
    for start in (pair,idx//8,idx%8):
        inner=start.copy()
        prev=-np.inf
        for _ in range(8):
            # aggregate all contributions using the same code, then backtrace
            totals=np.zeros((8,8,7))
            np.add.at(totals,inner,cube)
            outer=choose(totals,penalty)
            costs=sum(cube[:,i,outer[:,i]] for i in range(8))
            value=costs[idx,inner].sum()-penalty[outer].sum()
            assert value+1e-8>=prev
            if best is None or value>best[0]:
                best=(float(value),inner.copy(),outer)
            new=costs.argmax(1)
            if value<=prev+1e-12 or np.array_equal(new,inner):
                break
            prev,inner=value,new
    return best


def table(f,arr,penalty):
    if len(f)==3:
        value,inner,outer=coordinate(arr.reshape(64,8,7),penalty)
        return dict(features=f,inner=inner.tolist(),outer=outer.ravel().tolist(),value=value)
    out=choose(arr,penalty)
    return dict(features=f,outer=out.tolist(),
                value=float((arr-penalty)[np.arange(len(out)),out].sum()))


def address(x,f):
    a=x[f[0]]
    for name in f[1:]:
        a=8*a+x[name]
    return a


def codes(program,addr):
    if "inner" in program:
        addr=8*np.array(program["inner"])[addr//8]+addr%8
    return np.array(program["outer"])[addr]


def predict(b,p):
    if "w1" in p:
        params=dict(PARAM,NNUE_W1=np.array(p["w1"]),NNUE_B1=np.array(p["b1"]))
        t=lut(params)
        q=activations(b)
        h=b.x["phase"]
        v=(t[h[:,None],np.arange(96),q].sum(1)+params["NNUE_B1"][h])>>4
        return v-np.array([r[7][7]-r[10] for r in b.rows])
    if "constant" in p:
        return np.full(len(b.rows),p["constant"])
    return GRID[codes(p,address(b.x,p["features"]))]


def activations(b):
    return np.frombuffer(bytes.fromhex("".join(r[11] for r in b.rows)),np.uint8).reshape(-1,96)


def ridge(b,y):
    # Ordinary regularized least-squares continuation of the existing
    # squared-activation head. Same phase buckets, quantized inference.
    w=PARAM["NNUE_W1"].reshape(8,96).copy()
    bias=PARAM["NNUE_B1"].copy()
    q=activations(b).astype(float)
    for i in range(3,8):
        mask=b.x["phase"]==i
        a=np.c_[q[mask]**2/16384,np.ones(mask.sum())]
        change=np.rint(16*np.linalg.solve(a.T@a+20*np.eye(97),a.T@y[mask])).astype(int)
        w[i]+=change[:-1]
        bias[i]+=change[-1]
    assert max(abs(w).max(),abs(bias).max())<30000
    return dict(w1=w.flatten().tolist(),b1=bias.tolist())


def proposals():
    for name,(job,r) in completed("authors").items():
        if "error" in r:
            continue
        features=json.loads(r["text"].strip().removeprefix("```json").removesuffix("```"))["features"]
        assert len(set(features))==len(features)==3 and set(features)<=set(VOCAB)
        assert job["focus"]!="latent" or set(features)&set(Q)
        yield name,features


class Grow:
    def __init__(self,b):
        self.b=b
        self.pay=b.y.clip(-.15,.15)-REG
        self.cache={}
        self.fast={}

    def folds(self,f):
        if f in self.cache:
            return self.cache[f]
        addr=address(self.b.x,f)
        n=8**len(f)
        arr=group(addr+n*(self.b.pair%4),self.pay,4*n).reshape(4,n,7)
        total=arr.sum(0)
        p=table(f,total,PENALTY)
        full=codes(p,addr)
        out=np.empty(len(addr),dtype=int)
        for j,h in enumerate(arr):
            fold=table(f,total-h,PENALTY)
            m=self.b.pair%4==j
            out[m]=codes(fold,addr[m])
        i=np.arange(len(out))
        metrics=dict(features=list(f),train=float(100*self.b.y[i,full].mean()),
                     fold=float(100*self.b.y[i,out].mean()),
                     regularized=float(100*self.pay[i,out].mean()),
                     edit=float(100*np.mean(full!=3)),size=float(np.mean(abs(GRID[full]))))
        self.cache[f]=(p,metrics)
        return p,metrics

    def best(self,candidates,k):
        return sorted(candidates,key=lambda f:(-self.folds(f)[1]["regularized"],f))[:k]

    def grow(self):
        # Explicitly allow two weak singletons to be strong together.
        # Screen ALL pairs, retain 32 from each space for cross-fitting.
        for a,b in combinations(VOCAB,2):
            v=group(8*self.b.x[a]+self.b.x[b],self.pay,64)
            self.fast[a,b]=float((v-PENALTY).max(1).sum())
        seeds=self.best([(a,) for a in VOCAB],1)
        shapes={"single":seeds[0]}
        for name,alphabet in (("raw",Q),("mixed",VOCAB)):
            pool=list(combinations(alphabet,2))
            head=sorted(pool,key=lambda f:-self.fast[f])[:32]
            best=self.best(head,2)
            shapes[name+"-pair"]=best[0]
            # Promote a pair to a new symbol. Refit its meaning in each context.
            more=[(*p,c) for p in best for c in alphabet if c not in p]
            shapes[name]=self.best(more,1)[0]
        return shapes


def fit():
    tic=time.monotonic()
    b=Batch("fit")
    y=point_labels(b)
    g=Grow(b)
    shapes=g.grow()
    shapes["random"]=tuple(random.Random(321812).sample(VOCAB,3))
    shapes.update({k:tuple(v) for k,v in proposals()})
    shapes["hand"]=("mat","pos","phase")
    models={k:g.folds(f)[0] for k,f in shapes.items()}
    menu={k:g.folds(f)[1] for k,f in shapes.items() if len(f)==3}
    # If a request failed, fill its slot with an explicitly named deterministic backup.
    for i,f in enumerate([("oursShield","theirsShield","phase"),
                          ("q12","q60","mat"),("abs","phase","pos"),("q42","q90","eval")]):
        if len(menu)==8:
            break
        models[f"fill{i}"],menu[f"fill{i}"]=g.folds(f)
    assert len(menu)==8
    # Same circuit, three supervision sources. Point regression for a
    # two-table program and the ordinary FE readout; self search and
    # Stockfish counterfactual prices share the same deployment grid.
    f=shapes["mixed"]
    a=address(b.x,f)
    payoff=(y[:,None]**2-(y[:,None]-GRID)**2)/1024
    models["point"]=table(f,group(a,payoff,512),PENALTY*10)
    models["self"]=table(f,group(a,b.deep*.15-REG,512),PENALTY)
    models["ridge"]=ridge(b,y)
    models["flat"]=dict(constant=-4)
    for k,p in models.items():
        v=predict(b,p)
        print(k,p.get("features",""),np.round([abs(v).mean(),np.mean((v-y)**2-y**2)],4),
              menu.get(k,{}).get("fold",""))
    rec = dict(files={p.name:digest(p) for p in [HERE/(k+".py") for k in ("fit","signals","reissue","propose")]
                     +[DATA/(s+".json.gz") for s in ("fit","fit-price","fit-leaf")]},
               programs=models,menu=menu,seed=321812)
    save(DATA/"models.json",rec)
    save(DATA/"growth.json.gz",dict(pairs=[[a,b,v] for (a,b),v in g.fast.items()],
                                    folds=[v for p,v in g.cache.values()],seconds=round(time.monotonic()-tic,3)))


if __name__=="__main__":
    fit()
