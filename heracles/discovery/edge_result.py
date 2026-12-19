#!/usr/bin/env python3
"""D28. Choose on the three complete JIT workloads; confirm by interpreter."""
from pathlib import Path
import sys

from edge_build import DATA, HERE, PILOT, audit, digest, inputs, layout, load, save
from edge_check import sizes
from edge_data import SUITES


def scores(slot,core):
    spec = load(DATA/f"{slot}.json")
    path = DATA/f"{slot}-{core}.json"
    r = load(path)
    second = load(DATA/f"{slot}-{core}-second.json")
    assert all(spec[k]==r[k] for k in ("name","uci","disk","application","elf","asm","free"))
    assert second["main"]==digest(path) and second["application"]==spec["application"]
    assert r["core"]==core==second["core"]
    assert {k:len(v) for k,v in r["ticks"].items()}==dict(ordinary=56,late=96,**{"64":17,"1024":17,"16384":17})
    assert len(second["ticks"])==96
    return dict(ordinary=r["ticks"]["ordinary"],late=r["ticks"]["late"],transfer=second["ticks"])


def grade(slot,config,parent):
    r = load(DATA/f"{slot}.json")
    assert r["inputs"]==config and r["parent"]==parent["application"]
    assert r["slot"]==slot and r["name"]=="d28-"+slot
    assert all(r[k]==parent[k] for k in ("uci","macro","picker","tt","make","tables","board"))
    assert r["partition"]["normalized"]==parent["partition"]["normalized"]
    assert r["raw"]["ordered_offsets"]==parent["raw"]["ordered_offsets"]
    assert r["free"]>=4096 and r["ticks_to_tt"]<=2400 and len(r["ticks"])==9
    jit = load(DATA/f"{slot}-jit.json")
    assert "PASS 203 traces against SprintAD" in jit["checks"]
    res = jit["resources"]
    assert res["tt"]==1572864 and res["slack"]>=32768 and res["min_heap_free"]>=262144
    rec = load(DATA/f"{slot}-audit.json")
    assert rec["application"]==r["application"]
    assert rec["files"]=={f:digest(HERE/f) for f in ("edge_check.h","edge_check.py")}
    tests = dict(normal=[sizes()]*4)
    if slot!="P":
        tests.update(fallback=[sizes()]*4)
    assert rec["tests"]==tests
    mask,words,directory = layout(slot)
    boot = rec["boot"]
    assert boot["vectors"]*24==words-directory
    uses = boot["uses"]
    assert uses["direct"]==768
    if mask:
        assert uses["plus"]==boot["vectors"]
        assert uses.get("minus",0)==(3668 if slot=="Q" else 0)
        assert sum(uses.values())==768+12*4096
    return scores(slot,"jit")


def diff(old,new):
    d = [x-y for x,y in zip(old,new,strict=True)]
    return dict(saved=sum(d),percent=100*sum(d)/sum(old),
                signs=[sum(x>0 for x in d),d.count(0),sum(x<0 for x in d)])


def select():
    design = audit()
    assert design["arms"]==["P","G","Q"]
    config = inputs()
    parent = load(PILOT/"combined.json")
    ticks = {s:grade(s,config,parent) for s in design["arms"]}
    ref = load(PILOT/"ref-jit.json")["ticks"]
    base = load(PILOT/"combined-jit.json")["ticks"]
    ref["transfer"] = load(PILOT/"package-transfer.json")["runs"]["d03-ref"]["ticks"]
    base["transfer"] = load(PILOT/"combined-transfer.json")["ticks"]
    totals = {}
    for k in SUITES:
        n = sum(base[k])
        assert n==load(PILOT/"combined-result.json")["suites"][k]["ticks"]
        totals[k] = dict(stock=sum(ref[k]),D16=n)
        for arm,t in ticks.items():
            totals[k][arm] = dict(ticks=sum(t[k]),vs_stock=diff(ref[k],t[k]),vs_D16=diff(base[k],t[k]),
                                  vs_P=diff(ticks["P"][k],t[k]))
        totals[k]["Q_over_G_pp"] = 100*(sum(ticks["G"][k])-sum(ticks["Q"][k]))/n
    def passes(value,minimum):
        return all(value(t)>=(0 if k=="late" else minimum) for k,t in totals.items())
    keep = passes(lambda t:t["Q_over_G_pp"],.25)
    choice = "Q" if keep else "G"
    bank = passes(lambda t:t[choice]["vs_P"]["percent"],1)
    if not bank:
        choice = "P"
    candidate = choice if passes(lambda t:t[choice]["vs_D16"]["percent"],.25) else None
    evidence = [DATA/(s+suffix+".json") for s in ticks for suffix in ("","-audit","-jit","-jit-second")]
    evidence.extend(PILOT/(f+".json") for f in ("combined","combined-jit","combined-transfer",
                    "ref-jit","package-transfer"))
    return dict(suites=totals,keep_inverse=keep,use_bank=bank,candidate=candidate,
                evidence={p.name:digest(p) for p in [*evidence,Path(__file__)]})


def result():
    nomination = select()
    path = DATA/"nomination.json"
    assert nomination==load(path)
    s = nomination["candidate"]
    interp = scores(s,"interp")
    old = load(PILOT/"combined-interp.json")["ticks"]
    jit = scores(s,"jit")
    totals = {}
    for k in SUITES:
        t = interp[k]
        totals[k] = dict(ticks=sum(t),vs_jit=diff(jit[k],t))
        if k in old:
            totals[k]["vs_D16"] = diff(old[k],t)
    retain = (totals["ordinary"]["vs_D16"]["percent"]>=.25 and totals["late"]["vs_D16"]["saved"]>=0)
    return dict(nomination=digest(path),interp=digest(DATA/f"{s}-interp-second.json"),suites=totals,
                retain=retain,development="d28-"+s if retain else "d16-all")


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["select"],["result"]):
        raise SystemExit("edge_result.py [select|result] with assertions")
    if sys.argv[1:]==["select"]:
        save(DATA/"nomination.json",select())
    if sys.argv[1:]==["result"]:
        save(DATA/"result.json",result())
    if len(sys.argv)==1:
        assert result()==load(DATA/"result.json")
    n = load(DATA/"nomination.json")
    print({k:n[k] for k in ("keep_inverse","use_bank","candidate")})
    for suite,d in n["suites"].items():
        print(suite,d)
    if sys.argv[1:]!=["select"]:
        print(load(DATA/"result.json"))
