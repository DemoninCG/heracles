"""R07: promote a learned subprogram, refit its consumers, then test on check."""
import sys

import numpy as np
from common import OUT, ROOT, digest, load, pins, save
from diagnose import interval
from learn import Batch, FACTS, MIN, PRIOR, MODEL, gate, solve

PLAN=ROOT/"R07.md"
LIBRARY=OUT/"library.json"
REPORT=OUT/"reuse.json"
PARENT=["raise","room","depth"]


def data(split):
    b=Batch(split)
    b.x["parity"]=2*(b.e[6]&1)+(b.e[5]&1)
    return b


def levels(b,features,training):
    address=b.address(features)[training]
    n=4**len(features)
    counts=np.bincount(address,minlength=n)
    benefit=np.bincount(address,weights=b.pay[training],minlength=n)
    if n<=64:
        program=solve(counts,benefit)
    else:
        assert n==256
        program=dict(outer=((counts>=MIN)&(benefit>PRIOR)).astype(int).tolist())
    return dict(features=features,**program)


def promote(b,program):
    assert program["features"]==PARENT
    b.x["W"]=np.array(program["inner"])[b.address(PARENT[:2])]


def act(b,p):
    return gate(p,b.address(p["features"]))


def arch():
    for x in [f for f in FACTS if f not in PARENT]+["parity"]:
        yield ["W","depth",x]
        yield ["W",x,"depth"]
        yield ["depth",x,"W"]


def train():
    b=data("fit")
    fs=list(arch())
    assert len(fs)==36
    out=np.empty((len(fs),len(b.pay)),dtype=int)
    symbols=[]
    for i in range(4):
        test=(b.pair%4==i)
        w=levels(b,PARENT,~test)
        promote(b,w)
        symbols.append(w["inner"])
        for j,f in enumerate(fs):
            p=levels(b,f,~test)
            out[j,test]=act(b,p)[test]
    menu=[dict(features=f,fold=b.report(v)) for f,v in zip(fs,out,strict=True)]
    top=max(menu,key=lambda r:r["fold"]["pay"])["features"]
    x,=[f for f in top if f not in ("W","depth")]
    all_fit=np.ones(len(b.pay),dtype=bool)
    parent=levels(b,PARENT,all_fit)
    assert parent.items()<=load(MODEL)["menu"]["synth"].items()
    promote(b,parent)
    programs=dict(synth=parent,grow=levels(b,top,all_fit),
                  raise_only=levels(b,["raise" if s=="W" else s for s in top],all_fit),
                  drop=levels(b,["depth",x],all_fit),
                  flat=levels(b,PARENT+[x],all_fit))
    record=dict(inputs={p.name:digest(p) for p in (PLAN,MODEL,ROOT/"reuse.py",OUT/"fit-tail.json.gz")},
                fold_symbols=symbols,menu=menu,programs=programs,extra=x,
                fit={k:b.report(act(b,v)) for k,v in programs.items()})
    if LIBRARY.exists():
        assert load(LIBRARY)==record
    else:
        save(LIBRARY,record)
    print(top,record["fit"])


def apply():
    lib=load(LIBRARY)
    assert lib["inputs"]=={p.name:digest(p) for p in (PLAN,MODEL,ROOT/"reuse.py",OUT/"fit-tail.json.gz")}
    fit,test=data("fit"),data("check")
    programs=lib["programs"]
    for b in (fit,test):
        promote(b,programs["synth"])
    answers={k:act(test,p) for k,p in programs.items()}
    raw=PARENT+[lib["extra"]]
    four=np.bincount(fit.address(raw),minlength=256)[test.address(raw)]
    stats={}
    for k,p in programs.items():
        f=p["features"]
        n=4**len(f)
        counts=np.bincount(fit.address(f),minlength=n)
        actions=gate(p,np.arange(n))
        assert not actions[counts<MIN].any()
        a=answers[k]
        diff=a-answers["synth"]
        stats[k]=dict(**test.report(a),cells=n,active=int(actions.sum()),
                      different=int((diff!=0).sum()),sparse=int((counts<MIN).sum()),
                      sparse_forks=int((counts[test.address(f)]<MIN).sum()),
                      rare_four_reduced=int(a[four<MIN].sum()),
                      delta_x100=interval(test.pay*diff,test.pair))
    risks={}
    errors={}
    for name,f in [("depth",["depth"]),("raise",["depth","raise"]),
                   ("W",["depth","W"]),("both",PARENT)]:
        x=fit.address(f)
        n=4**len(f)
        count=np.bincount(x,minlength=n)
        miss=np.bincount(x,weights=fit.miss,minlength=n)
        probability=(miss+1)/(count+2)
        errors[name]=(test.miss-probability[test.address(f)])**2
        risks[name]=dict(cells=n,brier=float(errors[name].mean()),
                         delta_x100=interval(errors[name]-errors["depth"],test.pair))
    risk_vs={k:interval(errors["W"]-v,test.pair) for k,v in errors.items() if k!="W"}
    result=dict(library=digest(LIBRARY),check=digest(OUT/"check-tail.json.gz"),
                stats=stats,risks=risks,W_minus_x100=risk_vs,
                miss=int(test.miss.sum()),rare_four=int((four<MIN).sum()))
    if REPORT.exists():
        assert result==load(REPORT)
    else:
        save(REPORT,result)
    for k,v in stats.items():
        print(k,v["pay"],v["delta_x100"])
    print(risks,risk_vs)


if __name__=="__main__":
    pins()
    for arg in sys.argv[1:]:
        {"train":train,"check":apply}[arg]()
