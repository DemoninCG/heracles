#!/usr/bin/env python3
"""D40. Recreate the logical D39 stream from different physical call frames."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import parcel_trace as ref
from threshold_build import (ARM, BASE, DATA, HERE, HOME, MARK, PREVIOUS, checked, checked_disk,
                             digest, edit, load, save)

EXTRA = "q_starts fused only_ab stop_ab stop_q checked_zero".split()
CC = ["gcc","-O3","-std=c99","-Wall","-Wextra","-Werror","-DTT_PROOF=2","-DFAST_PROOF"]


def pins(arm):
    paths = [Path(__file__),HERE/"threshold_cases.c",HERE/"threshold_trace.h",HERE/"parcel_trace.h",
             HERE/"parcel_trace.py",HERE/"short_roots.py",HOME/"trials/probe.c",HOME/"trials/proofcheck.h",
             DATA/f"{arm}.json",PREVIOUS/"B-trace.json"]
    return {str(p.relative_to(HOME)):digest(p) for p in paths}


def cases(src,dst):
    subprocess.run([*CC,"-I",src/"heracles/engine",HERE/"threshold_cases.c","-o",dst/"cases"],check=True)
    result = subprocess.check_output([dst/"cases"],text=True).splitlines()
    assert len(result)==14
    return result


def instrument(src,dst):
    eng = dst/"engine"
    shutil.copytree(src/"heracles/engine",eng)
    shutil.copyfile(HOME/"trials/proofcheck.h",eng/"proofcheck.h")
    f = eng/"tt.c"
    t = edit(f.read_text(),"void tt_store(",(HERE/"parcel_trace.h").read_text()+"\nvoid tt_store(")
    m = "| (flag & 3u));"
    f.write_text(edit(t,m,m+"\n    publish(slot,ply);"))
    f = eng/"search.c"
    t = edit(f.read_text(),MARK,(HERE/"threshold_trace.h").read_text())
    m = "static S_NOINLINE void check_time_slow(void)\n{"
    t = edit(t,m,m+"\n    event(4,0,g_ctx.nodes,0,0,0,0);")
    f.write_text(edit(t,"    TRACE(clear_leaf(ply);)","    ++q_starts;\n    TRACE(clear_leaf(ply);)"))
    p = dst/"probe.c"
    t = edit((HOME/"trials/probe.c").read_text(),"    board_init_tables();","""    assert(argc==3);
    parcel_file=fopen(argv[2],"wbx");
    assert(parcel_file);
    board_init_tables();""")
    p.write_text(edit(t,"    audit_report();","""    assert(!fclose(parcel_file));
    for (int i=0; i<6; ++i) fprintf(stderr,"%u%c",parcel_counts[i],i==5?'\\n':' ');
    fprintf(stderr,"%u %u %u %u %u %u\\n",q_starts,fused,only_ab,stop_ab,stop_q,checked_zero);
    audit_report();"""))
    subprocess.run([*CC,"-DAUDIT_PROOF","-I",eng,p,"-o",dst/"observe"],check=True)
    return {f.name:digest(f) for f in (p,eng/"tt.c",eng/"search.c",eng/"proofcheck.h")}


def block(dst,name,expected):
    case = ref.fixtures()[name]
    path = dst/name
    r = subprocess.run([dst/"observe",str(case["nodes"]),path],text=True,
                       capture_output=True,input="\n".join(case["lines"])+"\n")
    if r.returncode:
        raise RuntimeError(r.stderr[-800:])
    counts,extra,*footer = r.stderr.splitlines()
    with path.open("rb") as f:
        stream = hashlib.file_digest(f,"sha256").hexdigest()
    record = dict(lines=r.stdout.splitlines(),work=sum(int(x.split()[-1]) for x in r.stdout.splitlines()),
                  bytes=path.stat().st_size,stream=stream,footer=footer,
                  counts=dict(zip(ref.COUNTS,map(int,counts.split()),strict=True)))
    ref.check_block(name,record)
    assert record==expected,(name,[k for k in expected if expected[k]!=record[k]])
    path.unlink()
    return dict(stream=stream,**dict(zip(EXTRA,map(int,extra.split()),strict=True)))


def verify(arm,r):
    assert pins(arm)==r["inputs"]
    original = load(PREVIOUS/"B-trace.json")["suites"]
    assert r["suites"].keys()==original.keys() and len(r["cases"])==14
    for s,x in r["suites"].items():
        assert x["stream"]==original[s]["stream"] and x["q_starts"]==original[s]["counts"]["q"]
        assert x["checked_zero"]>0
        if arm=="W":
            assert not any(x[k] for k in EXTRA[1:5])
        else:
            assert 0<x["only_ab"]<x["fused"] and x["fused"]-x["only_ab"]<=x["q_starts"]
    if arm!="W":
        assert all(sum(x[k] for x in r["suites"].values())>0 for k in ("stop_ab","stop_q"))


def run(arm):
    t0 = time.monotonic()
    path = DATA/f"{arm}-trace.json"
    assert not path.exists() and sys.byteorder=="little" and checked_disk()[0]==BASE
    ref.short_roots.check(ref.fixtures())
    src,_ = checked(arm)
    original = load(PREVIOUS/"B-trace.json")["suites"]
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        dst = Path(tmp)
        tests = cases(BASE,dst)
        assert cases(src,dst)==tests
        sources = instrument(src,dst)
        suites = {k:block(dst,k,v) for k,v in original.items()}
    r = dict(inputs=pins(arm),sources=sources,suites=suites,cases=tests,seconds=round(time.monotonic()-t0,3))
    verify(arm,r)
    save(path,r)
    print(arm,suites,r["seconds"],"s")


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.argv[1] not in ARM:
        raise SystemExit("use threshold_trace.py C|W|G|SF with assertions")
    run(sys.argv[1])
