#!/usr/bin/env python3
"""D49. Verify the production link and test an identical kernel on the interpreter."""
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time

from balance_build import (ARMS, BASE, DATA, ELF, HERE, HOME, OUT, build, checked, digest,
                           edit, load, manifest, parent, save)
from balance_cases import arithmetic, panel
from edge_check import symbols, between
from handoff import application
from parcel_check import physical
import short_roots
import spool_check as spool
import threshold_check as gateway
from owner import fixtures


def pins(arm):
    files = [Path(__file__),HERE/"balance_build.py",HERE/"balance_cases.py",
             HERE/"balance_check.h",HERE/"balance_caller.S",HERE/"threshold_check.py",
             HERE/"parcel_check.py",HERE/"spool_check.py",HERE/"short_roots.py",HERE/"owner.py",
             HERE/"synthesis.py",HERE/"edge_check.py",HOME/"match/mac_driver.py",
             parent.DATA/"G-audit.json",DATA/f"{arm}.json"]
    return {str(p.relative_to(HOME)):digest(p) for p in files}


def link(src):
    names,_ = symbols(src,"Q")
    elf = src/ELF
    rows = subprocess.check_output(["readelf","-SW",elf],text=True).splitlines()
    seg, = [r.split(".code00002 ")[1].split() for r in rows if " .code00002 " in r]
    lo,off,n = (int(x,16) for x in seg[1:4])
    data = elf.read_bytes()[off:off+n]
    reloc = subprocess.check_output(["readelf","-Wr",elf],text=True)
    calls,refs = [],[]
    for line in reloc.split("'.rela.code00002'")[1].split("\n\n")[0].splitlines()[2:]:
        pc,_,kind,val,sym,sign,add = line.split()
        pc = int(pc,16)
        j = pc-lo
        if sym in ("see_ge","find_lva"):
            assert kind=="R_68K_32" and sign=="+" and add=="0"
            assert int.from_bytes(data[j:j+4],"big")==names[sym][0]==int(val,16)
            fn, = [k for k in ("ab_entry","q_entry","see_ge","checked_exchange")
                   if k in names and names[k][0]<=pc<sum(names[k])]
            if fn in ("ab_entry","q_entry"):
                calls.append([fn,pc-names[fn][0],sym,data[j-12:j].hex(),data[j+4:j+6].hex()])
        refs.append((pc,kind,val,sym,sign,add))
    def kernel(name):
        start,size = names[name]
        assert lo<=start<start+size<=lo+n
        buf = bytearray(data[start-lo:start-lo+size])
        targets = []
        for pc,kind,val,sym,sign,add in refs:
            i = pc-start
            if 0<=i<size:
                assert kind=="R_68K_32" and sign=="+"
                assert int.from_bytes(buf[i:i+4],"big")==int(val,16)+int(add,16)
                targets.append([i,sym,int(add,16)])
                buf[i:i+4] = bytes(4)
        return dict(bytes=size,body=buf.hex(),refs=targets)
    result = dict(calls=calls,lva=kernel("find_lva"))
    if src!=BASE:
        result["see"] = kernel("see_ge")
    return result


def check_link(arm,r,g):
    assert r["calls"]==g["calls"] and r["lva"]==g["lva"] and r["lva"]["bytes"]==306
    calls = [x for x in r["calls"] if x[2]=="see_ge"]
    assert len(calls)==6 and len(r["calls"])==9
    assert sum(c[0]=="q_entry" for c in calls)==3
    assert all(x[3].endswith("4eb9") and x[4]=="508f" for x in calls)
    kernel = r["see"]
    body = bytes.fromhex(kernel["body"])
    assert len(body)==kernel["bytes"]==394+12*(arm in "XY")+12*(arm in "DY")
    assert body[:30]==bytes.fromhex("302f0008 0800000b 6704 7001 4e75 48e73f3e 284f 206f0030 41e80040 4dfa")
    assert 30+int.from_bytes(body[30:32],"big")==len(body)-32
    assert body[64:68]==bytes.fromhex("de6f0036")
    assert body[-32:]==2*struct.pack(">8H",1,101,321,331,501,951,20001,1)
    assert bytes.fromhex("3f05 1eb05000 42305000") in body
    assert bytes.fromhex("9c47 6f14 43ef0022 b3cc") in body
    assert bytes.fromhex("4cdf 7cfc 4e75") in body
    assert (bytes.fromhex("be76 1000 6c00") in body)==(arm in "XY")
    assert (bytes.fromhex("0833 0006 5000") in body)==(arm in "DY")
    assert [(name,off) for _,name,off in kernel["refs"]]==[("DELTA_ATK",128),("DELTA_STEP",128)]
    assert all(body[i:i+4]==bytes(4) for i,_,_ in kernel["refs"])


def oracle():
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        exe = Path(tmp)/"oracle"
        subprocess.run(["gcc","-std=c99","-O3","-Wall","-Wextra","-Werror",*manifest(BASE)["flags"],
                        "-I",BASE/"heracles/engine","-include","stdio.h","-include","engine_unity.c",
                        "-x","c",HERE/"balance_check.h","-o",exe],check=True)
        meta,packets = panel()
        counts = [int(subprocess.check_output([exe],input=p)) for p in packets]
        assert sum(counts)==meta["count"]
        return counts


def diagnostic(src):
    lab = OUT/(src.name+"-exchange")
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tree = Path(tmp)
        for sub in ("engine","mac"):
            shutil.copytree(src/"heracles"/sub,tree/sub)
        shutil.copyfile(HERE/"balance_check.h",tree/"mac/balance_check.h")
        path = tree/"mac/m68k_hot.S"
        path.write_text(path.read_text()+(HERE/"balance_caller.S").read_text()+"\n")
        path = tree/"mac/main_mac.c"
        text = edit(path.read_text(),'#include "mailbox.h"','#include "mailbox.h"\n#include "balance_check.h"')
        path.write_text(between(text,"    } else if (cmd == MB_CMD_PERFT)",
                                "    } else if (cmd == MB_CMD_EVAL)",f"""    }} else if (cmd == MB_CMD_PERFT) {{
        const uint8_t *stream=(const uint8_t *)(edge_bank+{spool.size()['words']});
        g_mailbox.out_nodes=check_exchange(stream,g_mailbox.arg_depth);
        g_mailbox.out_ticks=(uint32_t)stream;
        g_mailbox.status=MB_ST_DONE;
"""))
        build.HOME = tree
        try:
            build.build(lab.name,manifest(src)["flags"],True)
        finally:
            build.HOME = HOME
    return lab


def exercise(lab,counts):
    names,_ = symbols(lab,"Q")
    mac = spool.HeraclesMacWorker(str(lab/"mac.dsk"),core="interp")
    try:
        loc = mac.mb_addr-names["g_mailbox"][0]+names["edge_bank"][0]
        root = int.from_bytes(spool.read(mac,loc,4),"big")
        tail = root+4*spool.size()["words"]
        assert mac.tt_bytes==1572864 and root and spool.read(mac,tail,131072)==bytes(131072)
        results = []
        for i,(p,count) in enumerate(zip(panel()[1],counts,strict=True)):
            for j in range(0,len(p),128):
                mac._poke_bytes(tail+j,p[j:j+128])
            assert spool.read(mac,tail,len(p))==p
            n,addr,_ = mac.perft(len(p))
            assert (n,addr)==(count,tail),(i,n,count,addr,tail)
            results.append(n)
        return results
    finally:
        mac.close()


def verify(arm,r):
    rec = load(DATA/f"{arm}.json")
    assert r["inputs"]==pins(arm) and r["application"]==rec["application"]
    assert r["arithmetic"]==arithmetic() and r["panel"]==panel()[0]
    assert r["oracle"]==r["guest"] and sum(r["guest"])==r["panel"]["count"]
    check_link(arm,r["link"],r["original"])
    assert r["link"]==r["diagnostic"] and len(bytes.fromhex(r["lab"]))==32
    gateway.verify_link("G",load(parent.DATA/"G.json")["wire"],r["gateway"])
    old = load(parent.DATA/"G-audit.json")["physical"]
    a = r["physical"]
    assert dict(a["body"],pc=old["body"]["pc"])==old["body"]
    assert all(a[k]==old[k] for k in ("make","tests","partition","picker","cases"))
    assert a["raw"]["ordered_offsets"]==old["raw"]["ordered_offsets"]
    assert dict(a["boot"],bank=old["boot"]["bank"])==old["boot"]
    assert a["short"]["canary"]==old["short"]["canary"] and len(a["short"]["ticks"])==9
    assert a["short"]["tail"]-a["short"]["base"]==4*spool.size()["words"]
    assert a["ticks_to_tt"]<=2400 and rec["free"]>=4096
    return sum(a["short"]["ticks"])


def run(arm):
    t0 = time.monotonic()
    path = DATA/f"{arm}-audit.json"
    assert not path.exists() and not (DATA/"seal.json").exists()
    src,b = checked(arm)
    short_roots.check(fixtures())
    r = dict(inputs=pins(arm),application=b["application"],arithmetic=arithmetic(),
             panel=panel()[0],oracle=oracle(),link=link(src),original=link(BASE),
             gateway=gateway.inspect(src,"G",load(parent.DATA/"G.json")["wire"]))
    check_link(arm,r["link"],r["original"])
    lab = diagnostic(src)
    r.update(diagnostic=link(lab),lab=application(lab))
    assert r["link"]==r["diagnostic"] and manifest(lab)["uci"]==b["uci"]
    r["guest"] = exercise(lab,r["oracle"])
    print(arm,"passed",sum(r["guest"]),"guest exchanges",flush=True)
    r["physical"] = physical(src,b)
    short = verify(arm,r)
    assert checked(arm)[1]==b
    r["seconds"] = round(time.monotonic()-t0,3)
    save(path,r)
    print(arm,short,r["physical"]["ticks_to_tt"],r["seconds"],"s")


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.argv[1] not in ARMS:
        raise SystemExit("balance_check.py F|X|D|Y with assertions")
    run(sys.argv[1])
