"""R10. Search wiring on fit only, freeze the programs, score on other sets."""
from itertools import combinations
import json
import sys

import numpy as np
from scipy.stats import t

from base import OUT, ROOT, digest, load, pins, save
from ask import FACTS, PLANES, authors
from solve import TAX, UNIT, general, numerical, table

MODEL=OUT/"programs.json"
CONTRASTS=[("joint","always"),("joint","pair"),("refit","grow"),
           ("grow","left"),("grow","right"),("ordered","general")]


def features(e):
    def bin4(x,*edges):
        return np.searchsorted(edges,x,side="right")
    ha,hb,ca,cb=e[19:23]
    gain,gap=cb-ca,ha-hb
    d=dict(push=bin4(cb,0,1,64),pull=bin4(-ca,0,1,64),gain=bin4(gain,8,32,128),
           near=bin4(-gap,-127,-15,0),edge=bin4(4*gain-gap,16,64,256),
           weight=(gain>2*gap).astype(int)+(gain>gap)+(2*gain>gap),
           old=bin4(ha,0,16,128),new=bin4(hb,0,16,128),depth=np.minimum(3,e[7]-1),
           tried=np.minimum(3,e[13]),lack=bin4(e[8]-e[9],-24,24,96),
           trend=2*e[12]+(e[15]!=0),pawns=2*(e[23]%8==1)+(e[24]%8==1),
           phase=bin4(e[11],6,12,18))
    assert d.keys()==FACTS.keys() and all(0<=v.min()<=v.max()<=3 for v in d.values())
    return d


class Data:
    def __init__(self,split):
        data=load(OUT/f"{split}.json.gz")
        assert data["inputs"]["collect.py"]==digest(ROOT/"collect.py")
        self.keys=[r[:3] for r in data["rows"] for _ in r[6]]
        examples=[v for r in data["rows"] for v in r[6]]
        self.pair=np.array(self.keys)[:,0]
        self.e=e=np.array([v[0] for v in examples]).T
        self.x=features(e)
        self.a,self.b=[np.array([v[i] for v in examples]).T for i in (2,3)]
        ca,cb=self.a[1]>=e[8],self.b[1]>=e[8]
        ref=np.array([v[-1][1] for v in examples])>=e[8]
        self.got=ca&cb
        self.added=~ca&cb
        self.lost=ca&~cb
        self.correct=(ca!=cb)&(cb==ref)
        self.wrong=(ca!=cb)&(ca==ref)
        self.saved=self.a[2]-self.b[2]
        self.pay=self.saved/(self.a[2]+self.b[2]+8)+self.correct-self.wrong
        self.reward=np.rint(UNIT*self.pay).astype(np.int64)

    def address(self,f):
        a=self.x[f[0]]
        for name in f[1:]:
            a=4*a+self.x[name]
        return a

    def action(self,p):
        if "constant" in p:
            return np.full(len(self.pay),p["constant"])
        return table(p)[self.address(p["features"])]

    def stats(self,act):
        m=act.astype(bool)
        def n(mask):
            return int((m&mask).sum())
        return dict(n=len(m),exchanges=int(m.sum()),pay=float(np.mean(self.pay*act)),
                    work=int(self.a[2].sum()),saved=int(self.saved[m].sum()),
                    both_cut=n(self.got),earlier=n(self.got&(self.b[3]<self.a[3])),
                    later=n(self.got&(self.b[3]>self.a[3])),
                    recovered=n(self.added&self.correct),spurious=n(self.added&self.wrong),
                    suppressed=n(self.lost&self.wrong),removed=n(self.lost&self.correct),
                    first_b_cuts=n((self.b[0]==self.e[18])&(self.b[1]>=self.e[8])),
                    first_a_cuts=n((self.a[0]==self.e[17])&(self.a[1]>=self.e[8])))

    def contrast(self,x,y):
        vals=(x-y)*self.pay
        n=len(vals)
        k=len(np.unique(self.pair))
        mean=float(vals.mean())
        sums=np.bincount(self.pair,weights=vals-mean)
        radius=float(t.ppf(.975,k-1)*np.linalg.norm(sums)*np.sqrt(k/(k-1))/n)
        return dict(groups=k,different=int((x!=y).sum()),delta=mean,ci=[mean-radius,mean+radius])


def learn(d,kind,f,parent=None):
    # Table training and validation use integer sums for stable tie rules.
    addr=d.address(f)
    size=4**len(f)
    bins=np.bincount(addr+size*(d.pair%4),weights=d.reward,minlength=size*4).astype(np.int64)
    fold=bins.reshape(4,size)
    full=fold.sum(0)-TAX
    def solver(v,i):
        if kind=="pair":
            return dict(outer=(v>0).astype(int).tolist(),objective=int(v[v>0].sum()))
        if kind=="general":
            return general(v)
        if kind=="grow":
            rank=(parent if i is None else parent["folds"][i])["rank"]
            return numerical(v,rank)
        if kind=="raw":
            return numerical(v,[0,1,2,3])
        assert kind=="ordered"
        return numerical(v)
    model=solver(full,None)
    folds=[solver(full-v,i) for i,v in enumerate(fold)]
    for v,p in [(full,model)]+[(full-s,f) for s,f in zip(fold,folds)]:
        assert v@table(p)==p["objective"]
    score=sum(int(v@table(p)) for v,p in zip(fold,folds))
    return dict(kind=kind,features=f,**model,folds=folds,score=score)


def suggestions():
    yield from authors()
    for path in sorted((OUT/"writers-transport").glob("[SL].json")):
        prev=load(OUT/"writers"/path.name)
        new=load(path)
        assert "error" in prev and new["request_sha"]==prev["request_sha"]
        if "text" in new:
            f=json.loads(new["text"])["features"]
            if f[:2] in PLANES and len(set(f))==len(f)==4 and set(f)<=FACTS.keys():
                yield path.stem,f


def train():
    pins()
    d=Data("fit")
    trials=[]
    def choose(kind,options,parent=None):
        rows=[learn(d,kind,list(f),parent) for f in options]
        trials.extend(rows)
        return max(rows,key=lambda p:p["score"])
    triples=[p+[c] for p in PLANES for c in FACTS if c not in p]
    quads=[p+list(pair) for p in PLANES for pair in combinations(FACTS,2) if not set(p)&set(pair)]
    pair=choose("pair",combinations(FACTS,2))
    free=choose("general",triples)
    seed=choose("ordered",triples)
    joint=choose("ordered",quads)
    direct=next(p for p in trials if p["kind"]=="ordered" and p["features"]==free["features"])
    ext=choose("grow",[seed["features"]+[c] for c in FACTS if c not in seed["features"]],seed)
    f=ext["features"]
    menu=dict(always=dict(constant=1),positive=dict(features=["push"],outer=[0,0,1,1]),
              pair=pair,general=free,ordered=direct,seed=seed,joint=joint,grow=ext,
              refit=learn(d,"ordered",f),left=learn(d,"raw",[f[0],*f[2:]]),
              right=learn(d,"raw",[f[1],*f[2:]]))
    for k,wiring in suggestions():
        menu[k]=learn(d,"ordered",wiring)
    path=OUT/"enumerated.json.gz"
    save(path,trials)
    files=[ROOT/p for p in ("fit.md","ask.py","solve.py","synthesize.py")]+[path,OUT/"fit.json.gz"]
    files+=sorted(OUT.glob("writers*/*.json"))
    save(MODEL,dict(inputs={str(p.relative_to(ROOT)):digest(p) for p in files},
                    trials=len(trials),unit=UNIT,tax=TAX,menu=menu))
    for k,p in menu.items():
        print(k,p.get("features"),p.get("score",0)/(len(d.pay)*UNIT))


def score(split):
    programs=load(MODEL)["menu"]
    d=Data("fit" if split=="fold" else split)
    actions={}
    for k,p in programs.items():
        if split=="fold" and "folds" in p:
            act=np.array([table(x) for x in p["folds"]])[d.pair%4,d.address(p["features"])]
            assert act@d.reward==p["score"]
        else:
            act=d.action(p)
        actions[k]=act
    def summary(mask):
        return {k:d.stats(m*mask) for k,m in actions.items()}
    stats=summary(1)
    contrasts={a+"-"+b:d.contrast(actions[a],actions[b]) for a,b in CONTRASTS}
    aliases={}
    for i,(k,col) in enumerate(actions.items()):
        for x in list(actions)[:i]:
            if np.array_equal(col,actions[x]):
                aliases[k]=x
                break
    slices={}
    for k,z in dict(positive=d.e[22]>0,nonpositive=d.e[22]<=0,shallow=d.e[7]<=2,
                    deep=d.e[7]>=3,no_prior=d.e[13]==0,prior=d.e[13]>0).items():
        slices[k]=summary(z)
    res=dict(programs=digest(MODEL),stats=stats,contrasts=contrasts,aliases=aliases,slices=slices)
    save(OUT/(split+"-scores.json"),res)
    print(split,[(k,r["exchanges"],round(r["pay"],6)) for k,r in stats.items()],aliases)
    print(contrasts)


if __name__=="__main__":
    for arg in sys.argv[1:]:
        if arg=="train":
            train()
        else:
            score(arg)
