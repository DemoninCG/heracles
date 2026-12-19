#!/usr/bin/env python3
"""D49. Freeze two nine-search selections before running full production disks."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import time
from unittest.mock import patch

import balance_check
from balance_build import ARMS, DATA, HERE, HOME, PILOT, checked, digest, identify, load, parent, pins, save
import cross
import longrun
import parcel_time
from reference import HeraclesMacWorker, guest_check, probe


def plan():
    p = parent.DATA
    assert digest(p/"result.json")=="7c768ce6259f2e11d945350fc516e1946ca525c28aeca25d84847afb27f7e514"
    files = [Path(__file__),p/"result.json",p/"G.json",p/"G-audit.json",HERE/"balance_check.py"]
    g = load(p/"G.json")
    short = dict(G=sum(load(p/"G-audit.json")["physical"]["short"]["ticks"]))
    sizes = dict(G=676)
    apps = {g["application"]}
    for arm in ARMS:
        files.extend([DATA/f"{arm}.json",DATA/f"{arm}-audit.json"])
        b,a = map(load,files[-2:])
        assert b["inputs"]==pins() and b["slot"]==arm and b["parent"]==g["application"]
        assert b["uci"]==g["uci"] and b["header"]==g["header"] and b["application"] not in apps
        apps.add(b["application"])
        short[arm] = balance_check.verify(arm,a)
        sizes[arm] = a["link"]["see"]["bytes"]
    return dict(inputs={str(f.relative_to(HOME)):digest(f) for f in files},short=short,sizes=sizes,
                control=min("GFX",key=short.get),pick=min(short,key=short.get),small=min(sizes,key=sizes.get))


def audit():
    r = plan()
    assert load(DATA/"seal.json")==r
    return r


def inputs(arm,core):
    with patch.object(parcel_time,"DATA",DATA):
        v = parcel_time.inputs(arm,core)
    return {**v,str(Path(__file__).relative_to(HOME)):digest(Path(__file__))}


def measure(arm,core):
    start = time.monotonic()
    assert arm in audit()["short"]
    if core=="interp":
        from balance_result import nomination
        n = nomination()
        assert n==load(DATA/"nomination.json") and arm==n["candidate"]
    src,b = checked(arm)
    target = DATA/f"{arm}-{core}.json"
    cfg = inputs(arm,core)
    assert not target.exists()
    second = load(PILOT/"package-transfer.json")
    def run(case):
        mac = HeraclesMacWorker(str(src/"mac.dsk"),core=core)
        return guest_check(src.name,case["lines"],case["nodes"],case["host"],mac)["ticks"]
    if core=="jit":
        handoff = DATA/f"{arm}-handoff.json"
        assert not handoff.exists()
        with patch.object(longrun,"identity",lambda name:identify(src)):
            longrun.grade(arm,DATA/f"{arm}.json",handoff,None)
        h = load(handoff)
        assert h["checks"][-1]=="PASS 203 traces against SprintAD"
        ticks = h["ticks"]
        assert probe(src.name,second["lines"],second["nodes"])==second["host"]
        ticks["transfer"] = run(second)
        cfg["handoff"] = digest(handoff)
    else:
        assert core=="interp"
        cases = dict(cross.workloads(),transfer=second)
        with ThreadPoolExecutor(3) as pool:
            ticks = dict(zip(cases,pool.map(run,cases.values()),strict=True))
    assert sum(map(len,ticks.values()))==299 and checked(arm)[1]==b
    seconds = round(time.monotonic()-start,3)
    save(target,dict(inputs=cfg,core=core,application=b["application"],ticks=ticks,seconds=seconds))
    print(arm,core,{k:sum(v) for k,v in ticks.items()},seconds,"s")


if __name__=="__main__":
    if __debug__ and sys.argv[1:]==["seal"]:
        assert not any(DATA.glob("*-jit.json")) and not any(DATA.glob("*-handoff.json"))
        r = plan()
        save(DATA/"seal.json",r)
        print({k:v for k,v in r.items() if k!="inputs"},digest(DATA/"seal.json"))
    elif __debug__ and len(sys.argv)==3 and sys.argv[1] in ARMS and sys.argv[2] in ("jit","interp"):
        measure(*sys.argv[1:])
    else:
        raise SystemExit("balance_time.py seal | F|X|D|Y jit|interp with assertions")
