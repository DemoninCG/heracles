#!/usr/bin/env python3
"""D63. Compare both factors, the reset control and the sealed nomination."""
from pathlib import Path
import sys
from unittest.mock import patch

import imprint_result as prev
import parcel_result
from parcel_result import SUITES, compare
from pulse_time import ARMS, DATA, HERE, HOME, PILOT, audit, digest, inputs, load, parent, save


def observed(a,core):
    with patch.object(parcel_result,"DATA",DATA),patch.object(parcel_result,"inputs",inputs):
        return parcel_result.observed(a,core)


def passes(t):
    return all(t[s]["P"]["percent"]>=(.25 if s=="late" else .35) for s in SUITES)


def effects(times,plan):
    def gain(a,b):
        return {s:100*(times[b][s]["ticks"]-times[a][s]["ticks"])/times["P"][s]["ticks"]
                for s in SUITES}
    def keep(pp,gate):
        return all(v>=(0 if s=="late" else gate) for s,v in pp.items())
    def factor(a,b):
        alone,added = gain(a,"P"),gain("Z",b)
        mean = {s:(alone[s]+added[s])/2 for s in SUITES}
        return dict(alone=alone,added=added,mean=mean,keep=keep(mean,.08))
    best = min(times,key=lambda a:times[a]["transfer"]["ticks"])
    regret = {a:gain(best,a)["transfer"] for a in times}
    cycle = gain("Z","D")
    return dict(gate=factor("G","B"),split=factor("B","G"),
                cycle=cycle,vs_pair=gain("Z",plan["pair"]),keep_cycle=keep(cycle,.02),
                best=best,regret=regret,uniform=sum(regret.values())/len(regret))


def nomination():
    plan = audit()
    assert prev.result()==load(parent.DATA/"result.json")
    stock = load(PILOT/"ref-jit.json")["ticks"]
    stock["transfer"] = load(PILOT/"package-transfer.json")["runs"]["d03-ref"]["ticks"]
    refs = dict(P=prev.observed("P","jit"),SprintAD=stock)
    files = [Path(__file__),DATA/"seal.json",HERE/"imprint_result.py",HERE/"parcel_result.py",
             HERE/"edge_result.py",parent.DATA/"P-jit.json",PILOT/"ref-jit.json",PILOT/"package-transfer.json"]
    times = dict(P=compare(refs["P"],refs))
    for a in ARMS:
        times[a] = compare(observed(a,"jit"),refs)
        files.extend(DATA/f"{a}-{tag}.json" for tag in ("handoff","jit"))
    speed = {a:passes(t) for a,t in times.items()}
    pick = plan["pick"]
    return dict(evidence={str(p.relative_to(HOME)):digest(p) for p in files},times=times,
                methods=effects(times,plan),speed=speed,pick=pick,candidate=pick if speed[pick] else None)


def result():
    n = nomination()
    assert n==load(DATA/"nomination.json")
    a = n["candidate"]
    r = dict(nomination=digest(DATA/"nomination.json"),candidate=a,retain=False,development="d56-P")
    if a:
        t = compare(observed(a,"interp"),dict(P=prev.observed("P","interp")))
        r.update(interp=t,interp_record=digest(DATA/f"{a}-interp.json"))
        if passes(t):
            from pulse_rebuild import verify
            f = DATA/"rebuild.json"
            verify(load(f),a)
            r.update(rebuild=digest(f),retain=True,development="d63-"+a)
    return r


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["select"],["result"]):
        raise SystemExit("pulse_result.py [select|result] with assertions")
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
        print(a,[(t[s]["ticks"],round(t[s]["P"]["percent"],5),
                  round(t[s]["SprintAD"]["percent"],5),t[s]["P"]["signs"]) for s in SUITES])
    print({k:v for k,v in n.items() if k not in ("times","evidence")})
