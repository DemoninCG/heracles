#!/usr/bin/env python3
"""D37. Verify both cores and price the reservation against the same J runs."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import time
from unittest.mock import patch

from spool_build import (DATA, HERE, HOME, J, NAME, OUT, PILOT, SPARE, checked_disk,
                         digest, identify, load, pins, save, size)
import spool_check
import cross
from edge_result import diff
import longrun
from reference import HeraclesMacWorker, guest_check, probe


def inputs():
    paths = [Path(__file__),DATA/"audit.json",HERE/"longrun.py",HERE/"cross.py",
             PILOT/"package-transfer.json",HOME/"match/mac_driver.py"]
    paths.extend(HOME/"trials"/k for k in ("handoff.py","resources.py","reference.py","probe.c","measure.py"))
    return {str(p.relative_to(HOME)):digest(p) for p in paths}


def validate(core):
    t0 = time.monotonic()
    src,rec = checked_disk()
    assert load(DATA/"audit.json")["inputs"]==spool_check.pins()
    target = DATA/(core+".json")
    assert not target.exists()
    cfg = inputs()
    def run(suite):
        mac = HeraclesMacWorker(str(src/"mac.dsk"),core=core)
        return guest_check(NAME,suite["lines"],suite["nodes"],suite["host"],mac)["ticks"]
    second = load(PILOT/"package-transfer.json")
    if core=="jit":
        path = DATA/"handoff.json"
        with patch.object(longrun,"identity",lambda name:identify(OUT/name)):
            longrun.grade("P",DATA/"build.json",path,None)
        cfg["handoff"] = digest(path)
        ticks = load(path)["ticks"]
        assert probe(NAME,second["lines"],second["nodes"])==second["host"]
        ticks["transfer"] = run(second)
    else:
        assert core=="interp"
        suites = dict(cross.workloads(),transfer=second)
        with ThreadPoolExecutor(3) as pool:
            ticks = dict(zip(suites,pool.map(run,suites.values()),strict=True))
    assert sum(map(len,ticks.values()))==299 and rec==checked_disk()[1]
    seconds = round(time.monotonic()-t0,3)
    save(target,dict(inputs=cfg,core=core,application=rec["application"],ticks=ticks,seconds=seconds))
    print(core,{k:sum(v) for k,v in ticks.items()},seconds,"s")


def result():
    b,a,h = (load(DATA/(k+".json")) for k in ("build","audit","handoff"))
    parent = load(J/"J.json")
    old = load(J/"J-audit.json")
    assert digest(J/"result.json")=="0b83464b5fb1db990d6a9f9ce482cdcc71def2839a3efdbe2b1ae7d28f761a0a"
    files = load(J/"result.json")["evidence"]
    for suffix in ("","-audit","-jit","-interp"):
        f = J/f"J{suffix}.json"
        assert digest(f)==files[str(f.relative_to(HOME))]
    assert b["name"]==NAME and b["size"]==size() and b["inputs"]==pins() and b["parent"]==parent["application"]
    assert a["inputs"]==spool_check.pins() and a["coverage"]==spool_check.coverage()
    assert all(b[k]==parent[k] for k in ("uci","asm","header"))
    assert all(b[k]==h[k] for k in ("name","disk","free","application","asm","header","elf","uci"))
    assert h["checks"][-1]=="PASS 203 traces against SprintAD" and h["core"]=="jit"
    assert a["tests"]==old["tests"] and len(a["short"]["ticks"])==9
    assert a["short"]["tail"]-a["short"]["base"]==b["size"]["bytes"]-SPARE
    assert dict(a["body"],pc=old["body"]["pc"])==old["body"]
    assert all(a[k]==old[k] for k in ("make","picker","cases","partition"))
    assert a["raw"]["ordered_offsets"]==old["raw"]["ordered_offsets"]
    for k in ("tables","bound","cells","lut"):
        assert a["boot"][k]==old["boot"][k]
    e = a["boot"]["edge"]
    assert all(e[k]==old["boot"]["edge"][k] for k in ("kernel","vectors","edges","weights"))
    assert e["reserve"]==SPARE and e["uses"]==dict(direct=768,plus=3904,minus=3668,promotion=44)
    r = h["resources"]
    resources = (r["min_heap_free"]>=262144 and r["slack"]>=32768 and r["tt"]==1572864 and
                 b["free"]>=4096 and a["ticks_to_tt"]<=2400)
    suites = {}
    for core in ("jit","interp"):
        record = load(DATA/(core+".json"))
        expected = inputs()
        if core=="jit":
            expected["handoff"] = digest(DATA/"handoff.json")
            assert all(h["ticks"][k]==record["ticks"][k] for k in cross.SUITES)
        assert record["inputs"]==expected and record["core"]==core and record["application"]==b["application"]
        orig = load(J/f"J-{core}.json")["ticks"]
        now = record["ticks"]
        assert now.keys()==orig.keys() and sum(map(len,now.values()))==299
        suites[core] = {s:dict(before=sum(orig[s]),after=sum(t),**diff(orig[s],t)) for s,t in now.items()}
    neutral = all(abs(s[k]["percent"])<=.05 for s in suites.values() for k in ("ordinary","late","transfer"))
    return dict(files={k:digest(DATA/(k+".json")) for k in ("build","audit","handoff","jit","interp")},
                resources=r,free=b["free"],reservation=SPARE,boot=a["ticks_to_tt"],suites=suites,
                keep_exhaustive=a["coverage"]["keep_exhaustive"],resources_pass=resources,
                neutral=neutral,retain=resources and neutral)


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["jit"],["interp"],["result"]):
        raise SystemExit("use spool_time.py [jit|interp|result] with assertions")
    if sys.argv[1:] in (["jit"],["interp"]):
        validate(sys.argv[1])
    else:
        r = result()
        if sys.argv[1:]:
            save(DATA/"result.json",r)
        else:
            assert r==load(DATA/"result.json")
        print({k:v for k,v in r.items() if k not in ("suites","files")})
        for c,v in r["suites"].items():
            print(c,{k:(s["after"],s["saved"],s["signs"]) for k,s in v.items()})
