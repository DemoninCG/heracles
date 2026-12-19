#!/usr/bin/env python3
"""D32. Export locked lane layouts and schedules into isolated copies of D28-Q."""
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time

import numpy as np

from edge_build import HERE, HOME, OUT, PILOT, between, build, digest, identity, load, manifest, save
from handoff import application
from integer import arrays
from lane_solve import graph, program
from reference import GOLDEN

ARMS = ("P","B","J","G")
LOCK = PILOT/"joint.md"
DATA = PILOT/"joint"
LANES = PILOT/"lanes"
BASE = OUT/"d28-Q"
ELF = "heracles/build/cmake/Heracles.code.bin.gdb"
HEADER = "heracles/engine/nnue_data.h"
ASM = "heracles/mac/m68k_hot.S"


def pins():
    assert digest(LOCK)=="bee49bd740157bde6b4c6bf560c5f926c0512651e4a0d1d409d76b718ef45fc3"
    assert digest(LANES/"result.json")=="017378ca61a8faccd2b728f7b8cdc94bb77b34d96c0d72a9268b3b3c740f8ec5"
    assert digest(PILOT/"edges/result.json")=="fb89aaaa2754c68f0ce78ffdff7cd3cee4c515aba02d62680a02e9211eb5ba46"
    return {str(p.relative_to(HOME)):digest(p) for p in (
        LOCK,Path(__file__),HERE/"lane_solve.py",HERE/"synthesis.py",LANES/"nomination.json",
        LANES/"result.json",PILOT/"edges/result.json",GOLDEN/"builds.json",HOME/"trials/build.py")}


def assignment(slot):
    assert slot in ARMS
    r = load(LANES/"result.json")
    assert r["build"] and r["choice"]=="plus" and r["nomination"]==digest(LANES/"nomination.json")
    n = load(LANES/"nomination.json")
    assert n["solver"]==digest(HERE/"lane_solve.py")
    p = n["plans"]["G" if slot=="G" else "plus"]
    columns = [i for a,b,_ in p for i in (a,b)] if slot!="B" else list(range(48))
    keys = [k for _,_,k in p] if slot!="P" else ["Q"]*24
    assert sorted(columns)==list(range(48)) and len(keys)==24
    return columns,keys,n["book"]


def shuffle(stream,lengths,columns):
    """Move verbatim prefix codewords within each of the 736 stored rows."""
    first = [0]
    for count in lengths[:-1]:
        first.append((first[-1]+int(count))*2)
    bits = "".join(f"{v:08b}" for v in stream)
    pos,out = 0,[]
    for _ in range(736):
        row = []
        for _ in range(48):
            start = pos
            value = 0
            for width in range(1,len(lengths)):
                value = 2*value+int(bits[pos])
                pos += 1
                if first[width]<=value<first[width]+lengths[width]:
                    row.append(bits[start:pos])
                    break
            else:
                raise AssertionError("invalid AD prefix")
        out.extend(row[i] for i in columns)
    assert len(bits)-pos<8
    payload = "".join(out)+bits[pos:]
    assert len(payload)==len(bits)
    return np.packbits(np.frombuffer(payload.encode(),dtype="u1")-48)


def permute(text,columns):
    a = arrays(text)
    moved = dict(NNUE_L0_COMP=shuffle(a["NNUE_L0_COMP"],a["NNUE_HUFF_BLCNT"],columns),
                 NNUE_B0=a["NNUE_B0"][columns])
    for k in ("NNUE_W1","NNUE_BENDS"):
        moved[k] = a[k].reshape(8,2,48,-1)[:,:,columns,:].ravel()
    for key,row in moved.items():
        assert row.shape==a[key].shape
        data = ",\n".join("    "+", ".join(map(str,row[j:j+16])) for j in range(0,len(row),16))
        text,count = re.subn(key+r"\[\d+\]\s*=\s*\{[^}]*\}",f"{key}[{len(row)}] = {{\n{data}\n}}",text)
        assert count==1
    return text


def readout(keys,book):
    ops = dict(load="move.l (%a0)+,%d0",sign="tst.w %d0",word="cmp.w %d3,%d0",swap="swap %d0",
               low="adda.w 0(%a1,%d0.w),%a3",high="adda.w 2(%a1,%d0.w),%a3",
               borrow="adda.w 3(%a1,%d0.w),%a3",satL="adda.w 508(%a1),%a3",
               satH="adda.w 510(%a1),%a3",step="adda.w %d4,%a1")
    lines = ["\tmoveq #1,%d2",".Ljoint:"]
    for i,k in enumerate(keys):
        spec = book[k]
        assert spec["mask"] in (0,2,6)
        label = f".Lj{i}_"
        for block,body,branch in program(graph(spec["mask"]),tuple(spec["order"])):
            lines.append(label+block+":")
            lines.extend("\t"+ops[op] for op in body)
            if branch:
                lines.append(f"\tb{branch[0]}.s {label}{branch[1]}")
    lines.extend(["\texg %a0,%a2","\tdbra %d2,.Ljoint",""])
    return "\n".join(lines)


def identify(path):
    m = manifest(path)
    expected = load(GOLDEN/"builds.json")["SprintAD"]
    assert m["flags"]==expected["flags"] and m["free"]>=4096
    assert digest(path/"heracles/engine/book_data.h")==expected["book"]
    assert digest(path/"mac.dsk")==m["disk"] and (path/"mac.dsk").stat().st_size==819200
    return dict(name=path.name,uci=m["uci"],disk=m["disk"],free=m["free"],application=application(path),
                elf=digest(path/ELF),asm=digest(path/ASM),header=digest(path/HEADER))


def checked(slot):
    rec = load(DATA/f"{slot}.json")
    assert rec["inputs"]==pins() and rec["slot"]==slot
    assert rec["parent"]==load(PILOT/"edges/Q.json")["application"]
    path = OUT/("d32-"+slot)
    assert all(rec[k]==v for k,v in identify(path).items())
    return path,rec


def compile_arm(slot):
    t0 = time.monotonic()
    inputs = pins()
    columns,keys,book = assignment(slot)
    prev = load(PILOT/"edges/Q.json")
    assert all(prev[k]==v for k,v in identity(BASE.name).items())
    name = "d32-"+slot
    DATA.mkdir(exist_ok=True)
    assert not (DATA/f"{slot}.json").exists()
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tree = Path(tmp)
        for folder in ("engine","mac"):
            shutil.copytree(BASE/"heracles"/folder,tree/folder)
        if slot!="B":
            f = tree/"engine/nnue_data.h"
            f.write_text(permute(f.read_text(),columns))
        if slot!="P":
            f = tree/"mac/m68k_hot.S"
            f.write_text(between(f.read_text(),"\t.macro\tNE_PAIR_Q128\n",
                                 "\tmove.l\t%a3, %d0",readout(keys,book)))
        build.HOME = tree
        try:
            build.build(name,manifest(BASE)["flags"],True)
        finally:
            build.HOME = HOME
    rec = identify(OUT/name)
    assert (slot=="B")==(rec["uci"]==prev["uci"])
    assert (slot=="P")==(rec["asm"]==prev["asm"])
    a,b = [manifest(p)["source"] for p in (BASE,OUT/name)]
    assert a.keys()==b.keys() and all(a[k]==b[k] for k in a if k not in (HEADER,ASM))
    rec.update(inputs=inputs,parent=prev["application"],slot=slot,columns=columns,keys=keys,
               seconds=round(time.monotonic()-t0,3))
    save(DATA/f"{slot}.json",rec)
    print(name,rec["application"],rec["seconds"],"s")


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.argv[1] not in ARMS:
        raise SystemExit("joint_build.py {P|B|J|G} with assertions")
    compile_arm(sys.argv[1])
