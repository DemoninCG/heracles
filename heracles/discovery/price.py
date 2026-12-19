#!/usr/bin/env python3
"""D13 symmetric child labels in their own ledger, with offline rescoring."""
from collections import Counter
import multiprocessing as mp
from pathlib import Path
import random
import sys
import time

import chess
import numpy as np
from tickets import ARMS, PILOT, digest, load, save
from grade import interval
from judge import ENGINES, rate

PRIMARY = ("sf", 15)
REVIEW = (("sf", 19), ("dem", 14))


def load_rows():
    trials = load(PILOT/"ticket.json")
    assert trials["cohort"]==digest(PILOT/"cohort.json")
    rows = load(PILOT/"cohort.json")["rows"]
    for row, trial in zip(rows,trials["rows"],strict=True):
        b = chess.Board()
        for m in row["moves"]:
            b.push_uci(m)
        assert row["fen"]==b.fen() and not b.is_game_over(claim_draw=True)
        row.update(trial)
        for move, _, _, _ in row["result"].values():
            assert chess.Move.from_uci(move) in b.legal_moves
    return rows


def changed(rows, arm):
    return [i for i,r in enumerate(rows) if r["result"][arm][0]!=r["result"]["stock"][0]]


def jobs(rows, changes, specs):
    pairs = {(i,rows[i]["result"][a][0]) for arm,ids in changes.items()
             for i in ids for a in ("stock",arm)}
    return [(engine,depth,i,m) for engine,depth in specs for i,m in sorted(pairs)]


def buy(rows, tasks, cap, dst, workers):
    assert len(tasks)<=cap
    shuffled = tasks.copy()
    random.Random(321230).shuffle(shuffled)
    lookup = {}
    for who, depth, i, move in shuffled:
        task = who, depth, "moves "+" ".join(rows[i]["moves"]+[move])
        lookup[task] = (who,depth,i,move)
    assert len(tasks)==len(lookup)
    save(dst.with_suffix(".plan"),dict(versions={e:digest(ENGINES[e]) for e,*_ in tasks},
                                      tasks=shuffled, workers=workers, chess=chess.__version__,
                                      trials=digest(PILOT/"ticket.json")))
    print(dst.name, len(tasks), "calls", flush=True)
    start = time.monotonic()
    import json
    with dst.open("x") as f, mp.Pool(workers) as pool:
        for rec in pool.imap_unordered(rate, lookup):
            print(json.dumps([*lookup[tuple(rec[:3])],*rec[3:]]),file=f,flush=True)
        pool.close()
        pool.join()
    save(dst.with_suffix(".bill"),dict(sha=digest(dst),seconds=round(time.monotonic()-start,3)))


def read(dst, tasks):
    import json
    plan = load(dst.with_suffix(".plan"))
    assert plan["trials"]==digest(PILOT/"ticket.json") and digest(dst)==load(dst.with_suffix(".bill"))["sha"]
    assert sorted(map(tuple,plan["tasks"]))==sorted(tasks)
    data = {}
    for line in dst.read_text().splitlines():
        who,depth,i,m,cp,u,d,n,tag = json.loads(line)
        assert tag!="bound" and 0<=u<=1 and (d==depth or tag in ("terminal","mate"))
        data[who,depth,i,m] = u
    assert len(data)==len(tasks) and set(data)==set(tasks)
    return data


def delta(rows, i, arm, labels, spec=PRIMARY):
    base, cand = [rows[i]["result"][a][0] for a in ("stock",arm)]
    if base==cand:
        return 0.
    return round(100*(labels[(*spec,i,base)]-labels[(*spec,i,cand)]),7)


def ceiling(rows, values):
    totals, sizes = np.zeros(16), np.zeros(16,dtype=int)
    for row,v in zip(rows,values,strict=True):
        plan = row["nomination"]
        if plan:
            totals[plan["z"]] += v
            sizes[plan["z"]] += 1
        else:
            assert not v
    best = np.maximum(values,0).mean()
    cells = np.maximum(totals,0).sum()/len(rows)
    const = max(0.,np.mean(values))
    assert best+1e-8>=cells>=const-1e-8
    return dict(per_root=round(float(best),6),cells=round(float(cells),6),
                constant=round(float(const),6),gain=round(float(cells-const),6),
                sizes=sizes.tolist(),sums=totals.round(6).tolist())


def stats(rows, arm, diff):
    x = np.asarray(diff)
    clusters = [r["cluster"] for r in rows]
    group = Counter()
    for k, v in zip(clusters,diff,strict=True):
        group[k] += v
    largest = max(group,key=lambda k:abs(group[k]))
    phase = np.array([40<=len(r["moves"])<=120 for r in rows])
    fires = [r["fires"][arm] for r in rows if r["fires"][arm]]
    whole = int(sum(int(r["result"][arm][-1]) for r in rows))
    def mean(mask):
        return [int(mask.sum()),round(float(x[mask].mean()),6)] if mask.any() else [0,None]
    return dict(fired=len(fires), interrupted=sum(f["interrupted"] for f in fires),
                subtree=sum(f["subtree"] for f in fires), counts=whole,
                changed=len(changed(rows,arm)), mean=round(float(x.mean()),6),
                ci=interval(diff,clusters), inside=mean(phase), outside=mean(~phase),
                extremes=[min(diff),max(diff)], rescued=int(sum(x>=10)), harmed=int(sum(x<=-10)),
                drop_largest_cluster=mean(np.array(clusters)!=largest),
                ceiling=ceiling(rows,diff), diff=diff)


def price(dst, workers):
    rows = load_rows()
    assert len(rows)==400
    if workers:
        dst.mkdir(parents=True,exist_ok=False)
    changes = {a:changed(rows,a) for a in ARMS[1:]}
    main = jobs(rows,changes,[PRIMARY])
    if workers:
        buy(rows,main,2400,dst/"primary.jsonl",workers)
    labels = read(dst/"primary.jsonl",main)
    record = {}
    for arm in changes:
        diff = [delta(rows,i,arm,labels) for i in range(len(rows))]
        record[arm] = stats(rows, arm, diff)
        print(arm,{k:v for k,v in record[arm].items() if k not in ("diff","ceiling")},
              {k:v for k,v in record[arm]["ceiling"].items() if k not in ("sizes","sums")},flush=True)
    ref = record["ticket"]["diff"]
    ranked = sorted(changes["ticket"],key=lambda i:-abs(ref[i]))
    samples = dict(extreme=ranked[:50],random=random.Random(321230).sample(
        ranked[50:],min(50,len(ranked[50:]))))
    extra = jobs(rows,{"ticket":samples["extreme"]+samples["random"]},REVIEW)
    if workers:
        buy(rows,extra,400,dst/"audit.jsonl",workers)
    review = read(dst/"audit.jsonl",extra)
    record["audit"] = {}
    for group,idx in samples.items():
        group_stats = dict(indices=idx,d15_sum=round(sum(ref[i] for i in idx),5))
        for spec in REVIEW:
            vals = [delta(rows,i,"ticket",review,spec) for i in idx]
            group_stats[spec[0]] = dict(diff=vals,total=round(sum(vals),5),
                                        conflicts=sum(ref[i]*v<0 for i,v in zip(idx,vals)))
        record["audit"][group]=group_stats
    if workers:
        save(dst/"result.json",record)
    else:
        assert load(dst/"result.json")==record


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    price(Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv)>2 else 0)
