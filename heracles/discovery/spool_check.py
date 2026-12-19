#!/usr/bin/env python3
"""D37. Compare the physical directory to a disjoint synthesis of all legal demands."""
from collections import Counter
import gzip
import hashlib
from pathlib import Path
import struct
import sys
import time
from unittest.mock import patch

import numpy as np

from spool_build import (DATA, HERE, HOME, J, NAME, NOMINEE, PILOT, SPARE, checked_disk, digest,
                         load, save, size)
from combined import check_offsets, linked, linked_picker, routine, startup
import joint_check
from edge_check import symbols
from edge_data import SUITES, domain
from joint_build import ELF
from loom_check import PIECES, SQUARES, geometry, weights
from reference import HeraclesMacWorker, probe


def pins():
    files = [Path(__file__),PILOT/"spool-reader.md",PILOT/"pre-spool-reader.diff",
             DATA/"build.json",J/"J-audit.json",PILOT/"transaction-ref.json",
             PILOT/"edges/traffic.json",HOME/"match/mac_driver.py"]
    files += [HERE/p for p in ("joint_check.py","edge_check.h","edge_check.py","combined.py",
                                "partition_check.py","field.py","transitions.py","hotpick.py")]
    return {str(p.relative_to(HOME)):digest(p) for p in files}


def indices():
    # Return offsets from the first cell of the zero row, not bank addresses.
    d = load(NOMINEE)["layout"]
    base = np.zeros((16,128),dtype=np.int64)
    for i in range(384):
        k,f = 1+i//64,i%8+16*(i%64//8)
        shift = d["offsets"][i]
        if shift>=0:
            base[k,f] = 128+shift
            base[k+8,119-f] = 128+2*d["width"]-120-shift
    return base


def coverage():
    base = indices()
    ok,promo = geometry()
    def cells(mask):
        p,f,t = np.nonzero(mask)
        return set(map(int,base[p,f]+t))
    needed = cells(ok|promo)
    assert len(needed)==7572+16
    detected = set()
    previous = load(PILOT/"edges/traffic.json")
    for s in SUITES:
        path = PILOT/"edges"/(s+".gz")
        assert digest(path)==previous["coverage"][s]
        v = np.frombuffer(gzip.decompress(path.read_bytes()),"<u4").reshape(ok.shape)
        assert not v[~(ok|promo)].any()
        detected |= cells(v)
    # Separate construction using empty-board attacks, then explicitly
    # add EP and promotions. Account for the early out on a zero tag.
    seen = set()
    counts = Counter()
    def visit(p,f,t):
        for wx in (0,7):
            for bx in (112,119):
                counts["cases"] += 1
                for k,z in ((p,wx),(p^8,bx)):
                    cell = int(base[k,f^z]+(t^z))
                    counts["reads"] += 1
                    seen.add(cell)
                    if cell<128:
                        counts["fallback"] += 1
                        break
    for p,f,t in zip(*np.nonzero(domain())):
        visit(p,f,t)
        if p%8!=1 or ((f&7)!=(t&7) and f//16==(4 if p==1 else 3)):
            visit(p,f,t)
    for side in (0,1):
        for f in range(8):
            for t in range(max(0,f-1),min(8,f+2)):
                for _ in range(4):
                    visit(1+8*side,96-80*side+f,112*(1-side)+t)
    assert seen==needed and detected<=needed
    assert counts["cases"]==60448 and counts["fallback"]==704
    assert counts["reads"]==2*60448-704
    total = size()["directory"]-4096
    assert max(needed)<total
    return dict(total=total,irrelevant=total-len(needed),exhaustive=len(needed),traffic=len(detected),
                missed=sorted(needed-detected),diagnostic=dict(counts),keep_exhaustive=bool(needed-detected))


def read(mac,addr,n):
    assert not addr%2 and 0<addr<=addr+n<=4194304
    return b"".join(mac._peek_bytes(addr+j,min(4096,n-j)) for j in range(0,n,4096))


def inspect(mac,path,slot):
    assert slot=="Q" and mac.tt_bytes==1572864
    names,kernel = symbols(path,slot)
    slide = mac.mb_addr-names["g_mailbox"][0]
    def data(name):
        addr,n = names[name]
        return read(mac,slide+addr,n)
    loc = names["edge_bank"][0]+slide
    root, = struct.unpack(">I",data("edge_bank"))
    spec = size()
    bank = read(mac,root,spec["bytes"])
    assert bank[-SPARE:]==bytes(SPARE)
    w,old = weights()
    assert kernel==old["kernel"] and w.tobytes()==data("g_nnue_w0")
    dense = names["g_nnue_w0"][0]+slide
    direct = struct.unpack(">4096I",data("edge_direct"))
    rows = struct.unpack(">16I",data("g_nnue_wrow"))
    # Synthesize every byte expected, including every unused physical
    # cell. Build reverse addresses from canonical keys, never by reading
    # the other direction's (possibly wrong) live pointer.
    ref = bytearray(len(bank))
    ok,promo = geometry()
    start = indices()
    addresses = {}
    uses = Counter()
    hashes = hashlib.sha256()
    off = spec["directory"]*4
    for i,p in enumerate(PIECES):
        for j,f in enumerate(SQUARES):
            idx = 256*p+f
            assert direct[idx]==dense+96*(i*64+j)==rows[p]+96*j
            uses["direct"] += 1
            ptr = 4*(4096+int(start[p,f]))
            struct.pack_into(">I",ref,4*idx,root+ptr)
            for l,t in enumerate(SQUARES):
                cell = ptr+4*t
                assert 16384<=cell<4*spec["directory"]
                if promo[p,f,t]:
                    assert ptr==16384 and not any(bank[cell:cell+4])
                    uses["promotion"] += 1
                if not ok[p,f,t]:
                    continue
                assert not any(ref[cell:cell+4])
                reverse = p%8!=1 and f>t
                a,b = (l,j) if reverse else (j,l)
                payload = (w[64*i+b]-w[64*i+a]).astype(">u4").tobytes()
                if reverse:
                    address = -addresses[p,a,b]
                else:
                    address = root+off
                    addresses[p,a,b] = address
                    ref[off:off+96] = payload
                    off += 96
                struct.pack_into(">i",ref,cell,address)
                assert struct.unpack_from(">i",bank,cell)[0]==address
                assert bank[abs(address)-root:abs(address)-root+96]==payload
                hashes.update(bytes([p,f,t,reverse])+payload)
                uses["minus" if reverse else "plus"] += 1
    assert off==4*spec["words"] and len(addresses)==3904 and uses["promotion"]==44
    assert hashes.hexdigest()==old["edges"] and bytes(ref)==bank
    return loc,dict(kernel=kernel,weights=old["weights"],edges=hashes.hexdigest(),
                    vectors=len(addresses),uses=dict(uses),reserve=SPARE)


def live(mac,src,columns):
    a,table,bound = joint_check.inverse(src,columns)
    loc,edge = inspect(mac,src,"Q")
    old = load(J/"J-audit.json")["boot"]["edge"]
    assert all(edge[k]==old[k] for k in ("kernel","vectors","weights","edges"))
    assert edge["uses"]==dict(direct=768,plus=3904,minus=3668,promotion=44)
    names,_ = symbols(src,"Q")
    delta = mac.mb_addr-names["g_mailbox"][0]
    def data(name):
        addr,n = names[name]
        return read(mac,addr+delta,n)
    bias = a["NNUE_B0"]
    assert data("g_nnue_b0")==(4*(bias[::2]+65536*bias[1::2])).astype(">u4").tobytes()
    assert data("g_nnue_b1")==a["NNUE_B1"].astype(">i2").tobytes()
    raw = data("g_nnue_lut")
    assert raw==table.reshape(8,48,2,128).swapaxes(2,3).astype(">i2").tobytes()
    starts = delta+names["g_nnue_lut"][0]+np.arange(8)*24576
    assert data("g_nnue_lut_bkt")==starts.astype(">u4").tobytes()
    return loc,dict(edge=edge,bound=bound,cells=table.size,lut=hashlib.sha256(raw).hexdigest(),
                    bank=loc-mac.mb_addr,tables=joint_check.boot_data(mac,src/ELF,"G3"))


def short(src,delta):
    r = load(PILOT/"transaction-ref.json")
    assert probe(NAME,r["lines"],r["nodes"])==r["host"]
    canary = bytes(1+(j*71+j//251)%255 for j in range(SPARE))
    ticks = []
    mac = HeraclesMacWorker(str(src/"mac.dsk"))
    try:
        root = int.from_bytes(read(mac,mac.mb_addr+delta,4),"big")
        addr = root+4*size()["words"]
        assert root>0 and read(mac,addr,SPARE)==bytes(SPARE)
        for i in range(0,SPARE,128):
            mac._poke_bytes(addr+i,canary[i:i+128])
        assert read(mac,addr,SPARE)==canary
        for line in r["lines"]:
            if line.startswith("+"):
                mac.play_move(line[1:])
                continue
            if line!="?":
                mac.new_game()
                mac.set_fen(line)
            got = mac.search(0,0,max_nodes=r["nodes"])
            assert [str(got[k]) for k in ("move","score","depth","nodes")]==r["host"][len(ticks)].split()[-4:]
            ticks.append(got["ticks"])
            assert read(mac,addr,SPARE)==canary
    finally:
        mac.close()
    assert len(ticks)==9
    return dict(base=root,tail=addr,canary=hashlib.sha256(canary).hexdigest(),ticks=ticks)


def run():
    t0 = time.monotonic()
    src,rec = checked_disk()
    assert not (DATA/"audit.json").exists()
    old = load(J/"J-audit.json")
    body = joint_check.readout(src,"J")
    assert dict(body,pc=old["body"]["pc"])==old["body"]
    a = dict(inputs=pins(),body=body,coverage=coverage(),raw=check_offsets(NAME),
             make=linked(NAME),partition=routine(NAME),ticks_to_tt=startup(src))
    a.update(linked_picker(src/ELF))
    assert a["ticks_to_tt"]<=2400 and a["raw"]["ordered_offsets"]==old["raw"]["ordered_offsets"]
    assert all(a[k]==old[k] for k in ("make","picker","cases"))
    assert a["partition"]["normalized"]==old["partition"]["normalized"]
    columns = load(J/"J.json")["columns"]
    # Retain the D32 network, LUT, update diagnostic and fallback checks.
    # The outer decoder also checks which logical misses were promised.
    with patch.object(joint_check,"live",live):
        mac = HeraclesMacWorker(str(src/"mac.dsk"),core="interp")
        try:
            _,boot = joint_check.live(mac,src,columns)
        finally:
            mac.close()
        assert all(boot[k]==v for k,v in old["boot"].items() if k not in ("edge","bank"))
        a.update(boot=boot,short=short(src,boot["bank"]))
        a.update(joint_check.update(src,dict(rec,columns=columns),boot,body))
    assert a["tests"]==old["tests"] and checked_disk()[1]==rec
    a["seconds"] = round(time.monotonic()-t0,3)
    save(DATA/"audit.json",a)
    print(a["short"],a["tests"],a["ticks_to_tt"],a["seconds"],"s")
    print({k:v for k,v in a["coverage"].items() if k!="missed"})


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=1:
        raise SystemExit("use spool_check.py with assertions")
    run()
