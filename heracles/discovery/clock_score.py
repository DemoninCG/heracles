#!/usr/bin/env python3
"""D17 offline audit: re-referee every ply and reconstruct all clocks before scoring."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import statistics
import sys

import numpy as np
from scipy.stats import t

from timed import CANDIDATE, PANEL, PILOT, REFERENCE, SEED, chess, digest, key, load, save
from analyze import audit_game
from grade import interval


def load_checked(block):
    control = block=="control"
    bill = load(PILOT/f"clock-{block}.bill")
    cfg = bill["manifest"]
    assert cfg["chess"]==chess.__version__ and cfg["seed"]==SEED
    records = PILOT/f"clock-{block}.json.gz"
    assert digest(records)==bill["ledger"]
    assert load(PANEL)["lock"]==digest(PILOT/"clock.md")
    files = {Path(k).name:v for k,v in cfg["files"].items()}
    assert files[PANEL.name]==digest(PANEL)
    for player in set(cfg["args"]["engines"]):
        rec = load(PILOT/("ref-jit.json" if player==REFERENCE else "combined.json"))
        assert [v for k,v in cfg["files"].items() if k.endswith(f"/{player}/mac.dsk")]==[rec["disk"]]
    assert cfg["args"]["engines"]==[REFERENCE if control else CANDIDATE,REFERENCE]
    assert cfg["args"]["period"]==432000 and cfg["args"]["nodes"] is None
    openings = load(PANEL)["rows"]
    assert len(openings)==len(set(r["cluster"] for r in openings))==80
    rows = json.loads(gzip.decompress(records.read_bytes()))
    starts = openings[:16] if control else openings[16:]
    rng = random.Random(SEED)
    turns = [[],[]]
    for i,(row,start) in enumerate(zip(rows,starts,strict=True)):
        assert row["idx"]==i and row["prefix"]==start["moves"] and len(row["prefix"])==10
        b = chess.Board()
        for j,m in enumerate(row["prefix"],1):
            b.push_uci(m)
            if j==6:
                assert row["cluster"]==start["cluster"]==key(b)
            if j==8:
                assert start["family"]==key(b)
        first = rng.randrange(2)
        assert [g["white"] for g in row["games"]]==[first,1-first]
        for game in row["games"]:
            audit_game(game,row["prefix"],cfg["args"],turns)
        assert row["y"]==sum(g["score"] for g in row["games"])/2
        if control:
            a,b = row["games"]
            assert a["turns"]==b["turns"] and a["end"]==b["end"] and row["y"]==.5
            assert a["end"] not in ("FLAG","ILLEGAL")
    order = list(range(len(rows)))
    rng.shuffle(order)
    assert cfg["order"]==order and sum(map(len,turns))==bill["host_replayed"]
    return rows,turns


def clock(turns):
    ticks = sum(t["debit"] for t in turns)
    nodes = sum(t["nodes"] for t in turns)
    return dict(n=len(turns),nodes=nodes,ticks=ticks,counts_per_second=60*nodes/ticks,
                depth=statistics.mean(t["depth"] for t in turns),
                hard_stops=sum(t["ticks"]>=t["hard"] for t in turns),
                max_over_hard=max(t["ticks"]-t["hard"] for t in turns),
                max_delivery=max(t["debit"]-t["ticks"] for t in turns),
                min_before_credit=min(t["rem"]-t["debit"] for t in turns))


def summarize(block):
    rows,turns = load_checked(block)
    games = [g for r in rows for g in r["games"]]
    outcomes = Counter(g["end"] for g in games)
    def wdl(side):
        values = [g["score"] for g in games if g["white"]==side]
        return [values.count(x) for x in (1,.5,0)]
    margins = np.array([100*(r["y"]-.5) for r in rows])
    se = float(margins.std(ddof=1)/np.sqrt(len(rows)))
    margin = float(margins.mean())
    summary = dict(pairs=len(rows),white=wdl(0),black=wdl(1),
                   counts=[int(sum(margins==p)) for p in (-50,-25,0,25,50)],ends=dict(outcomes),
                   margin=margin,se=se,ci=(margin+se*t.ppf([.025,.975],len(rows)-1)).tolist(),
                   bootstrap=interval(margins,[r["cluster"] for r in rows]),
                   caps_as_losses=margin-25*outcomes["CAP"]/len(rows),
                   clock=list(map(clock,turns)),symmetric=block=="control")
    # White starts each leg in exactly the same search state and wallet.
    submitted = [[],[]]
    divergent = []
    for row in rows:
        a,b = sorted(row["games"],key=lambda g:g["white"])
        for g in (a,b):
            submitted[g["white"]].append(g["turns"][0])
        different = next((i+11 for i,(u,v) in enumerate(zip(a["turns"],b["turns"]))
                          if u["move"]!=v["move"]),None)
        divergent.append(different)
    changes = Counter()
    for x,y in zip(*submitted,strict=True):
        for k in ("move","depth","nodes"):
            changes[k] += int(x[k]!=y[k])
        changes["deeper"] += int(x["depth"]>y["depth"])
        changes["more_counts"] += int(x["nodes"]>y["nodes"])
    summary["first_white"] = dict(clock=list(map(clock,submitted)),differences=dict(changes))
    summary["first_different_ply"] = divergent
    # Absolute move index, prefix already counted. Every crossing is also
    # covered by audit_game, including a partial period at termination.
    summary["boundary"] = {}
    for m in (38,39,40,41):
        sample = [u for g in games for i,u in enumerate(g["turns"]) if (5+i//2)%40==(m-1)%40]
        summary["boundary"][str(m)] = clock(sample) if sample else None
    return summary


if __name__=="__main__":
    if not __debug__ or sys.argv[1] not in ("control","match"):
        raise ValueError("expected control or match with assertions")
    block = sys.argv[1]
    record = summarize(block)
    out = PILOT/f"clock-{block}.json"
    if out.exists():
        assert load(out)==record
    else:
        save(out,record)
    print(json.dumps(record,indent=2))
