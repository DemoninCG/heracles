#!/usr/bin/env python3
"""D43. Re-referee both complete rows before opening a single paired comparison."""
import gzip
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

import benchmark_score as prior
from tempo import (ARMS, DATA, DRAW, HERE, LOCK, PANEL, PILOT, RECORD, SEED, SIZE,
                   chess, digest, load, old, order, panel, pins, save, settings)


def check(arm,starts):
    bill = load(DATA/f"{arm}.bill")
    cfg = bill["manifest"]
    assert bill["mismatches"]==[] and cfg["inputs"]==pins()
    assert cfg["args"]==settings(arm) and cfg["chess"]==chess.__version__ and cfg["seed"]==SEED
    colors,indices = order()
    assert cfg["order"]==indices
    original = PILOT/"benchmark/R.bill"
    assert digest(original)=="2711a7e8d5651c33017598ec279e0a080a7723b41ba2d2a36de13067270fdb96"
    fixed = load(original)["manifest"]["files"]
    def get(files,suffix):
        h, = (v for k,v in files.items() if k.endswith("/"+suffix))
        return h
    files = cfg["files"]
    assert len(files)==7 and get(files,"tempo/panel.json")==digest(PANEL)
    for suffix in ("maxplus","vMac.ROM","S/mac.dsk","S/manifest.json"):
        assert get(files,suffix)==get(fixed,suffix)
    assert get(files,"S/mac.dsk")==old.RELEASE
    name = ARMS[arm]
    assert get(files,name+"/mac.dsk")==load(RECORD[arm])["disk"]
    build = get(files,name+"/manifest.json")
    if arm=="G":
        assert build=="ef35bb0df98d454eea535d054e56bc2b5415a9975e7c2b05dd2f598410a6f760"
    else:
        assert build==get(fixed,name+"/manifest.json")
    ledger = DATA/f"{arm}.json.gz"
    assert digest(ledger)==bill["ledger"]
    rows = json.loads(gzip.decompress(ledger.read_bytes()))
    turns = [[],[]]
    for i,(row,start) in enumerate(zip(rows,starts,strict=True)):
        assert row["idx"]==i and row["cluster"]==start["cluster"] and row["prefix"]==start["moves"]
        assert [g["white"] for g in row["games"]]==[colors[i],1-colors[i]]
        for game in row["games"]:
            prior.audit_game(game,row["prefix"],cfg["args"],turns)
        assert row["y"]==sum(g["score"] for g in row["games"])/2
    assert sum(map(len,turns))==bill["host_replayed"]
    return rows,turns


def metrics(rows,turns):
    out = prior.metrics(rows,turns)
    # The free ten-ply prefix counts toward the absolute ply number.
    middle = [[],[]]
    for row in rows:
        for g in row["games"]:
            for i,u in enumerate(g["turns"]):
                if 40<=i+11<=120:
                    middle[g["white"]^(i&1)].append(u)
    out.update(middle=list(map(prior.clock,middle)),
               max_debit_over_hard=[max(u["debit"]-u["hard"] for u in t) for t in turns])
    return out


def matched(a,b):
    # Use D29's exact first-decision and equal-work controls. Its first
    # argument is called Q; record the actual player in this study.
    common = prior.matched(a,b)
    for key in ("first","first_white","first_black","equal_work"):
        item = common[key]
        if item["n"]:
            item["G"] = item.pop("Q")
    common["columns"][1] = "G_black"
    common["stop_changes"] = sum(row[2] is not None for row in common["legs"])
    common["move_changes"] = sum(row[3] is not None for row in common["legs"])
    assert all(move is None or stop is not None and stop<=move for _,_,stop,move in common["legs"])
    return common


def result():
    assert all((DATA/f"{a}.bill").is_file() for a in ARMS)
    starts = panel()
    keys = [s["cluster"] for s in starts]
    assert len(keys)==len(set(keys))==SIZE
    a,ta = check("G",starts)
    b,tb = check("R",starts)
    common = matched(a,b)
    G,R = metrics(a,ta),metrics(b,tb)
    g,r = (np.array([row["y"] for row in rows]) for rows in (a,b))
    x = 100*(g-r)
    primary = prior.estimate(x,keys)
    primary.update(by_opening=x.tolist(),signs=[int(sum(x>0)),int(sum(x==0)),int(sum(x<0))],
                   pessimistic=primary["mean"]-25*sum(k["ends"].get("CAP",0) for k in (G,R))/SIZE)
    with patch.object(prior,"DRAW",DRAW):
        precision = prior.precision(g,r)
    clean = not any(s["ends"].get(k) for s in (G,R) for k in ("ILLEGAL","FLAG"))
    mechanism = common["first"]["rate_gain"]>=5
    advance = (clean and mechanism and G["margin"]["mean"]>0 and G["caps_as_losses"]>0
               and primary["mean"]>primary["se"] and primary["pessimistic"]>0)
    files = [LOCK,PANEL,DATA/"G.bill",DATA/"R.bill",Path(__file__),HERE/"benchmark_score.py",
             HERE/"clock_score.py",PILOT/"benchmark/R.bill"]
    return dict(evidence={str(f.relative_to(HERE)):digest(f) for f in files},
                G=G,R=R,increment=primary,matched=common,precision=precision,mechanism=mechanism,
                clean=clean,advance=advance,investigate=not clean or primary["ci"][1]<0)


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["result"]):
        raise SystemExit("tempo_score.py [result] with assertions")
    r = result()
    target = DATA/"result.json"
    if sys.argv[1:]:
        save(target,r)
    else:
        assert load(target)==r
    for arm in ARMS:
        s = r[arm]
        print(arm,{k:v for k,v in s.items() if k not in ("boundary","clock","middle")})
        print("clock",s["clock"],"middle",s["middle"])
        print("boundary",[s["boundary"][str(i)]["min_before_credit"] for i in range(38,42)])
    print({k:v for k,v in r["increment"].items() if k!="by_opening"})
    print({k:v for k,v in r["matched"].items() if k not in ("legs","first_white","first_black")})
    print({k:r[k] for k in ("precision","mechanism","clean","advance","investigate")},digest(target))
