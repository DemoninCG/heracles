#!/usr/bin/env python3
"""D15. Compare diagnostic and actual kernels, check both table paths."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from transitions import (HERE, OUT, PILOT, HeraclesMacWorker, between, build, digest,
                         edit, identity, load, manifest, save)


def routine(name):
    elf = OUT/name/"heracles/build/cmake/Heracles.code.bin.gdb"
    headers = subprocess.check_output(["readelf","-SW",elf],text=True).splitlines()
    seg, = [s.split(".code00002 ")[1].split() for s in headers if " .code00002 " in s]
    base,off,size = (int(x,16) for x in seg[1:4])
    syms = subprocess.check_output(["nm","-Sn",elf],text=True).splitlines()
    row, = [s for s in syms if s.endswith(" T score_quiets_part_m68k")]
    start,length = (int(x,16) for x in row.split()[:2])
    assert base<=start<start+length<=base+size
    pos = off+start-base
    body = bytearray(elf.read_bytes()[pos:pos+length])
    refs = []
    rel = subprocess.check_output(["readelf","-Wr",elf],text=True)
    for entry in rel.split("'.rela.code00002'")[1].split("\n\n")[0].splitlines()[2:]:
        pc,_,kind,val,symbol,sign,delta = entry.split()
        i = int(pc,16)-start
        if 0<=i<length:
            assert kind=="R_68K_32" and sign=="+"
            assert int.from_bytes(body[i:i+4],"big")==int(val,16)+int(delta,16)
            refs.append((i,symbol,int(delta,16)))
            body[i:i+4] = bytes(4)
    assert {s for _,s,_ in refs} in ({"SQ64_HI_OFF","SQ64_LO_OFF"},
                                     {"SQ64_HI_OFF","SQ64_LO_OFF","quiet_mid"},
                                     {"raw_from","raw_to"})
    return dict(bytes=length,refs=refs,normalized=hashlib.sha256(body+repr(refs).encode()).hexdigest())


def diagnostic(name,extended):
    src = OUT/name
    large = any(s=="quiet_mid" for _,s,_ in routine(name)["refs"])
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tree = Path(tmp)
        for sub in ("engine","mac"):
            shutil.copytree(src/"heracles"/sub,tree/sub)
        shutil.copyfile(HERE/"partition_check.h",tree/"mac/partition_check.h")
        main = tree/"mac/main_mac.c"
        define = "#define CHECK_END_RANKS\n" if extended else ""
        text = edit(main.read_text(),'#include "mailbox.h"',
                    '#include "mailbox.h"\n'+define+'#include "partition_check.h"')
        declare = """        extern uint16_t *quiet_mid;
        uint16_t *original = quiet_mid;
        if (g_mailbox.arg_depth==2) quiet_mid = NULL;
""" if large else ""
        after = """        quiet_mid = original;
        g_mailbox.out_ticks = (uint32_t)original;
""" if large else "        g_mailbox.out_ticks = 0;\n"
        main.write_text(between(text,"    } else if (cmd == MB_CMD_PERFT)",
                                "    } else if (cmd == MB_CMD_EVAL)",
                                "    } else if (cmd == MB_CMD_PERFT) {\n"+declare+
                                "        g_mailbox.out_nodes = check_partition();\n"+after+
                                "        g_mailbox.status = MB_ST_DONE;\n"))
        original = build.HOME
        build.HOME = tree
        try:
            build.build(name+("-end" if extended else "-lab"),manifest(src)["flags"],True)
        finally:
            build.HOME = original


def check(name,extended=False):
    subprocess.run([sys.executable,__file__,"build",name,str(int(extended))],check=True)
    lab = name+("-end" if extended else "-lab")
    keys = 24576 if extended else 16384
    kernel = routine(name)
    assert kernel==routine(lab)
    large = any(s=="quiet_mid" for _,s,_ in kernel["refs"])
    mac = HeraclesMacWorker(str(OUT/lab/"mac.dsk"),core="interp")
    try:
        assert mac.tt_bytes==1572864
        cases = []
        for mode in ([1,2] if large else [1]):
            n,pointer,_ = mac.perft(mode)
            assert n==keys//128+4*219 and bool(pointer)==large and not pointer&1,(name,mode,n,pointer)
            cases.append(n)
    finally:
        mac.close()
    print(name,cases,flush=True)
    return dict(application=identity(name)["application"],lab=identity(lab)["application"],
                kernel=kernel,raw_keys=keys,normal=cases[0],fallback=cases[1] if large else None)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("enable assertions")
    if sys.argv[1]=="build":
        diagnostic(sys.argv[2],bool(int(sys.argv[3])))
    else:
        extended = "--end-ranks" in sys.argv
        if extended:
            sys.argv.remove("--end-ranks")
        names = sys.argv[2:] or ["d03-ref"]+["d15-"+k for k in "WCHJ"]
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = dict(zip(names,pool.map(lambda n:check(n,extended),names),strict=True))
        save(Path(sys.argv[1]),dict(results=results,files={f:digest(HERE/f)
                                  for f in ["partition_check.h","partition_check.py"]}))
