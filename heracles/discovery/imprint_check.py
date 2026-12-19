#!/usr/bin/env python3
"""D56. Link, independent writer lab, then byte-for-byte live table comparisons."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

import numpy as np

import balance_check as balance
from edge_check import between, symbols
from handoff import application
from imprint_build import (ARMS, BASE, DATA, ELF, HERE, HOME, OUT, PILOT, build, checked,
                           digest, edit, load, manifest, parent, save)
from imprint_cases import BATCH, COUNT, packed, panel
from parcel_check import physical
import spool_check as spool
import threshold_check as gateway

SIZE = 1572864
WIRE = PILOT/"threshold/G.json"
REF = PILOT/"transaction-ref.json"
Y = parent.DATA/"Y-audit.json"


def pins(arm):
    paths = [Path(__file__),PILOT/"imprint-reader.md",PILOT/"pre-imprint-reader.diff",
             REF,WIRE,Y,DATA/f"{arm}.json",HOME/"trials/probe.c",
             HOME/"match/mac_driver.py"]
    paths += [HERE/f for f in ("imprint_build.py","imprint_cases.py","imprint_lab.h",
              "imprint_caller.S","balance_check.py","threshold_check.py","parcel_check.py",
              "joint_check.py","edge_check.py","edge_check.h","spool_check.py","synthesis.py")]
    return {str(p.relative_to(HOME)):digest(p) for p in paths}


def writer(src):
    names,_ = symbols(src,"Q")
    elf = src/ELF
    rows = subprocess.check_output(["readelf","-SW",elf],text=True).splitlines()
    seg, = [r.split(".code00002 ")[1].split() for r in rows if " .code00002 " in r]
    lo,off,n = (int(x,16) for x in seg[1:4])
    data = elf.read_bytes()[off:off+n]
    pc,size = names["imprint"]
    assert lo<=pc<pc+size<=lo+n and "tt_store" not in names
    buf = bytearray(data[pc-lo:pc-lo+size])
    calls,refs,ages,wrapper = [],[],[],[]
    rel = subprocess.check_output(["readelf","-Wr",elf],text=True)
    for row in rel.split("'.rela.code00002'")[1].split("\n\n")[0].splitlines()[2:]:
        addr,_,kind,val,sym,sign,delta = row.split()
        at = int(addr,16)
        j = at-lo
        if sym not in ("imprint","g_age") and not pc<=at<pc+size:
            continue
        assert kind=="R_68K_32" and sign=="+" and int(val,16)==names[sym][0]
        d = int(delta,16)
        assert int.from_bytes(data[j:j+4],"big")==int(val,16)+d
        if pc<=at<pc+size:
            refs.append([at-pc,sym,d])
            buf[at-pc:at-pc+4] = bytes(4)
        if sym=="g_age":
            assert not d
            ages.append(data[j-2:j].hex())
        if sym=="imprint":
            assert not d and data[j-2:j].hex()=="4eb9"
            fn, = [k for k in ("imprint_checked","ab_entry","q_entry")
                   if k in names and names[k][0]<=at<sum(names[k])]
            if fn=="imprint_checked":
                wrapper.append((data[j-22:j]+data[j+4:j+8]).hex())
            else:
                tail = data[j+4:j+30]
                if not calls:
                    assert fn=="q_entry" and tail[-8:-4].hex()=="4e752039"
                    assert int.from_bytes(tail[-4:],"big")==names["g_ctx"][0]+36
                    tail = tail[:-4]+bytes(4)
                calls.append([fn,at-names[fn][0],data[j-42:j].hex(),tail.hex()])
    assert [names[k][1] for k in ("g_tt","g_mask","g_age","tt_proof")]==[4,4,1,128]
    return dict(kernel=dict(bytes=size,body=buf.hex(),refs=refs),calls=calls,ages=ages,wrapper=wrapper)


def check_writer(a,r,lab):
    # LINK-relative loads and right-to-left pushes from this specific compiler.
    carry = a=="A"
    k = r["kernel"]
    raw = bytes.fromhex(k["body"])
    assert len(raw)==k["bytes"]==dict(C=328,V=300,P=298,A=274)[a]
    prefix = [] if carry else [["g_tt",0],["g_mask",0]]
    assert [v[1:] for v in k["refs"]]==prefix+[["g_age",0],["g_mask",2],["tt_proof",0]]
    assert all(raw[j:j+4]==bytes(4) for j,_,_ in k["refs"])
    assert raw[:4].hex()==("202f0010" if carry else "22390000")
    assert raw[10:14].hex()=="226f0004"
    if carry:
        assert raw[8:10].hex()=="2040" and raw[14:18].hex()=="202f0014"
    else:
        assert raw[14:24].hex()=="202901b82400302901bc"
    assert all(bytes.fromhex(op) in raw for op in ("322f000c","202f0008","342f000e","20c0 30c1"))
    assert r["ages"]==["4239"]*3+["5839"]*2+["8239"] and not r["wrapper"]
    assert lab["kernel"]==k and lab["calls"]==r["calls"]
    assert lab["wrapper"]==["2f2f003c"*5+"4eb94fef0014"]
    calls = r["calls"]
    assert [v[0] for v in calls]==["q_entry"]*4+["ab_entry"]*3
    clean = "4fef0014" if carry else "4fef000c"
    first = "2f2effc42f0b" if carry else ""
    board = "2f2effa2" if carry else "2f2effae"
    pair = (["3f2effbc3f2effc0","3f023f05","3f023f05","3f053f2effb2"] if carry else
            ["3f2effc83f2effcc","3f023f06","3f023f06","3f063f2effbc"])
    for i,(_,_,pre,post) in enumerate(calls[:4]):
        spill = ("2d42ffa6" if carry else "2d42ffb2") if i in (1,2) else ""
        assert pre.endswith(first+"3f033f3c000"+("1" if not i else "2")+pair[i]+board+spill+"4eb9")
        assert post.startswith(clean)
    # AB delays the cleanup across a PV move copy. Three distinct flag constants.
    args = ("2f2efe9e2f2efe923f2efe28322efe50e14982403f013f2efe603f2efe8e2f2efe42" if carry else
            "3f2efe30322efe58e14982403f013f2efe683f2efe962f2efe4a")
    for f,(_,_,pre,post) in zip("231",calls[4:],strict=True):
        assert pre.endswith("700"+f+args+"4eb9") and post.endswith(clean)


def host(tmp,source,name):
    exe = tmp/name
    subprocess.run(["gcc","-std=c99","-O3","-Wall","-Wextra","-Werror",*manifest(BASE)["flags"],
                    "-I",BASE/"heracles/engine","-x","c",source,"-o",exe],check=True)
    return exe


def oracle():
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        tmp = Path(tmp)
        c = tmp/"oracle.c"
        c.write_text('#include <stdio.h>\n#include "engine_unity.c"\n'+(HERE/"imprint_lab.h").read_text())
        exe = host(tmp,c,"oracle")
        counts = [int(subprocess.check_output([exe],input=p)) for p in panel()[1]]
        assert counts==[BATCH]*(COUNT//BATCH)
        return counts


def dense():
    ref = load(REF)
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        tmp = Path(tmp)
        c = tmp/"probe.c"
        end = "        move_to_str(res.best_move, move);"
        c.write_text(edit((HOME/"trials/probe.c").read_text(),end,
                          "        if (fwrite(g_tt,24,65536,stderr)!=65536) return 7;\n"+end))
        exe = host(tmp,c,"probe")
        p = subprocess.run([exe,str(ref["nodes"])],check=True,capture_output=True,
                           input=("\n".join(ref["lines"])+"\n").encode())
    assert p.stdout.decode().splitlines()==ref["host"] and len(p.stderr)==9*SIZE
    # Endian conversion is fieldwise: swapping whole words would reverse depth and flags.
    dt = np.dtype("u4,u2,i2,i1,u1,u2")
    assert dt.itemsize==12
    cells = np.frombuffer(p.stderr,dt).reshape(9,-1)
    return [v.tobytes() for v in cells.astype(dt.newbyteorder(">"))]


def diagnostic(src):
    lab = OUT/(src.name+"-writer")
    if lab.exists():
        assert src.name=="d56-C"
        assert digest(lab/"manifest.json")=="967a6750150d1d4db234682bfeff4b1ca4d6eb6223f6069ff414044e9b056941"
        assert digest(lab/"mac.dsk")==manifest(lab)["disk"]
        assert application(lab)=="05001bfc8ad475733fa3d45da0125ea79099c6082b21e7d1c913cd82d79d41da"
        return lab
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tree = Path(tmp)
        for sub in ("engine","mac"):
            shutil.copytree(src/"heracles"/sub,tree/sub)
        shutil.copyfile(HERE/"imprint_lab.h",tree/"mac/imprint_lab.h")
        path = tree/"mac/m68k_hot.S"
        path.write_text(path.read_text()+(HERE/"imprint_caller.S").read_text()+"\n")
        path = tree/"mac/main_mac.c"
        text = edit(path.read_text(),'#include "mailbox.h"','#include "mailbox.h"\n#include "imprint_lab.h"')
        path.write_text(between(text,"    } else if (cmd == MB_CMD_PERFT)",
                                "    } else if (cmd == MB_CMD_EVAL)",f"""    }} else if (cmd == MB_CMD_PERFT) {{
        const uint8_t *stream=(const uint8_t *)(edge_bank+{spool.size()['words']});
        g_mailbox.out_nodes=check_imprint(stream,g_mailbox.arg_depth/74u);
        g_mailbox.out_ticks=(uint32_t)stream;
        g_mailbox.status=MB_ST_DONE;
"""))
        build.HOME = tree
        try:
            build.build(lab.name,manifest(src)["flags"],True)
        finally:
            build.HOME = HOME
    return lab


def production(src,b):
    names,_ = symbols(src,"Q")
    snapshots = dense()
    checks = []
    normal = spool.short
    class Observer(spool.HeraclesMacWorker):
        def search(self,*args,**kwargs):
            result = super().search(*args,**kwargs)
            slide = self.mb_addr-names["g_mailbox"][0]
            def value(sym):
                addr,n = names[sym]
                return int.from_bytes(spool.read(self,slide+addr,n),"big")
            base = value("g_tt")
            i = len(checks)
            assert self.tt_bytes==SIZE and value("g_mask")==65535 and value("g_age")==4*(i+1)
            actual = spool.read(self,base,SIZE)
            want = snapshots[i]
            if actual!=want:
                j = next(x for x in range(0,SIZE,24) if actual[x:x+24]!=want[x:x+24])
                raise AssertionError((i,j//24,want[j:j+24].hex(),actual[j:j+24].hex()))
            checks.append(hashlib.sha256(actual).hexdigest())
            return result
    def short(*args):
        with patch.object(spool,"HeraclesMacWorker",Observer):
            return normal(*args)
    with patch.object(spool,"short",short):
        r = physical(src,b)
    assert len(checks)==9
    return dict(r,tables=checks)


def verify(a,r):
    b = load(DATA/f"{a}.json")
    assert r["inputs"]==pins(a) and r["application"]==b["application"]
    assert r["packed"]==packed() and r["panel"]==panel()[0]
    assert r["oracle"]==r["guest"]==[BATCH]*(COUNT//BATCH)
    check_writer(a,r["link"],r["diagnostic"])
    assert len(bytes.fromhex(r["lab"]))==32
    gateway.verify_link("G",load(WIRE)["wire"],r["gateway"])
    y = load(Y)
    link = r["exchange"]
    assert all(link[k]==y["link"][k] for k in ("see","lva"))
    assert [c[0::2] for c in link["calls"]]==[c[0::2] for c in y["link"]["calls"]]
    assert all(c[3].endswith("4eb9") for c in link["calls"])
    v,old = r["physical"],y["physical"]
    assert dict(v["body"],pc=old["body"]["pc"])==old["body"]
    assert all(v[k]==old[k] for k in ("make","tests","partition","picker","cases"))
    assert v["raw"]["ordered_offsets"]==old["raw"]["ordered_offsets"]
    assert dict(v["boot"],bank=old["boot"]["bank"])==old["boot"]
    assert v["short"]["canary"]==old["short"]["canary"] and len(v["short"]["ticks"])==9
    assert v["short"]["tail"]-v["short"]["base"]==4*spool.size()["words"]
    assert len(set(v["tables"]))==9 and all(len(bytes.fromhex(t))==32 for t in v["tables"])
    assert v["ticks_to_tt"]<=2400 and b["free"]>=4096
    return sum(v["short"]["ticks"])


def run(a):
    start = time.monotonic()
    path = DATA/f"{a}-audit.json"
    assert not path.exists() and not (DATA/"seal.json").exists()
    src,b = checked(a)
    r = dict(inputs=pins(a),application=b["application"],packed=packed(),panel=panel()[0],
             oracle=oracle(),exchange=balance.link(src),link=writer(src),
             gateway=gateway.inspect(src,"G",load(WIRE)["wire"]))
    lab = diagnostic(src)
    assert manifest(lab)["uci"]==b["uci"]
    r.update(diagnostic=writer(lab),lab=application(lab))
    check_writer(a,r["link"],r["diagnostic"])
    with patch.object(balance,"panel",panel):
        r["guest"] = balance.exercise(lab,r["oracle"])
    print(a,"passed",sum(r["guest"]),"guest writes",flush=True)
    r["physical"] = production(src,b)
    ticks = verify(a,r)
    assert checked(a)[1]==b
    r["seconds"] = round(time.monotonic()-start,3)
    save(path,r)
    print(a,ticks,r["physical"]["ticks_to_tt"],r["seconds"],"s")


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.argv[1] not in tuple(ARMS):
        raise SystemExit("imprint_check.py C|V|P|A with assertions")
    run(sys.argv[1])
