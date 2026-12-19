#!/usr/bin/env python3
"""D49. Reconstruct the factorial effects, selections and exact-disk decision."""
from pathlib import Path
import sys
from unittest.mock import patch

from balance_time import ARMS, DATA, HERE, HOME, PILOT, audit, digest, inputs, load, parent, save
import parcel_result
from parcel_result import SUITES, compare
import threshold_result


def observed(arm,core):
    with patch.object(parcel_result,"DATA",DATA),patch.object(parcel_result,"inputs",inputs):
        return parcel_result.observed(arm,core)


def passes(t):
    return all(t[s]["G"]["percent"]>=(.25 if s=="late" else .50) for s in SUITES)


def nomination():
    plan = audit()
    assert threshold_result.result()==load(parent.DATA/"result.json")
    stock = load(PILOT/"ref-jit.json")["ticks"]
    stock["transfer"] = load(PILOT/"package-transfer.json")["runs"]["d03-ref"]["ticks"]
    refs = dict(G=threshold_result.observed("G","jit"),SprintAD=stock)
    files = [Path(__file__),DATA/"seal.json",HERE/"threshold_result.py",HERE/"parcel_result.py",
             HERE/"edge_result.py",parent.DATA/"G-jit.json",PILOT/"ref-jit.json",PILOT/"package-transfer.json"]
    times = dict(G=compare(refs["G"],refs))
    for a in ARMS:
        times[a] = compare(observed(a,"jit"),refs)
        files.extend(DATA/f"{a}-{tag}.json" for tag in ("handoff","jit"))

    def gain(a,b):
        return {s:times[a][s]["G"]["percent"]-times[b][s]["G"]["percent"] for s in SUITES}
    def effect(a,b,c,d):
        first,second = gain(a,b),gain(c,d)
        mean = {k:(first[k]+second[k])/2 for k in SUITES}
        keep = all(mean[k]>=(0 if k=="late" else .05) for k in SUITES)
        return {a+"-"+b:first,c+"-"+d:second,"mean":mean,"keep":keep}

    pick = plan["pick"]
    hybrid = gain(pick,plan["control"])
    best = min(times,key=lambda a:times[a]["transfer"]["ticks"])
    regret = {a:gain(best,a)["transfer"] for a in times}
    methods = dict(early=effect("X","F","Y","D"),defer=effect("D","F","Y","X"),
                   interaction={s:gain("Y","D")[s]-gain("X","F")[s] for s in SUITES},
                   hybrid=hybrid,keep_hybrid=hybrid["transfer"]>=.10 and min(hybrid.values())>=0,
                   best=best,regret=regret,uniform=sum(regret.values())/len(regret),
                   small=plan["small"],small_beats_short=regret[plan["small"]]<regret[pick])
    speed = {a:passes(t) for a,t in times.items()}
    return dict(evidence={str(p.relative_to(HOME)):digest(p) for p in files},
                times=times,methods=methods,speed=speed,pick=pick,candidate=pick if speed[pick] else None)


def result():
    n = nomination()
    assert n==load(DATA/"nomination.json")
    a = n["candidate"]
    r = dict(nomination=digest(DATA/"nomination.json"),candidate=a,retain=False,development="d40-G")
    if a:
        t = compare(observed(a,"interp"),dict(G=threshold_result.observed("G","interp")))
        r.update(interp=t,interp_record=digest(DATA/f"{a}-interp.json"))
        if passes(t):
            from balance_rebuild import verify
            f = DATA/"rebuild.json"
            verify(load(f),a)
            r.update(rebuild=digest(f),retain=True,development="d49-"+a)
    return r


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["select"],["result"]):
        raise SystemExit("balance_result.py [select|result] with assertions")
    if sys.argv[1:]==["select"]:
        save(DATA/"nomination.json",nomination())
        print(digest(DATA/"nomination.json"))
    else:
        r = result()
        if sys.argv[1:]:
            save(DATA/"result.json",r)
        assert r==load(DATA/"result.json")
        print(r,digest(DATA/"result.json"))
    n = load(DATA/"nomination.json")
    for a,t in n["times"].items():
        print(a,[(t[s]["ticks"],round(t[s]["G"]["percent"],5),
                  round(t[s]["SprintAD"]["percent"],5),t[s]["G"]["signs"]) for s in SUITES])
    print({k:v for k,v in n.items() if k not in ("times","evidence")})
