#!/usr/bin/env python3
"""D10: build a slot, independently read the boot tables, probe the short bench."""
import argparse
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import time

from history import HERE, ROOT, HeraclesMacWorker, guest_check
import build
from build import HOME, OUT, digest
from census import edit
from handoff import rebuild
from reference import probe
from round import save
from score import load
from synthesis import deterministic, init, keys, solve
from timing import identity

PILOT = HERE/"pilot"
FIELD = load(PILOT/"field.json")
SLOTS = [r[0] for rows in FIELD.values() for r in rows]


def author(slot, board, asm):
    """Translate the four actual proposals. Keep their different saves and storage."""
    assert slot in ("L0","L1","S0","S1")
    # All four agree with G1 on the arithmetic, addressing and rejoin.
    _,asm = deterministic("G1",board,asm)
    if slot=="S1":
        board = edit(board,"PcSqEntry PCSQ_TBL[16][128];",
                     "PcSqEntry PCSQ_TBL[16][128];\n#ifdef __m68k__\n"
                     "PcSqEntry M[16][128], *M_ROW[16];\n#endif")
        board = init(board,"""    for (pc=0; pc<16; ++pc) {
        M_ROW[pc] = M[pc];
        for (s=0; s<64; ++s) {
            int f = SQ88_TBL[s];
            M[pc][f] = PCSQ_TBL[pc][f];
            M[pc][f+8].zob = M[pc][f].zob ^ ZOB_SIDE;
            M[pc][f+8].zob_hi = M[pc][f].zob_hi ^ ZOB_SIDE_HI;
            M[pc][f+8].pad = 0;
        }
    }
""")
        asm = edit(asm,"\tlea\tPCSQ_ROW, %a0\n\tmove.l\t(%a0, %d0.w), %a1",
                       "\tlea\tM_ROW, %a0\n\tmove.l\t(%a0, %d0.w), %a1")
        return board,asm
    copy = """    for (pc=0; pc<16; ++pc) {
        for (s=0; s<64; ++s) {
            unsigned f = SQ88_TBL[s];
            PcSqEntry *r = PCSQ_TBL[pc];
            r[f+8].zob = r[f].zob ^ ZOB_SIDE;
            r[f+8].zob_hi = r[f].zob_hi ^ ZOB_SIDE_HI;
        }
    }
"""
    if slot=="S0":
        board = edit(board,"    eval_init_tables();",
                     "    eval_init_tables();\n#ifdef __m68k__\n"+copy+"#endif")
    elif slot=="L1":
        board = init(board,copy.replace("SQ88_TBL[s]","SQ_FROM_64(s)"))
    else:
        board = init(board,copy.replace("        }\n","            r[f+8].pad = 0;\n        }\n"))
    start = asm.index(".mm_chk_leg:\n")
    end = asm.index("\ttst.l\t%d0",start)
    body = asm[start:end]
    if slot=="L0":
        call = "\tjsr\tis_square_attacked\n"
        body = edit(body,call,"\tmove.l\t%d2, %d7\n"+call+"\tmove.l\t%d7, %d2\n")
    else:
        src = "%d7" if slot=="L1" else "-(%sp)"
        dst = "%d7" if slot=="L1" else "(%sp)+"
        body = edit(body,".mm_chk_leg:\n",f".mm_chk_leg:\n\tmove.l\t%d2, {src}\n")
        body += f"\tmove.l\t{dst}, %d2\n"
    return board,asm[:start]+body+asm[end:]


def materialize(slot, tree):
    board = tree/"engine/board.c"
    asm = tree/"mac/m68k_hot.S"
    emit = deterministic if slot.startswith("G") else author
    code,hot = emit(slot,board.read_text(),asm.read_text())
    board.write_text(code)
    asm.write_text(hot)


def boot_data(mac, elf, slot):
    """Locate data via a known RAM symbol. Check *every* key and auxiliary word."""
    symbols = {}
    for line in subprocess.check_output(["nm","-Sn",elf],text=True).splitlines():
        fs = line.split()
        if len(fs)==4 and fs[2] in ("D","B"):
            symbols[fs[3]] = int(fs[0],16)
    delta = mac.mb_addr - symbols["g_mailbox"]

    def data(name, n):
        return mac._peek_bytes(delta+symbols[name],n)
    low,high = keys()
    assert data("ZOB_SIDE",4) == struct.pack(">I",low)
    assert data("ZOB_SIDE_HI",2) == struct.pack(">H",high)
    result = {}
    for name,row in [("PCSQ_TBL","PCSQ_ROW")]+([("M","M_ROW")] if slot=="S1" else []):
        ptrs = struct.unpack(">16I",data(row,64))
        assert list(ptrs) == [delta+symbols[name]+i*1024 for i in range(16)]
        raw = b"".join(mac._peek_bytes(ptr,1024) for ptr in ptrs)
        # Reconstruct canonical entries with a separate, streaming reference.
        x = 0x5eed1987
        def draw():
            nonlocal x
            for shift in (13,-17,5):
                x ^= (x << shift if shift>0 else x >> -shift) & 0xffffffff
            return x
        for pc in range(16):
            for j in range(64):
                q = (j&7) + 16*(j//8)
                a = draw()
                draw()
                z = (pc*64+j+1)*0x9e3779b9 & 0xffffffff
                for shift,mult in [(16,0x85ebca6b),(13,0xc2b2ae35)]:
                    z = ((z^(z>>shift))*mult)&0xffffffff
                b = (z^(z>>16))&65535
                flag = 0
                if slot in ("G2","G3"):
                    flag = ((34 if pc==1 else 42) if pc in (1,9) else (16 if pc>=8 else 0))-32
                off = 1024*pc+8*q
                assert struct.unpack_from(">IHh",raw,off) == (a,b,flag)
                fold = name=="M" or slot in ("G1","G3","L0","L1","S0")
                other = (a^low,b^high,0) if fold else (0,0,0)
                assert struct.unpack_from(">IHH",raw,off+64) == other
        result[name] = hashlib.sha256(raw).hexdigest()
    return result


def bench(name,slot):
    ref = load(PILOT/"transaction-ref.json")
    info = identity(name)
    assert info["free"]>=4096
    src = OUT/name
    info["board"] = digest(src/"heracles/engine/board.c")
    assert probe(name,ref["lines"],ref["nodes"]) == ref["host"]
    mac = HeraclesMacWorker(str(src/"mac.dsk"))
    try:
        info["tables"] = boot_data(mac,src/"heracles/build/cmake/Heracles.code.bin.gdb",slot)
        info["tt"] = mac.tt_bytes
    except BaseException:
        mac.close()
        raise
    check = guest_check(name,ref["lines"],ref["nodes"],ref["host"],mac)
    info["ticks"] = check["ticks"]
    info["slot"] = slot
    assert info["disk"]==digest(src/"mac.dsk")
    return info


def run(slot,name,target):
    started = datetime.now(timezone.utc).isoformat()
    clock = time.monotonic()
    subprocess.run(["sha256sum","-c","--quiet","heracles/trials/golden/sources.sha256"],
                   cwd=ROOT,check=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tree = Path(tmp)
        for sub in ("engine","mac"):
            shutil.copytree(HOME/sub,tree/sub)
        materialize(slot,tree)
        build.HOME = tree
        try:
            rebuild(name,"SprintAD",True,[])
        finally:
            build.HOME = HOME
    info = bench(name,slot)
    info.update(started=started,seconds=round(time.monotonic()-clock,3),
                lock={f:digest(PILOT/f) for f in ("transaction.md","field.md","field.json")},
                files={f:digest(HERE/f) for f in ("field.py","synthesis.py")})
    save(target,info)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("slot",choices=SLOTS+["solve"])
    p.add_argument("target",type=Path)
    p.add_argument("--prefix",default="d10-")
    args = p.parse_args()
    if not __debug__:
        raise RuntimeError("enable assertions")
    if args.slot=="solve":
        save(args.target,solve())
    else:
        run(args.slot,args.prefix+args.slot,args.target)
