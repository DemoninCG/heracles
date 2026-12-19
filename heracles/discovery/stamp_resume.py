#!/usr/bin/env python3
"""D55b. Reuse the first complete controls; fix only the snapshot loader."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time

import stamp
from stamp import DATA, HERE, HOME, PILOT, RAW, RESULT, digest, edit, load, relay, save

LOCK = PILOT/"stamp-resume.md"
FIRST = DATA/"failure.json"


def pins():
    assert digest(LOCK)=="2584ca619303ac3a79633a4ccf1b715771446628e8b66607ea26a33058afcc7b"
    assert digest(FIRST)=="cdece97103210f3e2530a57e0ff9c3bf72a3983b33faface10149550fdc6307f"
    old = load(FIRST)
    assert old["inputs"]==stamp.pins() and old["theorem"]==stamp.theorem()
    runs = old["observations"]
    assert list(runs)==["ordinary","late","transfer","0"]
    assert sum(int(l.split()[-1]) for r in runs.values() for l in r["lines"]
               if not l.startswith("A "))==22261808
    assert runs["0"]["mismatch"]==12 and runs["0"]["lines"][-2].endswith("f8g8 -209 12 143972")
    return {str(p.relative_to(HOME)):digest(p) for p in (Path(__file__),LOCK,FIRST)}


def build(dst):
    first = load(FIRST)
    original = stamp.build(dst)
    for k in ("manifest.json","probe.c","stamp_relay.h","search.c"):
        assert original[k]==first["build"][k]
    h = dst/"stamp_relay.h"
    s = edit(h.read_text(),"    /* saved[] starts zero in this new process. */",
             "    memset(s->tt,0,sizeof s->tt);")
    s = edit(s,"        last=k;\n    }","""        last=k;
    }
    unsigned filled=0;
    for (int k=0;k<65536;++k) filled+=!!TT_FLAG(&s->tt[k].e[0]);
    assert(filled==n);""")
    h.write_text(edit(s,"    if (!lim.max_nodes) lim.max_nodes=1048576;","""    unsigned expected;
    assert(sscanf(line,"? %*u %*d %u",&expected)==1);
    if (!lim.max_nodes) lim.max_nodes=expected+64;
    assert(lim.max_nodes<=expected+64);"""))
    c = dst/"resume.c"
    c.write_text(edit((HERE/"stamp.c").read_text(),"side==2 && fgetc","(side==1 || side==2) && fgetc"))
    exe = dst/"pairs"
    subprocess.run([*relay.CC,"-DPLAIN","-I",dst/"engine","-I",dst,"-I",HERE,c,"-o",exe],check=True)
    return {f.name:digest(f) for f in (c,h,exe,dst/"engine/search.c")}


def jobs():
    work = 22261808
    for name,cmd,block,refs,targets in stamp.jobs():
        if not targets:
            continue
        if name=="0":
            assert targets==[5,12]
            n = struct.unpack_from("<I",block)[0]
            split = relay.HEADER+26*n
            def indices(b):
                return {i for i, in struct.iter_unpack("<H24x",b[relay.HEADER:])}
            r,y = indices(block[:split]),indices(block[split:])
            assert (len(r),len(y),len(r-y))==(4599,6331,2255)
            block = block[split:]
            cmd = cmd[cmd.rindex(b"!\n"):]
            refs,targets = refs[7:],[5]
        lines = []
        it = iter(refs)
        for l in cmd.decode().splitlines():
            if l.startswith("?"):
                ref = next(it)
                nodes = int((ref[0] if isinstance(ref,list) else ref).split()[-1])
                work+=nodes
                l+=f" {nodes}"
            lines.append(l)
        assert next(it,None) is None
        yield name,("\n".join(lines)+"\n").encode(),block,refs,targets
    assert work==135857136


def join(job,r):
    stamp.verify(job,r)
    if job[0]!="0":
        return r
    old = load(FIRST)["observations"]["0"]
    for k in ("lines","cases","stats"):
        step = 2 if k=="lines" else 1
        assert r[k][:6*step]==old[k][7*step:13*step]
    left = old["stats"][:7]
    # The two unmodified records contain the actual stream digests. For
    # the combined logical job identify the ordered set of case digests.
    cases = old["cases"][:7]+r["cases"]
    return dict(r,stats=left+r["stats"],cases=cases,lines=old["lines"][:14]+r["lines"],
                trace=relay.sha(bytes.fromhex("".join(cases))),diff=old["diff"]+r["diff"],
                bytes=r["bytes"]+24*sum(v[0]+v[2] for v in left))


def collect():
    t = time.monotonic()
    assert not RAW.exists() and not RESULT.exists() and sys.byteorder=="little"
    rec = dict(inputs=pins(),observations={})
    todo = list(jobs())
    assert len(todo)==64
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp, ThreadPoolExecutor(4) as pool:
        dst = Path(tmp)
        rec["build"] = build(dst)
        for i in range(0,len(todo),4):
            batch = todo[i:i+4]
            tasks = [(j,pool.submit(stamp.execute,dst,j)) for j in batch]
            try:
                for j,f in tasks:
                    rec["observations"][j[0]] = f.result()
                for j in batch:
                    join(j,rec["observations"][j[0]])
            except Exception:
                rec["seconds"] = round(time.monotonic()-t,3)
                save(DATA/"resume-failure.json",rec)
                raise
    rec["seconds"] = round(time.monotonic()-t,3)
    save(RAW,rec)
    print(135857136,rec["seconds"],"s",digest(RAW))


def score():
    new = load(RAW)
    assert new["inputs"]==pins()
    old = load(FIRST)
    view = old["observations"]
    original = {k:relay.sha(cmd) for k,cmd,*_ in stamp.jobs()}
    for job,(k,r) in zip(jobs(),new["observations"].items(),strict=True):
        assert job[0]==k
        # Verify actual commands before presenting the combined cases
        # under D55's original names and stop instructions for scoring.
        view[k] = dict(join(job,r),input=original[k])
    summary = stamp.score(old)
    charge = summary["counts"]+143972+626600
    assert charge==135857136<136000000
    return dict(summary,charged=charge,incident=digest(FIRST),resume=digest(Path(__file__)))


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in ([],["collect"],["result"]):
        raise SystemExit("stamp_resume.py [collect|result] with assertions")
    if sys.argv[1:]==["collect"]:
        collect()
    else:
        t = time.monotonic()
        r = score()
        if sys.argv[1:]:
            save(RESULT,r)
        assert r==load(RESULT)
        print([(k,v["rate"],v["eligible"]) for k,v in r["suites"].items()])
        print([(v["both_pp"],v["way_pct"]) for v in r["halves"]])
        print({k:v for k,v in r.items() if k not in ("halves","pooled","warm","suites")})
        print(digest(RESULT),round(time.monotonic()-t,3),"s")
