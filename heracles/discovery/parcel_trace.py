#!/usr/bin/env python3
"""D39. Require all live recursive returns, score writes and time checks to agree."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import bridge
import short_roots
from owner import fixtures
from parcel_build import ARMS, DATA, HERE, HOME, PILOT, checked, digest, edit, load, save

COUNTS = "ab q stores keys poll nonempty".split()
BLOCKS = bridge.SETS


def pins(arm):
    paths = [HERE/"parcel_trace.h",Path(__file__),DATA/f"{arm}.json",HERE/"short_roots.py",
             HOME/"trials/proofcheck.h",HOME/"trials/probe.c",PILOT/"weft/result.json",
             PILOT/"weft/seal.json",HERE/"bridge.py",HERE/"owner.py"]
    paths += [bridge.DATA/f"{k}.json" for k in BLOCKS]
    return {str(p.relative_to(HOME)):digest(p) for p in paths}


def instrument(src,dst,base):
    eng = dst/"engine"
    shutil.copytree(src/"heracles/engine",eng)
    shutil.copyfile(HOME/"trials/proofcheck.h",eng/"proofcheck.h")
    shutil.copyfile(HERE/"parcel_trace.h",eng/"parcel_trace.h")
    path = eng/"tt.c"
    t = edit(path.read_text(),"void tt_store(",'#include "parcel_trace.h"\nvoid tt_store(')
    mark = "| (flag & 3u));"
    path.write_text(edit(t,mark,mark+"\n    publish(slot,ply);"))
    path = eng/"search.c"
    t = edit(path.read_text(),"static S_NOINLINE void check_time_slow(void)\n{",
             "static S_NOINLINE void check_time_slow(void)\n{\n    event(4,0,g_ctx.nodes,0,0,0,0);")
    for q in (0,1):
        name = ("qsearch" if base else "parcel_q") if q else "alphabeta"
        ret = "Score" if base else "Parcel"
        a = t.index(f"static {ret} {name}(")
        sig = t[a:t.index("\n{",a)]
        args = "b,alpha,beta,ply,q_in_chk" if q else "b,depth,alpha,beta,ply,allow_null,in_chk"
        inner = sig.replace(name+"(","inner_"+name+"(")
        values = "r,tt_proof[ply]" if base else "parcel_score(r),parcel_word(r,ply)"
        t = edit(t,sig+"\n{",f"""{inner};
{sig}
{{
    {ret} r = inner_{name}({args});
    returned({q},ply,g_ctx.nodes,{values},g_ctx.stopped);
    return r;
}}
{inner}
{{""")
    path.write_text(t)
    probe = dst/"probe.c"
    s = edit((HOME/"trials/probe.c").read_text(),"    board_init_tables();","""    assert(argc==3);
    parcel_file = fopen(argv[2],"wbx");
    assert(parcel_file);
    board_init_tables();""")
    probe.write_text(edit(s,"    audit_report();","""    assert(!fclose(parcel_file));
    for (int i=0; i<6; ++i) fprintf(stderr,"%u%c",parcel_counts[i], i==5?'\\n':' ');
    audit_report();"""))
    subprocess.run(["gcc","-O3","-std=c99","-Wall","-Wextra","-DTT_PROOF=2","-DFAST_PROOF",
                    "-DAUDIT_PROOF","-I",eng,probe,"-o",dst/"observe"],check=True)
    return {f.name:digest(f) for f in (probe,path,eng/"tt.c",eng/"parcel_trace.h",eng/"proofcheck.h")}


def check_block(name,record):
    case = fixtures()[name]
    n = [int(s.split()[-1]) for s in case["host"]]
    assert record["work"]==sum(n) and record["lines"]==case["host"]
    v = record["counts"]
    prior = load(PILOT/"weft"/("result.json" if name=="transfer" else "seal.json"))[name]
    assert v["ab"]+v["q"]==sum(n)-sum(x==1 for x in n)
    assert v["stores"]==v["keys"]==prior["bill"]["stores"] and 0<v["nonempty"]<=sum(n)
    assert v["poll"]==sum(x//64 for x in n)
    assert record["bytes"]==16*sum(v[k] for k in COUNTS[:-1])
    path = bridge.DATA/f"{name}.gz"
    assert digest(path)==load(path.with_suffix(".json"))["events"]
    assert record["footer"]==gzip.decompress(path.read_bytes()).decode().splitlines()[-8:]


def block(dst,name):
    case = fixtures()[name]
    trace = dst/name
    p = subprocess.run([dst/"observe",str(case["nodes"]),trace],capture_output=True,
                       input=("\n".join(case["lines"])+"\n").encode())
    if p.returncode:
        raise RuntimeError(p.stderr[-800:])
    counts,*footer = p.stderr.decode().splitlines()
    with trace.open("rb") as f:
        sha = hashlib.file_digest(f,"sha256").hexdigest()
    record = dict(lines=p.stdout.decode().splitlines(),footer=footer,work=sum(int(l.split()[-1]) for l in case["host"]),
                  counts=dict(zip(COUNTS,map(int,counts.split()),strict=True)),bytes=trace.stat().st_size,stream=sha)
    check_block(name,record)
    trace.unlink()
    return record


def run(arm):
    begin = time.monotonic()
    path = DATA/f"{arm}-trace.json"
    assert not path.exists() and sys.byteorder=="little"
    src,_ = checked(arm)
    short_roots.check(fixtures())
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        dst = Path(tmp)
        inputs = pins(arm)
        sources = instrument(src,dst,arm=="B")
        suites = {name:block(dst,name) for name in BLOCKS}
        if arm!="B":
            assert suites==load(DATA/"B-trace.json")["suites"]
        seconds = round(time.monotonic()-begin,3)
        save(path,dict(inputs=inputs,sources=sources,suites=suites,seconds=seconds))
    print(arm,{k:v["counts"] for k,v in suites.items()},seconds,"s",flush=True)


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([s] for s in (*ARMS,"all")):
        raise SystemExit("use parcel_trace.py B|M|L|P|H|all with assertions")
    if sys.argv[1]=="all":
        run("B")
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(run,ARMS[1:]))
    else:
        run(sys.argv[1])
