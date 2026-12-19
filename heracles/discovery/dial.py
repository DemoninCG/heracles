#!/usr/bin/env python3
"""D62. Synthesize polling clocks from 68000 byte arithmetic and branch conditions."""
from collections import Counter
from itertools import product
from math import gcd
from pathlib import Path
import sys
import time

from dial_write import CALLS, DATA, HERE, HOME, PILOT, digest, load, save, seal

RESULT = DATA/"result.json"
OLD = PILOT/"parcel/B-trace.json"
FUSED = PILOT/"threshold/G-trace.json"
BRANCHES = "hi ls cc cs ne eq vc vs pl mi ge lt gt le".split()
MASK = (1<<32)-1


def conditions(x,d):
    """Bcc, Motorola codes 2 through 15, including borrow on subtraction."""
    y = (x+d)&255
    c = y!=x+d
    n = y>=128
    z = y==0
    s = x-256 if x>=128 else x
    v = not -128<=s+d<128
    even = [not (c or z),not c,not z,not v,not n,n==v,not z and n==v]
    return [v for e in even for v in (e,not e)]


def synthesis():
    keep = {"reset":[],"cycle":[]}
    for d in [*range(-8,0),*range(1,9)]:
        flags = [conditions(x,d) for x in range(256)]
        for initial in range(256):
            path = [(initial+i*d)%256 for i in range(65)]
            if len(set(path[:64]))<64:
                continue
            for j,branch in enumerate(BRANCHES):
                if not flags[path[63]][j] or any(flags[x][j] for x in path[:63]):
                    continue
                code = [d,initial,branch]
                keep["reset"].append(code)
                if path[-1]==initial:
                    keep["cycle"].append(code)
                    assert 256//gcd(d,256)==64
                    inv = pow(d//4,-1,64)
                    decoded = [((x-initial)%256//4*inv)%64 for x in path]
                    assert decoded==[*range(64),0]
    assert [-1,64,"eq"] in keep["reset"] and [4,0,"eq"] in keep["cycle"]
    assert all((code in keep["cycle"])==(gcd(code[0],256)==4) for code in keep["reset"])
    return dict(candidates=16*256*14*2,**keep)


def boundary(d,start):
    # Callbacks return symbolic booleans. Record observations in order, including
    # checks that do not stop. An arbitrary subset of the callbacks can be disabled.
    seen = Counter()
    for origin in (0,2**32-512):
        base,byte,n = origin,start,origin
        for _ in range(512):
            n = (n+1)&MASK
            byte = (byte+d)&255
            if not byte:
                byte = start
                base = (base+64)&MASK
            read = base+(byte//4 if d==4 else 64-byte)
            assert read==n and (byte==start)==(n%64==0)
            for cap,tick,abort in product((0,(n-1)&MASK,n,(n+1)&MASK),(None,False,True),(None,False,True)):
                expected = []
                if n%64==0:
                    if cap and n>=cap:
                        expected.append("limit")
                    else:
                        if tick is not None:
                            expected.append("hard" if tick else "time")
                        if not tick and n%512==0 and abort is not None:
                            expected.append("abort" if abort else "hook")
                actual = []
                if byte==start:
                    if cap and base>=cap:
                        actual.append("limit")
                    elif tick:
                        actual.append("hard")
                    else:
                        if tick is not None:
                            actual.append("time")
                        if not (base&511) and abort is not None:
                            actual.append("abort" if abort else "hook")
                assert actual==expected
                seen.update(["checks",*actual])
    return dict(seen)


def coverage():
    assert digest(OLD)=="dda329fb1a8432c380be701edb08d5b88f5cb44eee07e3fd44bd7862414f4dac"
    assert digest(FUSED)=="939a7091870c5172eeff08a6de58f09612bc83e4049e37e1e070943cc8f23220"
    suites = {}
    for name,r in load(OLD)["suites"].items():
        g = load(FUSED)["suites"][name]
        n = [int(line.split()[-1]) for line in r["lines"]]
        c = r["counts"]
        assert g["stream"]==r["stream"] and g["q_starts"]==c["q"]
        assert sum(n)==r["work"] and sum(v//64 for v in n)==c["poll"]
        sites = [c["ab"]-g["fused"],g["fused"],g["q_starts"]]
        assert min(sites)>0 and sum(sites)==sum(v for v in n if v!=1)
        suites[name] = dict(work=sum(n),sites=sites,polls=c["poll"],ordinary=sum(sites)-c["poll"])
    return suites


def result():
    calls = seal()
    assert calls==load(CALLS)
    sources = (Path(__file__),HERE/"dial_write.py",CALLS,OLD,FUSED,DATA/"entry.md",
               DATA/"marks.json",DATA/"marks.md")
    marks = load(DATA/"marks.json")
    assert set(marks)=={"SF","Splus","LF","Lplus"}
    assert all(len(v)==2 and set(v)<={0,1} for v in marks.values())
    delta = {a:sum(marks[a+"plus"])-sum(marks[a+"F"]) for a in "SL"}
    codes = synthesis()
    suite = coverage()
    reset,cycle = boundary(-1,64),boundary(4,0)
    assert reset==cycle
    return dict(inputs={str(f.relative_to(HOME)):digest(f) for f in sources},
                codes=codes,per_code=cycle,coverage=suite,delta=delta,
                keep=not calls["errors"] and min(delta.values())>=0 and sum(delta.values())>=2,
                fund=all(sum(v["sites"])*100>=99*v["work"] and
                         v["ordinary"]*100>=98*sum(v["sites"]) for v in suite.values()))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["result"]):
        raise SystemExit("dial.py [result] with assertions")
    start = time.monotonic()
    r = result()
    if sys.argv[1:]:
        save(RESULT,r)
    assert r==load(RESULT)
    print({k:v for k,v in r.items() if k not in ("inputs","codes")})
    print(len(r["codes"]["reset"]),len(r["codes"]["cycle"]),digest(RESULT),
          round(time.monotonic()-start,3),"s")
