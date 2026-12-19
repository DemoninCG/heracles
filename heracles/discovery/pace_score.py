#!/usr/bin/env python3
"""D51. Reconstruct the paired score and review only the first different stops."""
import gzip
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

import tempo_score
from tempo_score import prior
from pace import (ARMS, BUILD, DATA, DRAW, HERE, LOCK, PANEL, PILOT, RECORD, SIZE,
                  digest, load, old, order, panel, pins, save, settings)


def check(arm,starts):
    bill = load(DATA/f"{arm}.bill")
    cfg = bill["manifest"]
    assert bill["mismatches"]==[] and cfg["args"]==settings(arm) and cfg["inputs"]==pins()
    assert cfg["chess"]==old.chess.__version__ and cfg["seed"]==old.SEED
    colors,indices = order()
    assert cfg["order"]==indices
    original = PILOT/"benchmark/R.bill"
    assert digest(original)=="2711a7e8d5651c33017598ec279e0a080a7723b41ba2d2a36de13067270fdb96"
    ref = load(original)["manifest"]["files"]
    def get(files,suffix):
        h, = (v for k,v in files.items() if k.endswith("/"+suffix))
        return h
    files = cfg["files"]
    assert len(files)==7 and get(files,"pace/panel.json")==digest(PANEL)
    for suffix in ("maxplus","vMac.ROM","S/mac.dsk","S/manifest.json"):
        assert get(files,suffix)==get(ref,suffix)
    assert get(files,"S/mac.dsk")==old.RELEASE
    name = ARMS[arm]
    assert get(files,name+"/mac.dsk")==load(RECORD[arm])["disk"]
    manifest = name+"/manifest.json"
    assert get(files,manifest)==(BUILD if arm=="Y" else get(ref,manifest))
    ledger = DATA/f"{arm}.json.gz"
    assert digest(ledger)==bill["ledger"]
    rows = json.loads(gzip.decompress(ledger.read_bytes()))
    turns = [[],[]]
    for i,(row,start) in enumerate(zip(rows,starts,strict=True)):
        assert row["idx"]==i and row["prefix"]==start["moves"] and row["cluster"]==start["cluster"]
        assert [g["white"] for g in row["games"]]==[colors[i],1-colors[i]]
        for game in row["games"]:
            prior.audit_game(game,row["prefix"],cfg["args"],turns)
        assert row["y"]==sum(g["score"] for g in row["games"])/2
    assert sum(map(len,turns))==bill["host_replayed"]
    return rows,turns


def review(a,b,legs):
    features,changed = [],set()
    for i,side,stop,move in legs:
        if stop is None:
            assert move is None
            continue
        def at(rows):
            g, = (g for g in rows[i]["games"] if g["white"]==side)
            return g["turns"][stop-11]
        x,y = at(a),at(b)
        dx,dn = (x[k]-y[k] for k in ("depth","nodes"))
        assert dx or dn
        features.append([i,side,dx,dn])
        assert (stop==move)==(x["move"]!=y["move"])
        if stop==move:
            changed.add((i,side))
    def rank(depth):
        def key(r):
            i,side,d,n = r
            return (-abs(d) if depth else 0,-abs(n),i,side)
        return [r[:2] for r in sorted(features,key=key)[:len(features)//4]]
    def score(order):
        by = [sum((i,s) in changed for i,s in order if s==side) for side in (0,1)]
        return dict(order=order,hits=sum(by),by_color=by)
    counts,levels = score(rank(False)),score(rank(True))
    keep = levels["hits"]>=counts["hits"]+2 and all(
        a>=b for a,b in zip(levels["by_color"],counts["by_color"],strict=True))
    n = len(features)
    return dict(n=n,changed=len(changed),uniform=(n//4)*len(changed)/n if n else 0,
                features=features,counts=counts,levels=levels,keep_levels=keep)


def result():
    assert all((DATA/f"{a}.bill").is_file() for a in ARMS)
    starts = panel()
    keys = [s["cluster"] for s in starts]
    assert len(keys)==len(set(keys))==SIZE
    a,ta = check("Y",starts)
    b,tb = check("R",starts)
    y,r = (np.array([row["y"] for row in rows]) for rows in (a,b))
    x = 100*(y-r)
    with patch.multiple(prior,SIZE=SIZE,DRAW=DRAW):
        Y,R = tempo_score.metrics(a,ta),tempo_score.metrics(b,tb)
        primary = prior.estimate(x,keys)
        precision = prior.precision(y,r)
        common = tempo_score.matched(a,b)
    for k in ("first","first_white","first_black","equal_work"):
        if "G" in common[k]:
            common[k]["Y"] = common[k].pop("G")
    common["columns"][1] = "Y_black"
    primary.update(by_opening=x.tolist(),signs=[int(sum(x>0)),int(sum(x==0)),int(sum(x<0))],
                   pessimistic=primary["mean"]-25*sum(k["ends"].get("CAP",0) for k in (Y,R))/SIZE)
    clean = not any(s["ends"].get(k) for s in (Y,R) for k in ("ILLEGAL","FLAG"))
    mechanism = common["first"]["rate_gain"]>=8
    promising = (clean and mechanism and Y["caps_as_losses"]>0 and primary["mean"]>primary["se"]
                 and primary["pessimistic"]>0)
    files = [LOCK,PANEL,DATA/"Y.bill",DATA/"R.bill",Path(__file__),HERE/"tempo_score.py",
             HERE/"benchmark_score.py",HERE/"clock_score.py",PILOT/"benchmark/R.bill"]
    return dict(evidence={str(f.relative_to(HERE)):digest(f) for f in files},Y=Y,R=R,
                increment=primary,matched=common,precision=precision,review=review(a,b,common["legs"]),
                mechanism=mechanism,clean=clean,promising=promising,investigate=not clean or primary["ci"][1]<0)


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["result"]):
        raise SystemExit("pace_score.py [result] with assertions")
    r = result()
    target = DATA/"result.json"
    if sys.argv[1:]:
        save(target,r)
    assert load(target)==r
    for arm in ARMS:
        s = r[arm]
        print(arm,{k:v for k,v in s.items() if k not in ("boundary","clock","middle")})
    print({k:v for k,v in r["increment"].items() if k!="by_opening"})
    print("first",r["matched"]["first"])
    print("review",{k:v for k,v in r["review"].items() if k!="features"})
    print({k:r[k] for k in ("precision","mechanism","clean","promising","investigate")},digest(target))
