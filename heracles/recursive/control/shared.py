"""R08. Learn a two-bit symbol for a decision and an estimate of risk."""
from itertools import product
import subprocess as sp

import numpy as np
from common import OUT, ROOT, TMP, digest, lab, load, pins, save
from diagnose import interval
from learn import Batch, MIN, PRIOR, gate
from reuse import PARENT, LIBRARY, levels

EXE=TMP/"split"
ORDER=["W","one","eight","more","risk"]


def split(keep,flex):
    n=len(keep).bit_length()-1
    assert 1<<n==len(keep)==len(flex)
    text=str(n)+"\n"+"".join(f"{float(x)} {float(y)}\n" for x,y in zip(keep[1:],flex[1:],strict=True))
    *groups,score=sp.check_output([EXE],input=text,text=True).split()
    groups=list(map(int,groups))
    assert len(groups)==4 and min(groups)>0
    assert all(sum(m>>i & 1 for m in groups)==1 for i in range(n))
    assert abs(float(score)-keep[groups[0]]-sum(flex[j] for j in groups[1:]))<1e-8
    return groups,float(score)


def validate():
    # Compare against enumeration of *all* labelled eight-address codes,
    # using unstructured test utilities, including negative values.
    lab.compile_c("control/split",ROOT/"split.c",ROOT)
    rng=np.random.default_rng(321908)
    a,b=rng.integers(-10000,10000,(2,256))
    best=-np.inf
    for code in product(range(4),repeat=8):
        groups=[0]*4
        for i,j in enumerate(code):
            groups[j]+=1<<i
        if min(groups):
            best=max(best,a[groups[0]]+sum(b[g] for g in groups[1:]))
    assert split(a,b)[1]==best


def subsets(b):
    # For each possible group of raw addresses, determine its two
    # consumers at each depth, then its contribution to the objective.
    addr=b.address(PARENT)
    masks=(np.arange(65536)[:,None]>>np.arange(16))&1
    def sums(y):
        return np.bincount(addr,weights=y,minlength=64).reshape(16,4)
    raw=sums(None)
    n=masks@raw
    hits=masks@sums(b.miss)
    prob=np.minimum(255,(512*(hits+1)+n+2)//(2*(n+2))).astype(int)
    p=prob/256
    loss=((hits+1)*(1-p)**2+(n-hits+1)*p**2).sum(1)
    gain=masks@(sums(b.pay)-PRIOR)
    cut=(gain>0)&((masks@(raw<MIN))==0)
    return prob,loss,cut,(gain*cut).sum(1)


def program(groups,prob,cut):
    code=[next(j for j,m in enumerate(groups) if m>>i & 1) for i in range(16)]
    outer=cut[groups].astype(int)
    outer[0]=0
    return dict(inner=code,outer=outer.ravel().tolist(),byte=prob[groups].ravel().tolist())


def fit(b):
    prob,loss,cut,value=subsets(b)
    lib=load(LIBRARY)
    parent=lib["programs"]["synth"]
    frozen=[sum(1<<i for i,a in enumerate(parent["inner"]) if a==j) for j in range(4)]
    assert min(frozen)>0
    programs={"W":program(frozen,prob,cut)}
    assert programs["W"]["outer"]==parent["outer"]
    tests={}
    opt=split(loss*0,value)[1]
    assert abs(opt-sum(value[g] for g in frozen[1:]))<1e-8
    for k,w in zip(ORDER[1:],(1,8,32,None),strict=True):
        penalty=-loss*(w or 1)
        groups,score=split(penalty,penalty+value if w else penalty)
        if w is None:
            groups.sort(key=lambda j:value[j])  # assign the cheapest keep-only symbol
        programs[k]=program(groups,prob,cut)
        tests[k]=dict(weight=w,objective=score)
    tests["W"]=dict(weight=0,objective=opt)
    for k,g in programs.items():
        b.x["W"]=np.array(g["inner"])[b.address(PARENT[:2])]
        g["third"]=levels(b,["W","swing","depth"],np.ones(len(b.pair),bool))
        if k=="W":
            assert g["third"]==lib["programs"]["grow"]
    # Raw risk baselines: one symbol per raise or per exact window.
    for k,groups in (("raise",[15<<j for j in range(0,16,4)]),("raw",[1<<j for j in range(16)])):
        g=program(groups,prob,cut)
        programs[k]={"inner":g["inner"],"byte":g["byte"]}
    return programs,tests


def evaluate(b,programs):
    risk={}
    samples={}
    for k,g in programs.items():
        sym=b.x["W"]=np.array(g["inner"])[b.address(PARENT[:2])]
        risk[k]=(b.miss-np.array(g["byte"])[4*sym+b.x["depth"]]/256)**2
        if k in ORDER:
            a=gate(g,b.address(PARENT))
            h=g["third"]
            c=gate(h,b.address(h["features"]))
            samples[k]={"action":a,"third":c}
    results={}
    for k,err in risk.items():
        row=results[k]=dict(brier=float(err.mean()),vs_W_x100=interval(err-risk["W"],b.pair),
                            vs_raise_x100=interval(err-risk["raise"],b.pair))
        for name,x in samples.get(k,{}).items():
            d=x-samples["W"][name]
            row[name]=dict(**b.report(x),different=int(np.count_nonzero(d)),
                           vs_W_x100=interval(d*b.pay,b.pair))
    return results


if __name__=="__main__":
    pins()
    validate()
    files=[ROOT/name for name in ("shared.py","R08.md","split.c","reuse.py","learn.py")]
    files+=[LIBRARY,EXE]+[OUT/f"{s}-tail.json.gz" for s in ("fit","tune","check")]
    b=Batch("fit")
    programs,tests=fit(b)
    data=dict(inputs={f.name:digest(f) for f in files},programs=programs,tests=tests)
    for s in ("fit","tune","check"):
        stats=data[s]=evaluate(b if s=="fit" else Batch(s),programs)
        print(s,[(k,v.get("action",{}).get("pay"),v["brier"],v.get("third",{}).get("pay"))
                 for k,v in stats.items()])
    path=OUT/"shared.json"
    if path.exists():
        assert load(path)==data
    else:
        save(path,data)
