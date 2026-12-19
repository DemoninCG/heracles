"""R09: extract a comparison or a crossing, then fit ordered programs."""
from itertools import permutations

import numpy as np

from common import OUT, ROOT, digest, load, pins, save
from learn import MIN, PRIOR, gate
from reuse import LIBRARY, PARENT, data, levels, promote

FIELDS=["W","swing","depth"]
SPLITS={"window":(0,1,2,3),"raise_swing":(0,2,1,3),"raise_depth":(0,3,1,2)}


def factor(matrix):
    """A comparator exists iff all sets of positive columns are nested."""
    rows=[frozenset(np.flatnonzero(row).tolist()) for row in matrix]
    out=dict(rows=len(set(rows)),columns=len(set(map(tuple,matrix.T))))
    for i,a in enumerate(rows):
        for j,b in enumerate(rows[:i]):
            if a-b and b-a:
                return dict(**out,cross=[i,j,min(a-b),min(b-a)])
    chain=sorted(set(rows),key=len)
    rank=[chain.index(s) for s in rows]
    cut=[sum(j not in s for s in chain)-1 for j in range(16)]
    assert np.array_equal(np.greater.outer(rank,cut),matrix)
    return dict(**out,rank=rank,cut=cut)


def characterize(symbols,serial):
    addr=np.array(symbols)[:,None]*16+np.arange(16)
    table=gate(serial,addr).reshape(4,4,4,4)
    return {name:factor(table.transpose(axes).reshape(16,16)) for name,axes in SPLITS.items()}


def values(b,fields,train):
    addr=b.address(fields)[train]
    n=np.bincount(addr,minlength=64)
    gain=np.bincount(addr,weights=b.pay[train],minlength=64)
    return np.where(n>=MIN,gain-PRIOR,-1e8).reshape(4,16)


def ordered(benefit):
    # For fixed ranks, each context independently admits a suffix
    # of the ranked symbols. Start at threshold 3 (always keep).
    best=None
    for ranks in permutations(range(4)):
        reduce=np.less.outer(np.arange(3,-1,-1),ranks)
        scores=reduce@benefit
        cut=3-scores.argmax(axis=0)
        value=float(scores.max(axis=0).sum())
        if best is None or value>best["objective"]:
            best=dict(rank=list(ranks),cut=cut.tolist(),objective=value)
    return best


def learn(b,train):
    parent=levels(b,PARENT,train)
    promote(b,parent)
    serial=levels(b,FIELDS,train)
    pooled=values(b,FIELDS,train)
    raw=values(b,["raise","swing","depth"],train)
    return dict(symbols=parent["inner"],serial=serial,
                nested=characterize(parent["inner"],serial)["window"],
                flat=(pooled>0).astype(int).ravel().tolist(),
                ordered=ordered(pooled),raise_only=ordered(raw))


def apply(b,p):
    w=np.array(p["symbols"])[b.address(PARENT[:2])]
    context=b.address(["swing","depth"])
    addr=w*16+context
    def compare(model,x):
        return (np.array(model["rank"])[x]>np.array(model["cut"])[context]).astype(int)
    return dict(serial=gate(p["serial"],addr),flat=np.array(p["flat"])[addr],
                ordered=compare(p["ordered"],w),raise_only=compare(p["raise_only"],b.x["raise"]))


def summary(b,actions):
    return {k:dict(**b.report(a),different=int((a!=actions["serial"]).sum()))
            for k,a in actions.items()}


def run():
    pins()
    files=[ROOT/f for f in ("R09.md","ordinal.py","reuse.py","learn.py")]
    files+=[LIBRARY,OUT/"shared.json"]+[OUT/f"{s}-tail.json.gz" for s in ("fit","tune","check")]
    library=load(LIBRARY)
    cases={k:characterize(p["inner"],p["third"])
           for k,p in load(OUT/"shared.json")["programs"].items() if "third" in p}
    b=data("fit")
    model=learn(b,np.ones(len(b.pay),bool))
    assert model["symbols"]==library["programs"]["synth"]["inner"]
    assert model["serial"]==library["programs"]["grow"]
    assert model["nested"]==cases["W"]["window"]
    fit=apply(b,model)
    folds=[]
    predictions={k:np.full(len(b.pay),-1) for k in fit}
    for i in range(4):
        mask=b.pair%4==i
        p=learn(b,~mask)
        assert p["symbols"]==library["fold_symbols"][i]
        folds.append(p)
        for k,v in apply(b,p).items():
            predictions[k][mask]=v[mask]
    assert all((v>=0).all() for v in predictions.values())
    stats=dict(fit=summary(b,fit),fold=summary(b,predictions))
    for k,v in next(item for item in library["menu"] if item["features"]==FIELDS)["fold"].items():
        assert abs(v-stats["fold"]["serial"][k])<1e-10
    for split in ("tune","check"):
        sample=data(split)
        stats[split]=summary(sample,apply(sample,model))
    result=dict(inputs={f.name:digest(f) for f in files},cases=cases,model=model,folds=folds,stats=stats)
    dest=OUT/"ordinal.json"
    if dest.exists():
        assert load(dest)==result
    else:
        save(dest,result)
    print("Serial nesting by fold:",["cross" not in f["nested"] for f in folds])
    for name,row in stats.items():
        print(name,[(k,round(x["pay"],7),x["different"]) for k,x in row.items()])


if __name__=="__main__":
    run()
