#!/usr/bin/env python3
"""D40. Decode the actual stack loads, jumps and call sites; exercise the disk."""
from pathlib import Path
import struct
import subprocess
import sys
import time

from edge_check import symbols
from parcel_check import physical
import spool_check
from threshold_build import ARM, DATA, ELF, HERE, HOME, PARENT, checked, digest, load, save
import threshold_trace
from threshold_wire import TYPES


def pins(arm):
    paths = [Path(__file__),HERE/"parcel_check.py",HERE/"spool_check.py",PARENT/"audit.json",
             DATA/f"{arm}.json",DATA/f"{arm}-trace.json"]
    return {str(p.relative_to(HOME)):digest(p) for p in paths}


def prologue(raw,sig):
    # LINK A6; MOVEM; MOVE.W/L disp(A6),Dn or disp(A6).
    assert raw[:2]==b"\x4e\x56" and raw[4:6]==b"\x48\xe7"
    i = offset = 8
    for c in sig:
        op,x = struct.unpack_from(">HH",raw,i)
        assert op&63==0x2e and x==offset
        assert op>>12==(3 if TYPES[c]==2 else 2)
        mode = (op>>6)&7
        assert mode==0 or (mode==5 and (op>>9)&7==6)
        i += 4+2*(mode==5)
        offset += TYPES[c]
    return i


def verify_link(arm,wire,link):
    for k in ("ab","q"):
        raw = bytes.fromhex(link[k]["start"])
        assert prologue(raw,wire[k])==len(raw)
    refs = link["refs"]
    for caller,pc,callee,op,nxt in refs:
        assert op in ("4eb9","45f9","4ef9","2d7c") and pc%2==0
    assert sum(c=="q_entry" and t=="q_entry" and op=="4eb9" for c,_,t,op,_ in refs)>=2
    gate = arm in ("G","SF")
    name = "via_gate" if gate else "ab_entry"
    def calls(region):
        return sum(c==region and t==name and (op=="4eb9" or (op=="45f9" and nxt=="4e92"))
                   for c,_,t,op,nxt in refs)
    assert calls("ab_entry")>=5 and calls("search_go")>=1
    if gate:
        g = link["gate"]
        # TST.L offset(SP), BEQ.S +6, JMP abs.l, JMP abs.l. No register
        # or stack writes; the two destinations are real C entry points.
        assert bytes.fromhex(g["body"])==struct.pack(">HHHHIHI",0x4aaf,wire["offset"],0x6706,
                                                     0x4ef9,link["ab"]["pc"],0x4ef9,link["q"]["pc"])
        assert [(pc-g["pc"],t,op) for c,pc,t,op,_ in refs if c=="via_gate"]==[
            (8,"ab_entry","4ef9"),(14,"q_entry","4ef9")]
        assert all(c=="via_gate" for c,_,t,_,_ in refs if t=="ab_entry")
    else:
        assert "gate" not in link and not any(t=="via_gate" for _,_,t,_,_ in refs)


def inspect(src,arm,wire):
    names,_ = symbols(src,"Q")
    elf = src/ELF
    rows = subprocess.check_output(["readelf","-SW",elf],text=True).splitlines()
    segment, = [r.split(".code00002 ")[1].split() for r in rows if " .code00002 " in r]
    lo,off,n = (int(x,16) for x in segment[1:4])
    raw = elf.read_bytes()[off:off+n]
    r = dict(refs=[])
    for k in ("ab","q"):
        pc,size = names[k+"_entry"]
        assert lo<=pc<pc+size<=lo+n
        text = raw[pc-lo:pc-lo+size]
        r[k] = dict(pc=pc,bytes=size,start=text[:prologue(text,wire[k])].hex())
    if "via_gate" in names:
        pc,size = names["via_gate"]
        assert size==18 and lo<=pc<pc+size<=lo+n
        r["gate"] = dict(pc=pc,body=raw[pc-lo:pc-lo+size].hex())
    rel = subprocess.check_output(["readelf","-Wr",elf],text=True)
    for row in rel.split("'.rela.code00002'")[1].split("\n\n")[0].splitlines()[2:]:
        addr,_,kind,val,sym,sign,delta = row.split()
        pc = int(addr,16)
        if "gate" in r and r["gate"]["pc"]<=pc<r["gate"]["pc"]+18:
            assert sym in ("ab_entry","q_entry")
        if sym not in ("ab_entry","q_entry","via_gate"):
            continue
        assert kind=="R_68K_32" and sign=="+" and delta=="0"
        assert int.from_bytes(raw[pc-lo:pc-lo+4],"big")==names[sym][0]==int(val,16)
        owner, = [x for x in ("ab_entry","q_entry","via_gate","search_go")
                  if x in names and names[x][0]<=pc<sum(names[x])]
        r["refs"].append([owner,pc,sym,raw[pc-lo-2:pc-lo].hex(),raw[pc-lo+4:pc-lo+6].hex()])
    verify_link(arm,wire,r)
    return r


def verify(arm,r):
    rec = load(DATA/f"{arm}.json")
    assert r["inputs"]==pins(arm) and r["application"]==rec["application"]
    verify_link(arm,rec["wire"],r["link"])
    threshold_trace.verify(arm,load(DATA/f"{arm}-trace.json"))
    a,old = r["physical"],load(PARENT/"audit.json")
    assert old["inputs"]==spool_check.pins()
    assert dict(a["body"],pc=old["body"]["pc"])==old["body"]
    assert all(a[k]==old[k] for k in ("make","tests","partition","picker","cases"))
    assert a["raw"]["ordered_offsets"]==old["raw"]["ordered_offsets"]
    assert dict(a["boot"],bank=old["boot"]["bank"])==old["boot"]
    assert a["short"]["canary"]==old["short"]["canary"] and len(a["short"]["ticks"])==9
    assert a["short"]["tail"]-a["short"]["base"]==4*spool_check.size()["words"]
    assert a["ticks_to_tt"]<=2400
    return sum(a["short"]["ticks"])


def run(arm):
    t0 = time.monotonic()
    out = DATA/f"{arm}-audit.json"
    assert not out.exists()
    src,b = checked(arm)
    assert b["free"]>=4096
    threshold_trace.verify(arm,load(DATA/f"{arm}-trace.json"))
    r = dict(inputs=pins(arm),application=b["application"],link=inspect(src,arm,b["wire"]),
             physical=physical(src,b))
    short = verify(arm,r)
    assert b==checked(arm)[1]
    r["seconds"] = round(time.monotonic()-t0,3)
    save(out,r)
    print(arm,short,r["physical"]["ticks_to_tt"],r["seconds"],"s")


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.argv[1] not in ARM:
        raise SystemExit("use threshold_check.py C|W|G|SF with assertions")
    run(sys.argv[1])
