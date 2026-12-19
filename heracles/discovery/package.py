#!/usr/bin/env python3
"""Build the D11 disk from the frozen SprintAD recipe and three isolated transforms."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

from field import HOME, HERE, OUT, ROOT, PILOT, bench, digest, load, materialize, save
import build
from handoff import rebuild
from hotpick import linked_picker, picker
from longrun import grade
from reference import check, positions, GOLDEN
from timing import identity, rotate
from transitions import linked, startup


def compose(name,target):
    subprocess.run(["sha256sum","-c","--quiet","heracles/trials/golden/sources.sha256"],
                   cwd=ROOT,check=True)
    OUT.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tree = Path(tmp)
        for folder in ["engine","mac"]:
            shutil.copytree(HOME/folder, tree/folder)
        materialize("G3",tree)
        path = tree/"mac/m68k_hot.S"
        path.write_text(picker(rotate(path.read_text())))
        build.HOME = tree
        try:
            rebuild(name,"SprintAD",True,[])
        finally:
            build.HOME = HOME
    record = bench(name,"G3")
    state = load(PILOT/"states.json")
    original = load(PILOT/"bench-G3.json")
    assert state["results"]["d10-G3"]["application"]==original["application"]
    assert record["tables"]==original["tables"] and record["board"]==original["board"]
    record["make"] = linked(name)
    assert record["make"]==state["results"]["d10-G3"]["kernel"]
    record.update(linked_picker(OUT/name/"heracles/build/cmake/Heracles.code.bin.gdb"))
    assert record["macro"]==load(PILOT/"rotate-jit.json")["macro"]
    assert record["picker"]==load(PILOT/"pick-jit.json")["picker"]
    record["ticks_to_tt"] = startup(OUT/name)
    record["lock"] = digest(PILOT/"package.md")
    save(target,record)


def transfer(name,target):
    exclude = set(load(GOLDEN/"SprintAD.json")["suites"][0]["lines"])
    lines = list(dict.fromkeys(s for s in reversed(positions()) if s not in exclude))[:96]
    assert len(lines)==96
    data = dict(lines=lines,nodes=65536,lock=digest(PILOT/"package.md"),runs={})
    for player,key in [("d03-ref","ref-jit"),("d09-both","both-jit"),
                       ("d10-G3","long-G3"),(name,None)]:
        record = identity(player)
        if key:
            assert record["application"]==load(PILOT/(key+".json"))["application"]
        result = check(player,lines,data["nodes"])
        assert result["host"]==data.setdefault("host",result["host"])
        assert record==identity(player)
        data["runs"][player] = dict(application=record["application"],ticks=result["ticks"])
    save(target,data)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["build","check","transfer"])
    p.add_argument("target",type=Path)
    p.add_argument("--name",default="d11-all")
    p.add_argument("--build-record",type=Path,default=PILOT/"package.json")
    a = p.parse_args()
    if a.action=="check":
        assert load(a.build_record)["name"]==a.name
        grade("G3",a.build_record,a.target,None)
    else:
        (compose if a.action=="build" else transfer)(a.name,a.target)
