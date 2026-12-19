"""R15–16. Gather exact generated sources and seal only after clean extraction."""
from collections import Counter
from pathlib import Path
import os
import shutil
import statistics
import subprocess as sp
import sys
import tempfile
from zipfile import ZipFile, ZipInfo

from inputs import COST, HERE, OUT, REPLY, WORK, digest, guard, lab, load, scope

H=lab.HERE.parent
ROOT=H.parent
INVENTORY=HERE/"SHA256SUMS"


def collect(pids):
    guard()
    def copy(src,dest):
        if not dest.exists():
            with dest.open("xb") as out,src.open("rb") as f:
                shutil.copyfileobj(f,out)
        assert digest(dest)==digest(src)
    for name in ("words","reuse","test-byte","standalone","feedback","byte-host"):
        copy(WORK/(name+".c"),OUT/(name+".c"))
    copy(WORK/"logical/search.c",OUT/"logical.c")
    image=load(OUT/"byte-disk.json")
    assert image["disk"]==digest(WORK/"byte/mac.dsk")
    assert image["manifest"]==(WORK/"byte/manifest.json").read_text()
    assert image["inputs"]["compact"]==digest(WORK/"byte/heracles/engine/search.c")
    for pid in pids:
        src=lab.WORK/"thermal"/f"heracles-recursive-job-{int(pid)}.scope.tsv"
        assert not scope().endswith(src.stem)
        copy(src,OUT/f"thermal-{pid}.tsv")
    hot=Counter()
    vals=[]
    for f in OUT.glob("thermal-*.tsv"):
        prev="cooling"
        for line in f.read_text().splitlines():
            _,v,state=line.split()
            if v!="None":
                vals.append(int(v))
                hot["held"]+=int(v)>=82000
            hot["paused"]+=prev=="running" and state=="cooling"
            prev=state
    print(len(vals),statistics.mean(vals),max(vals),hot)
    d=load(OUT/"optima.json.gz")
    print("strings",d["words"],"fit ties",*[d[k][:3680].count(min(d[k][:3680])) for k in ("action","value")])
    votes=Counter()
    for _,_,_,turns,solo in load(OUT/"feedback.json.gz")["rows"]:
        a,b,c=[t[0][0] for t in turns]
        votes[(a==b,a==c,b==c)]+=1
    print("X=D, X=B, D=B:",votes)
    collisions=Counter()
    for *_,offers in load(OUT/"reuse.json.gz")["rows"]:
        for v in offers:
            if v[6] and v[9]>0 and v[6]!=v[11] and (v[6]^v[11])&0x77==0:
                collisions["always"]+=1
                collisions["joint"]+=v[12]
    print("different move but same origin",collisions)


def inputs():
    yield from (p for p in HERE.iterdir() if p.suffix in (".py",".h",".md"))
    yield from (p for p in OUT.iterdir() if p.is_file())
    yield from (H/s for s in ("match/mac_driver.py","trials/build.py","trials/probe.c"))
    yield from (lab.HERE/s for s in ("SHA256SUMS","ORIGIN.md","R01.md","lab.py","trace.c",
                "control/thermal.py","control/study.py","control/common.py"))
    yield from (lab.DATA/(s+".json.gz") for s in lab.SPLITS)
    yield from (REPLY/s for s in ("SHA256SUMS","base.py","verify.py","R10.md","duel.h","README.md",
                "evidence/turns.json.gz","evidence/programs.json","evidence/X01-search.c",
                "evidence/reduce.patch","evidence/build.json"))
    yield from (COST/s for s in ("SHA256SUMS","bench.py","price_guest.py","disks.py","guarded_podman.py",
                "README.md","R13.md","evidence/X.json.gz","evidence/reduce.json.gz","evidence/X-disk.json",
                "evidence/reduce-disk.json","evidence/linked.json","evidence/prefixes.json"))


def seal(dest):
    guard()
    files=sorted(inputs())
    assert len(set(files))==len(files) and not dest.exists()
    assert all(p.is_relative_to(ROOT) and p.resolve()==p for p in files)
    raw="".join(f"{digest(p)}  {os.path.relpath(p,HERE)}\n" for p in files)
    if INVENTORY.exists():
        assert INVENTORY.read_text()==raw
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as temp:
        root=Path(temp)
        archive=root/"state.zip"
        with ZipFile(archive,"x") as z:
            for p in files:
                z.writestr(ZipInfo(str(p.relative_to(ROOT))),p.read_bytes())
            z.writestr(ZipInfo(str(INVENTORY.relative_to(ROOT))),raw.encode())
        with ZipFile(archive) as z:
            z.extractall(root)
        sp.run([sys.executable,"-B","-u","audit.py"],cwd=root/HERE.relative_to(ROOT),check=True)
        if not INVENTORY.exists():
            with INVENTORY.open("x") as stream:
                stream.write(raw)
        with dest.open("xb") as out,archive.open("rb") as src:
            shutil.copyfileobj(src,out)
        assert digest(dest)==digest(archive)
    print(len(files),digest(INVENTORY),dest.stat().st_size,digest(dest))


if __name__=="__main__":
    if sys.argv[1]=="collect":
        collect(sys.argv[2:])
    else:
        seal(Path(sys.argv[1]))
