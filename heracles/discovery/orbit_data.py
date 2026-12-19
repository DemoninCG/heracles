#!/usr/bin/env python3
"""D41. One fixed-tree pass; retain every short proof's full-key paths."""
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
import orbit_keys
import short_roots
import weft_data as prior
from bridge import BASE, HERE, OUT, PILOT, ROOT, SETS, digest, edit, fixtures, load, save
from orbit_keys import DATA

FIELDS = "start slot serial ply side rights root word known O D T grants".split()


def pins():
    paths = [Path(__file__),HERE/"orbit.h",HERE/"orbit_tree.h",DATA/"keys.json",
             HERE/"weft_data.py",HERE/"weft.h",HERE/"short_roots.py",HERE/"bridge.py",
             PILOT/"threshold/G-jit.json",PILOT/"weft/seal.json"]
    return dict(keys=orbit_keys.pins(),files={str(f.relative_to(HERE)):digest(f) for f in paths})


def extend(eng):
    prior.extend(eng)
    for name in ("orbit.h","orbit_tree.h","orbit_keys.h"):
        shutil.copyfile(HERE/name,eng/name)
    f = eng/"proofcheck.h"
    text = edit(f.read_text(),"static void audit_clear(",
                '#include "orbit_tree.h"\nstatic void audit_clear(')
    for anchor,code in (
        ("memset(audit_stack+p, 0, sizeof *audit_stack);","branch[p]=0;"),
        ("audit_stack[p] = *audit_slot(e);","branch[p]=roots[root_number(e)];"),
        ("*audit_slot(e) = audit_stack[p];","roots[root_number(e)]=branch[p];"),
        ("audit_stack[p] = audit_stack[p+1];","branch[p]=0; /* pass severs repetition prefix */"),
        ("if (cut) audit_clear(p);","add_branch(b,p);"),
    ):
        text = edit(text,anchor,anchor+"\n    "+code)
    f.write_text(text)
    f = eng/"weft.h"
    text = edit(f.read_text(),"static void weft_offer(",'#include "orbit.h"\nstatic void weft_offer(')
    mark = "    assert(n && both.n && both.i && both.y);"
    f.write_text(edit(text,mark,mark+"\n    orbit(r,b,e,span);"))
    f = eng.parent/"probe.c"
    text = edit(f.read_text(),"    board_init_tables();","""    assert(argc==3);
    orbit_file=fopen(argv[2],"wx");
    assert(orbit_file);
    board_init_tables();
    orbit_tables();""")
    mark = "        search_go(&b, &lim, &res);"
    text = edit(text,mark,'        root_rights=b.castle;\n'+mark+
                '\n        fprintf(orbit_file,"R %u %u\\n",epoch,allocated);')
    f.write_text(edit(text,"    audit_report();","    assert(!fclose(orbit_file));\n    audit_report();"))


def observe(exe,meta,name):
    case = fixtures()[name]
    start = time.monotonic()
    raw = exe.parent/name
    p = subprocess.run([exe,str(case["nodes"]),raw],capture_output=True,
                       input=("\n".join(case["lines"])+"\n").encode())
    seconds = round(time.monotonic()-start,3)
    if p.returncode:
        raise RuntimeError(p.stderr[-700:])
    assert p.stdout.decode().splitlines()==case["host"]
    a,b = hashlib.sha256(),hashlib.sha256()
    for line in p.stderr.splitlines(keepends=True):
        (b if line.startswith((b"X ",b"Y ")) else a).update(line)
    old = prior.DATA/f"{name}.json"
    assert a.hexdigest()==prior.old_digest(name)==load(old)["prior"]
    path = prior.DATA/f"{name}.gz"
    assert digest(path)==load(old)["events"]
    assert b.digest()==hashlib.sha256(gzip.decompress(path.read_bytes())).digest()
    dst = DATA/f"{name}.gz"
    with dst.open("xb") as out:
        out.write(gzip.compress(raw.read_bytes(),compresslevel=5,mtime=0))
    r = dict(inputs=pins(),sources=meta,exe=digest(exe),seconds=seconds,fields=FIELDS,
             previous=digest(old),D35=a.hexdigest(),D38=b.hexdigest(),events=digest(dst),
             lines=case["host"])
    if name=="transfer":
        r["seal"] = digest(DATA/"seal.json")
    save(dst.with_suffix(".json"),r)
    print(name,seconds,"s",dst.stat().st_size,"bytes",r["events"],flush=True)


def collect(names):
    assert all(not (DATA/f"{s}.gz").exists() for s in names)
    if names==SETS[2:]:
        from orbit_score import audit
        audit()
    else:
        assert names==SETS[:2] and not (DATA/"seal.json").exists()
    orbit_keys.read()
    short_roots.check(fixtures())
    subprocess.run(["sha256sum","-c","--quiet","heracles/trials/golden/sources.sha256"],cwd=ROOT,check=True)
    bridge.verify(BASE.name,"SprintAD")
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        dst = Path(tmp)
        bridge.instrument(BASE,dst,extend)
        files = [dst/"probe.c",*(dst/"engine"/f for f in ("search.c","tt.c","proofcheck.h",
                 "refusals.h","bridge.h","weft.h","orbit.h","orbit_tree.h","orbit_keys.h"))]
        meta = {f.name:digest(f) for f in files}
        if names==SETS[2:]:
            assert meta==load(DATA/"ordinary.json")["sources"]
        with ThreadPoolExecutor(len(names)) as pool:
            list(pool.map(lambda name:observe(dst/"observe",meta,name),names))


def read(name):
    r = load(DATA/f"{name}.json")
    assert r["inputs"]==pins() and r["fields"]==FIELDS
    assert r["sources"]==load(DATA/"ordinary.json")["sources"]
    old = prior.DATA/f"{name}.json"
    assert r["previous"]==digest(old) and r["lines"]==load(old)["lines"]
    assert r["D35"]==load(old)["prior"]
    assert r["D38"]==hashlib.sha256(gzip.decompress(old.with_suffix(".gz").read_bytes())).hexdigest()
    if name=="transfer":
        assert r["seal"]==digest(DATA/"seal.json")
    path = DATA/f"{name}.gz"
    assert digest(path)==r["events"]
    allocated = 0
    with gzip.open(path,"rb") as src:
        for i,(n,bill,ab,v) in enumerate(prior.read(name),1):
            head,hist,tree,hits = [],[],[],[]
            for line in src:
                if line.startswith(b"R "):
                    break
                left,edges,count = line.split(b" :")
                row = list(map(int,left.split()))
                head.append(row[:len(FIELDS)])
                hist.append(row[len(FIELDS):])
                tree.append(list(map(int,edges.split())))
                hits.append(int(count))
            else:
                raise ValueError("missing root")
            allocated += bill["reversible"]
            assert line.split()==[b"R",str(i).encode(),str(allocated).encode()]
            yield n,bill,ab,v,head,hist,tree,hits
        assert not src.read()


if __name__=="__main__":
    if not __debug__ or sys.argv[1:] not in (["design"],["transfer"]):
        raise SystemExit("use orbit_data.py design|transfer with assertions")
    collect(SETS[:2] if sys.argv[1]=="design" else SETS[2:])
