#!/usr/bin/env python3
"""D54. Split inherited table readers, capture sparse fixtures and replay in isolation."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import io
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time

import inherit as old
from inherit import CC, HERE, HOME, PILOT, answer, checked, digest, load, save, stop
from census import edit

LOCK = PILOT/"relay.md"
DATA = PILOT/"relay"
PRIOR = old.DATA/"result.json"
PACK = DATA/"pack.gz"
STAGES = ("collect","replay","plain")
HEADER = 5+3*16384
LIMIT = 420_000_000


def sha(b):
    return hashlib.sha256(b).hexdigest()


def pins():
    assert digest(LOCK)=="b20e13f11ddd6ac16f3e049b77c345f62d718fca85fa2af29c6ab251b2f335e2"
    assert digest(PRIOR)=="94efc83c1010a0dd50f26ba4fe396695b70437c45806771f80820a7ad7b425d2"
    d = load(PRIOR)
    assert d["study"]=="T" and d["require_full"] and d["capture"]==digest(old.RECORD)
    assert d["lines"]==digest(old.OUT) and load(old.RECORD)["inputs"]==old.pins()
    assert sha(load(old.RECORD)["source"].encode())==old.pace.BUILD
    files = [LOCK,PRIOR,old.RECORD,old.OUT,Path(__file__),HERE/"relay.c",HERE/"relay.h",
             HERE/"census.py",HERE/"inherit_score.py"]
    return {str(f.relative_to(HOME)):digest(f) for f in files}


def build(tmp,plain):
    src,_ = checked("Y")
    assert (src/"manifest.json").read_text()==load(old.RECORD)["source"]
    assert all(digest(src/f)==h for f,h in load(src/"manifest.json")["source"].items())
    original = src/"heracles/engine"
    if plain:
        eng = original
    else:
        eng = tmp/"engine"
        shutil.copytree(original,eng)
        f = eng/"search.c"
        s = edit(f.read_text(),"static SearchCtx g_ctx;",'static SearchCtx g_ctx;\n#include "relay.h"')
        assert s.count("tt_probe(")==3 and s.count("tt_store(")==4
        s = edit(s,"tte = tt_probe(b->hash, b->hash_hi);\n    if (tte) tt_move = tte->move;",
                 "tte = relay_read(b,&tt_move);")
        s = edit(s,"tte = tt_probe(b->hash, b->hash_hi);\n    if (tte) {\n        tt_move = tte->move;",
                 "tte = relay_read(b,&tt_move);\n    if (tte) {")
        s = edit(s,"""TTEntry *tte = tt_probe(b->hash, b->hash_hi);
            if (tte && tte->move != MV_NONE) {
                res->ponder_move = tte->move;
            }""","relay_read(b,&res->ponder_move);")
        assert "tte->move" not in s and "tt_probe(" not in s
        f.write_text(s.replace("tt_store(","relay_write("))
    exe = tmp/"test"
    flags = CC+(["-DPLAIN"] if plain else [])
    subprocess.run([*flags,"-I",eng,"-I",HERE,HERE/"relay.c","-o",exe],check=True)
    return dict(flags=flags,search=digest(eng/"search.c"),binary=digest(exe))


def cases():
    lines = iter(gzip.decompress(old.OUT.read_bytes()).decode().splitlines())
    for cv,p in zip(old.cases(),load(PRIOR)["rows"],strict=True):
        idx,color,ply,moves,legal,turns = cv
        assert (idx,color,ply)==(p["idx"],p["black"],p["ply"])
        warm = []
        for side in (0,1):
            warm.extend(next(lines) for _ in range(len(legal)-1))
            if side:
                assert next(lines)=="# "+" ".join(map(str,p["states"]))
            next(lines)  # chronological target, already checked by D53
        for _ in range(p["searches"]["cold"]+p["searches"]["last"]):
            next(lines)
        pure = [next(lines) for _ in range(8)]
        assert [x.split()[-4] for x in pure]==p["cells"]
        yield cv,p,warm,pure
    assert next(lines)=="TOTAL 211997085" and next(lines,None) is None


def plan(case,stage):
    (_,_,ply,moves,legal,turns),_,warm,pure = case
    commands,tests = [],[]
    def query(k,t,ref):
        n,d = stop(t)
        commands.append(f"? {n} {d}")
        tests.append((k,n,d,ref))
    if stage=="collect":
        refs = iter(warm)
        for side,t in enumerate(turns):
            commands.append("!")
            for k,m in enumerate(moves):
                if k in legal:
                    query(k,t[k-10],next(refs))
                commands.append("+"+m)
            commands.append("@"+str(side))
        assert next(refs,None) is None
    else:
        commands = ["!",*("+"+m for m in moves),"*"]
    for mask in ((0,15) if stage=="plain" else range(16)):
        commands.append("="+str(mask))
        query(ply-1,turns[mask>>3][-1],pure[mask>>1] if mask%4 in (0,3) else None)
    return ("\n".join(commands)+"\n").encode(),tests


def packs(data,records):
    f = io.BytesIO(data)
    for r in records:
        pos = f.tell()
        for n in r["sizes"]:
            size,age = struct.unpack("<IB",f.read(5))
            assert size==n and age==r["age"]<63 and len(f.read(HEADER-5))==HEADER-5
            last = -1
            for _ in range(size):
                k,a,b = struct.unpack("<H12s12s",f.read(26))
                assert k>last and a[9]&3 and 1<=a[9]>>2<=age
                assert (b==bytes(12) or
                        (b[9]&3 and 1<=b[9]>>2<=age and a[:4]!=b[:4]))
                last = k
        block = data[pos:f.tell()]
        assert sha(block)==r["pack"]
        yield block
    assert not f.read()


def verify(r,case,stage,original=None):
    (_,_,ply,_,legal,_),p,_,_ = case
    commands,tests = plan(case,stage)
    assert r["commands"]==sha(commands) and r["code"]==0 and r["error"]==""
    assert r["age"]==p["states"][0] and len(bytes.fromhex(r["pack"]))==32
    lines = iter(r["lines"])
    cells = []
    work = warm = events = 0
    for k,n,d,ref in tests:
        if k==ply-1 and not cells and stage=="collect":
            assert next(lines)=="# "+" ".join(map(str,p["states"]))
        line = next(lines)
        _,_,depth,nodes = answer(line,legal[k],n or old.LIMIT-1)
        assert not d or depth<=d
        if ref is not None:
            assert line==ref
        work+=nodes
        tag,hint,*stats = next(lines).split()
        assert tag=="A" and len(hint)==4 and 0<=int(hint,16)<65536
        if k<ply-1:
            assert not stats
            warm+=nodes
            continue
        stats = list(map(int,stats))
        if stage=="plain":
            assert not stats
        else:
            reads,writes,raw,hints,bounds = stats
            assert 0<=writes<=reads<=nodes+1 and 0<=max(hints,bounds)<=raw<=reads
            assert min(hints,bounds)>=0
            events+=reads+writes
        cells.append((line,hint,stats))
    assert r["warm"]==warm and r["count"]==work
    if stage=="plain":
        assert r["trace"] is None and r["bytes"]==0 and len(cells)==2
    else:
        assert len(bytes.fromhex(r["trace"]))==32 and r["bytes"]==32*events
        assert len(cells)==16
        for i in range(2):
            tag,side,touched,needed,hits = next(lines).split()
            assert tag=="P" and int(side)==i and 0<=int(hits)<=int(needed)<=int(touched)<=65536
            assert [int(touched),int(needed),int(hits)]==[r["touched"],r["sizes"][i],r["hits"][i]]
        for m,cell in enumerate(cells):
            equal = (not cell[2][3],not cell[2][4],not any(p["states"][2:]),
                     p["stops"][0]==p["stops"][1])
            for bit,same in enumerate(equal):
                if same:
                    assert cell==cells[m^(1<<bit)]
            assert p["states"][1] or not cell[2][2]
    assert next(lines)==f"TOTAL {work}" and next(lines,None) is None
    if original:
        assert r["pack"]==original["pack"]
        if stage=="plain":
            for cell,i in zip(cells,(0,15),strict=True):
                assert cell[:2]==original["cells"][i][:2]
        else:
            assert cells==original["cells"] and original["trace"]==r["trace"]
    return dict(cells=cells,count=work,warm=warm,pack=r["pack"],trace=r["trace"])


def launch(tmp,i,case,stage,block):
    cmd,_ = plan(case,stage)
    f = tmp/f"{i}.bin"
    trace = tmp/f"{i}.raw"
    if block:
        f.write_bytes(block)
    proc = subprocess.run([tmp/"test",stage,f,trace],input=cmd,capture_output=True)
    raw = f.read_bytes() if f.exists() else b""
    lines = proc.stdout.decode().splitlines()
    r = dict(commands=sha(cmd),pack=sha(raw),code=proc.returncode,error=proc.stderr.decode(),
             lines=lines,age=case[1]["states"][0],trace=None,bytes=0)
    if trace.exists():
        with trace.open("rb") as stream:
            r.update(trace=hashlib.file_digest(stream,"sha256").hexdigest(),bytes=trace.stat().st_size)
        trace.unlink()
    if not proc.returncode:
        r["count"] = int(lines[-1].split()[-1])
        warms = len(case[2]) if stage=="collect" else 0
        r["warm"] = sum(int(x.split()[-1]) for x in lines[:2*warms:2])
        if stage!="plain":
            a,b = (list(map(int,z.split()[2:])) for z in lines[-3:-1])
            r.update(touched=a[0],sizes=[a[1],b[1]],hits=[a[2],b[2]])
    return r,raw


def stage_file(stage):
    return DATA/(stage+".json")


def read(stage,cs,prev):
    rec = load(stage_file(stage))
    assert rec["inputs"]==pins() and rec["pack"]==digest(PACK) and rec["stage"]==stage
    assert rec["earlier"]=={k:digest(stage_file(k)) for k in prev}
    assert rec["build"]["flags"]==CC+(["-DPLAIN"] if stage=="plain" else [])
    if stage=="plain":
        assert rec["build"]["search"]==json.loads(load(old.RECORD)["source"])["source"]["heracles/engine/search.c"]
    elif stage=="replay":
        assert rec["build"]==load(stage_file("collect"))["build"]
    if stage=="collect":
        assert len(list(packs(gzip.decompress(PACK.read_bytes()),rec["records"])))==64
    rows = [verify(r,c,stage,prev["collect"][i] if prev else None)
            for i,(r,c) in enumerate(zip(rec["records"],cs,strict=True))]
    assert sum(r["count"] for r in rows)==rec["count"]
    if stage=="collect":
        assert sum(r["warm"] for r in rows)==86460114
    if stage=="plain":
        assert rec["count"]==13965237
    return rows


def run(stage,cs,prev):
    start = time.monotonic()
    assert sys.byteorder=="little" and list(prev)==list(STAGES[:STAGES.index(stage)])
    if stage=="collect":
        DATA.mkdir(exist_ok=False)
        blocks = [None]*64
    else:
        blocks = list(packs(gzip.decompress(PACK.read_bytes()),load(stage_file("collect"))["records"]))
    assert not stage_file(stage).exists()
    spent = sum(r["count"] for rows in prev.values() for r in rows)
    inputs = pins()
    records,out = [],[]
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as name, ThreadPoolExecutor(4) as pool:
        tmp = Path(name)
        version = build(tmp,stage=="plain")
        while len(records)<len(cs):
            jobs = []
            cap = spent
            for i in range(len(records),min(len(cs),len(records)+4)):
                bound = sum(n or old.LIMIT for _,n,_,_ in plan(cs[i],stage)[1])
                if cap+bound>LIMIT:
                    break
                cap+=bound
                jobs.append(pool.submit(launch,tmp,i,cs[i],stage,blocks[i]))
            assert jobs
            first = len(records)
            for job in jobs:
                r,block = job.result()
                records.append(r)
                out.append(block)
            try:
                for i in range(first,len(records)):
                    verify(records[i],cs[i],stage,prev["collect"][i] if prev else None)
                    spent+=records[i]["count"]
                assert spent<=cap
            except Exception:
                save(DATA/(stage+"-failure.json"),dict(inputs=inputs,build=version,records=records))
                with (DATA/(stage+"-failure.gz")).open("xb") as f:
                    f.write(gzip.compress(b"".join(out),mtime=0))
                raise
    if stage=="collect":
        data = b"".join(out)
        assert list(packs(data,records))==out
        with PACK.open("xb") as f:
            f.write(gzip.compress(data,mtime=0))
    rec = dict(inputs=inputs,stage=stage,earlier={k:digest(stage_file(k)) for k in prev},
               build=version,pack=digest(PACK),records=records,count=sum(r["count"] for r in records),
               seconds=round(time.monotonic()-start,3))
    save(stage_file(stage),rec)


def stages(target=None):
    cs = list(cases())
    assert len(cs)==64
    prev = {}
    for stage in STAGES:
        if stage==target:
            run(stage,cs,prev)
        prev[stage] = read(stage,cs,prev)
        assert sum(r["count"] for rows in prev.values() for r in rows)<=LIMIT
        if stage==target:
            break
    return prev


if __name__=="__main__":
    if not __debug__ or len(sys.argv)>2 or (sys.argv[1:] and sys.argv[1] not in STAGES):
        raise SystemExit("relay.py [collect|replay|plain] with assertions")
    for stage in stages(*sys.argv[1:]):
        rec = load(stage_file(stage))
        print(stage,rec["count"],rec["seconds"],"s",digest(stage_file(stage)),rec["pack"])
