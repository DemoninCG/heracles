#!/usr/bin/env python3
"""D15b. Restore the actual partition input domain, including capturing underpromotions."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from partition import (HERE, HOME, OUT, PILOT, ROOT, bench, build, digest, edit, grade,
                       init, load, rebuild, save, startup, transform)
from partition_check import HeraclesMacWorker, between, identity, manifest, routine


def enumerate_indices():
    indices = {}
    raw = set()
    for f in range(128):
        for t in range(128):
            for flag in ((0,128,0x8080) if t>>4 in (0,7) else (0,)):
                move = (t<<8)|f|flag
                # Reconstruct what signed word indexing does, not the producer.
                byte = (2*move)&65535
                offset = 32768 + (byte if byte<32768 else byte-65536)
                index = offset//2
                assert 0<=offset<=0xfefe and not offset%2
                history = 128*(8*(f>>4)+(f&7)) + 2*(8*(t>>4)+(t&7))
                assert indices.setdefault(index,history)==history
                raw.add(move)
    assert len(raw)==24576 and len(indices)==20480 and max(indices)==0x7f7f
    # Explicitly check every producer encoding; include one unreachable
    # queen subtype as a stronger test of the slot arithmetic.
    for f in range(64):
        for t in range(64):
            for flags in range(8 if t//8 in (0,7) else 4):
                m = (f%8 + 16*(f//8)) | ((t%8 + 16*(t//8))<<8)
                m |= (flags&1)<<3 | (flags&2)<<10 | (flags&4)<<5
                assert indices.pop(m^0x4000)==128*f+2*t
    assert not indices
    return len(raw)


def corrected(tree, slot):
    transform(tree,slot)
    board = tree/"engine/board.c"
    text = board.read_text()
    if slot=="H":
        text = edit(text,"static int tables_ready = 0;", """#ifdef __m68k__
uint16_t raw_from[256];
uint8_t raw_to[256];
#endif
static int tables_ready = 0;""")
        text = edit(text,"for (int k=0; k<128; ++k) {","for (int k=0; k<256; ++k) {")
        text = text.replace("SQ64_HI_OFF[k]","raw_from[k]").replace("SQ64_LO_OFF[k]","raw_to[k]")
        asm = tree/"mac/m68k_hot.S"
        body = edit(asm.read_text(),"SQ64_HI_OFF","raw_from")
        body = edit(body,"SQ64_LO_OFF","raw_to")
        asm.write_text(edit(body,".sqp_loop:\n",".sqp_loop:\n\tmoveq\t#0, %d1\n"))
    else:
        mark = "                    raw[m ^ 0x4000] = 128*f + 2*t;"
        text = edit(text,mark,mark+"""
                    if (t<8 || t>=56)
                        raw[m ^ 0x4080] = 128*f + 2*t;""")
    board.write_text(text)


def make(slot,name,record):
    t = time.monotonic()
    subprocess.run(["sha256sum","-c","--quiet","heracles/trials/golden/sources.sha256"],
                   cwd=ROOT,check=True)
    keys = enumerate_indices()
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tree = Path(tmp)
        for sub in ("engine","mac"):
            shutil.copytree(HOME/sub,tree/sub)
        corrected(tree,slot)
        build.HOME = tree
        try:
            rebuild(name,"SprintAD",True,[])
        finally:
            build.HOME = HOME
    info = bench(name,slot)
    info.update(ticks_to_tt=startup(OUT/name),keys=keys,lock=digest(PILOT/"domain.md"),
                script=digest(Path(__file__)),seconds=round(time.monotonic()-t,3))
    save(record,info)


if __name__=="__main__":
    action,slot = sys.argv[1:]
    if not __debug__ or slot not in list("WHJ"):
        raise ValueError("expected W, H or J, with assertions")
    name = "d15-"+slot+"2"
    record = PILOT/(name+".json")
    if action=="build":
        make(slot,name,record)
    elif action=="check":
        assert load(record)["lock"]==digest(PILOT/"domain.md")
        grade(slot,record,PILOT/(name+"-jit.json"),None)
    else:
        raise ValueError(action)
