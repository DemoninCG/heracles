#!/usr/bin/env python3
"""D36. Open the remaining swaps only after the routing decision is sealed."""
from collections import defaultdict
from itertools import combinations
from pathlib import Path
import sys
import time

import numpy as np

from loom import DATA, HERE, JOBS, PILOT, PROGRAMS, TYPES, WRITERS, digest, load, order, place, price, save
from loom_check import geometry, verify
from loom_route import ARMS, MODES, SWAPS, audit, jobs, swap


def first_fit(layout,ok):
    # Reconstruct with a boolean array of occupied cells and check all
    # smaller offsets, independently of the solver's big-integer shifts.
    used = np.zeros(layout["width"],bool)
    for kind,f in order(layout["program"]):
        j = TYPES.index(kind)
        off = layout["offsets"][64*j+8*(f//16)+f%16]
        targets = np.flatnonzero(ok[1+j,f])
        assert off>=0 and not used[off+targets].any()
        earlier = np.zeros(off,bool)
        for t in targets:
            earlier |= used[t:t+off]
        assert earlier.all()
        used[off+targets] = True
    assert used.sum()==layout["live"]==3786


def bill(d):
    logs = [load(WRITERS/f"{n}.json") for n,_,_ in JOBS]
    logs += [load(DATA/f"{a}-{i}-{m}.json")["response"] for a,i,m in jobs(d)]
    assert len({r["started"] for r in logs})==len(logs)
    out = {}
    for a in sorted(set(r["arm"] for r in logs)):
        rows = [r for r in logs if r["arm"]==a]
        out[a] = dict(calls=len(rows),errors=sum("error" in r for r in rows),
                      bytes=sum(r["input_bytes"] for r in rows),
                      seconds=round(sum(r["seconds"] for r in rows),3))
    return out


def result():
    p = audit()
    d = p["design"]
    ok,_ = geometry()
    diagnostics = [price(TYPES+" +T"),price("random")]
    moves = [None,*combinations(range(6),2)]
    expands,original,best,points = {},{},{},{}
    programs,orders,layouts = (defaultdict(list) for _ in range(3))
    for k in PROGRAMS:
        program = d["scores"][k][0]["program"]
        prices = [price(swap(program,x)) for x in moves]
        assert [prices[moves.index(x)] for x in (None,*SWAPS)]==d["scores"][k]
        expands[k] = prices
        original[k] = prices[0]["bytes"]
        j = max(range(16),key=lambda i:prices[i]["bytes"])
        best[k] = dict(**prices[j],move=list(moves[j]) if j else None)
        points[k] = best[k]["bytes"]
        if program:
            programs[program].append(k)
            orders[tuple(order(program))].append(k)
            layouts[tuple(place(program)["offsets"])].append(k)
            for r in prices:
                first_fit(place(r["program"]),ok)
    duplicates = {t:[v for v in m.values() if len(v)>1] for t,m in
                  zip(("program","order","offsets"),(programs,orders,layouts),strict=True)}
    gains = {a:original[a+"plus"]-original[a+"F"] for a in "SL"}
    keep_marginal = min(gains.values())>=0 and sum(gains.values())>=4096
    pick = max(PROGRAMS,key=points.get)
    gain = points[pick]-max(original.values())
    regret = {k:points[pick]-points[k] for k in PROGRAMS}
    lead = regret[d["H"]]-regret[d["plus"]]
    model = None
    if p["choices"]:
        means = {m:{a:sum(regret.get(k,points[pick]) for k in v)/2 for a,v in f.items()}
                 for m,f in p["choices"].items()}
        x,y = (means[m] for m in MODES)
        model = dict(regret=means,keep=sum(x.values())>sum(y.values()) and all(y[a]<=x[a] for a in ARMS))
    layout = place(best[pick]["program"])
    checks = verify(layout)
    assert layout["bytes"]==196608-checks["table_bytes"]==points[pick]
    files = [Path(__file__),HERE/"loom_check.py",PILOT/"joint/J.json",PILOT/"joint/J-audit.json",
             PILOT/"edges/solve.json",PILOT/"edges/traffic.json"]
    return dict(seal=digest(DATA/"seal.json"),files={str(q.relative_to(HERE)):digest(q) for q in files},
                cost=bill(d),diagnostics=diagnostics,duplicates=duplicates,original=original,
                marginal_gains=gains,keep_marginal=keep_marginal,moves=[list(x) if x else None for x in moves],
                expanded=expands,best=best,neighborhood=gain,keep_neighborhood=gain>=2048,
                regret=regret,uniform=sum(regret.values())/6,probe_lead=lead,keep_probes=lead>=1024,model=model,
                pick=pick,layout=layout,checks=checks,advance=points[pick]>=131072)


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["result"]):
        raise SystemExit("use loom_result.py [result] with assertions")
    start = time.monotonic()
    r = result()
    if sys.argv[1:]:
        save(DATA/"result.json",r)
    else:
        assert r==load(DATA/"result.json")
    for k,v in r.items():
        if k not in ("expanded","layout","files"):
            print(k,v)
    print(round(time.monotonic()-start,3),"s")
