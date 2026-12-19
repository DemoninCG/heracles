#!/usr/bin/env python3
"""D19. External geometry checks with an assembly caller that monitors saved registers."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from attacks import DATA, HERE, HOME, OUT, SLOTS, HeraclesMacWorker, between, build, digest, edit, save
from handoff import manifest
from timing import identity

CALLER = """
    .text
    .align 2
    .globl checked_attack
checked_attack:
    movem.l %d2-%d4/%a2-%a3,-(%sp)
    move.l  #0x32123342,%d2
    move.l  #0xc455f001,%d3
    move.l  #0x17be2222,%d4
    move.l  %d3,%a2
    move.l  %d4,%a3
    move.l  32(%sp),-(%sp)
    move.l  32(%sp),-(%sp)
    move.l  32(%sp),-(%sp)
    jsr     is_square_attacked
    lea     12(%sp),%sp
    cmpi.l  #0x32123342,%d2
    bne.s   .lost
    cmpi.l  #0xc455f001,%d3
    bne.s   .lost
    cmpi.l  #0x17be2222,%d4
    bne.s   .lost
    cmpa.l  %d3,%a2
    bne.s   .lost
    cmpa.l  %d4,%a3
    beq.s   .ok
.lost:
    moveq   #-1,%d0
.ok:
    movem.l (%sp)+,%d2-%d4/%a2-%a3
    rts
"""


def kernel(name):
    elf = OUT/name/"heracles/build/cmake/Heracles.code.bin.gdb"
    sections = subprocess.check_output(["readelf","-SW",elf],text=True).splitlines()
    seg, = [s.split(".code00002 ")[1].split() for s in sections if " .code00002 " in s]
    base,off,size = (int(x,16) for x in seg[1:4])
    syms = subprocess.check_output(["nm","-Sn",elf],text=True).splitlines()
    row, = [s for s in syms if s.endswith(" T is_square_attacked")]
    start,n = (int(x,16) for x in row.split()[:2])
    assert base<=start<start+n<=base+size
    body = bytearray(elf.read_bytes()[off+start-base:off+start-base+n])
    refs = []
    rel = subprocess.check_output(["readelf","-Wr",elf],text=True)
    for entry in rel.split("'.rela.code00002'")[1].split("\n\n")[0].splitlines()[2:]:
        pc,_,kind,val,symbol,sign,delta = entry.split()
        i = int(pc,16)-start
        if 0<=i<n:
            assert kind=="R_68K_32" and sign=="+"
            assert int.from_bytes(body[i:i+4],"big")==int(val,16)+int(delta,16)
            refs.append((i,symbol,int(delta,16)))
            body[i:i+4] = bytes(4)
    assert refs and {s for _,s,_ in refs} <= {"ISA_ROWS","DELTA_ATK","DELTA_STEP","PC_ATK_BIT"}
    return dict(bytes=n,refs=refs,normalized=hashlib.sha256(body+repr(refs).encode()).hexdigest())


def lab(name):
    src = OUT/name
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tree = Path(tmp)
        for sub in ("engine","mac"):
            shutil.copytree(src/"heracles"/sub,tree/sub)
        shutil.copyfile(HERE/"attack_check.h",tree/"mac/attack_check.h")
        path = tree/"mac/m68k_hot.S"
        path.write_text(path.read_text()+CALLER)
        main = tree/"mac/main_mac.c"
        body = edit(main.read_text(),'#include "mailbox.h"',
                    '#include "mailbox.h"\n#include "attack_check.h"')
        main.write_text(between(body,"    } else if (cmd == MB_CMD_PERFT)",
                               "    } else if (cmd == MB_CMD_EVAL)", """    } else if (cmd == MB_CMD_PERFT) {
        g_mailbox.out_nodes = check_attacks();
        g_mailbox.out_ticks = 0;
        g_mailbox.status = MB_ST_DONE;
"""))
        build.HOME = tree
        try:
            build.build(name+"-attack",manifest(src)["flags"],True)
        finally:
            build.HOME = HOME


def oracle():
    # 6 basic piece types; queen plus one of bishop/rook on every ray.
    cases = 2*(17+14)
    for f in range(64):
        for t in range(64):
            u,v = abs(f%8-t%8),abs(f//8-t//8)
            rays = 2 if f!=t and (u==v or not u*v) else 0
            subsets = 1 << max(0,max(u,v)-1)
            cases += 2*(1+(f!=t))*(6+rays*(subsets-1))
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        src = Path(tmp)/"oracle.c"
        exe = src.with_suffix("")
        src.write_text("""#include <stdio.h>
#include "engine_unity.c"
#include "attack_check.h"
int main(void) { board_init_tables(); printf("%u\\n",check_attacks()); }
""")
        subprocess.run(["gcc","-O3","-std=c99","-DTT_PROOF=2","-DFAST_PROOF",
                        "-I",OUT/"d03-ref/heracles/engine","-I",HERE,src,"-o",exe],check=True)
        assert int(subprocess.check_output([exe]))==cases
    return cases


def check(name,n):
    diagnostic = name+"-attack"
    subprocess.run([sys.executable,__file__,"build",name],check=True)
    code = kernel(name)
    assert kernel(diagnostic)==code
    mac = HeraclesMacWorker(str(OUT/diagnostic/"mac.dsk"),core="interp")
    try:
        assert mac.tt_bytes==1572864
        count,_,_ = mac.perft(1)
        assert count==n,(name,count,n)
    finally:
        mac.close()
    print(name,count,"geometry/register checks",flush=True)
    return dict(application=identity(name)["application"],lab=identity(diagnostic)["application"],
                kernel=code,cases=count)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    if len(sys.argv)==3 and sys.argv[1]=="build":
        lab(sys.argv[2])
    else:
        n = oracle()
        names = ["d03-ref"]+["d19-"+s for s in SLOTS]
        with ThreadPoolExecutor(3) as pool:
            rows = dict(zip(names,pool.map(lambda k:check(k,n),names),strict=True))
        save(DATA/"states.json",dict(results=rows,files={f:digest(HERE/f)
                 for f in ("attack_check.py","attack_check.h")}))
