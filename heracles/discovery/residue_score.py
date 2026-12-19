#!/usr/bin/env python3
"""D61. Attribute the successor's depth and measure bias from choosing its cap."""
from bisect import bisect_left
from collections import Counter
from itertools import permutations
from math import fsum, isclose
from pathlib import Path
import sys
import time

import numpy as np

from dividend import BLOCKS
from dividend_score import review
from residue import CAP, DATA, FOUR, OUT, PRIOR, RECORD, TAGS, digest, load, read, save

RESULT = DATA/"result.json"
EFFECTS = ("carry","T","H")
BITS = {"Q":1,"C":2,"K":4}
DROP = {"dropQ":6,"dropC":5,"dropK":3,"dropH":0}


def curve(ends,forced,limit):
    """Depth at a poll and mean depth over the upper half through that poll."""
    assert limit>0 and not limit%64
    if forced:
        assert not ends
        return 1,1
    n = bisect_left(ends,limit)
    high = limit//64
    low = high//2
    total = sum(high-max(low,c//64) for c in ends[:n])
    assert total==sum(bisect_left(ends,c) for c in range(64*(low+1),limit+1,64))
    return n,total/(high-low)


def split(v):
    ee,fe,ef,ff = v
    t = ((fe-ee)+(ff-ef))/2
    h = ((ef-ee)+(ff-fe))/2
    assert isclose(t+h,ff-ee,abs_tol=1e-12)
    return dict(carry=ff-ee,T=t,H=h)


def effects(v):
    out = split([v[i] for i in FOUR])
    # All paths from FE to FF at full T. H above averages both T settings.
    sums = {k:0 for k in BITS}
    for order in permutations(BITS):
        mask = 0
        for k in order:
            nxt = mask|BITS[k]
            sums[k]+=v[nxt]-v[mask]
            mask = nxt
        assert mask==7
    for k,b in BITS.items():
        out[k] = sums[k]/6
        check = sum((2 if j in (0,7^b) else 1)*(v[j|b]-v[j])
                    for j in range(8) if not j&b)
        assert isclose(out[k],check/6,abs_tol=1e-12)
    assert isclose(sum(out[k] for k in BITS),v[7]-v[0],abs_tol=1e-12)
    out.update({k:v[j]-v[7] for k,j in DROP.items()})
    return out


def measure(r):
    answers,ends = r["answers"],r["ends"]
    forced = answers[7][-1]==1
    assert all((a[-1]==1)==forced for a in answers+r["old_answers"])
    depth,area = zip(*(curve(e,forced,CAP) for e in ends),strict=True)
    assert list(depth)==[a[2] for a in answers]
    before,avg = zip(*(curve(e,forced,r["B"]) for e in r["old_ends"]),strict=True)
    assert list(before)==[a[2] for a in r["old_answers"]]
    # Same two trajectories; vary only whose final completion selects the poll.
    anchors = {}
    for name,index in (("F",7),("E",8)):
        b = CAP if forced else (ends[index][-1]//64+1)*64
        assert b<=CAP
        f,g = curve(ends[7],forced,b)
        e,h = curve(ends[8],forced,b)
        assert (f if index==7 else e)==depth[index]
        anchors[name+"_cap"] = f-e
        anchors[name+"_area"] = g-h
    assert anchors["E_cap"]<=depth[7]-depth[8]<=anchors["F_cap"]
    def diff(i,j):
        return int(answers[i][0]!=answers[j][0])
    changes = {k:diff(i,7) for k,i in DROP.items()}
    changes["carry"] = diff(8,7)
    for k,b in BITS.items():
        changes[k+"_edges"] = sum(diff(i,i|b) for i in range(8) if not i&b)
    return dict(idx=r["idx"],black=r["black"],ply=r["ply"],salvage=r["salvage"],
                W=r["tail"],weight=r["weight"],change=changes["carry"],moves=changes,
                quiet=r["quiet"],decayed=r["decayed"],cap=effects(depth),area=effects(area),
                old_cap=split(before),old_area=split(avg),anchors=anchors)


def summarize(rows):
    n = len(rows)
    result = dict(n=n,quiet=sum(r["quiet"] for r in rows),decayed=sum(r["decayed"] for r in rows))
    for label in ("cap","area","anchors","old_area","old_cap"):
        result[label] = {k:fsum(r[label][k] for r in rows)/n for k in rows[0][label]}
    result["moves"] = {k:sum(r["moves"][k] for r in rows) for k in rows[0]["moves"]}
    result["dropQ_depth"] = sum(r["cap"]["dropQ"] for r in rows)
    return result


def intervals(rows,draws):
    labels = ("cap","area","anchors","moves")
    keys = [(s,k) for s in labels for k in rows[0][s]]
    by_open = np.zeros((32,1+len(keys)))
    for r in rows:
        by_open[r["idx"]]+=[1]+[r[s][k] for s,k in keys]
    # draw multiplicities include both colors and all the associated sources
    sums = draws@by_open
    assert np.all(sums[:,0]>0)
    ci = np.percentile(sums[:,1:]/sums[:,:1],[2.5,97.5],axis=0)
    result = {s:{} for s in labels}
    for (s,k),pair in zip(keys,ci.T,strict=True):
        result[s][k] = pair.tolist()
    return result


def section(rows,old):
    primary = [r for r in rows if not r["salvage"]]
    all_cases = summarize(rows)
    p = summarize(primary)
    check = old["primary"]["means"]
    assert p["n"]==old["primary"]["n"]
    assert all(isclose(p["old_area"][k],check[k],abs_tol=1e-12) for k in EFFECTS)
    assert isclose(p["old_cap"]["carry"],check["carry_cap"],abs_tol=1e-12)
    errors = {}
    for label in ("old_cap","old_area"):
        e = {k:abs(p["area"][k]-p[label][k]) for k in EFFECTS}
        errors[label] = dict(e,total=sum(e.values()))
    gain = 1-errors["old_area"]["total"]/errors["old_cap"]["total"]
    rank = review(primary)
    assert all(rank[k]["picks"]==old["review"][k]["picks"] for k in ("tail","probe"))
    return dict(all=all_cases,primary=p,middle=summarize([r for r in primary if r["ply"]>=40]),
                salvage=summarize([r for r in rows if r["salvage"]]),review=rank,errors=errors,
                reduction=gain,qualify=all_cases["area"]["dropQ"]>=.08 and
                all_cases["dropQ_depth"]>0 and p["area"]["dropQ"]>0)


def result():
    old = load(PRIOR)
    legs = list(read())
    assert len(legs)==64
    costs = Counter()
    blocks = {}
    rows = []
    for j,name in enumerate(BLOCKS):
        part = []
        for cases,cost,_ in legs[32*j:32*(j+1)]:
            costs.update(cost)
            part.extend(map(measure,cases))
        assert all(r["idx"]//16==j for r in part)
        assert len(part)==(154,201)[j]
        blocks[name] = section(part,old["blocks"][name])
        rows.extend(part)
    assert set(costs)==set("CE"+TAGS)
    assert costs["C"]==old["counts"]["C"] and costs["E"]==old["counts"]["E"]
    assert sum(costs.values())<=768820176
    audits = [sum(col) for col in zip(*(a for _,_,a in legs),strict=True)]
    indices = np.random.default_rng(321261).integers(32,size=(10000,32))
    draws = np.array([np.bincount(i,minlength=32) for i in indices])
    assert (draws.sum(axis=1)==32).all()
    primary = [r for r in rows if not r["salvage"]]
    assert len(primary)==322
    ci = dict(all=intervals(rows,draws),primary=intervals(primary,draws))
    return dict(capture=digest(RECORD),lines=digest(OUT),scorer=digest(Path(__file__)),
                charge=dict(costs),total=sum(costs.values()),audits=audits,blocks=blocks,
                pooled=dict(all=summarize(rows),primary=summarize(primary)),intervals=ci,
                fund=all(s["qualify"] for s in blocks.values()) and ci["all"]["area"]["dropQ"][0]>0,
                keep_area=all(s["reduction"]>=.25 for s in blocks.values()),
                calibrated={k:all(s["errors"]["old_area"][k]<=.05 for s in blocks.values())
                            for k in EFFECTS},rows=rows)


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["result"]):
        raise SystemExit("residue_score.py [result] with assertions")
    start = time.monotonic()
    r = result()
    if sys.argv[1:]:
        save(RESULT,r)
    assert load(RESULT)==r
    print({k:v for k,v in r.items() if k not in ("pooled","blocks","intervals","rows")})
    for name,b in r["blocks"].items():
        print(name,b["all"]["area"]["dropQ"],b["all"]["dropQ_depth"],b["primary"]["area"],
              b["primary"]["anchors"],b["reduction"])
    print(digest(RESULT),round(time.monotonic()-start,3),"s")
