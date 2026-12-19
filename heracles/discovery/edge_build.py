#!/usr/bin/env python3
"""D28. Emit the two-view 68000 transactions into disposable D16 source copies."""
from pathlib import Path
import shutil
import sys
import tempfile
import time

from combined import (HOME, OUT, PILOT, bench, build, check_offsets, grade, identity, linked,
                      linked_picker, routine, startup)
from edge_data import DATA, HERE, LOCK, audit, digest, edit, load, save
from edge_write import seal
from handoff import manifest
from reference import HeraclesMacWorker, guest_check
from synthesis import between
from timing import measure

BASE = OUT/"d16-all"


def orient(side):
    return ("""\tmoveq #0,%d1
	move.b ACC_WXOR_OFF(%a3),%d1
""" if not side else """	move.w #0x0800,%d1
	move.b ACC_BXOR_OFF(%a3),%d1
""")


def lookup(field,dst,base="%a5"):
    return f"""	move.w ACC_{field}_OFF(%a3),%d0
	eor.w %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l ({base},%d0.w),{dst}
"""


def find_edge(ptr):
    # Placed type can differ only on promotion. No pawn entry can
    # point to the back rank, so these take the direct path.
    return lookup("MVPC",ptr,"%a6")+f"""	moveq #0,%d0
	move.b ACC_MVTO_OFF(%a3),%d0
	eor.b %d1,%d0
	add.w %d0,%d0
	add.w %d0,%d0
	move.l ({ptr},%d0.w),%d0
	beq.w .edge_direct
	move.l %d0,{ptr}
"""


def update(side,streams):
    code = []
    for i in range(3):
        code.append("\tmovem.l (%a0)+,%d0-%d7\n")
        for op,reg in streams:
            code.extend(f"\t{op}.l ({reg})+,%d{j}\n" for j in range(8))
        code.append(f"\tmovem.l %d0-%d7,{side*96+32*i}(%a3)\n")
    return "".join(code)


def kernel(slot):
    start = """	movem.l %d2-%d7/%a2-%a6,-(%sp)
	move.l 48(%sp),%a0
	move.l 52(%sp),%a3
	lea edge_direct,%a5
	move.w ACC_WXOR_OFF(%a0),ACC_WXOR_OFF(%a3)
	clr.w ACC_DW_OFF(%a3)
"""
    end = """	movem.l (%sp)+,%d2-%d7/%a2-%a6
	rts
"""
    if slot!="P":
        start += """	move.l edge_bank,%d0
	beq.w .edge_direct
	move.l %d0,%a6
"""
        start += orient(0)+find_edge("%a1")+orient(1)+find_edge("%a2")
        start += "\ttst.b ACC_CAPPC_OFF(%a3)\n\tbne.w .edge_capture\n"
        for cap in (0,1):
            if cap:
                # D1 still holds Black's transform. Both edges have
                # been found; A6 is now available for the other victim.
                start += ".edge_capture:\n"+lookup("CAPPC","%a6")+orient(0)+lookup("CAPPC","%a4")
            for side,reg in enumerate(("%a1","%a2")):
                rest = [("sub",("%a4","%a6")[side])] if cap else []
                pos = update(side,[("add",reg)]+rest)
                if slot=="Q":
                    label = f".edge{cap}{side}"
                    start += f"\tmove.l {reg},%d0\n\tbmi.w {label}_neg\n"+pos
                    start += f"\tbra.w {label}_next\n{label}_neg:\n\tneg.l %d0\n\tmove.l %d0,{reg}\n"
                    start += update(side,[("sub",reg)]+rest)+label+"_next:\n"
                else:
                    start += pos
            start += end
    start += ".edge_direct:\n\ttst.b ACC_CAPPC_OFF(%a3)\n\tbne.w .direct_capture\n"
    for cap in (0,1):
        if cap:
            start += ".direct_capture:\n"
        for side in (0,1):
            start += orient(side)+lookup("MVPC","%a1")+lookup("MVPR","%a2")
            if cap:
                start += lookup("CAPPC","%a4")
            start += update(side,[("sub","%a1"),("add","%a2")]+[("sub","%a4")]*cap)
        start += end
    return start


def layout(slot):
    spec = load(DATA/"solve.json")["best"][slot]
    if slot=="P":
        return 0,0,0
    mask = spec["mask"]
    words = (spec["bytes"]-16384-4)//4
    directory = 4096+128+8192*mask.bit_count()
    assert directory<words and not (words-directory)%24
    return mask,words,directory


def transform(tree,slot):
    path = tree/"mac/m68k_hot.S"
    path.write_text(between(path.read_text(),"\nnnue_apply_both_m68k:\n",
                            "\t.size\tnnue_apply_both_m68k,", "\nnnue_apply_both_m68k:\n"+kernel(slot)))
    main = tree/"mac/main_mac.c"
    text = main.read_text()
    # Initialize the optional bank only after TT allocation. Publish
    # the mailbox ready flag only after the whole boot sequence.
    ready = "g_mailbox.out_tt_bytes = tt_size_bytes();"
    assert text.count(ready)==2
    text = edit(text.replace(ready,""),"    init_tt_mac();","""    init_tt_mac();
    extern void init_edges(void);
    init_edges();
    """+ready)
    if slot!="P":
        text = edit(text,"int main(void)","""uint32_t *edge_memory(uint32_t n)
{
    if ((uint32_t)FreeMem() < n+262144u) return NULL;
    return (uint32_t *)NewPtr((Size)n);
}

int main(void)""")
    main.write_text(text)
    mask,words,directory = layout(slot)
    nn = tree/"engine/nnue.c"
    nn.write_text(nn.read_text()+f"""
#ifdef __m68k__
#define EDGE_MASK {mask}
#define EDGE_INVERSE {int(slot=="Q")}
#define EDGE_WORDS {words}
#define EDGE_DIRECTORY {directory}
"""+(HERE/"edge_boot.h").read_text()+"\n#endif\n")


def inputs():
    assert seal()==load(DATA/"seal.json")
    return {p.name:digest(p) for p in (Path(__file__),HERE/"edge_boot.h",LOCK,
            DATA/"solve.json",DATA/"seal.json",DATA/"cards.md")}


def compile_arm(slot):
    t0 = time.monotonic()
    name = "d28-"+slot
    cfg = inputs()
    assert slot in audit()["arms"]
    prev = load(PILOT/"combined.json")
    assert identity(BASE.name)["application"]==prev["application"]
    assert not (DATA/(slot+".json")).exists()
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        tree = Path(d)
        for sub in ("mac","engine"):
            shutil.copytree(BASE/"heracles"/sub,tree/sub)
        transform(tree,slot)
        build.HOME = tree
        try:
            build.build(name,manifest(BASE)["flags"],True)
        finally:
            build.HOME = HOME
    path = OUT/name
    rec = bench(name,"G3")
    rec.update(linked_picker(path/"heracles/build/cmake/Heracles.code.bin.gdb"))
    rec.update(inputs=cfg,slot=slot,make=linked(name),raw=check_offsets(name),
               partition=routine(name),ticks_to_tt=startup(path),parent=prev["application"],
               sources={s:digest(path/"heracles"/s) for s in ("engine/nnue.c","mac/main_mac.c")})
    assert all(rec[k]==prev[k] for k in ("uci","tables","macro","picker","make","tt","board"))
    assert rec["partition"]["normalized"]==prev["partition"]["normalized"]
    assert rec["raw"]["ordered_offsets"]==prev["raw"]["ordered_offsets"]
    rec["seconds"] = round(time.monotonic()-t0,3)
    save(DATA/(slot+".json"),rec)
    print(name,rec["ticks_to_tt"],"ticks to TT; short",sum(rec["ticks"]),rec["seconds"],"s")


def check(slot,interp):
    name = "d28-"+slot
    rec = load(DATA/f"{slot}.json")
    assert rec["inputs"]==inputs()
    t0 = time.monotonic()
    core = "interp" if interp else "jit"
    target = DATA/f"{slot}-{core}.json"
    if interp:
        from edge_result import select
        assert select()["candidate"]==slot
        measure(name,target,True)
    else:
        grade(slot,DATA/f"{slot}.json",target,None)
    case = load(PILOT/"package-transfer.json")
    mac = HeraclesMacWorker(str(OUT/name/"mac.dsk"),core=core)
    test = guest_check(name,case["lines"],case["nodes"],case["host"],mac)
    assert len(test["ticks"])==96 and identity(name)["disk"]==rec["disk"]
    save(DATA/f"{slot}-{core}-second.json",dict(application=rec["application"],ticks=test["ticks"],
         core=core,main=digest(target),seconds=round(time.monotonic()-t0,3)))


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=3 or sys.argv[1] not in ("build","jit","interp"):
        raise SystemExit("edge_build.py {build|jit|interp} {P|G|Q}")
    action,slot = sys.argv[1:]
    assert slot in ("P","G","Q")
    if action=="build":
        compile_arm(slot)
    else:
        check(slot,action=="interp")
