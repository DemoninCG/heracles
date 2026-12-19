#!/usr/bin/env python3
"""D63. Read the real guest count and root effort, then run D56's dense checks."""
from pathlib import Path
import sys
import time

import imprint_check as parent
import pulse_link
import pulse_trace
from pulse_build import ARMS, DATA, HERE, HOME, PILOT, checked, digest, load, save


def pins(a):
    files = [Path(__file__),DATA/f"{a}.json",DATA/f"{a}-trace.json",pulse_link.REFERENCE,
             pulse_link.WIRE,parent.REF,PILOT/"joint/J.json",HOME/"match/mac_driver.py",HOME/"trials/probe.c"]
    files += [HERE/f for f in ("pulse_build.py","pulse_trace.py","pulse_link.py","imprint_check.py",
              "balance_check.py","threshold_check.py","parcel_check.py","joint_check.py",
              "edge_check.py","edge_check.h","spool_check.py","combined.py","synthesis.py")]
    return {str(f.relative_to(HOME)):digest(f) for f in files}


def guests(src):
    names,_ = parent.symbols(src,"Q")
    mac = parent.spool.HeraclesMacWorker(str(src/"mac.dsk"),core="interp")
    out = []
    try:
        assert mac.tt_bytes==parent.SIZE
        slide = mac.mb_addr-names["g_mailbox"][0]
        ctx,size = names["g_ctx"]
        assert size==115390
        def peek(addr,n=4):
            return int.from_bytes(mac._peek_bytes(slide+addr,n),"big")
        for i in range(8):
            mac.new_game()
            r = mac.search(0,0,i+1 if i<6 else 12,16384 if i<6 else (65,513)[i-6])
            # The last two move/score buffers occupy 64*256*4 bytes.
            # Immediately before those are root_best_nodes and root_depth.
            effort = peek(ctx+size-64*256*4-8)
            phase = peek(*names["pulse_phase"]) if "pulse_phase" in names else None
            out.append([r["depth"],r["score"],r["move_raw"],r["nodes"],peek(ctx+40),
                        effort,peek(ctx+36),phase])
    finally:
        mac.close()
    return out


def count_check(a,actual):
    trace = load(DATA/f"{a}-trace.json")
    pulse_trace.verify(a,trace)
    roots = trace["callbacks"]["roots"][:8]
    for i,(row,line) in enumerate(zip(actual,roots,strict=True)):
        case,d,s,m,_,n,stop,effort = map(int,line.split()[1:])
        assert i==case and (n%64!=0)==(i<6)
        phase = None if a=="G" else (64-n%64 if a=="D" else 4*(n%64))
        assert row==[d,s,m,n,stop,effort,n if a=="G" else n&~63,phase],(a,i,row,line)


def verify(a,r):
    b = load(DATA/f"{a}.json")
    assert r["inputs"]==pins(a) and r["application"]==b["application"]
    assert r["branches"]==pulse_link.verify(a,r["link"])
    count_check(a,r["counts"])
    v,old = r["physical"],load(pulse_link.REFERENCE)["physical"]
    assert dict(v["body"],pc=old["body"]["pc"])==old["body"]
    assert all(v[k]==old[k] for k in ("make","tests","partition","picker","cases","tables"))
    assert v["raw"]["ordered_offsets"]==old["raw"]["ordered_offsets"]
    assert dict(v["boot"],bank=old["boot"]["bank"])==old["boot"]
    assert v["short"]["canary"]==old["short"]["canary"] and len(v["short"]["ticks"])==9
    assert v["short"]["tail"]-v["short"]["base"]==4*parent.spool.size()["words"]
    assert v["ticks_to_tt"]<=2400 and b["free"]>=4096 and len(bytes.fromhex(v["lab"]))==32
    return sum(v["short"]["ticks"])


def run(a):
    start = time.monotonic()
    path = DATA/f"{a}-audit.json"
    assert not path.exists() and not (DATA/"seal.json").exists()
    src,b = checked(a)
    r = dict(inputs=pins(a),application=b["application"],link=pulse_link.collect(src))
    r["branches"] = pulse_link.verify(a,r["link"])
    r["counts"] = guests(src)
    count_check(a,r["counts"])
    print(a,"linked + guest counts passed",flush=True)
    r["physical"] = parent.production(src,b)
    ticks = verify(a,r)
    assert checked(a)[1]==b
    r["seconds"] = round(time.monotonic()-start,3)
    save(path,r)
    print(a,ticks,r["physical"]["ticks_to_tt"],r["seconds"],"s")


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.argv[1] not in tuple(ARMS):
        raise SystemExit("pulse_check.py G|B|D|Z with assertions")
    run(sys.argv[1])
