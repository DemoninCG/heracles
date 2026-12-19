#!/usr/bin/env python3
"""D10. Buy short probes, seal nominations, then score against the long runs."""
from concurrent.futures import ThreadPoolExecutor
from itertools import permutations
from pathlib import Path
import sys

from field import FIELD, PILOT, SLOTS, digest
from round import GOALS, SLATES, route, save, start
from score import load, replay

GOAL = """Optimize real move application in a chess search on a 7.83 MHz MC68000.
Maximize summed ticks saved on a long ordinary fixed-work workload. Keep exact
behavior, 1.5 MiB TT and at least 4096 installed bytes free. The actual assembly
attack routine preserves D2 (origin). Assembly saves are additional insurance.
Estimates are nominal clocks saved on one ordinary nonpawn quiet not needing
the full legality test. A probe buys the completed implementation with short
search results, including any follow-up, nine searches, 17037 stock ticks;
smaller is better. No extra revision. The scoring histories are hidden."""
ARMS = ["D","G2","L"]
ORDERS = [(1,3,0,2),(0,2,1,3)]


def menu():
    records = {}
    for group,items in FIELD.items():
        slate = []
        for slot,estimate,desc in items:
            r = load(PILOT/f"bench-{slot}.json")
            assert r["slot"]==slot and r["tt"]==1572864 and r["free"]>=4096
            assert len(r["ticks"])==9
            for file,sha in r["lock"].items():
                assert digest(PILOT/file)==sha
            outcome = (f"Boot, tables and short submissions pass. {r['free']} bytes free; "
                       f"{sum(r['ticks'])} total ticks.")
            slate.append([f"{desc} Estimate: {estimate} clocks.",outcome,"open"])
        records[group+"-plan"] = slate
    return records


def controls():
    short = {k:sum(load(PILOT/f"bench-{k}.json")["ticks"]) for k in SLOTS}
    base = sum(load(PILOT/"transaction-ref.json")["ticks"])
    assert base==17037
    result = {}
    for group,items in FIELD.items():
        def choose(order):
            slots = [items[i][0] for i in order]
            best = min(slots,key=short.get)
            return dict(seen=slots,nominee=best if short[best]<base else None)
        result[group] = dict(
            H=[choose(sorted(p,key=lambda i:-items[i][1])[:2]) for p in ORDERS],
            uniform=[choose(p) for p in permutations(range(4),2)])
    return result


def nominate(dst):
    slates = menu()
    SLATES.update(slates)
    GOALS.update(G=GOAL,F=GOAL)
    inputs = dict(menus=slates,goal=GOAL,arms=ARMS,orders=ORDERS,fields=FIELD,
                  controls=controls(),evidence={k:digest(PILOT/f"bench-{k}.json") for k in SLOTS})
    start(dst,"D10. Short probes only, hidden long outcomes. See transaction.md.",inputs)
    jobs = [(name,i,arm) for i in range(2) for name in slates for arm in ARMS]
    def job(args):
        name,i,arm = args
        data = route(name,i,arm)
        save(dst/f"{name}-{arm}{i}.json",data)
        print(*args,data.get("seen"),"->",data.get("nominee"),flush=True)
        return data["status"]=="ok"
    with ThreadPoolExecutor(max_workers=3) as pool:
        ok = list(pool.map(job,jobs))
    if not all(ok):
        raise RuntimeError("incomplete, inspect logs; no retries")
    save(dst/"seal.json",seal(dst))


def seal(dst):
    cfg = load(dst/"manifest.json")["inputs"]
    assert cfg["menus"]==menu() and cfg["goal"]==GOAL and cfg["controls"]==controls()
    assert cfg["evidence"]=={k:digest(PILOT/f"bench-{k}.json") for k in SLOTS}
    result = cfg["controls"]
    for name,items in cfg["menus"].items():
        group = name[0]
        for arm in ARMS:
            rows = result[group][arm] = []
            for i in range(2):
                data = load(dst/f"{name}-{arm}{i}.json")
                replay(data,GOAL,name,items,i)
                calls = [e["response"] for e in data["calls"]]
                assert all(r["arm"]==arm for r in calls)
                def key(n):
                    return None if n is None else FIELD[group][n][0]
                rows.append(dict(seen=list(map(key,data["seen"])),nominee=key(data["nominee"]),
                                 calls=len(calls),seconds=round(sum(r["seconds"] for r in calls),3),
                                 usd=None if arm=="L" else sum(r["usd"] for r in calls)))
    return result


def score(dst):
    nominations = load(dst/"seal.json")
    assert nominations==seal(dst)
    ref = load(PILOT/"ref-jit.json")["ticks"]
    for suite in ["ordinary","late"]:
        base = sum(ref[suite])
        print(suite,"reference",base)
        gain = {None:0}
        for slot in SLOTS:
            t = load(PILOT/f"long-{slot}.json")
            link = load(PILOT/f"bench-{slot}.json")
            assert all(t[k]==link[k] for k in ("application","disk","uci","asm","elf"))
            assert t["free"]>=4096 and t["core"]=="jit"
            ticks = t["ticks"][suite]
            diff = [a-b for a,b in zip(ref[suite],ticks,strict=True)]
            gain[slot] = sum(diff)
            print(slot,sum(link["ticks"]),sum(ticks),gain[slot],round(100*sum(diff)/base,5),
                  sum(d>0 for d in diff),sum(d==0 for d in diff),sum(d<0 for d in diff))
        for group,arms in nominations.items():
            best = max([0]+[gain[r[0]] for r in FIELD[group]])
            for arm,rows in arms.items():
                selected = [r["nominee"] for r in rows]
                total = sum(gain[k] for k in selected)/len(rows)
                print(group,arm,selected,"mean",round(total,2),"regret",round(best-total,2))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    action,folder = sys.argv[1:]
    {"nominate":nominate,"score":score}[action](Path(folder))
