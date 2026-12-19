#!/usr/bin/env python3
"""D32. Compare each arm against the old SprintAD oracle on the actual guest."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import time
from unittest.mock import patch

import cross
from joint_build import (ARMS, DATA, HERE, HOME, OUT, PILOT, checked, digest, identify, load, save)
from joint_check import files
import longrun
from reference import HeraclesMacWorker, guest_check, probe


def inputs(slot):
    build = DATA/f"{slot}.json"
    proof = DATA/f"{slot}-audit.json"
    a = load(proof)
    assert a["build"]==digest(build) and a["files"]==files()
    if slot in ("J","G","B"):
        p = load(DATA/("J-audit.json" if slot=="B" else proof.name))
        assert p["body"]==a["body"]
        assert p["proof"]==dict.fromkeys(p["body"]["programs"],16383**2)
    paths = [Path(__file__),build,proof,HERE/"longrun.py",HERE/"cross.py",HERE/"cross.lua",
             PILOT/"package-transfer.json",HOME/"match/mac_driver.py"]
    paths += [HOME/"trials"/s for s in ("reference.py","probe.c","handoff.py","resources.py","measure.py")]
    return {str(p.relative_to(HOME)):digest(p) for p in paths}


def validation(slot,core):
    t0 = time.monotonic()
    src,rec = checked(slot)
    info = inputs(slot)
    target = DATA/f"{slot}-{core}.json"
    assert not target.exists()
    second = load(PILOT/"package-transfer.json")
    def run(w):
        mac = HeraclesMacWorker(str(src/"mac.dsk"),core=core)
        return guest_check(src.name,w["lines"],w["nodes"],w["host"],mac)["ticks"]
    if core=="jit":
        # Preserve the full handoff and its assertions. Only the identity
        # reader needs the new contract: 482-byte code is no longer required.
        first = DATA/f"{slot}-handoff.json"
        with patch.object(longrun,"identity",lambda name:identify(OUT/name)):
            longrun.grade(slot,DATA/f"{slot}.json",first,None)
        record = load(first)
        assert record["checks"][-1]=="PASS 203 traces against SprintAD"
        ticks = record["ticks"]
        assert probe(src.name,second["lines"],second["nodes"])==second["host"]
        ticks["transfer"] = run(second)
        info[first.name] = digest(first)
    else:
        assert slot=="J" and core=="interp"
        # Each suite gets its own boot. Never split a warm chain.
        cases = dict(cross.workloads(),transfer=second)
        with ThreadPoolExecutor(3) as pool:
            ticks = dict(zip(cases,pool.map(run,cases.values()),strict=True))
    assert sum(map(len,ticks.values()))==299 and checked(slot)[1]==rec
    result = dict(inputs=info,core=core,application=rec["application"],ticks=ticks,
                  seconds=round(time.monotonic()-t0,3))
    save(target,result)
    print(slot,core,{k:sum(v) for k,v in ticks.items()},result["seconds"],"s")


def config(mode):
    cfg = cross.manifest("Q-strict" if mode=="strict" else "Q")
    rec = load(DATA/"J.json")
    assert cfg["bank"]==load(DATA/"J-audit.json")["boot"]["bank"]
    return dict(cfg,tag="J-"+mode,arm=rec["name"],disk=rec["disk"],inputs=inputs("J"))


def external(mode):
    src,rec = checked("J")
    cfg = config(mode)
    target = DATA/f"J-{mode}.json"
    assert not target.exists()
    assert digest(Path(cross.ROM_DEFAULT))==cfg["rom"]
    engine = cross.strict if mode=="strict" else cross.mame
    assert digest(Path(cross.MAXPLUS_DEFAULT) if mode=="strict" else cross.MAME)==cfg["executable"]
    t0 = time.monotonic()
    raw = engine(src/"mac.dsk",cfg)
    result = dict(manifest=cfg,raw=raw,seconds=round(time.monotonic()-t0,3))
    save(target,result)
    assert checked("J")[1]==rec and cfg==config(mode)
    print(mode,{k:sum(v) for k,v in cross.parse(result).items()},result["seconds"],"s")


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.argv[1] not in (*ARMS,"interp","strict","mame"):
        raise SystemExit("joint_time.py {P|B|J|G|interp|strict|mame} with assertions")
    arg = sys.argv[1]
    if arg in ("mame","strict"):
        external(arg)
    elif arg=="interp":
        validation("J",arg)
    else:
        validation(arg,"jit")
