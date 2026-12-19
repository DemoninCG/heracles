#!/usr/bin/env python3
"""D56. Compare a nested writer field, including the cost of the recursive callers."""
from pathlib import Path
import sys
from unittest.mock import patch

import balance_result as y
from imprint_time import ARMS, DATA, HERE, HOME, PILOT, audit, digest, inputs, load, parent, save
import parcel_result
from parcel_result import SUITES, compare


def observed(arm,core):
    with patch.object(parcel_result,"DATA",DATA),patch.object(parcel_result,"inputs",inputs):
        return parcel_result.observed(arm,core)


def passes(t):
    return all(t[s]["Y"]["percent"]>=(.15 if s=="late" else .25) for s in SUITES)


def nomination():
    plan = audit()
    assert y.result()==load(parent.DATA/"result.json")
    stock = load(PILOT/"ref-jit.json")["ticks"]
    stock["transfer"] = load(PILOT/"package-transfer.json")["runs"]["d03-ref"]["ticks"]
    refs = dict(Y=y.observed("Y","jit"),SprintAD=stock)
    files = [Path(__file__),DATA/"seal.json",HERE/"balance_result.py",HERE/"parcel_result.py",
             HERE/"edge_result.py",parent.DATA/"Y-jit.json",PILOT/"ref-jit.json",PILOT/"package-transfer.json"]
    times = dict(Y=compare(refs["Y"],refs))
    for a in ARMS:
        times[a] = compare(observed(a,"jit"),refs)
        files.extend(DATA/f"{a}-{tag}.json" for tag in ("handoff","jit"))

    def gain(a,b):
        return {s:100*(times[b][s]["ticks"]-times[a][s]["ticks"])/times["Y"][s]["ticks"]
                for s in SUITES}
    steps = {}
    for a,b in zip(ARMS,"Y"+ARMS[:-1],strict=True):
        delta = gain(a,b)
        steps[a+"-"+b] = dict(pp=delta,keep=all(v>=(0 if k=="late" else .025)
                                               for k,v in delta.items()))
    pick = plan["pick"]
    hybrid = gain(pick,plan["control"])
    best = min(times,key=lambda a:times[a]["transfer"]["ticks"])
    regret = {a:gain(best,a)["transfer"] for a in times}
    methods = dict(steps=steps,control=plan["control"],hybrid=hybrid,
                   keep_hybrid=hybrid["transfer"]>=.10 and min(hybrid.values())>=0,
                   best=best,regret=regret,uniform=sum(regret.values())/len(regret))
    speed = {a:passes(t) for a,t in times.items()}
    return dict(evidence={str(p.relative_to(HOME)):digest(p) for p in files},
                times=times,methods=methods,speed=speed,pick=pick,candidate=pick if speed[pick] else None)


def confirmation(a):
    assert a in ARMS
    return compare(observed(a,"interp"),dict(Y=y.observed("Y","interp")))


def result():
    n = nomination()
    assert n==load(DATA/"nomination.json")
    a = n["candidate"]
    r = dict(nomination=digest(DATA/"nomination.json"),candidate=a,retain=False,development="d49-Y")
    if a:
        t = confirmation(a)
        r.update(interp=t,interp_record=digest(DATA/f"{a}-interp.json"))
        if passes(t):
            from imprint_rebuild import verify
            f = DATA/"rebuild.json"
            verify(load(f),a)
            r.update(rebuild=digest(f),retain=True,development="d56-"+a)
    return r


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["select"],["result"]):
        raise SystemExit("imprint_result.py [select|result] with assertions")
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
        print(a,[(t[s]["ticks"],round(t[s]["Y"]["percent"],5),
                  round(t[s]["SprintAD"]["percent"],5),t[s]["Y"]["signs"]) for s in SUITES])
    print({k:v for k,v in n.items() if k not in ("times","evidence")})
