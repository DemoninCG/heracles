#!/usr/bin/env python3
"""D63. Split the count between a completed base and the next-poll predicate."""
from pathlib import Path
import shutil
import sys
import tempfile
import time

import imprint_build as parent
from imprint_build import (ELF, HERE, HOME, OUT, PILOT, build, digest, edit, identify,
                           load, manifest, save)
from parcel_build import SEARCH, repeated

ARMS = "GBDZ"
BASE = OUT/"d56-P"
DATA = PILOT/"pulse"
LOCK = PILOT/"pulse.md"
PRIOR = PILOT/"dial/result.json"


def pins():
    assert digest(LOCK)=="00f4629d1d14856c68eb2323f74c2cb32471ca2ee9e70870a142a0927d00d269"
    assert digest(PRIOR)=="9d95907f7b52ccc43b37f8f2e228e6145dbdb3945ad0756704eba3ad08975b73"
    assert load(PRIOR)["fund"]
    paths = [LOCK,PRIOR,Path(__file__),HERE/"pulse.h",PILOT/"pulse-asm.md",parent.DATA/"P.json",HERE/"imprint_build.py",
             HERE/"parcel_build.py",HERE/"census.py",HOME/"trials/build.py"]
    return {str(f.relative_to(HOME)):digest(f) for f in paths}


def search(text,a):
    assert a in ARMS
    prefix,body = text.split("static inline void check_time(void)")
    opts = (f"#define PULSE_BYTE {int(a!='G')}\n#define PULSE_DOWN {int(a=='D')}\n"
            f"#define PULSE_GATE {int(a!='B')}\n")
    since = "    g_ctx.nodes = 0;"
    assert body.count("g_ctx.nodes")==13
    # Keep the ordinary host translation unit. The D40 observers read
    # through READ_NODES in their instrumented copy, never the raw base.
    old,rest = body.split("/* History gravity")
    for pad in ("        ","    "):
        increment = pad+"g_ctx.nodes++;\n"
        rest = repeated(rest,"\n"+increment,"\n#if !PULSE_ACTIVE\n"+increment+"#endif\n",1 if len(pad)==8 else 2)
        check = "check_time();\n"+pad+"if (g_ctx.stopped) return 0;"
        assert rest.count(check)==(1 if pad=="        " else 2)
        rest = rest.replace(pad+check,"#if PULSE_ACTIVE\n"+pad+"if (pulse_charge()) return 0;\n"
                            "#else\n"+pad+check+"\n#endif")
    reads = rest.index("uint32_t nodes_before")
    head,tail = rest[:reads],rest[reads:]
    left,right = tail.split(since)
    reset = since+"\n#if PULSE_ACTIVE && PULSE_BYTE\n    pulse_phase = PULSE_ZERO;\n#endif"
    tail = repeated(left,"g_ctx.nodes","READ_NODES()",2)+reset
    tail += repeated(right,"g_ctx.nodes","READ_NODES()",6)
    return (prefix+opts+(HERE/"pulse.h").read_text()+"\n#if !PULSE_ACTIVE\n"
            "static inline void check_time(void)"+old+"#endif\n\n/* History gravity"+head+tail)


def src(a):
    return OUT/("d63-"+a)


def identity(a):
    path = src(a)
    base,rec = manifest(BASE),manifest(path)
    assert base["flags"]==rec["flags"] and base["source"].keys()==rec["source"].keys()
    changes = {k:h for k,h in rec["source"].items() if base["source"][k]!=h}
    assert set(changes)=={SEARCH} and (path/SEARCH).read_text()==search((BASE/SEARCH).read_text(),a)
    info = identify(path)
    p = load(parent.DATA/"P.json")
    assert all(info[k]==p[k] for k in ("uci","header","asm")) and info["free"]>=4096
    return dict(**info,inputs=pins(),slot=a,changes=changes,parent=p["application"])


def checked(a):
    r = load(DATA/f"{a}.json")
    assert r==dict(identity(a),seconds=r["seconds"])
    return src(a),r


def compile_arm(a):
    start = time.monotonic()
    pins()
    assert parent.checked("P")[0]==BASE
    DATA.mkdir(exist_ok=True)
    target = DATA/f"{a}.json"
    assert not target.exists() and not (DATA/"seal.json").exists()
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tree = Path(tmp)
        for sub in ("engine","mac"):
            shutil.copytree(BASE/"heracles"/sub,tree/sub)
        f = tree/"engine/search.c"
        f.write_text(search(f.read_text(),a))
        build.HOME = tree
        try:
            build.build(src(a).name,manifest(BASE)["flags"],True)
        finally:
            build.HOME = HOME
    r = dict(identity(a),seconds=round(time.monotonic()-start,3))
    save(target,r)
    print(a,r["application"],r["free"],r["seconds"],"s")


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.argv[1] not in tuple(ARMS):
        raise SystemExit("pulse_build.py G|B|D|Z with assertions")
    compile_arm(sys.argv[1])
