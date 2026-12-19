#!/usr/bin/env python3
"""D56. Seal the two nested short selectors and run the same D49 timings."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import time
from unittest.mock import patch

import cross
import imprint_check as check
from imprint_build import (ARMS, DATA, HERE, HOME, PILOT, checked, digest, identify, load,
                           parent, pins, save)
import longrun
import parcel_time
from reference import HeraclesMacWorker, guest_check, probe


def plan():
    prev = parent.DATA
    assert digest(prev/"result.json")=="402586243fc1012515162db8e2c8c334e29f67bb0077c68fd9146ec1b07e9dab"
    files = [Path(__file__),prev/"result.json",prev/"Y.json",check.Y,HERE/"imprint_check.py"]
    y = load(prev/"Y.json")
    short = dict(Y=sum(load(check.Y)["physical"]["short"]["ticks"]))
    sizes = dict(Y=574)
    apps = {y["application"]}
    tables = set()
    for a in ARMS:
        files.extend([DATA/f"{a}.json",DATA/f"{a}-audit.json"])
        b,r = map(load,files[-2:])
        assert b["inputs"]==pins() and b["slot"]==a and b["parent"]==y["application"]
        assert b["uci"]==y["uci"] and b["header"]==y["header"] and b["application"] not in apps
        apps.add(b["application"])
        short[a] = check.verify(a,r)
        sizes[a] = r["link"]["kernel"]["bytes"]
        tables.add(tuple(r["physical"]["tables"]))
    assert len(tables)==1
    return dict(inputs={str(f.relative_to(HOME)):digest(f) for f in files},short=short,sizes=sizes,
                control=min("YCV",key=short.get),pick=min(short,key=short.get))


def audit():
    r = plan()
    assert r==load(DATA/"seal.json")
    return r


def inputs(arm,core):
    with patch.object(parcel_time,"DATA",DATA):
        v = parcel_time.inputs(arm,core)
    return {**v,str(Path(__file__).relative_to(HOME)):digest(Path(__file__))}


def measure(arm,core):
    start = time.monotonic()
    assert arm in audit()["short"] and arm in ARMS
    if core=="interp":
        from imprint_result import nomination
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
    elif __debug__ and len(sys.argv)==3 and sys.argv[1] in tuple(ARMS) and sys.argv[2] in ("jit","interp"):
        measure(*sys.argv[1:])
    else:
        raise SystemExit("imprint_time.py seal | C|V|P|A jit|interp with assertions")
