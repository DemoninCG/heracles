"""D63. Decode relocated scheduling and proof of the linked byte transitions."""
from copy import deepcopy
import subprocess
from unittest.mock import patch

import balance_check
from edge_check import symbols
from pulse_build import ELF, PILOT, load
import threshold_check

WIRE = PILOT/"threshold/G.json"
REFERENCE = PILOT/"imprint/P-audit.json"
original_verify = threshold_check.verify_link


def gateway(arm,wire,r):
    # The D40 checker recognizes LEA target,A2; JSR (A2). Z uses A3.
    # Check the *pair*, then reduce just the register number for D40.
    normalized = deepcopy(r)
    for ref in normalized["refs"]:
        if ref[3]=="47f9":
            assert ref[0]=="ab_entry" and ref[2]=="via_gate" and ref[4]=="4e93"
            ref[3:] = ["45f9","4e92"]
    original_verify(arm,wire,normalized)


def collect(src):
    names,_ = symbols(src,"Q")
    elf = src/ELF
    rows = subprocess.check_output(["readelf","-SW",elf],text=True).splitlines()
    seg, = [r.split(".code00002 ")[1].split() for r in rows if " .code00002 " in r]
    lo,off,n = (int(x,16) for x in seg[1:4])
    raw = elf.read_bytes()[off:off+n]
    def get(pc,size):
        assert lo<=pc<=pc+size<=lo+n
        return raw[pc-lo:pc-lo+size]
    relevant = ("q_entry","ab_entry","search_go","check_time_slow","imprint","g_ctx","pulse_phase")
    positions = {k:list(names[k]) for k in relevant if k in names}
    wr,size = names["imprint"]
    body = bytearray(get(wr,size))
    targets,calls,refs = [],[],[]
    rel = subprocess.check_output(["readelf","-Wr",elf],text=True)
    for row in rel.split("'.rela.code00002'")[1].split("\n\n")[0].splitlines()[2:]:
        addr,_,kind,val,sym,sign,delta = row.split()
        pc,d = int(addr,16),int(delta,16)
        owner = next((k for k in relevant[:5] if names[k][0]<=pc<sum(names[k])),None)
        if not owner:
            continue
        if owner=="imprint":
            targets.append([pc-wr,sym,d])
            body[pc-wr:pc-wr+4] = bytes(4)
        dest = int(val,16)+d
        if sym=="imprint":
            assert get(pc-2,2).hex()=="4eb9" and dest==wr
            calls.append([owner,pc])
        if sym in ("pulse_phase","imprint") or owner=="imprint" or dest==names["g_ctx"][0]+36:
            assert kind=="R_68K_32" and sign=="+" and int.from_bytes(get(pc,4),"big")==dest
            if sym=="pulse_phase":
                assert dest==names[sym][0] and d==0
            if sym=="pulse_phase" or dest==names["g_ctx"][0]+36:
                refs.append([owner,pc,sym,get(pc-4,8).hex()])
    # The two C bodies contain the actual branches, including paths
    # duplicated by the compiler and calls without absolute relocations.
    code = {k:get(*names[k]).hex() for k in ("q_entry","ab_entry")}
    with patch.object(threshold_check,"verify_link",gateway):
        wire = threshold_check.inspect(src,"G",load(WIRE)["wire"])
    return dict(positions=positions,writer=dict(bytes=size,refs=targets,body=body.hex()),
                calls=calls,refs=refs,code=code,wire=wire,exchange=balance_check.link(src))


def verify(a,r):
    p = load(REFERENCE)
    assert r["writer"]==p["link"]["kernel"]
    assert [v[0] for v in r["calls"]]==["q_entry"]*4+["ab_entry"]*3
    gateway("G",load(WIRE)["wire"],r["wire"])
    ex = r["exchange"]
    assert all(ex[k]==p["exchange"][k] for k in ("see","lva"))
    assert sorted(c[0::2] for c in ex["calls"])==sorted(c[0::2] for c in p["exchange"]["calls"])
    assert all(c[3].endswith("4eb9") for c in ex["calls"])
    pos = r["positions"]
    base = pos["g_ctx"][0]+36
    slow = pos["check_time_slow"][0]
    word = lambda x:x.to_bytes(4,"big")
    def offset(b):
        return int.from_bytes(b,"big",signed=True)
    byte = a!="G"
    assert ("pulse_phase" in pos)==byte
    if byte:
        phase,size = pos["pulse_phase"]
        assert size==1
        init = ("13fc0040" if a=="D" else "4239")+word(phase).hex()
        assert sum(fn=="search_go" and h.endswith(init) for fn,_,_,h in r["refs"])==1
    sites = []
    for fn,hexstr in r["code"].items():
        pc,n = pos[fn]
        raw = bytes.fromhex(hexstr)
        assert n==len(raw)==r["wire"][fn.split("_")[0]]["bytes"]
        refs = {at-pc:bytes.fromhex(h) for k,at,_,h in r["refs"] if fn==k}
        assert all(raw[j-4:j+4]==h for j,h in refs.items())
        if byte:
            op = bytes.fromhex("5339" if a=="D" else "5839")
            tests = [j+4 for j in refs if raw[j-2:j]==op and raw[j:j+4]==word(phase)]
            assert len(tests)==(3 if fn=="q_entry" else 1)
        else:
            loads = [j for j in refs if raw[j-2:j+6]==b"\x20\x39"+word(base)+b"\x52\x80"]
            assert len(loads)==(2 if fn=="q_entry" else 1)
            tests = []
            for j in loads:
                store = raw.index(b"\x23\xc0"+word(base),j+6,j+34)
                assert store+2 in refs
                if store==j+6:
                    assert raw[store+6:store+14].hex()=="02800000003f4a80"
                    tests.append(store+14)
                else:
                    # GCC shares the increment and mask before splitting
                    # mode 0 from Q modes 1/2. Each successor tests D2.
                    assert raw[j+6:j+10].hex()=="743fc480" and raw[store+6:store+10].hex()=="4a846600"
                    tests.extend([store+14,store+10+offset(raw[store+10:store+12])+2])
                    assert all(raw[k-2:k].hex()=="4a82" for k in tests[-2:])
        for test in tests:
            assert raw[test:test+2].hex()=="6700"
            target = j = test+2+offset(raw[test+2:test+4])
            assert 0<j<n
            if raw[j:j+2].hex()=="3d42":  # saved D2 in D
                j+=4
            if byte:
                if a=="D":
                    assert raw[j:j+8]==bytes.fromhex("13fc0040")+word(phase) and j+4 in refs
                    j+=8
                # MOVEQ #64,Dn; ADD.L Dn,nodes. Byte and base have
                # separate relocations; the slow function reads the base.
                reg = (raw[j]>>1)&7
                assert raw[j:j+4]==bytes([0x70+2*reg,64,0xd1+2*reg,0xb9])
                assert raw[j+4:j+8]==word(base) and j+4 in refs
                j+=8
            if raw[j:j+2].hex()=="2d42":
                j+=4
            if raw[j:j+2].hex()=="4eba":
                assert pc+j+2+offset(raw[j+2:j+4])==slow
                j+=4
            else:
                assert raw[j:j+6]==bytes.fromhex("4eb9")+word(slow)
                j+=6
            if raw[j:j+2].hex()=="242e":
                j+=4
            if raw[j:j+2].hex()=="6000":
                assert a=="B"
                j+=2+offset(raw[j+2:j+4])
            assert raw[j:j+2].hex() in ("4ab9","2039") and raw[j+2:j+6]==word(base+4)
            if byte:
                assert (raw[test+6:test+10]==word(base+4))==(a=="B")
            sites.append([fn,test,target,j])
    assert len(sites)==4
    return sites
