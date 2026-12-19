#!/usr/bin/env python3
"""D28. Reconstruct every live address and exercise the linked transaction."""
from collections import Counter
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time

import numpy as np

from edge_build import (DATA, HERE, HOME, OUT, HeraclesMacWorker, between, build, digest, edit,
                        identity, inputs, layout, load, manifest, save)
from edge_data import domain
from handoff import application
from integer import arrays, decode


def symbols(path,slot):
    elf = path/"heracles/build/cmake/Heracles.code.bin.gdb"
    syms = subprocess.check_output(["nm","-Sn",elf],text=True).splitlines()
    names = {s[3]:(int(s[0],16),int(s[1],16)) for line in syms if len(s:=line.split())==4}
    sections = subprocess.check_output(["readelf","-SW",elf],text=True).splitlines()
    seg, = [s.split(".code00002 ")[1].split() for s in sections if " .code00002 " in s]
    base,off,size = (int(x,16) for x in seg[1:4])
    pc,n = names["nnue_apply_both_m68k"]
    assert base<=pc<pc+n<=base+size
    body = bytearray(elf.read_bytes()[off+pc-base:off+pc-base+n])
    rel = subprocess.check_output(["readelf","-Wr",elf],text=True)
    refs = {}
    for line in rel.split("'.rela.code00002'")[1].split("\n\n")[0].splitlines()[2:]:
        addr,_,kind,val,sym,sign,delta = line.split()
        i = int(addr,16)-pc
        if 0<=i<n:
            assert kind=="R_68K_32" and sign=="+" and delta=="0" and sym not in refs
            assert int.from_bytes(body[i:i+4],"big")==names[sym][0]==int(val,16)
            refs[sym] = i
            body[i:i+4] = bytes(4)
    assert set(refs)==({"edge_direct"} if slot=="P" else {"edge_direct","edge_bank"})
    return names,dict(bytes=n,refs=refs,sha=hashlib.sha256(body).hexdigest())


def packed(path):
    w = decode(arrays((path/"heracles/engine/nnue_data.h").read_text()))
    # Addition, not concatenation: a negative low half borrows.
    return (4*(w[:,::2]+65536*w[:,1::2])).astype(">u4")


def inspect(mac,path,slot):
    assert mac.tt_bytes==1572864
    names,kernel = symbols(path,slot)
    slide = mac.mb_addr-names["g_mailbox"][0]
    def peek(addr,n):
        assert not addr%2 and 0<addr<=addr+n<=4*1024*1024
        return b"".join(mac._peek_bytes(addr+j,min(4096,n-j)) for j in range(0,n,4096))
    def data(name):
        addr,n = names[name]
        return peek(addr+slide,n)
    w = packed(path)
    weights = data("g_nnue_w0")
    assert weights==w.tobytes()
    direct = struct.unpack(">4096I",data("edge_direct"))
    rows = struct.unpack(">16I",data("g_nnue_wrow"))
    actual = names["g_nnue_w0"][0]+slide
    mask,words,directory = layout(slot)
    loc = 0
    if mask:
        loc = names["edge_bank"][0]+slide
        root, = struct.unpack(">I",data("edge_bank"))
        assert root and root%2==0
        bank = peek(root,words*4)
    ok = domain()
    physical,places = set(),set()
    usage = Counter()
    h = hashlib.sha256()
    for i in range(768):
        code = 1+i//64%6+8*(i//384)
        f = i%8+16*(i%64//8)
        idx = 256*code+f
        assert direct[idx]==actual+96*i==rows[code]+96*(i%64)
        usage["direct"] += 1
        if not mask:
            continue
        start = struct.unpack_from(">I",bank,4*idx)[0]-root
        enabled = mask>>(code%8-1)&1
        for t in range(64):
            to = t%8+16*(t//8)
            cell = start+4*to
            assert not cell%4
            if enabled:
                assert 16896<=cell<directory*4 and cell not in places
                places.add(cell)
            else:
                assert start==16384
            ptr, = struct.unpack_from(">i",bank,cell)
            if not enabled or not ok[code,f,to]:
                assert ptr==0
                usage["miss"] += 1
                continue
            assert ptr!=0
            reverse = slot=="Q" and code%8!=1 and f>to
            assert (ptr<0)==reverse
            p = abs(ptr)-root
            assert directory*4<=p<=words*4-96 and not (p-directory*4)%96
            physical.add(p)
            a,b = i,i//64*64+t
            if reverse:
                a,b = b,a
            expected = (w[b]-w[a]).astype(">u4").tobytes()
            assert bank[p:p+96]==expected
            h.update(bytes([code,f,to,reverse])+expected)
            usage["minus" if reverse else "plus"] += 1
    if mask:
        assert len(places)==directory-4224
        assert len(physical)*24==words-directory
        assert usage["miss"]+usage["plus"]+usage["minus"]==12*4096
    return loc,dict(kernel=kernel,weights=hashlib.sha256(weights).hexdigest(),
                    edges=h.hexdigest(),vectors=len(physical),uses=usage)


def diagnostic(src):
    lab = OUT/(src.name+"-audit")
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tree = Path(tmp)
        for sub in ("engine","mac"):
            shutil.copytree(src/"heracles"/sub,tree/sub)
        shutil.copyfile(HERE/"edge_check.h",tree/"mac/edge_check.h")
        main = tree/"mac/main_mac.c"
        text = edit(main.read_text(),'#include "mailbox.h"',
                    '#include "mailbox.h"\n#include "edge_check.h"')
        main.write_text(between(text,"    } else if (cmd == MB_CMD_PERFT)",
                                "    } else if (cmd == MB_CMD_EVAL)", """    } else if (cmd == MB_CMD_PERFT) {
        g_mailbox.out_nodes = check_edges(g_mailbox.arg_depth);
        g_mailbox.status = MB_ST_DONE;
"""))
        build.HOME = tree
        try:
            build.build(lab.name,manifest(src)["flags"],True)
        finally:
            build.HOME = HOME
    return lab


def sizes():
    # Nonpawns: both quiet and captures. Pawn geometry already specifies
    # whether the move captures. Add 22 promotion targets/color x 4 and
    # 14 EP geometries/color. Cross with both independent mirror bits.
    ok = domain()
    pawns = int(ok[[1,9]].sum())
    return 2*(int(ok.sum())-pawns)+pawns+2*22*4+2*14


def run(slot):
    t0 = time.monotonic()
    rec = load(DATA/f"{slot}.json")
    assert rec["inputs"]==inputs()
    name = rec["name"]
    assert all(rec[k]==v for k,v in identity(name).items())
    src = OUT/name
    mac = HeraclesMacWorker(str(src/"mac.dsk"),core="interp")
    try:
        _,boot = inspect(mac,src,slot)
    finally:
        mac.close()
    lab = diagnostic(src)
    assert identity(lab.name)["uci"]==rec["uci"]
    mac = HeraclesMacWorker(str(lab/"mac.dsk"),core="interp")
    try:
        loc,second = inspect(mac,lab,slot)
        assert second==boot
        n = sizes()
        test = {}
        for mode in (["normal","fallback"] if loc else ["normal"]):
            if mode=="fallback":
                mac._poke_bytes(loc,bytes(4))
                assert mac._peek_bytes(loc,4)==bytes(4)
            test[mode] = [mac.perft(i)[0] for i in range(4)]
            assert test[mode]==[n]*4,(slot,mode,test[mode],n)
    finally:
        mac.close()
    result = dict(application=rec["application"],lab=application(lab),boot=boot,tests=test,
                  files={f:digest(HERE/f) for f in ("edge_check.h","edge_check.py")},
                  seconds=round(time.monotonic()-t0,3))
    save(DATA/f"{slot}-audit.json",result)
    print(slot,result)


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.argv[1] not in ("P","G","Q"):
        raise SystemExit("edge_check.py {P|G|Q} with assertions")
    run(sys.argv[1])
