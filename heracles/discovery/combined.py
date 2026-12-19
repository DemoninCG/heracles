#!/usr/bin/env python3
"""D16. Compile the one selected disk from the frozen sources, then gate it."""
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

from domain import corrected, enumerate_indices
from field import HeraclesMacWorker
from package import (HOME, HERE, OUT, ROOT, PILOT, bench, build, digest, grade, identity,
                     linked, linked_picker, load, materialize, picker, rebuild, rotate, save, startup)
from partition_check import routine
from reference import guest_check

NAME = "d16-all"


def check_offsets(name):
    """Read the actual clean guest table, including entries not used in the bench."""
    src = OUT/name
    symbols = {}
    elf = src/"heracles/build/cmake/Heracles.code.bin.gdb"
    for row in subprocess.check_output(["nm","-Sn",elf],text=True).splitlines():
        fields = row.split()
        if len(fields)==4 and fields[3] in ("g_mailbox","quiet_mid"):
            symbols[fields[3]] = int(fields[0],16)
    mac = HeraclesMacWorker(str(src/"mac.dsk"),core="interp")
    try:
        assert mac.tt_bytes==1572864
        loc = mac.mb_addr-symbols["g_mailbox"]+symbols["quiet_mid"]
        center = int.from_bytes(mac._peek_bytes(loc,4),"big")
        assert center>=32768 and not center%2 and center+32512<=4194304
        raw = b"".join(mac._peek_bytes(center-32768+i, min(4096,65280-i))
                       for i in range(0,65280,4096))
    finally:
        mac.close()
    entries, h = 0, hashlib.sha256()
    for move in range(65536):
        if move&128:
            if (move&0x7000) not in (0,0x7000):
                continue
        elif move&0x8000:
            continue
        f = ((move>>1)&56) + (move&7)
        t = ((move>>9)&56) + ((move>>8)&7)
        offset = 32768+int.from_bytes((2*move%65536).to_bytes(2,"big"),"big",signed=True)
        assert 0<=offset<=65278
        assert struct.unpack_from(">H",raw,offset)==(2*(64*f+t),)
        h.update(raw[offset:offset+2])
        entries += 1
    assert entries==enumerate_indices()
    return dict(center=center,entries=entries,ordered_offsets=h.hexdigest())


def compose():
    subprocess.run(["sha256sum","-c","--quiet","heracles/trials/golden/sources.sha256"],
                   cwd=ROOT,check=True)
    parent = load(PILOT/"package.json")
    lookup = load(PILOT/"d15-W2-interp.json")
    assert lookup["application"]==load(PILOT/"d15-W2-jit.json")["application"]
    assert sum(map(len,lookup["ticks"].values()))==203
    OUT.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tree = Path(tmp)
        for folder in ("engine","mac"):
            shutil.copytree(HOME/folder,tree/folder)
        materialize("G3",tree)
        path = tree/"mac/m68k_hot.S"
        path.write_text(picker(rotate(path.read_text())))
        assert digest(path)==parent["asm"] and digest(tree/"engine/board.c")==parent["board"]
        corrected(tree,"W")
        build.HOME = tree
        try:
            rebuild(NAME,"SprintAD",True,[])
        finally:
            build.HOME = HOME
    src = OUT/NAME
    rec = bench(NAME,"G3")
    rec.update(linked_picker(src/"heracles/build/cmake/Heracles.code.bin.gdb"))
    rec.update(make=linked(NAME),partition=routine(NAME),raw=check_offsets(NAME),
               ticks_to_tt=startup(src),lock=digest(PILOT/"combined.md"))
    assert all(rec[k]==parent[k] for k in ("tables","picker","macro","make","uci","tt"))
    original = load(PILOT/"domain-check.json")["results"]["d15-W2"]
    assert rec["partition"]["normalized"]==original["kernel"]["normalized"]
    assert original["application"]==lookup["application"]
    rec["files"] = {f:digest(HERE/f) for f in ("partition.py","domain.py","combined.py",
                    "hotpick.py","synthesis.py","timing.py","field.py","partition_check.py")}
    save(PILOT/"combined.json",rec)


def transfer():
    previous = PILOT/"package-transfer.json"
    stock = load(previous)
    record = identity(NAME)
    assert record["application"]==load(PILOT/"combined.json")["application"]
    # The host binary is identical. Use the archived per-root oracle directly.
    mac = HeraclesMacWorker(str(OUT/NAME/"mac.dsk"))
    data = guest_check(NAME,stock["lines"],stock["nodes"],stock["host"],mac)
    assert len(data["ticks"])==96 and record==identity(NAME)
    save(PILOT/"combined-transfer.json",dict(previous=digest(previous),
         application=record["application"],ticks=data["ticks"]))


def result():
    record = load(PILOT/"combined.json")
    assert record["lock"]==digest(PILOT/"combined.md")
    extra = load(PILOT/"combined-transfer.json")
    assert extra["previous"]==digest(PILOT/"package-transfer.json")
    tests = {k:load(PILOT/("combined-"+k+".json")) for k in ("jit","interp")}
    for core,v in tests.items():
        assert v["core"]==core and all(v[k]==record[k] for k in ("application","disk","elf","uci"))
        assert list(map(len,v["ticks"].values()))==[56,17,17,17,96]
    checks = load(PILOT/"combined-domain.json")["results"][NAME]
    assert checks["normal"]==checks["fallback"]==1068 and checks["kernel"]==record["partition"]
    states = load(PILOT/"combined-states.json")
    assert states["oracle"]==load(PILOT/"states-ref.json")["oracle"]
    assert states["results"][NAME]["kernel"]==record["make"]
    assert checks["application"]==record["application"]==extra["application"]==states["results"][NAME]["application"]
    ref,parent = [load(PILOT/(s+"-jit.json"))["ticks"] for s in ("ref","package")]
    prev = load(PILOT/"package-transfer.json")["runs"]
    metrics = {}
    ok = record["free"]>=4096 and tests["jit"]["resources"]["tt"]==1572864
    for suite in ("ordinary","late","transfer"):
        if suite=="transfer":
            a,b,c = prev["d03-ref"]["ticks"], prev["d11-all"]["ticks"], extra["ticks"]
        else:
            a,b,c = ref[suite],parent[suite],tests["jit"]["ticks"][suite]
        gain = 100*(sum(a)-sum(c))/sum(a)
        increment = 100*(sum(b)-sum(c))/sum(b)
        def signs(t):
            d = [x-y for x,y in zip(t,c,strict=True)]
            return [sum(i>0 for i in d),d.count(0),sum(i<0 for i in d)]
        metrics[suite] = dict(ticks=sum(c),saved=sum(a)-sum(c),percent=gain,over_D11=increment,
                              vs_reference=signs(a),vs_D11=signs(b))
        if suite!="transfer":
            ok &= gain>1.4
            metrics[suite]["interpreter"] = sum(tests["interp"]["ticks"][suite])
        ok &= increment>0.25 if suite=="ordinary" else (increment>=0 if suite=="late" else increment>0)
    return {"pass":ok,"suites":metrics}


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    action = sys.argv[1]
    if action=="build":
        compose()
    elif action=="check":
        grade("G3",PILOT/"combined.json",PILOT/"combined-jit.json",None)
    elif action=="transfer":
        transfer()
    elif action=="result":
        metrics = result()
        print(metrics)
        save(PILOT/"combined-result.json",metrics)
    else:
        raise ValueError(action)
