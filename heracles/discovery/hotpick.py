#!/usr/bin/env python3
"""D09 transfer: verify exactly the picker change alone or together with D03."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from history import HERE, ROOT
import build
from build import HOME, OUT
from handoff import rebuild
from picker import check_scan
from timing import identity, measure, rotate


def picker(asm):
    begin = asm.index("\tbge.s\t.pbm_next")
    end = asm.index("\tcmpa.l\t%a1, %a3",begin)
    return asm[:begin]+"""	dblt	%d2, .pbm_loop
	bge.s	.pbm_done
	move.w	-2(%a0), %d0
	lea	-2(%a0), %a3
	dbra	%d2, .pbm_loop
.pbm_done:
"""+asm[end:]


def linked_picker(elf):
    sections = subprocess.check_output(["readelf","-SW",elf],text=True).splitlines()
    code, = [s.split(".code00002 ")[1].split() for s in sections if " .code00002 " in s]
    start,offset,size = (int(x,16) for x in code[1:4])
    syms = subprocess.check_output(["nm","-Sn",elf],text=True).splitlines()
    symbol, = [s for s in syms if s.endswith(" T pick_best_move_m68k")]
    pc,length = (int(x,16) for x in symbol.split()[:2])
    assert start<=pc and pc+length<=start+size
    body = elf.read_bytes()[offset+pc-start:offset+pc-start+length]
    # The existing setup still initializes D2.W to n-start-2 and returns
    # for singletons; the two paths rejoin at the unchanged swap code.
    # CMP.W (A0)+,D0; DBLT D2,-4; BGE +12; MOVE.W -2(A0),D0;
    # LEA -2(A0),A3; DBRA D2,-18. Neither DBcc changes the compare flags.
    assert body==bytes.fromhex("""
        48e7 2030 246f 0010 226f 0014 342f 001a 322f 001e 9441 d241 d2c1 d4c1 5542 6b3c
        3011 2649 41e9 0002 b058 5dca fffc 6c0c 3028 fffe 47e8 fffe 51ca ffee
        b7c9 671c 3691 3280 97c9 220b 3412 7000 3032 1000 3480 3582 1000
        4cdf 0c04 4e75 7000 3012 4cdf 0c04 4e75""")
    return dict(picker_pc=pc,picker=body.hex(),cases=check_scan())


def run(name, combined, target):
    subprocess.run(["sha256sum","-c","--quiet","heracles/trials/golden/sources.sha256"],
                   cwd=ROOT,check=True)
    OUT.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tree = Path(tmp)
        for sub in ("engine","mac"):
            shutil.copytree(HOME/sub,tree/sub)
        path = tree/"mac/m68k_hot.S"
        asm = picker(path.read_text())
        path.write_text(rotate(asm) if combined else asm)
        build.HOME = tree
        try:
            rebuild(name,"SprintAD",True,[])
        finally:
            build.HOME = HOME
    base = "rotate" if combined else "ref"
    expected = json.loads((HERE/"pilot"/(base+"-jit.json")).read_text())
    info = identity(name)
    for key in ["uci","pc","macro"]:
        assert info[key] == expected[key]
    result = linked_picker(OUT/name/"heracles/build/cmake/Heracles.code.bin.gdb")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/"run.json"
        measure(name,path,False)
        result.update(json.loads(path.read_text()))
    with target.open("x") as f:
        json.dump(result,f,indent=2)
        f.write("\n")


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("name")
    p.add_argument("result",type=Path)
    p.add_argument("--combined",action="store_true")
    a = p.parse_args()
    if not __debug__:
        raise RuntimeError("enable assertions")
    run(a.name,a.combined,a.result)
