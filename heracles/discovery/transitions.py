#!/usr/bin/env python3
"""D10: compare live move states on diagnostic disks; measure startup on clean disks."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from field import HERE, PILOT, SLOTS, OUT, HeraclesMacWorker, digest, edit, load, save
import build
from handoff import manifest
from reference import positions, special
from synthesis import between
from timing import identity


def fixtures():
    fens = [s for s in special() if " " in s] + [
        "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 98 36",
        "r1b1k3/1P6/8/8/8/8/8/4K3 w - - 83 48",
        "4k3/8/8/8/8/8/1p6/R1B1K3 b - - 83 48",
        "4k3/8/8/8/8/8/3pP3/4K3 w - - 99 50",
        "4k3/8/8/8/3p4/8/4P3/4K3 w - - 23 50",
        "4k3/8/8/8/3pP3/8/8/4K3 b - e3 0 50",
    ]
    return ([(f,m) for f in fens for m in [0,1,2,3,7,15]]+
            [(f,3) for f in positions()[:64]])


def oracle(inputs):
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp)/"oracle"
        src = OUT/"d03-ref"
        data = manifest(src)
        assert identity(src.name)["application"] == load(PILOT/"ref-jit.json")["application"]
        subprocess.run(["gcc","-O3","-std=c99",*data["flags"],"-I",src/"heracles/engine",
                        "-include","stdio.h","-include","engine_unity.c",
                        "-x","c", HERE/"transitions.h","-o",exe],check=True)
        lines = "".join(f"{m} {f}\n" for f,m in inputs)
        raw = subprocess.check_output([exe],input=lines.encode())
    offset, rows, counts = 0, [], Counter()
    for _,mode in inputs:
        n = raw[offset]
        offset += 1
        rows.append(raw[offset:offset+n*1024])
        for i in range(offset,offset+n*1024,1024):
            r = raw[i]
            move = int.from_bytes(raw[i+4:i+6],"big")
            counts[f"return_{r}"] += 1
            counts[f"flags_{move&0x8888:04x}"] += 1
            if mode!=15 and r and move & 0x8888 == 8 and raw[i+24+438] != 128:
                if raw[i+24+440:i+24+446] != raw[i+24+459:i+24+465]:
                    counts["pinned_ep_history"] += 1
        offset += n*1024
    assert offset==len(raw)
    for field in ("return_0","return_1","return_2","pinned_ep_history","flags_8008",
                  "flags_0800","flags_0808","flags_8888","flags_8080","flags_0080"):
        assert counts[field],field
    return rows,dict(cases=len(inputs),attempts=sum(len(r)//1024 for r in rows),
                     sha256=hashlib.sha256(raw).hexdigest(),counts=counts)


def linked(name):
    """Compare the entire two-entry kernel modulo *identified* absolute relocations."""
    elf = OUT/name/"heracles/build/cmake/Heracles.code.bin.gdb"
    info = subprocess.check_output(["readelf","-SW",elf],text=True)
    section, = [s.split(".code00002 ")[1] for s in info.splitlines() if " .code00002 " in s]
    base,offset,size = [int(s,16) for s in section.split()[1:4]]
    syms = subprocess.check_output(["nm","-Sn",elf],text=True).splitlines()
    def location(symbol):
        item, = [s for s in syms if s.endswith(" T "+symbol)]
        return [int(s,16) for s in item.split()[:2]]
    start,head = location("make_move_search")
    middle,length = location("make_move_fast")
    assert base <= start and start+head==middle and middle+length<=base+size
    off = offset+start-base
    code = bytearray(elf.read_bytes()[off:off+head+length])
    refs = []
    rel = subprocess.check_output(["readelf","-Wr",elf],text=True)
    for entry in rel.split("'.rela.code00002'")[1].split("\n\n")[0].splitlines()[2:]:
        pc,_,kind,val,symbol,sign,delta = entry.split()
        k = int(pc,16)-start
        if not 0<=k<len(code):
            continue
        assert kind=="R_68K_32" and sign=="+"
        assert int.from_bytes(code[k:k+4],"big")==int(val,16)+int(delta,16)
        code[k:k+4] = bytes(4)
        refs.append((k,symbol,delta))
    assert len(refs)>=20 and sum(s=="is_square_attacked" for _,s,_ in refs)==2
    return dict(bytes=len(code),relocs=len(refs),
                normalized=hashlib.sha256(code+repr(refs).encode()).hexdigest())


class Startup(HeraclesMacWorker):
    def _boot_and_find(self):
        r = self._cmd(f"WAIT32 {self.target+56:X} 00180000 2400").split()
        assert r[:2]==["@@","OK"] and self._peek_bytes(self.target,8)==b"HRC1MAIL"
        self.elapsed = int(r[2])


def startup(src):
    disk = str(src/"mac.dsk")
    ready = HeraclesMacWorker(disk)
    try:
        assert ready.tt_bytes==1572864
        Startup.target = ready.mb_addr
    finally:
        ready.close()
    mac = Startup(disk)
    try:
        return mac.elapsed
    finally:
        mac.close()


def diagnostic(name):
    src = OUT/name
    data = manifest(src)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tree = Path(tmp)
        for sub in ("engine","mac"):
            shutil.copytree(src/"heracles"/sub,tree/sub)
        shutil.copyfile(HERE/"transitions.h",tree/"mac/transitions.h")
        main = tree/"mac/main_mac.c"
        text = edit(main.read_text(),'#include "mailbox.h"',
                    '#include "mailbox.h"\n#include "../engine/nnue.h"\n#include "transitions.h"')
        main.write_text(between(text,"    } else if (cmd == MB_CMD_PERFT)",
                                "    } else if (cmd == MB_CMD_EVAL)", """    } else if (cmd == MB_CMD_PERFT) {
        g_mailbox.out_nodes = transitions(&g_board, (int)g_mailbox.arg_depth);
        g_mailbox.out_ticks = (uint32_t)states;
        g_mailbox.status = MB_ST_DONE;
"""))
        home = build.HOME
        build.HOME = tree
        try:
            build.build(name+"-states",data["flags"],True)
        finally:
            build.HOME = home


def compare(name,inputs,rows):
    lab = name+"-states"
    code = linked(name)
    assert code==linked(lab)
    info = identity(name)
    assert info["uci"]==identity(lab)["uci"]
    mac = HeraclesMacWorker(str(OUT/lab/"mac.dsk"),core="interp")
    try:
        assert mac.tt_bytes==1572864
        for (fen,mode),expected in zip(inputs,rows,strict=True):
            mac.set_fen(fen)
            n,p,_ = mac.perft(mode)
            assert 0<n<=128 and len(expected)==1024*n,(name,fen,mode,n)
            actual = b"".join(mac._peek_bytes(p+i,min(len(expected)-i,4096))
                              for i in range(0,len(expected),4096))
            if actual!=expected:
                i = next(i for i,(a,b) in enumerate(zip(actual,expected,strict=True)) if a!=b)
                raise ValueError((name,fen,mode,i//1024,i%1024,actual[i],expected[i]))
    finally:
        mac.close()
    print(name,"state parity",code,flush=True)
    return dict(kernel=code,application=info["application"],lab=identity(lab)["application"])


def main(names, target):
    inputs = fixtures()
    rows,stats = oracle(inputs)
    print(stats,flush=True)
    # build.HOME is process-wide. Isolate builders; comparisons only read files.
    def run(name):
        subprocess.run([sys.executable,__file__,"build",name],check=True)
        return compare(name,inputs,rows)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = dict(zip(names,pool.map(run,names),strict=True))
    for name in names:
        results[name]["ticks_to_tt"] = startup(OUT/name)
    save(target,dict(oracle=stats,files={s:digest(HERE/s) for s in ["transitions.h","transitions.py"]},
                     results=results))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    if sys.argv[1]=="build":
        diagnostic(sys.argv[2])
    else:
        main(sys.argv[2:] or ["d03-ref"]+["d10-"+s for s in SLOTS],Path(sys.argv[1]))
