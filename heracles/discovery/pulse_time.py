#!/usr/bin/env python3
"""D63. Seal the short winner before measuring the five-way comparison."""
from pathlib import Path
import sys
from unittest.mock import patch

import imprint_time
import parcel_time
from pulse_build import ARMS, DATA, HERE, HOME, PILOT, checked, digest, load, parent, pins, save
import pulse_check


def plan():
    prev = parent.DATA
    assert digest(prev/"result.json")=="f882476abc00370f24d8de7c9d6e8488cf05b234c2a3c14a4e7ef22a03e6bd39"
    files = [Path(__file__),prev/"result.json",prev/"P.json",prev/"P-audit.json",
             HERE/"pulse_check.py",HERE/"imprint_time.py"]
    p = load(prev/"P.json")
    short = dict(P=sum(load(prev/"P-audit.json")["physical"]["short"]["ticks"]))
    apps = {p["application"]}
    callbacks = []
    for a in ARMS:
        files.extend(DATA/f"{a}{suffix}.json" for suffix in ("","-trace","-audit"))
        b,t,r = map(load,files[-3:])
        assert b["inputs"]==pins() and b["slot"]==a and b["parent"]==p["application"]
        assert all(b[k]==p[k] for k in ("uci","header","asm"))
        assert b["application"] not in apps and set(b["changes"])=={"heracles/engine/search.c"}
        apps.add(b["application"])
        callbacks.append(t["callbacks"])
        short[a] = pulse_check.verify(a,r)
    assert all(c==callbacks[0] for c in callbacks)
    return dict(inputs={str(f.relative_to(HOME)):digest(f) for f in files},short=short,
                pair=min("DZ",key=short.get),pick=min("PGBDZ",key=short.get))


def audit():
    r = plan()
    assert r==load(DATA/"seal.json")
    return r


def inputs(arm,core):
    with patch.object(parcel_time,"DATA",DATA):
        v = parcel_time.inputs(arm,core)
    return {**v,**{str(f.relative_to(HOME)):digest(f) for f in (Path(__file__),HERE/"imprint_time.py")}}


def measure(arm,core):
    # D56's checker, command order, cores and evidence writer. Resolve
    # the nomination first, before redirecting any parent module globals.
    import imprint_result
    n = None
    if core=="interp":
        from pulse_result import nomination
        n = nomination()
        assert n==load(DATA/"nomination.json") and n["candidate"]==arm
    with patch.multiple(imprint_time,ARMS=ARMS,DATA=DATA,checked=checked,audit=audit,inputs=inputs), \
         patch.object(imprint_result,"nomination",return_value=n):
        imprint_time.measure(arm,core)


if __name__=="__main__":
    if __debug__ and sys.argv[1:]==["seal"]:
        assert not any(DATA.glob("*-jit.json")) and not any(DATA.glob("*-handoff.json"))
        r = plan()
        save(DATA/"seal.json",r)
        print({k:v for k,v in r.items() if k!="inputs"},digest(DATA/"seal.json"))
    elif __debug__ and len(sys.argv)==3 and sys.argv[1] in tuple(ARMS) and sys.argv[2] in ("jit","interp"):
        measure(*sys.argv[1:])
    else:
        raise SystemExit("pulse_time.py seal | G|B|D|Z jit|interp with assertions")
