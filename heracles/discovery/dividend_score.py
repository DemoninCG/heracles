#!/usr/bin/env python3
"""D59. Separate what the interrupted turn leaves behind from its work budget."""
from bisect import bisect_left
from collections import Counter
import gzip
from pathlib import Path
import sys
import time

import numpy as np

from dividend import BLOCKS, DATA, OUT, RECORD, digest, load, read, save

RESULT = DATA/"result.json"
EDGES = ((0,1),(2,3),(0,2),(1,3))
LABELS = ("carry","shift","change","carry_cap","shift_cap","T","H")


def area(ends,answer,b,credit):
    # The search stops AT the poll, so that poll cannot complete an iteration.
    if answer[-1]==1:
        assert not ends and answer[2]==1
        return 1
    top = b//64
    lo,hi = top//2+credit//64,top+credit//64
    assert len(ends)==answer[2] and bisect_left(ends,hi*64)==len(ends)
    total = sum(hi-max(lo,n//64) for n in ends)
    assert total==sum(bisect_left(ends,j*64) for j in range(lo+1,hi+1))
    return total/(hi-lo)


def measure(r):
    arms = r["answers"]
    b,k = r["B"],r["K"]
    areas = [area(v,arms[i],b,k if i==4 else 0) for i,v in enumerate(r["ends"])]
    assert areas[4]>=areas[0] and arms[4][2]>=arms[0][2]
    t,h = [(areas[i]-areas[0]+areas[3]-areas[3-i])/2 for i in (1,2)]
    carry = areas[3]-areas[0]
    assert abs(t+h-carry)<1e-10
    def changed(i,j):
        return [int(a!=b) for a,b in zip(arms[i][:3],arms[j][:3],strict=True)]
    credit = arms[4][-1]-arms[0][-1]
    assert 0<=credit<=k<=r["tail"]<k+64
    return dict(idx=r["idx"],black=r["black"],ply=r["ply"],salvage=r["salvage"],
                W=r["tail"],K=k,used=credit,weight=r["weight"],different=r["different"],
                probes=r["probes"],areas=areas,carry=carry,shift=areas[4]-areas[3],
                carry_cap=arms[3][2]-arms[0][2],shift_cap=arms[4][2]-arms[3][2],
                T=t,H=h,change=changed(0,3)[0],edges=[changed(i,j)[0] for i,j in EDGES],
                equal=changed(0,3),extended=changed(3,4))


def summarize(rows):
    n = len(rows)
    if not n:
        return dict(n=0)
    def total(k):
        return sum(r[k] for r in rows)
    def columns(k):
        return [sum(c) for c in zip(*(r[k] for r in rows),strict=True)]
    gross = {k:total(k) for k in ("W","K","used","different","probes","carry_cap","shift_cap")}
    changes = {k:columns(k) for k in ("equal","extended","edges")}
    means = {k:total(k)/n for k in LABELS}
    return dict(n=n,**gross,**changes,means=means,
                zero=sum(r["weight"]==0 for r in rows),unused=gross["K"]-gross["used"])


def review(rows):
    n = len(rows)
    size = n//4
    count = sum(r["change"] for r in rows)
    def rank(child):
        def key(r):
            return (-r["weight"] if child else 0,-r["W"],r["idx"],r["black"],r["ply"])
        chosen = sorted(rows,key=key)[:size]
        return dict(picks=[[r["idx"],r["black"],r["ply"]] for r in chosen],
                    found=sum(r["change"] for r in chosen))
    parent,probe = rank(False),rank(True)
    return dict(n=n,size=size,changes=count,uniform=size*count/n,oracle=min(size,count),
                tail=parent,probe=probe,lead=probe["found"]-parent["found"])


def bootstrap(rows):
    # Ratio of sums: sample openings, but average over all their eligible forks.
    totals = np.zeros((32,1+len(LABELS)))
    for r in rows:
        totals[r["idx"]] += [1]+[r[k] for k in LABELS]
    draws = np.random.default_rng(321259).integers(32,size=(10000,32))
    sums = totals[draws].sum(axis=1)
    assert np.all(sums[:,0]>0)
    limits = np.percentile(sums[:,1:]/sums[:,:1],[2.5,97.5],axis=0)
    return {k:values.tolist() for k,values in zip(LABELS,limits.T,strict=True)}


def section(stops,work):
    rows = [measure(r) for r in stops if r["paired"]]
    primary = [r for r in rows if not r["salvage"]]
    salvages = [r for r in rows if r["salvage"]]
    s = summarize(primary)
    all_hard = dict(n=len(stops),salvage=sum(r["salvage"] for r in stops),
                    W=sum(r["tail"] for r in stops),unpaired=len(stops)-len(rows))
    all_hard["share"] = 100*all_hard["W"]/work
    s["share"] = 100*s["W"]/work
    return dict(chronological=work,hard=all_hard,primary=s,salvage=summarize(salvages),
                middle=summarize([r for r in primary if r["ply"]>=40]),
                review=review(primary),two_turn=s["means"]["change"]>=.10 or abs(s["means"]["carry"])>=.05,
                predict=s["share"]>=4 and s["means"]["shift"]>=.25 and s["shift_cap"]>0,
                rows=rows)


def result():
    records = list(read())
    assert len(records)==64
    bill = Counter()
    outcomes = {}
    all_stops = []
    for j,block in enumerate(BLOCKS):
        legs = records[32*j:32*(j+1)]
        rows = [r for v,_,_ in legs for r in v]
        for _,cost,_ in legs:
            bill.update(cost)
        work = sum(c["C"] for _,c,_ in legs)
        assert work==(171578160,167902578)[j]
        assert len(rows)==(158,203)[j] and sum(r["paired"] for r in rows)==(154,201)[j]
        outcomes[block] = section(rows,work)
        all_stops.extend(rows)
    paired = [r for r in all_stops if r["paired"]]
    assert bill["E"]+sum(r["tail"] for r in paired)==sum(
        int(line.split()[-1]) for line in source_lines())
    assert sum(bill.values())<=660396898
    audits = [sum(c) for c in zip(*(a for _,_,a in records),strict=True)]
    primary = [r for block in outcomes.values() for r in block["rows"] if not r["salvage"]]
    overall = summarize(primary)
    overall["share"] = 100*overall["W"]/bill["C"]
    return dict(capture=digest(RECORD),lines=digest(OUT),scorer=digest(Path(__file__)),
                counts=dict(bill),total=sum(bill.values()),audits=audits,blocks=outcomes,
                pooled=overall,intervals=bootstrap(primary),
                require_two=all(b["two_turn"] for b in outcomes.values()),
                fund=all(b["predict"] for b in outcomes.values()),
                keep_probe=all(b["review"]["lead"]>=2 for b in outcomes.values()))


def source_lines():
    """Independent accounting from the recorded chronological hard stops."""
    with gzip.open(OUT,"rt") as stream:
        early = False
        for line in stream:
            if early:
                assert line.startswith("C ")
                yield line
            early = line.startswith("E ")
        assert not early


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["result"]):
        raise SystemExit("dividend_score.py [result] with assertions")
    start = time.monotonic()
    r = result()
    if sys.argv[1:]:
        save(RESULT,r)
    assert load(RESULT)==r
    for k,s in r["blocks"].items():
        print(k,s["hard"],s["primary"])
        print("review",s["review"]["tail"]["found"],s["review"]["probe"]["found"])
    print({k:v for k,v in r.items() if k!="blocks"})
    print(digest(RESULT),round(time.monotonic()-start,3),"s")
