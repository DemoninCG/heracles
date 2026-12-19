#!/usr/bin/env python3
"""D40. Type-check proposed frames and decode an independent stack simulation."""
from itertools import product
import json
from pathlib import Path
import struct
import sys

from threshold_write import DATA, WRITERS, digest, load, save, seal

AUTHORS = ("SF","LF","Splus","Lplus")
G = dict(ab="BAZPdiN",q="BAZPM",offset=16,modes=[0,1,2])
C = dict(ab="BDAZPNI",q="BAZPM",modes=[0,1,2])
TYPES = {**dict.fromkeys("BPDINM",4),**dict.fromkeys("AZpdin",2)}


def fields(sig):
    return [(c.upper(),j) for c in sig for j in range(TYPES[c])]


def reason(v):
    if not isinstance(v,dict) or set(v)!={"ab","q","offset","modes"}:
        return "JSON schema"
    for k,want in (("ab","BAZPDIN"),("q","BAZPM")):
        s = v[k]
        if not isinstance(s,str) or any(c not in TYPES for c in s) or sorted(s.upper())!=sorted(want):
            return k+" fields"
    if ("p" in v["ab"])!=("p" in v["q"]):
        return "ply width"
    p = v["offset"]
    ab,q = fields(v["ab"]),fields(v["q"])
    if type(p)!=int or p%2 or not 4<=p<=len(ab):
        return "test outside frame"
    # All four bytes must be zero at D=I=0 for arbitrary other input.
    # Both variable low bytes must be in the test and the mode slot.
    entry = ab[p-4:p]
    if sorted(entry)!=[("D",0),("D",1),("I",0),("I",1)] or not {"d","i"}<=set(v["ab"]):
        return "test aliases"
    if len(q)>len(ab) or any(x!=y if y[0]!="M" else x[0] not in "DI" for x,y in zip(ab,q)):
        return "shifted Q field"
    if v["modes"]!=[0,1,2] or any(type(x)!=int for x in v["modes"]):
        return "mode encoding"
    return None


def pack(v):
    # Independent from fields(): big-endian struct, no C padding. Exercise
    # every legal flag/depth/ply combination with two pointer/score tuples.
    code = dict(B="I",A="h",Z="h",M="i",P="i",D="i",I="i",N="i",p="h",d="h",i="h",n="h")
    ab,q = (struct.Struct(">"+"".join(code[c] for c in v[k])) for k in ("ab","q"))
    n = hits = 0
    for p,d,i,allow,vals in product(range(64),range(128),range(2),range(2),
                                    [(0x213456,-32768,32767),(0x109e,0,1)]):
        b,a,z = vals
        arg = dict(B=b,A=a,Z=z,P=p,D=d,I=i,N=allow)
        stack = b"\x10\x20\x30\x40"+ab.pack(*(arg[c] for c in v["ab"].upper()))
        zero = not struct.unpack_from(">I",stack,v["offset"])[0]
        assert zero==(d==0 and not i)
        if zero:
            got = dict(zip(v["q"].upper(),q.unpack_from(stack,4),strict=True))
            assert got==dict(B=b,A=a,Z=z,P=p,M=0)
            hits += 1
        n += 1
    assert (n,hits)==(65536,256)
    return dict(count=n,hits=hits,ab=ab.size,q=q.size)


def design():
    assert seal()==load(DATA/"calls.json") and reason(G) is None
    options = dict(C=C,W=G,G=G)
    wires,failures = {},{}
    for name in AUTHORS:
        log = load(WRITERS/f"{name}.json")
        try:
            candidate = json.loads(log.get("text",""))
        except ValueError:
            candidate = None
        bad = log.get("error") or reason(candidate)
        if bad:
            failures[name] = bad
            wires[name] = "B"
            continue
        key = next((k for k,x in options.items() if k!="W" and x==candidate),name)
        options[key] = candidate
        wires[name] = key
    tests = {k:pack(v) for k,v in options.items() if k not in ("C","W")}
    return dict(inputs=digest(DATA/"calls.json"),checker=digest(Path(__file__)),
                options=options,wires=wires,errors=failures,tests=tests)


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["select"]):
        raise SystemExit("use threshold_wire.py [select] with assertions")
    r = design()
    if sys.argv[1:]:
        save(DATA/"wires.json",r)
    else:
        assert r==load(DATA/"wires.json")
    print(r)
