#!/usr/bin/env python3
"""D29: audit both complete rows, then compare within opening and color."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

import numpy as np
from scipy.stats import t

from benchmark import (DATA, DRAW, LOCK, PANEL, PILOT, RECORD, RELEASE, SEED, SIZE,
                       chess, digest, load, order, panel, save, settings, sources)
from clock_score import audit_game, clock, interval


def check(arm,starts):
    bill = load(DATA/(arm+".bill"))
    cfg = bill["manifest"]
    assert cfg["args"]==settings(arm) and cfg["seed"]==SEED and cfg["chess"]==chess.__version__
    assert bill["mismatches"]==[]
    files = cfg["files"]
    def hashed(suffix):
        h, = [v for k,v in files.items() if k.endswith("/"+str(suffix))]
        return h
    for f in [LOCK,PANEL,Path(__file__).with_name("benchmark.py"),RECORD[arm],
              PILOT/"clock-control.json",PILOT/"edges/result.json",*sources()]:
        assert hashed(f.name)==digest(f)
    control = load(PILOT/"clock-control.bill")["manifest"]["files"]
    for name,h in control.items():
        if Path(name).name in ("maxplus","vMac.ROM"):
            assert hashed(Path(name).name)==h
    player = cfg["args"]["engines"][0]
    assert hashed(player+"/mac.dsk")==load(RECORD[arm])["disk"]
    assert hashed("S/mac.dsk")==RELEASE
    ledger = DATA/(arm+".json.gz")
    assert digest(ledger)==bill["ledger"]
    rows = json.loads(gzip.decompress(ledger.read_bytes()))
    colors,indices = order()
    assert indices==cfg["order"]
    turns = [[],[]]
    for i,(row,start) in enumerate(zip(rows,starts,strict=True)):
        assert row["idx"]==i and row["prefix"]==start["moves"] and row["cluster"]==start["cluster"]
        assert [g["white"] for g in row["games"]]==[colors[i],1-colors[i]]
        for game in row["games"]:
            audit_game(game,row["prefix"],cfg["args"],turns)
        assert row["y"]==sum(g["score"] for g in row["games"])/2
    assert sum(map(len,turns))==bill["host_replayed"]
    return rows,turns


def estimate(x,keys):
    assert len(keys)==len(x)==SIZE
    se = float(x.std(ddof=1)/np.sqrt(SIZE))
    return dict(mean=float(x.mean()),se=se,ci=(x.mean()+se*t.ppf([.025,.975],SIZE-1)).tolist(),
                bootstrap=interval(x,keys))


def metrics(rows,turns):
    games = [g for r in rows for g in r["games"]]
    def wdl(c):
        values = [g["score"] for g in games if g["white"]==c]
        assert len(values)==SIZE
        return [values.count(x) for x in (1,.5,0)]
    ends = Counter(g["end"] for g in games)
    x = np.array([100*(r["y"]-.5) for r in rows])
    counts = [int(sum(x==p)) for p in (-50,-25,0,25,50)]
    boundary = {}
    for m in (38,39,40,41):
        sample = [u for g in games for i,u in enumerate(g["turns"]) if (5+i//2)%40==(m-1)%40]
        boundary[str(m)] = clock(sample) if sample else None
    return dict(white=wdl(0),black=wdl(1),counts=counts,points=sum(g["score"] for g in games),
                ends=dict(ends),margin=estimate(x,[r["cluster"] for r in rows]),
                caps_as_losses=float(x.mean())-25*ends["CAP"]/SIZE,
                clock=list(map(clock,turns)),boundary=boundary)


def precision(q,r):
    # Each sampled index carries both legs on both disks; unique clusters.
    def ratio(a,b):
        d = a.var(axis=-1,ddof=1)+b.var(axis=-1,ddof=1)
        if np.any(d==0):
            return None
        return (a-b).var(axis=-1,ddof=1)/d
    rng = np.random.default_rng(DRAW)
    ix = rng.integers(SIZE,size=(10000,SIZE))
    value,sample = ratio(q,r),ratio(q[ix],r[ix])
    if value is None or sample is None:
        return dict(keep=False,reason="zero variance")
    ci = np.percentile(sample,[2.5,97.5]).tolist()
    return dict(ratio=float(value),bootstrap=ci,keep=bool(value<=.8 and ci[1]<1))


def compare_turns(pairs):
    if not pairs:
        return dict(n=0)
    q,r = list(zip(*pairs))
    a,b = map(clock,(q,r))
    return dict(n=len(q),Q=a,R=b,rate_gain=100*(a["counts_per_second"]/b["counts_per_second"]-1),
                saved=100*(1-a["ticks"]/b["ticks"]),
                changes={k:sum(x[k]!=y[k] for x,y in pairs) for k in ("nodes","depth","move")},
                more_counts=sum(x["nodes"]>y["nodes"] for x,y in pairs),
                deeper=sum(x["depth"]>y["depth"] for x,y in pairs))


def matched(q,r):
    first = [[],[]]
    same = []
    marks = []
    common_s = 0
    tables = np.zeros((2,3,3),dtype=int)
    for a,b in zip(q,r,strict=True):
        for u,v in zip(a["games"],b["games"],strict=True):
            side = u["white"]
            assert v["white"]==side
            # R rows and Q columns, W/D/L on each axis.
            tables[side,int(2-2*v["score"]),int(2-2*u["score"])] += 1
            stop,move = None,None
            for i,(x,y) in enumerate(zip(u["turns"],v["turns"])):
                if (side ^ (i&1))==1:
                    assert x==y,(a["idx"],side,i,x,y)
                    common_s += 1
                    continue
                if i==side:
                    assert all((z["rem"],z["soft"],z["hard"])==(432000,11672,23344) for z in (x,y))
                    first[side].append((x,y))
                if stop is None:
                    if (x["nodes"],x["depth"])!=(y["nodes"],y["depth"]):
                        stop = 11+i
                    else:
                        assert (x["move"],x["score"])==(y["move"],y["score"])
                        same.append((x,y))
                if x["move"]!=y["move"]:
                    move = 11+i
                    break
            if move is None:
                assert len(u["turns"])==len(v["turns"]) and (u["end"],u["score"])==(v["end"],v["score"])
            marks.append([a["idx"],side,stop,move])
    assert len(first[0])==SIZE
    return dict(first_white=compare_turns(first[0]),first_black=compare_turns(first[1]),
                pre_reply_ends=SIZE-len(first[1]),first=compare_turns(first[0]+first[1]),
                equal_work=compare_turns(same),identical_S=common_s,transitions=tables.tolist(),
                columns=["opening","Q_black","first_stop_difference","first_move_difference"],legs=marks)


def result():
    starts = panel()
    assert len({s["cluster"] for s in starts})==SIZE
    a,ta = check("Q",starts)
    b,tb = check("R",starts)
    Q,R = metrics(a,ta),metrics(b,tb)
    q,r = (np.array([row["y"] for row in rows]) for rows in (a,b))
    x = 100*(q-r)
    primary = estimate(x,[s["cluster"] for s in starts])
    primary.update(by_opening=x.tolist(),signs=[int(sum(x>0)),int(sum(x==0)),int(sum(x<0))],
                   pessimistic=primary["mean"]-25*sum(s["ends"].get("CAP",0) for s in (Q,R))/SIZE)
    common = matched(a,b)
    clean = not any(s["ends"].get(k) for s in (Q,R) for k in ("FLAG","ILLEGAL"))
    mechanism = common["first"]["rate_gain"]>=2
    advance = (clean and mechanism and Q["margin"]["mean"]>0 and primary["mean"]>primary["se"]
               and Q["caps_as_losses"]>0 and primary["pessimistic"]>0)
    files = [LOCK,PANEL,DATA/"Q.bill",DATA/"R.bill",Path(__file__)]
    return dict(evidence={p.name:digest(p) for p in files},Q=Q,R=R,increment=primary,
                precision=precision(q,r),matched=common,mechanism=mechanism,clean=clean,
                advance=advance,investigate=not clean or primary["ci"][1]<0)


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["result"]):
        raise SystemExit("benchmark_score.py [result] with assertions")
    target = DATA/"result.json"
    record = result()
    if sys.argv[1:]:
        save(target,record)
    else:
        assert load(target)==record
    for k in ("Q","R"):
        print(k,{f:v for f,v in record[k].items() if f!="boundary"})
    print("increment",record["increment"])
    print({k:record[k] for k in ("precision","mechanism","clean","advance","investigate")})
    print("matched",{f:v for f,v in record["matched"].items() if f!="legs"})
