#!/usr/bin/env python3
"""D19: translate the private mask and step contracts; cross each with counted misses."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from field import (HERE, HOME, OUT, PILOT, ROOT, HeraclesMacWorker, bench, build, digest,
                   edit, load, rebuild, save)
from synthesis import between, init
from transitions import startup

SLOTS = ("T","U","R","M","B","K","TR","TB","RB")
DATA = PILOT/"attacks"
MENU = load(PILOT/"attack-menu.json")


def features(slot):
    assert slot in SLOTS
    treatment = "TRB" if slot=="M" else slot
    return ("T" in treatment or slot=="U", "R" in treatment, "B" in treatment)


def transform(tree,slot):
    tagged,steps,skip = features(slot)
    asm = tree/"mac/m68k_hot.S"
    original = asm.read_text()
    start = original.index("\nis_square_attacked:\n")
    end = original.index("\t.size\tis_square_attacked,",start)
    body = original[start:end]
    if tagged or steps:
        board = tree/"engine/board.c"
        old = "static int tables_ready = 0;"
        new = f"#ifdef __m68k__\nuint8_t ISA_ROWS[{512 if steps else 256}];\n#endif\n"+old
        code = edit(board.read_text(),old,new)
        fill = """    for (int j=0; j<256; ++j) {
        uint8_t m = DELTA_ATK[j];
"""
        if tagged:
            fill += "        m &= ATK_N | ATK_B | ATK_R | ATK_Q | ATK_K;\n"
            if slot=="U":
                fill += "        if (m & (ATK_N|ATK_K)) m |= 128;\n"
            else:
                fill += "        if ((m & (ATK_B|ATK_R|ATK_Q)) && !(m & ATK_K)) m |= 128;\n"
        if steps:
            fill += "        ISA_ROWS[256+j] = (uint8_t)(-(int)DELTA_STEP[j]);\n"
        board.write_text(init(code,fill+"        ISA_ROWS[j] = m;\n    }\n"))
        body = edit(body,"\tlea\tDELTA_ATK+128, %a3","\tlea\tISA_ROWS+128, %a3")
    if skip:
        body = between(body,"\tbne.s\t.isa_cand",".isa_ret0:", """\tdbne\t%d3, .isa_loop
\tbne.s\t.isa_cand
""")
        # Share the blocked tail's decrement, after A1 restoration.
        body = edit(body,"\tdbra\t%d3, .isa_loop",".isa_next:\n\tdbra\t%d3, .isa_loop")
    if tagged or steps:
        body = "".join(line for line in body.splitlines(keepends=True)
                       if not ("\tlea\tPC_ATK_BIT" in line and (tagged or "restore" in line)))
    if tagged:
        test = ("\tbtst\t%d4, (%a3, %d2.w)" if slot=="U" else
                "\tandi.w\t#7, %d4\n\tbtst\t%d4, %d1")
        jump = "bmi" if slot=="U" else "bpl"
        body = between(body,".isa_cand:","\t| Slider ray walk",f""".isa_cand:
\tmove.b\t(%a0, %d2.w), %d4
{test}
\tbeq.s\t.isa_next
\ttst.b\t%d1
\t{jump}.s\t.isa_ret1
""")
    if slot=="K":
        body = between(body,"\tand.b\t#7, %d4","\t| Slider ray walk",
                       "\tandi.b\t#0x44, %d1\n\tbne.s\t.isa_ret1\n")
    if steps:
        last = ".isa_next:" if skip else "\tdbra\t%d3, .isa_loop\n\tmoveq"
        body = between(body,"\t| Slider ray walk",last,"""\tmove.w\t%d2, %d1
\taddi.w\t#256, %d1
\tmove.b\t(%a3, %d1.w), %d4
\text.w\t%d4
.isa_ray:
\tadd.w\t%d4, %d2
\tcmp.w\t%d0, %d2
\tbeq.s\t.isa_ret1
\ttst.b\t(%a0, %d2.w)
\tbeq.s\t.isa_ray
""")
    assert body.count("\tdbra\t%d3, .isa_loop")==2-int(skip)
    assert body.count("\tlea\tPC_ATK_BIT")==(0 if tagged else 2-int(steps))
    asm.write_text(original[:start]+body+original[end:])


def geometry(slot):
    """Independent data from playable endpoints, not the shared generator."""
    tagged,steps,_ = features(slot)
    result = bytearray(512 if steps else 256)
    seen = {}
    for f in range(64):
        for t in range(64):
            x,y = f%8-t%8, f//8-t//8
            u,v = abs(x),abs(y)
            j = 128+16*y+x
            mask = step = 0
            if sorted([u,v])==[1,2]:
                mask = 4
            elif (x or y) and (not x or not y or u==v):
                mask = 40 if u==v else 48
                step = (x<0)-(x>0)+16*((y<0)-(y>0))
                if max(u,v)==1:
                    mask |= 64
                    if u and v and not tagged:
                        mask |= 1 if y>0 else 2
            if tagged and mask and ((max(u,v)==1 or mask==4)==(slot=="U")):
                mask |= 128
            assert seen.setdefault(j,(mask,step))==(mask,step)
            result[j] = mask
            if steps:
                result[256+j] = step&255
    return bytes(result)


def table(name,slot):
    if not any(features(slot)[:2]):
        return 0
    src = OUT/name
    elf = src/"heracles/build/cmake/Heracles.code.bin.gdb"
    symbols = {}
    for row in subprocess.check_output(["nm","-Sn",elf],text=True).splitlines():
        fields = row.split()
        if len(fields)==4 and fields[3] in ("g_mailbox","ISA_ROWS"):
            symbols[fields[3]] = int(fields[0],16)
    expected = geometry(slot)
    mac = HeraclesMacWorker(str(src/"mac.dsk"),core="interp")
    try:
        ptr = mac.mb_addr-symbols["g_mailbox"]+symbols["ISA_ROWS"]
        raw = mac._peek_bytes(ptr,len(expected))
        assert raw==expected, [(j,x,y) for j,(x,y) in enumerate(zip(raw,expected)) if x!=y]
    finally:
        mac.close()
    return len(expected)


def make(slot):
    name = "d19-"+slot
    start = time.monotonic()
    subprocess.run(["sha256sum","-c","--quiet","heracles/trials/golden/sources.sha256"],
                   cwd=ROOT,check=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tree = Path(tmp)
        for folder in ("engine","mac"):
            shutil.copytree(HOME/folder,tree/folder)
        transform(tree,slot)
        build.HOME = tree
        try:
            rebuild(name,"SprintAD",True,[])
        finally:
            build.HOME = HOME
    info = bench(name,slot)
    info.update(private=table(name,slot),ticks_to_tt=startup(OUT/name),
                seconds=round(time.monotonic()-start,3),script=digest(Path(__file__)),
                lock=digest(PILOT/"attacks.md"),menu=digest(PILOT/"attack-menu.json"))
    save(DATA/(slot+".json"),info)


def fanout(action,slots):
    def launch(slot):
        subprocess.run([sys.executable,__file__,action,slot],check=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(launch,slots))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    action = sys.argv[1]
    if len(sys.argv)==2:
        if action=="build":
            DATA.mkdir(exist_ok=False)
        fanout(action,SLOTS)
    elif action=="build":
        make(sys.argv[2])
    elif action=="check":
        from attack_route import seal
        from longrun import grade
        slot = sys.argv[2]
        assert seal()==load(DATA/"seal.json")
        grade(slot,DATA/(slot+".json"),DATA/(slot+"-jit.json"),None)
    else:
        raise ValueError(action)
