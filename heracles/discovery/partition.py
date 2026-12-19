#!/usr/bin/env python3
"""D15. Isolated implementations of the four locked quiet-move partitions."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from field import HERE, HOME, OUT, PILOT, ROOT, bench, build, digest, edit, load, rebuild, save
from longrun import grade
from synthesis import init
from transitions import startup

LARGE = """    uint16_t *raw = quiet_memory();
    if (raw) {
        for (int f=0; f<64; ++f)
            for (int t=0; t<64; ++t)
                for (int flags=0; flags<4; ++flags) {
                    unsigned m = SQ88_TBL[f] | ((unsigned)SQ88_TBL[t] << 8)
                               | ((flags & 1) << 3) | ((flags & 2) << 10);
                    raw[m ^ 0x4000] = 128*f + 2*t;
                }
        quiet_mid = raw + 0x4000;
    }
"""
SMALL = """    for (int k=0; k<128; ++k) {
        SQ64_LO_OFF[k] = 2*SQ64_TBL[k & 0x77];
        SQ64_HI_OFF[k] = 128*SQ64_TBL[k & 0x77];
    }
"""
LUT = """	move.w	(%a0), %d5
	move.w	%d5, %d0
	add.w	%d0, %d0
	move.w	(%a4, %d0.w), %d0
	move.w	(%a3, %d0.w), %d2
"""


def transform(tree, slot):
    large = slot in "WJ"
    board = tree/"engine/board.c"
    text = board.read_text()
    if large:
        text = edit(text,"static int tables_ready = 0;", """#ifdef __m68k__
extern uint16_t *quiet_memory(void);
uint16_t *quiet_mid;
#endif
static int tables_ready = 0;""")
        text = init(text,LARGE)
        main = tree/"mac/main_mac.c"
        main.write_text(edit(main.read_text(),"int main(void)", """uint16_t *quiet_memory(void)
{
    return (uint16_t *)NewPtr(0xff00L);
}

int main(void)"""))
    elif slot=="H":
        text = init(text,SMALL)
    board.write_text(text)

    path = tree/"mac/m68k_hot.S"
    text = path.read_text()
    first = text.index("\tlea\tSQ64_HI_OFF")
    last = text.index("\t.size\tscore_quiets_part_m68k",first)
    original = text[first:last]
    head,loop = original.split(".sqp_loop:\n")
    nz = loop[loop.index("\tbne.s\t.sqp_nz"):]
    if large:
        head = """	move.l	quiet_mid, %d0
	beq.w	.sqp_old
	move.l	%d0, %a4
"""
        nz = nz.replace("\tmove.w\t(%a0), %d5\n","")
        decode = LUT
    else:
        # D1.w always holds 0..254 after doubling; its next byte load
        # replaces that whole value. D0.w held a *word* offset, so H
        # must explicitly zero its stale high byte before the first load.
        decode = loop[loop.index("\tmove.b\t(%a0)"):loop.index("\tbne.s\t.sqp_nz")]
        decode = decode.replace("(%a0),","(%a0)+,").replace("1(%a0)+,","(%a0)+,")
        if slot=="H":
            decode = "\tmoveq\t#0, %d0\n"+decode.replace("\tand.w\t%d3, %d0\n","")
            decode = decode.replace("\tand.w\t%d3, %d1\n","")
        assert decode.count("(%a0)+")==2 and ("and.w" in decode)==(slot=="C")
    if slot=="W":
        fast = head+".sqp_loop:\n"+loop[:loop.index("\tmove.b\t(%a0)")]+decode+nz
    else:
        if large:
            decode = decode.replace("(%a0),","(%a0)+,")
        handlers = nz[nz.index("\tbmi.s\t.sqp_neg"):]
        assert handlers.count("\tbra.s\t.sqp_loop")==2
        handlers = handlers.replace("\tbra.s\t.sqp_loop","\tdbra\t%d7, .sqp_loop",1)
        handlers = handlers.replace("\tbra.s\t.sqp_loop","\tdbra\t%d7, .sqp_loop")
        handlers = edit(handlers,".sqp_neg:\n","\tbra.s\t.sqp_done\n.sqp_neg:\n")
        # DBNE never decrements on a nonzero score. SUBQ to an address
        # register does not change N, needed by the shared BMI.
        fast = head+"""	move.w	58(%sp), %d7
	subq.w	#1, %d7
	bmi.s	.sqp_done
.sqp_loop:
"""+decode+"""	dbne	%d7, .sqp_loop
	beq.s	.sqp_done
	subq.l	#2, %a0
"""+handlers
    if large:
        fast += ".sqp_old:\n"+original.replace(".sqp_",".slow_")
    start = text.index("\nscore_quiets_part_m68k:\n")
    body = text[start:first]+fast
    if slot!="W":
        body = body.replace("%d2-%d6/%a2-%a6","%d2-%d7/%a2-%a6")
        body = body.replace("10 regs = 40","11 regs = 44")
        # Preserve the existing decode and count-0 fallback; new count
        # read at 54+4 already accounts for the extra saved register.
        for k in (56,54,48,44):
            body = body.replace(f"{k}(%sp)",f"{k+4}(%sp)")
    path.write_text(text[:start]+body+text[last:])


def make(slot, name, record):
    start = time.monotonic()
    subprocess.run(["sha256sum","-c","--quiet","heracles/trials/golden/sources.sha256"],
                   cwd=ROOT,check=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tree = Path(tmp)
        for sub in ("engine","mac"):
            shutil.copytree(HOME/sub,tree/sub)
        transform(tree,slot)
        build.HOME = tree
        try:
            rebuild(name,"SprintAD",True,[])
        finally:
            build.HOME = HOME
    info = bench(name,slot)
    info["ticks_to_tt"] = startup(OUT/name)
    info.update(lock=digest(PILOT/"partition.md"),script=digest(Path(__file__)),
                seconds=round(time.monotonic()-start,3))
    save(record,info)


if __name__=="__main__":
    action,slot = sys.argv[1:]
    if not __debug__ or slot not in list("WCHJ"):
        raise ValueError("expected slot W, C, H or J with assertions enabled")
    name = "d15-"+slot
    record = PILOT/(name+".json")
    if action=="build":
        make(slot,name,record)
    elif action=="check":
        assert load(record)["lock"]==digest(PILOT/"partition.md")
        grade(slot,record,PILOT/(name+"-jit.json"),None)
    else:
        raise ValueError(action)
