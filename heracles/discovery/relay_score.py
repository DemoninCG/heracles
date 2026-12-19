#!/usr/bin/env python3
"""D54. Split D53's table share without changing the weight of either other input."""
import gzip
from itertools import permutations
from pathlib import Path
import sys
import time

import numpy as np

from relay import DATA, HEADER, PACK, PRIOR, STAGES, digest, load, save, stage_file, stages

RESULT = DATA/"result.json"


def attribute(p,c):
    moves = [v[0].split()[-4] for v in c["cells"]]
    r,y = p["controls"]["full"]
    assert r!=y and moves[0]==r and moves[-1]==y
    values = [0 if m==r else 2 if m==y else 1 for m in moves]
    # T switches as a unit in D53. Split it into two adjacent steps;
    # interleaving H or S between them would change the estimand.
    total = [0]*4
    for order in permutations(("T",2,3)):
        for inner in ([0,1],[1,0]):
            mask = 0
            for k in order:
                for j in (inner if k=="T" else [k]):
                    nxt = mask | (1<<j)
                    total[j]+=values[nxt]-values[mask]
                    mask = nxt
    assert [sum(total[:2]),*total[2:]]==[2*t for t in p["twelfths"]]
    edges = []
    for j in (0,1):
        pairs = [(k,k|1<<j) for k in range(16) if not k&(1<<j)]
        assert total[j]==sum((2,1,2)[(k>>2).bit_count()]*(values[z]-values[k]) for k,z in pairs)
        edges.append(sum(moves[k]!=moves[z] for k,z in pairs))
    return dict(idx=p["idx"],black=p["black"],moves=moves,units=total,edges=edges,
                new_third=sum(v==1 for i,v in enumerate(values) if i%4 in (1,2)),
                traffic=[sum(a) for a in zip(*(v[2] for v in c["cells"]),strict=True)])


def summarize(rows,records):
    assert len(rows)==len(records)
    n = 2*len(rows)
    effects = {}
    for j,key in enumerate("MB"):
        share = sum(x["units"][j] for x in rows)
        table = sum(sum(x["units"][:2]) for x in rows)
        changes = sum(x["edges"][j] for x in rows)
        effects[key] = dict(share=share/(24*len(rows)),fraction=share/table,changed=changes,
                            negative=sum(x["units"][j]<0 for x in rows),
                            legs=sum(x["edges"][j]>0 for x in rows))
    sizes = [n for r in records for n in r["sizes"]]
    extra = [n-h for r in records for n,h in zip(r["sizes"],r["hits"],strict=True)]
    assert min(extra)>=0
    touched = 2*sum(r["touched"] for r in records)
    dense = n*(HEADER+1572864)
    all_probed = n*HEADER+26*touched
    sparse = n*HEADER+26*sum(sizes)
    traffic = dict(zip(("probes","stores","raw","hint","bound"),
                       map(sum,zip(*(r["traffic"] for r in rows),strict=True)),strict=True))
    return dict(effects=effects,traffic=traffic,third=sum(r["new_third"] for r in rows),
                snapshots=n,buckets=sum(sizes),probed=touched,extra=sum(extra),
                incomplete=sum(v>0 for v in extra),max_extra=max(extra),
                dense=dense,all_probed=all_probed,sparse=sparse,
                pass_size=8*sparse<=dense and 4*sparse<=all_probed)


def result():
    data = stages()
    prior = load(PRIOR)
    records = load(stage_file("collect"))["records"]
    rows = [attribute(p,c) for p,c in zip(prior["rows"],data["collect"],strict=True)]
    assert len(rows)==64
    halves = [summarize(rows[i:i+32],records[i:i+32]) for i in (0,32)]
    pooled = summarize(rows,records)
    assert pooled["sparse"]==len(gzip.decompress(PACK.read_bytes()))
    for i in range(32):
        assert sorted((r["idx"],r["black"]) for r in rows[2*i:2*i+2])==[(i,0),(i,1)]
    paired = np.array([r["units"][:2] for r in rows]).reshape(32,2,2).sum(axis=1)
    rng = np.random.default_rng(321254)
    draws = paired[rng.integers(32,size=(10000,32))].sum(axis=1)/(32*48)
    interval = np.percentile(np.column_stack((draws,draws[:,0]-draws[:,1])),[2.5,97.5],axis=0)
    bootstrap = dict(zip(("M","B","M-B"),interval.T.tolist(),strict=True))
    single = None
    for k,peer in ("MB","BM"):
        wins = bootstrap["M-B"][0]>0 if k=="M" else bootstrap["M-B"][1]<0
        if wins and all(b["effects"][k]["fraction"]>=.60 and
                        b["effects"][k]["changed"]>b["effects"][peer]["changed"] for b in halves):
            single = k
    work = {k:sum(r["count"] for r in data[k]) for k in STAGES}
    warm = sum(r["warm"] for r in data["collect"])
    full = prior["pooled"]["work"]["full"]
    assert work["collect"]==warm+work["replay"] and full==warm+work["plain"]
    retain = all(h["pass_size"] for h in halves) and 5*work["plain"]<=full
    files = [Path(__file__),PACK,*(stage_file(k) for k in STAGES)]
    return dict(evidence={f.name:digest(f) for f in files},rows=rows,halves=halves,pooled=pooled,
                bootstrap=bootstrap,reader=single,retain=retain,work=work,warm=warm,
                compressed=PACK.stat().st_size,repeat_fraction=work["plain"]/full,
                counts=sum(work.values()))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["result"]):
        raise SystemExit("relay_score.py [result] with assertions")
    start = time.monotonic()
    r = result()
    if sys.argv[1:]:
        save(RESULT,r)
    assert r==load(RESULT)
    for block in r["halves"]+[r["pooled"]]:
        print(block)
    print({k:v for k,v in r.items() if k not in ("evidence","rows","halves","pooled")})
    print(digest(RESULT),round(time.monotonic()-start,3),"s")
