#!/usr/bin/env python3
"""D60. Replay frozen first alarms and join true hits to their D59 forks."""
from pathlib import Path
import sys
import time

from forecast import BLOCKS, DATA, PRICE, first, histories, key, load, price, save
from forecast_write import AUTHORS, SEAL, digest, seal

RESULT = DATA/"result.json"


def report(rows,n,work):
    chosen = list(rows)
    assert len(chosen)==len({r.turn for r in chosen})
    p = price(chosen)
    hits = [r.successor for r in chosen if r.credit]
    assert p["credit"]==sum(r["W"] for r in hits)
    assert p["net"]==p["credit"]-p["lost"]-PRICE*p["changes"]
    shift = sum(r["shift"] for r in hits)/len(hits) if hits else None
    successors = dict(n=len(hits),equal=sum(r["change"] for r in hits),
                      extended=sum(r["extended"][0] for r in hits),area=shift,
                      cap=sum(r["shift_cap"] for r in hits))
    gates = dict(work=100*p["credit"]>=work,precision=bool(hits) and 5*len(hits)>=3*len(chosen),
                 changes=200*p["changes"]<=n,net=400*p["net"]>=work,
                 area=bool(hits) and shift>0,cap=successors["cap"]>0)
    return dict(**p,percent=100*p["credit"]/work,utility=100*p["net"]/work,
                double=100*(p["net"]-PRICE*p["changes"])/work,
                precision=len(hits)/len(chosen) if chosen else None,
                successors=successors,gates=gates,passed=all(gates.values()),
                # Opening, Y black, absolute ply, predicted finish, credited,
                # lost through final completed level, different submission.
                rows=[[r.opening,r.black,r.ply,r.facts["d"],r.credit,r.lost,r.change] for r in chosen])


def block(which,plan):
    events,n,work = histories(which)
    def run(rule):
        r = report(first(events,rule),n,work)
        if which=="design":
            assert (r["robust"],-r["alarms"])==key(rule)[:2]
        return r
    variants = {k:run(rule) for k,rule in plan["picks"].items()}
    slots = {k:[run(rule) for rule in rules] for k,rules in plan["field"].items()}
    for k,rules in plan["field"].items():
        assert variants[k]==slots[k][rules.index(plan["picks"][k])]
    if which=="design":
        for k,p in plan["design"].items():
            assert p=={field:variants[k][field] for field in p}
    oracle = report((e for e in events if e.credit),n,work)
    # Count each nomination separately even if two authors found the same score.
    best = max(0,max(v["net"] for v in variants.values()))
    regret = {k:100*(best-v["net"])/work for k,v in variants.items()}
    regret["PASS"] = 100*best/work
    return dict(work=work,n=n,prefixes=len(events),eligible=len({e.turn for e in events}),
                reachable=oracle,variants=variants,slots=slots,regret=regret,
                mixed=plan["primary"],uniform=sum(regret.values())/len(regret))


def result():
    plan = seal()
    assert plan==load(SEAL)
    blocks = {k:block(k,plan) for k in BLOCKS}
    assert list(plan["field"])==["G",*AUTHORS]
    source = plan["primary"]
    tr = blocks["transfer"]["variants"]
    delta = {}
    for a in "SL":
        old,new = tr[a+"F"],tr[a+"plus"]
        delta[a] = dict(pp=new["utility"]-old["utility"],changes=new["changes"]-old["changes"])
    keep = None if plan["errors"] else all(v["pp"]>=.10 and v["changes"]<=0 for v in delta.values())
    return dict(seal=digest(SEAL),scorer=digest(Path(__file__)),primary=source,rule=plan["picks"][source],
                blocks=blocks,example_effect=delta,keep_examples=keep,
                fund=all(s["variants"][source]["passed"] for s in blocks.values()))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["result"]):
        raise SystemExit("forecast_score.py [result] with assertions")
    start = time.monotonic()
    r = result()
    if sys.argv[1:]:
        save(RESULT,r)
    assert load(RESULT)==r
    print({k:v for k,v in r.items() if k!="blocks"})
    for k,b in r["blocks"].items():
        print(k,b["n"],b["prefixes"],b["eligible"],b["reachable"]["credit"])
        for name,v in b["variants"].items():
            print(name,*(v[f] for f in ("alarms","hits","changes","credit","lost")),
                  round(v["utility"],4),v["passed"])
    print(digest(RESULT),round(time.monotonic()-start,3),"s")
