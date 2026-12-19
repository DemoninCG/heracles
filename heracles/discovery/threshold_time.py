#!/usr/bin/env python3
"""D40. Freeze the nine-search rankings; run the unchanged handoff and full suites."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import time
from unittest.mock import patch

from threshold_build import (ARM, DATA, HERE, HOME, PARENT, checked, digest, identify, load,
                             pins, save, wires)
import threshold_check
import cross
import longrun
import parcel_time
from reference import HeraclesMacWorker, guest_check, probe


def plan():
    w = wires()
    paths = [Path(__file__),DATA/"wires.json",PARENT/"audit.json"]
    short = dict(B=sum(load(PARENT/"audit.json")["short"]["ticks"]))
    apps = set()
    c = load(DATA/"C-trace.json")
    for a in ARM:
        f = DATA/f"{a}.json"
        paths.extend([f,DATA/f"{a}-trace.json"])
        b,t = load(f),load(paths[-1])
        assert b["inputs"]==pins() and b["slot"]==a and b["wire"]==w["options"][a]
        assert t["cases"]==c["cases"] and (a=="W" or t["suites"]==c["suites"])
        if b["free"]<4096:
            continue
        assert b["application"] not in apps
        apps.add(b["application"])
        audit = DATA/f"{a}-audit.json"
        paths.append(audit)
        short[a] = threshold_check.verify(a,load(audit))
    assert set(short)=={"B",*ARM}
    return dict(short=short,pick=min(short,key=short.get),control=min("BCWG",key=short.get),
                authors=w["wires"],inputs={str(f.relative_to(HOME)):digest(f) for f in paths})


def audit():
    d = plan()
    assert d==load(DATA/"seal.json")
    return d


def inputs(arm,core):
    # Same sources, harness, emulator and suites as D39.
    with patch.object(parcel_time,"DATA",DATA):
        cfg = parcel_time.inputs(arm,core)
    cfg[str(Path(__file__).relative_to(HOME))] = digest(Path(__file__))
    return cfg


def measure(arm,core):
    t0 = time.monotonic()
    assert arm in ARM and arm in audit()["short"]
    if core=="interp":
        from threshold_result import nomination
        n = nomination()
        assert n==load(DATA/"nomination.json") and n["candidate"]==arm
    src,b = checked(arm)
    cfg = inputs(arm,core)
    path = DATA/f"{arm}-{core}.json"
    assert not path.exists()
    second = load(parcel_time.PILOT/"package-transfer.json")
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
    seconds = round(time.monotonic()-t0,3)
    save(path,dict(inputs=cfg,core=core,application=b["application"],ticks=ticks,seconds=seconds))
    print(arm,core,{k:sum(v) for k,v in ticks.items()},seconds,"s")


if __name__=="__main__":
    if __debug__ and sys.argv[1:]==["seal"]:
        assert not any(DATA.glob("*-jit.json")) and not any(DATA.glob("*-handoff.json"))
        d = plan()
        save(DATA/"seal.json",d)
        print({k:v for k,v in d.items() if k!="inputs"})
    elif __debug__ and len(sys.argv)==3 and sys.argv[1] in ARM and sys.argv[2] in ("jit","interp"):
        measure(*sys.argv[1:])
    else:
        raise SystemExit("use threshold_time.py seal | C|W|G|SF jit|interp with assertions")
