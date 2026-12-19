#!/usr/bin/env python3
"""D39. Offline reconstruction of the short-probe and proof-channel decisions."""
from pathlib import Path
import sys

from edge_result import diff
from parcel_build import DATA, HOME, PARENT, PILOT, digest, load, save
from parcel_route import MODES, audit
from parcel_time import inputs
import spool_time

SUITES = ("ordinary","late","transfer")


def reference(core):
    assert digest(PARENT/"result.json")=="b8edd4b46d3b82181441e90cab61564154d643fbce17ef576d94d79ac1d1baa9"
    r = load(PARENT/"result.json")
    assert r==spool_time.result() and r["retain"]
    return dict(B=load(PARENT/f"{core}.json")["ticks"],J=load(PILOT/f"joint/J-{core}.json")["ticks"])


def observed(arm,core):
    b = load(DATA/f"{arm}.json")
    cfg = inputs(arm,core)
    r = load(DATA/f"{arm}-{core}.json")
    assert r["core"]==core and r["application"]==b["application"]
    if core=="jit":
        path = DATA/f"{arm}-handoff.json"
        cfg["handoff"] = digest(path)
        h = load(path)
        assert h["checks"][-1]=="PASS 203 traces against SprintAD" and h["core"]==core
        assert all(h[k]==b[k] for k in ("name","disk","free","uci","asm","elf","header","application"))
        assert all(h["ticks"][k]==r["ticks"][k] for k in h["ticks"])
        res = h["resources"]
        assert res["tt"]==1572864 and res["min_heap_free"]>=262144 and res["slack"]>=32768
    assert r["inputs"]==cfg
    assert {k:len(v) for k,v in r["ticks"].items()}=={
        "ordinary":56,"late":96,"transfer":96,"64":17,"1024":17,"16384":17}
    return r["ticks"]


def compare(t,ref):
    return {k:dict(ticks=sum(v),**{s:diff(old[k],v) for s,old in ref.items()}) for k,v in t.items()}


def qualifies(rows):
    return all(rows[s][k]["percent"]>=(0 if s=="late" else .25) for s in SUITES for k in ("J","B"))


def routes(seal,times):
    savings = {a:r["transfer"]["B"]["percent"] for a,r in times.items()}
    best = max(savings,key=savings.get)
    gap = {a:savings[best]-v for a,v in savings.items()}
    picks = seal["design"]["picks"]
    x,y = (picks[m] for m in MODES)
    transfer = gap[x]-gap[y]
    keep = transfer>=.10 and times[y]["late"]["ticks"]<=times[x]["late"]["ticks"]
    r = dict(best=best,uniform=sum(gap.values())/len(gap),regret=gap,picks=picks,
             improvement=transfer,keep_short=keep)
    if seal["choices"]:
        models,flips = {},{}
        for m,c in seal["choices"].items():
            models[m] = {arm:(gap[a]+gap[b])/2 for arm,(a,b) in c.items()}
            flips[m] = {arm:a!=b for arm,(a,b) in c.items()}
        old,new = (models[m] for m in MODES)
        gains = {arm:v-new[arm] for arm,v in old.items()}
        lead = sum(gains.values())/len(gains)
        r.update(models=models,flips=flips,mean_improvement=lead,keep_menu=lead>=.10 and min(gains.values())>=0)
    return r


def nomination():
    seal = audit()
    ref = reference("jit")
    times = {}
    files = [Path(__file__),DATA/"seal.json",PARENT/"result.json"]
    for a in seal["design"]["rows"]:
        t = ref["B"] if a=="B" else observed(a,"jit")
        if a!="B":
            files.extend(DATA/f"{a}-{k}.json" for k in ("jit","handoff"))
        times[a] = compare(t,ref)
    pick = seal["design"]["picks"]["short"]
    # Compare to the best working control on EACH suite, including late.
    control = {s:min((a for a in "BML" if a in times),key=lambda a:times[a][s]["ticks"]) for s in SUITES}
    leads = {a:{s:r[s]["B"]["percent"]-times[control[s]][s]["B"]["percent"] for s in SUITES}
             for a,r in times.items() if a in "PH"}
    packed = {a:all(v[s]>=(0 if s=="late" else .10) for s in SUITES) for a,v in leads.items()}
    passes = {a:qualifies(r) for a,r in times.items()}
    candidate = pick if passes[pick] and packed.get(pick,True) else None
    return dict(times=times,control=control,leads=leads,packed=packed,speed=passes,
                routes=routes(seal,times),candidate=candidate,
                evidence={str(f.relative_to(HOME)):digest(f) for f in files})


def result():
    n = nomination()
    assert n==load(DATA/"nomination.json")
    a = n["candidate"]
    r = dict(nomination=digest(DATA/"nomination.json"),candidate=a,retain=False,development="d32-J")
    if a:
        t = observed(a,"interp")
        now = compare(t,reference("interp"))
        keep = qualifies(now)
        r.update(interp=now,evidence=digest(DATA/f"{a}-interp.json"),retain=keep)
        if keep:
            r["development"] = "d39-"+a
    return r


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["select"],["result"]):
        raise SystemExit("use parcel_result.py [select|result] with assertions")
    if sys.argv[1:]==["select"]:
        save(DATA/"nomination.json",nomination())
    else:
        r = result()
        if sys.argv[1:]:
            save(DATA/"result.json",r)
        else:
            assert r==load(DATA/"result.json")
        print({k:v for k,v in r.items() if k!="interp"})
    n = load(DATA/"nomination.json")
    for a,t in n["times"].items():
        print(a,[(t[s]["ticks"],round(t[s]["B"]["percent"],6)) for s in SUITES])
    print({k:v for k,v in n.items() if k not in ("times","evidence")})
