#!/usr/bin/env python3
"""D34. Select on the design forks, including a risk constraint before ranking."""
from itertools import combinations, product
from pathlib import Path
import sys
import time

import numpy as np
from rung_data import DATA, LOCK, digest, load, read, save

FACTS = "DRSHNVCQ"
MODES = ("unprimed","actual")
CONSTANTS = [a+str(t) for a in "AB" for t in (0,8,32)]


def conditions():
    for size in range(3):
        for letters in combinations(FACTS,size):
            for signs in product(*[(k,k.lower()) for k in letters]):
                yield "".join(signs)


def flatten(rows):
    # Move intervals onto a common axis so no event in one root can
    # suppress an action in a later one. Only (mid,end] is replaceable.
    def columns(key):
        return {k:np.concatenate([r[key][k] for r in rows]) for k in rows[0][key]}
    x = columns("x")
    idx = np.repeat(np.arange(len(rows)),[len(r["x"]["mid"]) for r in rows])
    offset = np.cumsum([0]+[r["work"] for r in rows])[idx]
    for k in ("start","mid","end"):
        x[k] = x[k]+offset
    assert np.all(np.diff(x["mid"])>0)
    x["root"] = idx
    return x,{k:columns(k) for k in "AB"}


def actions(x):
    facts = dict(zip(FACTS,(
        x["depth"]>=5,x["reduction"]>=3,x["depth"]-1-x["reduction"]==1,
        x["history"]<=0,x["improving"]==0,x["scout"]>x["alpha"]+16,
        x["mid"]-x["start"]<=4,x["quiets"]>=3),strict=True))
    for rule in conditions():
        test = np.ones(len(x["mid"]),bool)
        for c in rule:
            test &= facts[c.upper()]==c.isupper()
        idx = np.flatnonzero(test)
        if len(idx):
            prev = np.maximum.accumulate(x["end"][idx])[:-1]
            # Intervals with overlapping interiors have to be nested.
            assert np.all((x["mid"][idx[1:]]>=prev)|(x["end"][idx[1:]]<=prev))
            idx = idx[np.r_[True,x["mid"][idx[1:]]>=prev]]
            assert np.all(x["end"][idx[:-1]]<=x["mid"][idx[1:]])
        yield rule,idx


def price(x,y,t,actual):
    # No credit for finishing a branch whose stock answer we never saw.
    ok = x["stop"]==0
    full = x["end"]-x["mid"]
    alpha = x["alpha"]
    again = (y["stop"]!=1)&(y["rung"]>alpha-t)
    stopped = (y["stop"]==1)|(again & (y["stop"]==2) & actual)
    score = np.where(again,y["retry"] if actual else x["final"],y["rung"])
    cost = y["paid"]+again*(y["extra"] if actual else full)
    done = ok&~stopped
    old,new = x["final"]>alpha,score>alpha
    lost = done&old&~new
    gained = done&~old&new
    best = done&~old&~new&(np.maximum(x["best"],x["final"])!=np.maximum(x["best"],score))
    risk = lost|gained|(ok&stopped)
    delta = ok*np.where(stopped,np.minimum(0,full-cost),full-cost)
    net = np.minimum(512,delta)-8*best-risk*(128<<(x["depth"]-3))
    return dict(completed=ok,unfinished=~ok,bought=again,original=ok*full,paid=ok*cost,
                lost=lost,gained=gained,stops=ok&stopped,changed_best=best,
                risk=risk,delta=delta,net=net,primed_flips=again&(lost|gained),
                primed_stops=again&ok&stopped)


def select(table,constrained):
    def key(k):
        head,_,rule = k.partition(":")
        return -table[k]["net"],len(rule),head[:1],int(head[1:] or 0),rule
    return min((k for k,v in table.items() if not constrained or v["safe"]),key=key)


def study(half,include=()):
    rows = read(half)
    x,paths = flatten(rows)
    bill = {k:sum(r[k] for r in rows) for k in ("work","warm","extra","control","checks","paths")}
    bill["total"] = sum(bill[k] for k in ("work","warm","extra","control"))
    bill["retries"] = len(x["mid"])
    bill["interrupted"] = int(x["stop"].sum())
    assert bill["total"]<=50000000
    eligible = dict(actions(x))
    choices,summary,reports = {},{},{}
    for mode in MODES:
        costs = {k:price(x,paths[k[0]],int(k[1:]),mode=="actual") for k in CONSTANTS}
        table = {}
        def measure(k,idx,detail,prices=costs):
            values = prices[k]
            def total(sub):
                v = {f:int(col[sub].sum()) for f,col in values.items()}
                v["actions"] = len(sub)
                v["safe"] = 50*v["risk"]<=v["completed"]
                assert v["risk"]==v["lost"]+v["gained"]+v["stops"]
                assert v["completed"]+v["unfinished"]==v["actions"]
                return v
            v = total(idx)
            if not detail:
                return {f:v[f] for f in ("net","delta","completed","risk","safe")}
            groups = {"warm":[r["warm"]>0 for r in rows],"middle":[40<=r["ply"]<=120 for r in rows]}
            for name,other in (("warm","cold"),("middle","outside")):
                for g,which in ((name,True),(other,False)):
                    roots = np.array(groups[name])==which
                    part = total(idx[roots[x["root"][idx]]])
                    part["roots"] = int(roots.sum())
                    part["work"] = sum(r["work"] for i,r in enumerate(rows) if roots[i])
                    v[g] = part
                    assert part["original"]<=part["work"]
            v["net_pct"] = 100*v["net"]/bill["work"]
            v["save_pct"] = 100*v["delta"]/bill["work"]
            v["risk_pct"] = 100*v["risk"]/max(1,v["completed"])
            return v
        empty = np.array([],dtype=int)
        table[""] = measure("A0",empty,False)
        for k in CONSTANTS:
            for rule,idx in eligible.items():
                table[k+(":"+rule if rule else "")] = measure(k,idx,False)
        assert len(table)==775
        choices[mode] = {name:select(table,c) for name,c in (("free",False),("constrained",True))}
        summary[mode] = table
        reports[mode] = measure
    for mode,measure in reports.items():
        show = dict.fromkeys(["",*CONSTANTS,*include,*(r for pair in choices.values() for r in pair.values())])
        for name in show:
            k,_,rule = name.partition(":")
            show[name] = measure(k or "A0",eligible[rule] if k else empty,True)
        reports[mode] = show
    return dict(data=digest(DATA/(half+".json")),bill=bill,choices=choices,report=reports,scores=summary)


def seal():
    return dict(script=digest(Path(__file__)),lock=digest(LOCK),design=study("design"))


def audit():
    plan = seal()
    assert plan==load(DATA/"seal.json")
    return plan


def result():
    d = audit()["design"]
    p = d["choices"]
    primary = p["actual"]["constrained"]
    t = study("transfer",d["report"]["actual"])
    def compare(rival):
        def value(name):
            v = t["scores"]["actual"][name]
            return v["net"] if v["safe"] else 0
        delta = value(primary)-value(rival)
        return dict(rival=rival,pp=100*delta/t["bill"]["work"],keep=1000*delta>=t["bill"]["work"])
    gates = {}
    for half,block in (("design",d),("transfer",t)):
        v = block["report"]["actual"][primary]
        n = block["bill"]["work"]
        gates[half] = dict(net=200*v["net"]>=n,saved=100*v["delta"]>=n,risk=v["safe"],
                           volume=v["completed"]>=500,strata=all(v[k]["net"]>0 for k in ("warm","cold","middle")))
    return dict(seal=digest(DATA/"seal.json"),primary=primary,choices=p,transfer=t,gates=gates,
                constraint=compare(p["actual"]["free"]),continuation=compare(p["unprimed"]["constrained"]),
                advance=all(all(g.values()) for g in gates.values()))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["select"],["result"]):
        raise SystemExit("use rung_score.py [select | result] with assertions")
    start = time.monotonic()
    if sys.argv[1:]==["select"]:
        assert not any((DATA/n).exists() for n in ("transfer.json","transfer.gz","result.json"))
        plan = seal()
        save(DATA/"seal.json",plan)
        print(plan["design"]["bill"],plan["design"]["choices"])
    else:
        r = result()
        if len(sys.argv)==2:
            save(DATA/"result.json",r)
        else:
            assert r==load(DATA/"result.json")
        print({k:v for k,v in r.items() if k!="transfer"})
        print(r["transfer"]["bill"],r["transfer"]["choices"])
    print(round(time.monotonic()-start,3),"s")
