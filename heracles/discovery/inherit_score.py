#!/usr/bin/env python3
"""D53. Attribute move identity and measure the cost of truncating search history."""
from collections import Counter
from itertools import permutations
from pathlib import Path
import sys
import time

import numpy as np

from inherit import DATA, OUT, RECORD, digest, load, read, save

FACTORS = "THS"
RESULT = DATA/"result.json"


def analyze(row):
    cells = row["cells"]
    r,y = row["controls"]["full"]
    assert r!=y and (r,y)==(cells[0],cells[7])
    values = [0 if m==r else 2 if m==y else 1 for m in cells]
    total = [0,0,0]
    for order in permutations(range(3)):
        mask = 0
        for j in order:
            nxt = mask|(1<<j)
            total[j]+=values[nxt]-values[mask]
            mask = nxt
    assert sum(total)==12
    edges = []
    for j,share in enumerate(total):
        bit = 1<<j
        pairs = [(m,m|bit) for m in range(8) if not m&bit]
        assert share==sum((2,1,2)[m.bit_count()]*(values[n]-values[m]) for m,n in pairs)
        edges.append(sum(cells[m]!=cells[n] for m,n in pairs))
    assert row["stops"][0]!=row["stops"][1] or not edges[2]
    return dict(row,twelfths=total,edges=edges,identity="".join("R?Y"[v] for v in values))


def block(rows):
    n = len(rows)
    assert n in (32,64)
    work = sum((Counter(r["work"]) for r in rows),Counter())
    searches = sum((Counter(r["searches"]) for r in rows),Counter())
    def compare(mode):
        pairs = [r["controls"][mode] for r in rows]
        hits = [sum(m==v for m,v in zip(p,r["controls"]["full"],strict=True))
                for p,r in zip(pairs,rows,strict=True)]
        different = sum(a!=b for a,b in pairs)
        return dict(both=hits.count(2),individual=sum(hits),different=different,
                    different_but_wrong=different-hits.count(2),cost=work[mode]/work["full"])
    cold,last = compare("cold"),compare("last")
    def factor(i):
        x = [r["twelfths"][i] for r in rows]
        changes = sum(r["edges"][i] for r in rows)
        return dict(share=sum(x)/(12*n),negative=sum(v<0 for v in x),changed=changes,
                    rate=changes/(4*n),any=sum(bool(r["edges"][i]) for r in rows))
    effects = {name:factor(i) for i,name in enumerate(FACTORS)}
    # Read the two persistent endpoints, keeping each stop fixed in turn.
    fixed = {k:dict(Counter(r["identity"][start:start+4:3] for r in rows))
             for k,start in (("R",0),("Y",4))}
    third = sum(r["identity"].count("?") for r in rows)
    return dict(legs=n,work=dict(work),searches=dict(searches),effects=effects,third=third,
                third_legs=sum("?" in r["identity"] for r in rows),fixed=fixed,
                same_stop=sum(r["stops"][0]==r["stops"][1] for r in rows),
                same_tt=sum(not r["states"][1] for r in rows),
                same_history=sum(not any(r["states"][2:]) for r in rows),
                cold=cold,last=last,lead=last["both"]-cold["both"])


def result():
    rows = list(map(analyze,read()))
    assert len(rows)==64
    for i in range(32):
        assert sorted((r["idx"],r["black"]) for r in rows[i*2:i*2+2])==[(i,0),(i,1)]
    halves = [block(rows[:32]),block(rows[32:])]
    pooled = block(rows)
    pairs = np.array([r["twelfths"] for r in rows]).reshape(32,2,3).sum(axis=1)
    assert np.all(pairs.sum(axis=1)==24)
    rng = np.random.default_rng(321253)
    draws = pairs[rng.integers(32,size=(10000,32))].sum(axis=1)/(32*24)
    bootstrap = {k:np.percentile(draws[:,i],[2.5,97.5]).tolist() for i,k in enumerate(FACTORS)}
    eligible = [k for k in "TH" if bootstrap[k][0]>0 and
                all(min(h["effects"][k]["share"],h["effects"][k]["rate"])>=.25 for h in halves)]
    study = max(eligible,key=lambda k:pooled["effects"][k]["share"],default=None)
    keep = min(h["lead"] for h in halves)>=4 and pooled["last"]["cost"]<=.60
    full = max(pooled[k]["both"] for k in ("cold","last"))<=48
    return dict(script=digest(Path(__file__)),capture=digest(RECORD),lines=digest(OUT),
                rows=rows,halves=halves,pooled=pooled,bootstrap=bootstrap,eligible=eligible,
                study=study,keep_last=keep,require_full=full,counts=sum(pooled["work"].values()))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["result"]):
        raise SystemExit("inherit_score.py [result] with assertions")
    t = time.monotonic()
    r = result()
    if sys.argv[1:]:
        save(RESULT,r)
    assert load(RESULT)==r
    for h in r["halves"]+[r["pooled"]]:
        print(h)
    print({k:r[k] for k in ("bootstrap","eligible","study","keep_last","require_full","counts")},
          digest(RESULT),round(time.monotonic()-t,3),"s")
