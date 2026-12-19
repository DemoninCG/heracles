#!/usr/bin/env python3
"""D38. Follow ownership and projection back through actual imports, at fixed work."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np
import bridge
import short_roots
from bridge import BASE, HERE, OUT, PILOT, ROOT, SETS, digest, edit, fixtures, load, save

DATA = PILOT/"weft"
LOCK = PILOT/"weft.md"
REPAIR = PILOT/"weft-forced.md"
DIFF = PILOT/"pre-forced.diff"
DEPTHS = (1,3,5)
COUNTERS = "starts draws nulls edges reversible stores imports denied".split()
COUNTERS += [f"{k}{m}" for m in DEPTHS for k in ("pub","load","miss","collision")]
FIELDS = "start slot serial scan exactN exactI exactY allN allI allY bothI bothY".split()
FIELDS += [f"{k}{m}" for m in DEPTHS for k in ("owner","write","N","L","I","Y")]
FIELDS += ["ideal","actual","known"]


def pins():
    assert digest(LOCK)=="29ba1295f0466b48b9b38d11a3dba409672cadf3f02575ee03b88bfc959060dc"
    assert digest(REPAIR)=="410035eff8dc19f99f4c818a61146241c1253bc5c7c4901fdecdf7f14a8da869"
    assert digest(PILOT/"spool/result.json")=="b8edd4b46d3b82181441e90cab61564154d643fbce17ef576d94d79ac1d1baa9"
    assert load(PILOT/"spool/result.json")["retain"]
    assert digest(bridge.DATA/"result.json")=="66d3bee23c9e504962d6cbba65425d16f2d9585d3f5d78735e0b2457c15c9a55"
    files = [LOCK,REPAIR,DIFF,HERE/"short_roots.py",Path(__file__),HERE/"weft.h",HERE/"weft_score.py",PILOT/"spool/result.json",
             bridge.DATA/"result.json",bridge.DATA/"seal.json",PILOT/"joint/result.json"]
    return dict(parent=bridge.pins(),files={str(p.relative_to(HERE)):digest(p) for p in files})


def extend(eng):
    bridge.extend(eng)
    shutil.copyfile(HERE/"weft.h",eng/"weft.h")
    f = eng/"refusals.h"
    s = edit(f.read_text(),'#include "bridge.h"','#include "bridge.h"\n#include "weft.h"')
    f.write_text(edit(s,"r->kind=6;\n    }","r->kind=6;\n    }\n    weft_offer(r,b,e);"))
    f = eng/"tt.c"
    anchor = "| (flag & 3u));"
    f.write_text(edit(f.read_text(),anchor,anchor+"\n    weft_save(slot,ply);"))
    f = eng/"search.c"
    s = f.read_text()
    for mark,n,extra in [
        ("PROOF_START(ply);",3,"weft_start(ply);"),
        ("PROOF_TT(ply, tte);",3,"weft_load(ply,tte);"),
        ("tt_proof_draw(b, ply);",1,"weft_draw(ply);"),
        ("audit_null(ply);",1,"weft_null(ply);"),
        ("if (!tt_usable(tte, b)) {",1,"++toll.denied;"),
    ]:
        assert s.count(mark)==n
        s = s.replace(mark,mark+" "+extra)
    for cond in ("if (q_in_chk) ",""):
        mark = f"PROOF({cond}tt_proof_edge(b, ply, sc >= beta);)"
        s = edit(s,mark,mark+f"\n                {cond}weft_edge(b,ply,sc>=beta);")
    f.write_text(s)
    f = eng.parent/"probe.c"
    mark = '        fprintf(stderr,"R %u\\n",epoch);'
    f.write_text(edit(f.read_text(),mark,"        weft_report();\n"+mark))


def old_digest(name):
    old = bridge.DATA/f"{name}.gz"
    assert digest(old)==load(old.with_suffix(".json"))["events"]
    return hashlib.sha256(gzip.decompress(old.read_bytes())).hexdigest()


def observe(exe,meta,name):
    case = fixtures()[name]
    t = time.monotonic()
    proc = subprocess.run([exe,str(case["nodes"])],input=("\n".join(case["lines"])+"\n").encode(),
                          capture_output=True)
    seconds = round(time.monotonic()-t,3)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-900:])
    assert proc.stdout.decode().splitlines()==case["host"]
    old = hashlib.sha256()
    extra = bytearray()
    for line in proc.stderr.splitlines(keepends=True):
        if line.startswith((b"X ",b"Y ")):
            extra.extend(line)
        else:
            old.update(line)
    assert old.hexdigest()==old_digest(name)
    path = DATA/f"{name}.gz"
    with path.open("xb") as f:
        f.write(gzip.compress(extra,compresslevel=5,mtime=0))
    record = dict(inputs=pins(),sources=meta,binary=digest(exe),seconds=seconds,fields=FIELDS,
                  counters=COUNTERS,prior=old.hexdigest(),events=digest(path),lines=case["host"])
    if name=="transfer":
        record["seal"] = digest(DATA/"seal.json")
    save(path.with_suffix(".json"),record)
    print(name,seconds,"s",record["prior"],flush=True)


def collect(names):
    pins()
    short_roots.check(fixtures())
    if names==SETS[:2]:
        DATA.mkdir(exist_ok=False)
    else:
        assert names==SETS[2:] and (DATA/"seal.json").is_file() and not (DATA/"transfer.gz").exists()
    subprocess.run(["sha256sum","-c","--quiet","heracles/trials/golden/sources.sha256"],cwd=ROOT,check=True)
    bridge.verify(BASE.name,"SprintAD")
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        path = Path(tmp)
        bridge.instrument(BASE,path,extend)
        files = [path/"probe.c",*(path/"engine"/f for f in ("search.c","tt.c","proofcheck.h","refusals.h","bridge.h","weft.h"))]
        meta = {p.name:digest(p) for p in files}
        if names==SETS[2:]:
            assert meta==load(DATA/"ordinary.json")["sources"]
        with ThreadPoolExecutor(len(names)) as pool:
            list(pool.map(lambda n:observe(path/"observe",meta,n),names))


def read(name):
    record = DATA/f"{name}.json"
    rec = load(record)
    expected = pins()
    if rec["inputs"]["files"]["weft_data.py"]!=expected["files"]["weft_data.py"]:
        assert name in SETS[:2] and digest(record) in REPAIR.read_text()
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp)/"weft_data.py"
            shutil.copyfile(__file__,src)
            subprocess.run(["git","apply","-p0","--unidiff-zero",DIFF],cwd=tmp,check=True)
            assert digest(src) in REPAIR.read_text()
            expected["files"]["weft_data.py"] = digest(src)
        for f in (REPAIR,DIFF,HERE/"short_roots.py"):
            del expected["files"][str(f.relative_to(HERE))]
    assert rec["inputs"]==expected and rec["fields"]==FIELDS and rec["counters"]==COUNTERS
    forced = short_roots.check(fixtures())[name]
    assert rec["lines"]==fixtures()[name]["host"] and rec["prior"]==old_digest(name)
    assert rec["sources"]==load(DATA/"ordinary.json")["sources"]
    if name=="transfer":
        assert rec["seal"]==digest(DATA/"seal.json")
    path = DATA/f"{name}.gz"
    assert rec["events"]==digest(path)
    rows,_ = bridge.parse(name)
    with gzip.open(path,"rb") as src:
        for i,(r,line) in enumerate(zip(rows,rec["lines"],strict=True)):
            entries,history = [],[]
            for text in src:
                if text.startswith(b"Y "):
                    break
                assert text.startswith(b"X ")
                row,suffix = text[2:].split(b" :")
                entries.append(row)
                history.append(suffix)
            else:
                raise ValueError("missing tolls")
            bill = dict(zip(COUNTERS,map(int,text.split()[1:]),strict=True))
            extra = np.fromstring(b" ".join(entries),dtype=np.int64,sep=" ").reshape(len(entries),len(FIELDS))
            v = dict(zip(FIELDS,extra.T,strict=True))
            v["suffix"] = np.fromstring(b"".join(history),dtype=np.int64,sep=" ")
            x = dict(zip(bridge.COLUMNS,r.T,strict=True))
            n = int(line.split()[-1])
            masks = bridge.groups(x,n)
            multi = ((x["saved"]>0)&(x["saved"]<4096))|((x["saved"]>=8192)&(x["saved"]<61440))
            span = np.maximum(1,x["saved"]>>12)
            scope = masks["ab"]&~masks["virtual"]&multi&(x["target"]+span<100)&(x["stored_depth"]>=1)
            assert np.array_equal(x["start"][scope],v["start"])
            assert np.all((x["span"]==span)[scope]) and np.all((x["draw"]==0)[scope])
            assert bill["denied"]>=int(masks["ab"].sum())
            if i in forced:
                assert line==forced[i][1] and n==1 and not len(r) and not entries and not any(bill.values())
            else:
                assert bill["starts"]>=n>=bill["edges"]>=bill["reversible"]
            for key in ("end","stop","stored_depth","key","target","span","saved","bits"):
                v[key] = x[key][scope]
            v["wide"] = masks["W"][scope]
            yield n,bill,int(masks["ab"].sum()),v
        assert not src.read()


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in (["design"],["transfer"]):
        raise SystemExit("use weft_data.py design|transfer with assertions")
    if sys.argv[1]=="design":
        collect(SETS[:2])
    else:
        from weft_score import audit
        audit()
        collect(SETS[2:])
