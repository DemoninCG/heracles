#!/usr/bin/env python3
"""D39. Time only sealed alternatives; reused B totals are from D37."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import time
from unittest.mock import patch

import parcel_route
from parcel_build import ARMS, DATA, HERE, HOME, OUT, PILOT, checked, digest, identify, load, save
import cross
import longrun
from reference import HeraclesMacWorker, guest_check, probe


def inputs(arm,core):
    paths = [Path(__file__),DATA/"seal.json",DATA/f"{arm}.json",DATA/f"{arm}-audit.json",
             HERE/"longrun.py",HERE/"cross.py",PILOT/"package-transfer.json",HOME/"match/mac_driver.py"]
    paths += [HOME/"trials"/k for k in ("handoff.py","reference.py","resources.py","regression.c",
                                        "forest.py","integer.py","probe.c","measure.py")]
    if core=="interp":
        paths.append(DATA/"nomination.json")
    return {str(f.relative_to(HOME)):digest(f) for f in paths}


def measure(arm,core):
    t0 = time.monotonic()
    seal = parcel_route.audit()
    assert arm in seal["design"]["rows"] and arm!="B"
    if core=="interp":
        from parcel_result import nomination
        n = nomination()
        assert load(DATA/"nomination.json")==n and n["candidate"]==arm
    src,b = checked(arm)
    cfg = inputs(arm,core)
    path = DATA/f"{arm}-{core}.json"
    assert not path.exists()
    second = load(PILOT/"package-transfer.json")
    def run(case):
        mac = HeraclesMacWorker(str(src/"mac.dsk"),core=core)
        return guest_check(src.name,case["lines"],case["nodes"],case["host"],mac)["ticks"]
    if core=="jit":
        handoff = DATA/f"{arm}-handoff.json"
        assert not handoff.exists()
        with patch.object(longrun,"identity",lambda name:identify(OUT/name)):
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
    seconds = round(time.monotonic()-t0,3)
    save(path,dict(inputs=cfg,core=core,application=b["application"],ticks=ticks,seconds=seconds))
    print(arm,core,{k:sum(v) for k,v in ticks.items()},seconds,"s")


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=3 or sys.argv[1] not in tuple(ARMS[1:]) or sys.argv[2] not in ("jit","interp"):
        raise SystemExit("use parcel_time.py M|L|P|H jit|interp with assertions")
    measure(*sys.argv[1:])
