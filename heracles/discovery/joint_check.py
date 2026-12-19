#!/usr/bin/env python3
"""D32. Invert the layout, inspect booted data, prove the linked pair programs."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import numpy as np

from joint_build import (ARMS, DATA, ELF, GOLDEN, HEADER, HERE, HOME, PILOT, application,
                         assignment, checked, digest, load, manifest, save)
from combined import check_offsets, linked, linked_picker, routine, startup
from edge_check import diagnostic, inspect, sizes, symbols
from field import boot_data
from integer import arrays, decode, lut
from reference import HeraclesMacWorker, guest_check, probe
from timing import linked as rotation


def files():
    paths = [Path(__file__),GOLDEN/"AD.json",HOME/"engine/nnue_data.h",HOME/"trials/integer.py",
             PILOT/"transaction-ref.json",PILOT/"edges/Q.json",PILOT/"edges/Q-audit.json"]
    paths.extend(HERE/f for f in ("joint_pair.c","edge_check.h","edge_check.py","field.py","timing.py",
                                  "transitions.py","hotpick.py","combined.py","partition_check.py"))
    return {str(p.relative_to(HOME)):digest(p) for p in paths}


def inverse(src,columns):
    a = arrays((src/HEADER).read_text())
    old = arrays((HOME/"engine/nnue_data.h").read_text())
    old.update({k:np.array(v) for k,v in load(GOLDEN/"AD.json").items()})
    rev = np.argsort(columns)
    assert sorted(columns)==list(range(48)) and a.keys()==old.keys()
    for k in a:
        if k=="NNUE_L0_COMP":
            assert len(a[k])==len(old[k])==29851
        elif k in ("NNUE_BENDS","NNUE_W1"):
            np.testing.assert_array_equal(a[k].reshape(16,48,-1)[:,rev].ravel(),old[k])
        elif k=="NNUE_B0":
            np.testing.assert_array_equal(a[k][rev],old[k])
        else:
            np.testing.assert_array_equal(a[k],old[k])
    w = decode(a)
    np.testing.assert_array_equal(w[:,rev],decode(old))
    bound = int((abs(a["NNUE_B0"])+np.sort(abs(w),axis=0)[-33:].sum(0)).max())
    assert bound<=8191
    table = lut(a)
    np.testing.assert_array_equal(table.reshape(16,48,128)[:,rev],lut(old).reshape(16,48,128))
    assert not table[:,:,0].any()
    return a,table,bound


def live(mac,src,columns):
    a,table,bound = inverse(src,columns)
    loc,edge = inspect(mac,src,"Q")
    old = load(PILOT/"edges/Q-audit.json")["boot"]
    assert all(edge[k]==old[k] for k in ("kernel","vectors","uses"))
    names,_ = symbols(src,"Q")
    delta = mac.mb_addr-names["g_mailbox"][0]
    def read(name):
        addr,n = names[name]
        return b"".join(mac._peek_bytes(delta+addr+i,min(4096,n-i)) for i in range(0,n,4096))
    bias = a["NNUE_B0"]
    assert read("g_nnue_b0")==(4*(bias[::2]+65536*bias[1::2])).astype(">u4").tobytes()
    assert read("g_nnue_b1")==a["NNUE_B1"].astype(">i2").tobytes()
    raw = read("g_nnue_lut")
    assert raw==table.reshape(8,48,2,128).swapaxes(2,3).astype(">i2").tobytes()
    starts = delta+names["g_nnue_lut"][0]+np.arange(8)*24576
    assert read("g_nnue_lut_bkt")==starts.astype(">u4").tobytes()
    return loc,dict(edge=edge,bound=bound,cells=table.size,lut=hashlib.sha256(raw).hexdigest(),
                    bank=loc-mac.mb_addr,tables=boot_data(mac,src/ELF,"G3"))


def readout(src,slot):
    elf = src/ELF
    names,_ = symbols(src,"Q")
    pc,n = names["nnue_eval_m68k"]
    rows = subprocess.check_output(["readelf","-SW",elf],text=True).splitlines()
    seg, = [r.split(".code00002 ")[1].split() for r in rows if " .code00002 " in r]
    base,off,size = (int(w,16) for w in seg[1:4])
    assert base<=pc<pc+n<=base+size
    raw = elf.read_bytes()[off+pc-base:off+pc-base+n]
    rel = subprocess.check_output(["readelf","-Wr",elf],text=True)
    for row in rel.split("'.rela.code00002'")[1].split("\n\n")[0].splitlines()[2:]:
        assert not pc<=int(row.split()[0],16)<pc+n
    _,keys,book = assignment(slot)
    programs = {}
    if slot=="P":
        addr,_,macro = rotation(src)
        assert pc==addr and macro.hex()==load(PILOT/"edges/Q.json")["macro"]
        programs["Q"] = macro.hex()
    else:
        # Save five registers; A0/A2 the two accumulator pointers, A1
        # the advancing table, A3 bias; D3.W=508, D4.W=512, D2=1.
        assert raw[:30]==bytes.fromhex("48e7 3830 206f 0018 246f 001c 226f 0020 266f 0024 363c 01fc 383c 0200 7401")
        pos = 30
        for k in keys:
            width = book[k]["bytes"]
            assert 0<width<=120 and width%2==0
            macro = raw[pos:pos+width].hex()
            assert programs.setdefault(k,macro)==macro
            pos += width
        # EXG A0,A2 then DBRA D2 back to byte 30. The second EXG is
        # harmless; return A3 in D0 and restore the entire saved set.
        assert raw[pos:pos+4]==bytes.fromhex("c14a 51ca")
        assert int.from_bytes(raw[pos+4:pos+6],"big",signed=True)+pos+4==30
        assert raw[pos+6:]==bytes.fromhex("200b 4cdf 0c1c 4e75")
    return dict(pc=pc,bytes=n,sha=hashlib.sha256(raw).hexdigest(),programs=programs)


def prove(programs,book):
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        exe = Path(tmp)/"pair"
        subprocess.run(["gcc","-std=c99","-O3","-Wall","-Wextra",HERE/"joint_pair.c","-o",exe],
                       check=True)
        def one(k):
            assert len(programs[k])==book[k]["bytes"]*2
            cmd = [exe,programs[k],*map(str,book[k]["cost"])]
            count = int(subprocess.check_output(cmd))
            assert count==16383**2
            return count
        with ThreadPoolExecutor(5) as pool:
            return dict(zip(programs,pool.map(one,programs),strict=True))


def update(src,rec,boot,body):
    lab = diagnostic(src)
    assert manifest(lab)["uci"]==rec["uci"] and readout(lab,"J")["sha"]==body["sha"]
    mac = HeraclesMacWorker(str(lab/"mac.dsk"),core="interp")
    try:
        loc,second = live(mac,lab,rec["columns"])
        # Only the symbol slide of bank relative to mailbox may change.
        assert {**second,"bank":boot["bank"]}==boot
        tests = {}
        for mode in ("normal","fallback"):
            if mode=="fallback":
                mac._poke_bytes(loc,bytes(4))
                assert mac._peek_bytes(loc,4)==bytes(4)
            tests[mode] = [mac.perft(i)[0] for i in range(4)]
            assert tests[mode]==[sizes()]*4
    finally:
        mac.close()
    return dict(lab=application(lab),tests=tests)


def audit(slot):
    t0 = time.monotonic()
    src,rec = checked(slot)
    columns,keys,book = assignment(slot)
    assert rec["columns"]==columns and rec["keys"]==keys
    parent = load(PILOT/"edges/Q.json")
    name = src.name
    body = readout(src,slot)
    r = dict(build=digest(DATA/f"{slot}.json"),files=files(),body=body,
             board=digest(src/"heracles/engine/board.c"),make=linked(name),
             partition=routine(name),raw=check_offsets(name),ticks_to_tt=startup(src))
    r.update(linked_picker(src/ELF))
    assert all(r[k]==parent[k] for k in ("board","make","picker","cases"))
    assert r["partition"]["normalized"]==parent["partition"]["normalized"]
    assert r["raw"]["ordered_offsets"]==parent["raw"]["ordered_offsets"] and r["ticks_to_tt"]<=2400
    mac = HeraclesMacWorker(str(src/"mac.dsk"),core="interp")
    try:
        _,boot = live(mac,src,columns)
        assert boot["tables"]==parent["tables"]
        r.update(boot=boot)
    finally:
        mac.close()
    if slot=="J":
        r.update(update(src,rec,boot,body))
    if slot in ("G","J"):
        r["proof"] = prove(body["programs"],book)
    elif slot=="B":
        assert body==readout(checked("J")[0],"J")
    ref = load(PILOT/"transaction-ref.json")
    assert probe(name,ref["lines"],ref["nodes"])==ref["host"]
    mac = HeraclesMacWorker(str(src/"mac.dsk"))
    r["ticks"] = guest_check(name,ref["lines"],ref["nodes"],ref["host"],mac)["ticks"]
    assert checked(slot)[1]==rec and len(r["ticks"])==9
    r["seconds"] = round(time.monotonic()-t0,3)
    save(DATA/f"{slot}-audit.json",r)
    print(slot,body["bytes"],"bytes",r.get("proof"),"boot",r["ticks_to_tt"],sum(r["ticks"]),r["seconds"],"s")


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.argv[1] not in ARMS:
        raise SystemExit("joint_check.py {P|B|J|G} with assertions")
    audit(sys.argv[1])
