#!/usr/bin/env python3
"""D63. Drive the new entry logic on host and check D40 at every logical event."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

from pulse_build import (ARMS, BASE, DATA, HERE, HOME, PILOT, checked, digest, edit, load,
                         parent, save)
import threshold_trace as old

G = PILOT/"threshold/G-trace.json"
PREV = PILOT/"parcel/B-trace.json"
CC = [*old.CC,"-DPULSE_AUDIT","-include","assert.h"]


def pins(a):
    paths = [Path(__file__),DATA/f"{a}.json",parent.DATA/"P.json",G,PREV,HOME/"trials/probe.c",
             HOME/"trials/proofcheck.h",PILOT/"package-transfer.json"]
    paths += [HERE/f for f in ("pulse_cases.c","pulse_build.py","threshold_cases.c","threshold_trace.h",
              "threshold_trace.py","parcel_trace.h","parcel_trace.py","short_roots.py","owner.py")]
    return {str(f.relative_to(HOME)):digest(f) for f in paths}


def boundaries(src,dst):
    def exercise(path,cc):
        subprocess.run([*cc,"-I",path/"heracles/engine",HERE/"pulse_cases.c","-o",dst/"callbacks"],check=True)
        return subprocess.check_output([dst/"callbacks"])
    ref = exercise(BASE,old.CC)
    assert exercise(src,CC)==ref
    lines = ref.decode().splitlines()
    roots = [line for line in lines if line.startswith("R ")]
    reads = [line.split() for line in lines if line.startswith("I ")]
    assert len(roots)==12 and lines[0].startswith("edges 16384 ")
    assert [int(row.split()[6]) for row in roots[6:10]]==[128,576,1408,1536]
    assert all(int(row[-1])>0 for row in reads)
    return dict(edges=lines[0],roots=roots,trace=hashlib.sha256(ref).hexdigest(),
                events=len(lines),reports=len(reads),between=sum(int(r[3])%64!=0 for r in reads))


def fixtures(dst):
    tests = (HERE/"threshold_cases.c").read_text()
    tests = edit(tests,"#include \"engine_unity.c\"","""#include "engine_unity.c"
static void position_count(uint32_t n)
{
#if PULSE_BYTE
    g_ctx.nodes=n&~63u;
    pulse_phase=PULSE_DOWN ? 64-(n&63) : 4*(n&63);
#else
    g_ctx.nodes=n;
#endif
}""")
    head,tail = tests.split("static int calls;")
    tail = edit(tail,"g_ctx.nodes=64-k;","position_count(64-k);")
    tail = edit(tail,"g_ctx.nodes=512-k;","position_count(512-k);")
    tail = edit(tail,"g_ctx.root_depth=3;","g_ctx.root_depth=3;\n    position_count(0);")
    (dst/"threshold_cases.c").write_text(head+"static int calls;"+tail.replace("g_ctx.nodes","READ_NODES()"))
    h = (HERE/"threshold_trace.h").read_text().replace("g_ctx.nodes","READ_NODES()")
    (dst/"threshold_trace.h").write_text(h)
    shutil.copyfile(HERE/"parcel_trace.h",dst/"parcel_trace.h")


def verify(a,r):
    assert r["inputs"]==pins(a)
    g = load(G)
    assert r["suites"]==g["suites"] and r["cases"]==g["cases"]
    assert all(len(bytes.fromhex(h))==32 for h in r["sources"].values())
    checks = r["callbacks"]
    assert len(checks["roots"])==12 and checks["between"]>0
    assert checks["edges"].startswith("edges 16384 ") and checks["events"]>checks["reports"]


def run(a):
    t = time.monotonic()
    output = DATA/f"{a}-trace.json"
    assert not output.exists() and not (DATA/"seal.json").exists() and sys.byteorder=="little"
    src,_ = checked(a)
    old.ref.short_roots.check(old.ref.fixtures())
    raw = dict(inputs=pins(a))
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        dst = Path(tmp)
        fixtures(dst)
        raw["callbacks"] = boundaries(src,dst)
        with patch.object(old,"CC",CC),patch.object(old,"HERE",dst):
            raw["cases"] = old.cases(src,dst)
            raw["sources"] = old.instrument(src,dst)
        raw["suites"] = {k:old.block(dst,k,v) for k,v in load(PREV)["suites"].items()}
    verify(a,raw)
    raw["seconds"] = round(time.monotonic()-t,3)
    save(output,raw)
    print(a,raw["callbacks"]["edges"],raw["callbacks"]["reports"],digest(output),raw["seconds"],"s")


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.argv[1] not in tuple(ARMS):
        raise SystemExit("pulse_trace.py G|B|D|Z with assertions")
    run(sys.argv[1])
