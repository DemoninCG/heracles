#!/usr/bin/env python3
"""D40. Separate the frame experiment, author intervention and disk gates."""
from pathlib import Path
import sys
from unittest.mock import patch

import parcel_result
from parcel_result import SUITES, compare, reference
from threshold_time import ARM, DATA, HERE, HOME, PARENT, audit, digest, inputs, load, save


def observed(arm,core):
    with patch.object(parcel_result,"DATA",DATA),patch.object(parcel_result,"inputs",inputs):
        return parcel_result.observed(arm,core)


def passes(times):
    return all(times[s][k]["percent"]>=(.25 if s=="late" else .50) for s in SUITES for k in ("B","J"))


def nomination():
    d = audit()
    ref = reference("jit")
    files = [Path(__file__),DATA/"seal.json",PARENT/"result.json",HERE/"parcel_result.py"]
    times = dict(B=compare(ref["B"],ref))
    for a in ARM:
        times[a] = compare(observed(a,"jit"),ref)
        files.extend(DATA/f"{a}-{tag}.json" for tag in ("handoff","jit"))
    def gain(a,b):
        return {s:times[a][s]["B"]["percent"]-times[b][s]["B"]["percent"] for s in SUITES}
    gw,gc = gain("G","W"),gain("G","C")
    keep = all(gw[s]>=(0 if s=="late" else .25) for s in SUITES)
    authors = d["authors"]
    by_slot = {k:gain(a,"B") for k,a in authors.items()}
    leads = {k:gain(authors[k+"plus"],authors[k+"F"])["transfer"] for k in ("S","L")}
    prompt = sum(leads.values())>=.20 and min(leads.values())>=0 and all(
        authors[k+"F"]=="B" or authors[k+"plus"]!="B" for k in leads)
    pick = d["pick"]
    hybrid = gain(pick,d["control"])
    best = min(times,key=lambda a:times[a]["transfer"]["ticks"])
    regrets = {a:gain(best,a)["transfer"] for a in times}
    methods = dict(slots=by_slot,lead=leads,keep_examples=prompt,hybrid=hybrid,
                   keep_authors=hybrid["transfer"]>=.1 and hybrid["late"]>=0,
                   best=best,regrets=regrets,uniform=sum(regrets.values())/len(regrets))
    speed = {a:passes(t) for a,t in times.items()}
    return dict(evidence={str(p.relative_to(HOME)):digest(p) for p in files},
                times=times,G_W=gw,G_C=gc,keep_gateway=keep,methods=methods,speed=speed,
                pick=pick,candidate=pick if speed[pick] else None)


def result():
    n = nomination()
    assert n==load(DATA/"nomination.json")
    a = n["candidate"]
    r = dict(nomination=digest(DATA/"nomination.json"),candidate=a,retain=False,development="d32-J")
    if a:
        current = compare(observed(a,"interp"),reference("interp"))
        r.update(interp=current,interp_record=digest(DATA/f"{a}-interp.json"))
        if passes(current):
            from threshold_rebuild import verify
            f = DATA/"rebuild.json"
            verify(load(f),a)
            r.update(rebuild=digest(f),retain=True,development="d40-"+a)
    return r


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["select"],["result"]):
        raise SystemExit("use threshold_result.py [select|result] with assertions")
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
        print(a,[(t[s]["ticks"],round(t[s]["B"]["percent"],5)) for s in SUITES])
    print({k:v for k,v in n.items() if k not in ("evidence","times")})
