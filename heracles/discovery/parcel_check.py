#!/usr/bin/env python3
"""D39. Verify the linked word interface and run the D37 physical checks."""
from pathlib import Path
import struct
import subprocess
import sys
import time
from unittest.mock import patch

from parcel_build import (ARMS, DATA, ELF, HERE, HOME, PARENT, PILOT, checked,
                          digest, load, save)
from parcel_trace import pins as trace_pins
from edge_check import symbols
import joint_check
import spool_check as spool


def pins(arm):
    files = [Path(__file__),HERE/"spool_check.py",PARENT/"audit.json",
             DATA/f"{arm}.json",DATA/f"{arm}-trace.json",DATA/"B-trace.json"]
    return {str(f.relative_to(HOME)):digest(f) for f in files}


def linked(src,base):
    names,_ = symbols(src,"Q")
    elf = src/ELF
    q,edge = ("qsearch","tt_proof_edge") if base else ("parcel_q","parcel_join")
    lengths = dict(ab=names["alphabeta"][1],q=names[q][1],join=names[edge][1])
    rows = subprocess.check_output(["readelf","-SW",elf],text=True).splitlines()
    seg, = [s.split(".code00002 ")[1].split() for s in rows if " .code00002 " in s]
    lo,off,size = (int(x,16) for x in seg[1:4])
    code = elf.read_bytes()[off:off+size]
    start,n = names[edge]
    assert lo<=start-32<start+n<=lo+size
    table = code[start-lo-32:start-lo]
    assert struct.unpack(">16H",table)==tuple(1<<(i%12) for i in range(16))
    body = code[start-lo:start-lo+n]
    rel = subprocess.check_output(["readelf","-Wr",elf],text=True)
    refs,calls = [],[]
    for row in rel.split("'.rela.code00002'")[1].split("\n\n")[0].splitlines()[2:]:
        addr,_,kind,val,symbol,sign,delta = row.split()
        pc = int(addr,16)
        if start-32<=pc<start+n:
            refs.append([pc-start,symbol,kind,sign,delta])
        if symbol!=edge:
            continue
        assert kind=="R_68K_32" and delta=="0" and int(val,16)==start
        i = pc-lo
        assert code[i-2:i+4]==bytes.fromhex("4eb9")+start.to_bytes(4,"big")
        caller, = [f for f in (q,"alphabeta") if names[f][0]<=pc<sum(names[f])]
        # All readers take D0.W directly. D0's upper half is unspecified.
        after = code[i+4:i+6].hex()
        if not base:
            assert after in ("3d40","3a00","3c00")
        calls.append([caller,pc,after])
    assert [c[0] for c in calls]==[q,q,"alphabeta"]
    assert refs==([[12,"tt_proof","R_68K_32","+","0"]] if base else [])
    return dict(lengths=lengths,total=sum(lengths.values()),calls=calls,refs=refs,
                pc=start,body=body.hex(),table=table.hex(),stack=names["tt_proof"][0])


def verify_join(ref,record):
    # Replace only the argument fetch and three word destinations in
    # Scope. Relocate PC-relative references to the table and exits.
    old = bytes.fromhex(ref["body"])
    assert len(old)==258
    assert old[:64]==(bytes.fromhex("226f 0004 302f 000a d040 41f9")+
                      ref["stack"].to_bytes(4,"big")+bytes.fromhex("""
        d0c0 7000 4a6f 000e 6602 3010 4a29 01b7 671a 3228 0002 3429 01ba
        4a40 6612 4a41 660e 3002 0240 0fff 0040 1000 3080 4e75"""))
    # 4(sp) is the board; low words of the two unsigned longs at
    # 10(sp),14(sp). Reset returns prior; the caller supplies 0 on cut.
    intro = bytes.fromhex("""
        226f 0004 302f 000a 4a29 01b7 671a 322f 000e 3429 01ba 4a40 6610
        4a41 660c 3002 0240 0fff 0040 1000 4e75""")
    merge = old[64:].hex()
    for before,after in (("43faff82","43faff98"),("6400ff80","6400ff82"),
                         ("6000ff78","6000ff7a"),("6000ff42","6000ff44"),
                         ("30bcf0004e75","303cf0004e75"),("30bcffff4e75","303cffff4e75")):
        assert merge.count(before)==1 and merge.index(before)%4==0
        merge = merge.replace(before,after)
    assert record["body"]==(intro+bytes.fromhex(merge)).hex()
    assert record["table"]==ref["table"] and not record["refs"]


def verify(arm,record):
    ref = load(PARENT/"audit.json")
    assert ref["inputs"]==spool.pins()
    assert record["inputs"]==pins(arm)
    assert record["application"]==load(DATA/f"{arm}.json")["application"]
    trace = load(DATA/f"{arm}-trace.json")
    assert trace["inputs"]==trace_pins(arm)
    assert trace["suites"]==load(DATA/"B-trace.json")["suites"]
    r = record["link"]
    assert r["total"]==sum(r["lengths"].values())
    assert len(bytes.fromhex(r["body"]))==r["lengths"]["join"]
    if arm!="B":
        verify_join(load(DATA/"B-audit.json")["link"],r)
    a = record["physical"]
    assert dict(a["body"],pc=ref["body"]["pc"])==ref["body"]
    assert all(a[k]==ref[k] for k in ("tests","partition","make","picker","cases"))
    assert a["raw"]["ordered_offsets"]==ref["raw"]["ordered_offsets"]
    assert dict(a["boot"],bank=ref["boot"]["bank"])==ref["boot"]
    assert a["ticks_to_tt"]<=2400
    assert a["short"]["canary"]==ref["short"]["canary"] and len(a["short"]["ticks"])==9
    assert a["short"]["tail"]-a["short"]["base"]==4*spool.size()["words"]
    return dict(linked=r["total"],components=r["lengths"],short=sum(a["short"]["ticks"]))


def physical(src,rec):
    # As in D37: production disk for boot and the nine searches,
    # separate test driver for both sets of 60,448 updates.
    name = src.name
    columns = load(PILOT/"joint/J.json")["columns"]
    a = dict(body=joint_check.readout(src,"J"),raw=spool.check_offsets(name),
             make=spool.linked(name),partition=spool.routine(name),ticks_to_tt=spool.startup(src))
    a["partition"]["refs"] = list(map(list,a["partition"]["refs"]))
    a.update(spool.linked_picker(src/ELF))
    mac = spool.HeraclesMacWorker(str(src/"mac.dsk"),core="interp")
    try:
        _,boot = spool.live(mac,src,columns)
    finally:
        mac.close()
    with patch.object(spool,"NAME",name),patch.object(joint_check,"live",spool.live):
        a.update(boot=boot,short=spool.short(src,boot["bank"]))
        a.update(joint_check.update(src,dict(rec,columns=columns),boot,a["body"]))
    return a


def run(arm):
    start = time.monotonic()
    dst = DATA/f"{arm}-audit.json"
    assert not dst.exists()
    src,rec = checked(arm)
    assert rec["free"]>=4096
    a = dict(inputs=pins(arm),application=rec["application"],link=linked(src,arm=="B"))
    if arm=="B":
        assert rec["application"]==load(PARENT/"build.json")["application"]
        a["physical"] = load(PARENT/"audit.json")
    else:
        verify_join(load(DATA/"B-audit.json")["link"],a["link"])
        a["physical"] = physical(src,rec)
    summary = verify(arm,a)
    assert checked(arm)[1]==rec
    a["seconds"] = round(time.monotonic()-start,3)
    save(dst,a)
    print(arm,summary,a["seconds"],"s",flush=True)


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([a] for a in ARMS):
        raise SystemExit("use parcel_check.py B|M|L|P|H with assertions")
    run(sys.argv[1])
