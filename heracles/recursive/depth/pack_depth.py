"""R17–19. Preserve generated probes and logs; publish after a clean read only."""
from pathlib import Path
import os
import shutil
import statistics
import subprocess as sp
import sys
import tempfile
from zipfile import ZipFile, ZipInfo

from depth_io import HERE, OLD, OUT, STATE, WORK, digest, lab, load, pins, scope

H=lab.HERE.parent
ROOT=H.parent
COST=STATE.parent/"cost"
REPLY=STATE.parent/"reply"
LIST=HERE/"SHA256SUMS"


def collect(ids):
    pins()
    def copy(p,dest):
        if not dest.exists():
            with dest.open("xb") as out,p.open("rb") as src:
                shutil.copyfileobj(src,out)
        assert digest(p)==digest(dest)
    for name in ("test-depth.c","depth.c","on-policy.c","byte-player.c","byte-host.c","single.c"):
        copy(WORK/name,OUT/name)
    d=WORK/"joint-depth"
    disk=load(OUT/"guest-disk.json")
    assert digest(d/"mac.dsk")==disk["disk"] and (d/"manifest.json").read_text()==disk["manifest"]
    assert digest(d/"heracles/engine/search.c")==disk["inputs"]["compact"]
    assert digest(WORK/"logical/search.c")==disk["inputs"]["logical"]
    for pid in ids:
        log=lab.WORK/"thermal"/("heracles-recursive-job-%d.scope.tsv"%int(pid))
        assert not scope().endswith(log.stem)
        copy(log,OUT/f"thermal-{pid}.tsv")
    values=[]
    pauses=0
    for f in OUT.glob("thermal-*.tsv"):
        prev="cooling"
        for line in f.read_text().splitlines():
            _,x,mode=line.split()
            if x!="None":
                values.append(int(x))
            pauses+=prev=="running" and mode=="cooling"
            prev=mode
    print(len(values),pauses,sum(v>=82000 for v in values),statistics.mean(values),max(values))
    front=load(OUT/"fronts.json.gz")
    rows=front["optima"][:3680]
    best=max(r[0] for r in rows)
    print("strings",front["strings"],"ties at max corrections",sum(r[0]==best for r in rows),
          "max width",max(r[3] for r in rows))


def inputs():
    yield from (p for p in HERE.iterdir() if p.suffix in (".md",".h",".py",".c",".pgn"))
    yield from OUT.iterdir()
    yield from (H/f for f in ("match/mac_driver.py","trials/build.py","trials/probe.c"))
    yield from (lab.HERE/f for f in ("ORIGIN.md","R01.md","lab.py","trace.c","cool.py","control/thermal.py",
                                    "control/common.py","control/study.py"))
    yield from (lab.DATA/(split+".json.gz") for split in lab.SPLITS)
    yield from (STATE/f for f in ("SHA256SUMS","README.md","R15.md","R16.md","audit.py","automata.py",
                                 "inputs.py","encode.py","policy.py","record.py","words.h","linked.py"))
    yield from (OLD/f for f in ("words.c","machines.json","byte.h","logical.c","byte-disk.json",
                               "byte.json.gz","fit.json.gz","tune.json.gz","check.json.gz"))
    yield from (COST/f for f in ("SHA256SUMS","README.md","R13.md","bench.py","disks.py","guarded_podman.py",
                                "price_guest.py","evidence/prefixes.json","evidence/X-disk.json",
                                "evidence/reduce-disk.json","evidence/linked.json",
                                "evidence/X.json.gz","evidence/reduce.json.gz"))
    yield from (REPLY/f for f in ("SHA256SUMS","base.py","verify.py","sample.h","evidence/X01-search.c",
                                 "evidence/build.json","evidence/reduce.patch"))


def seal(dest):
    pins()
    files=sorted(inputs())
    assert len(files)==len(set(files)) and not dest.exists()
    assert all(p.is_relative_to(ROOT) and p.resolve()==p and p.is_file() for p in files)
    raw="".join(f"{digest(p)}  {os.path.relpath(p,HERE)}\n" for p in files)
    if LIST.exists():
        assert LIST.read_text()==raw
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as temp:
        root=Path(temp)
        path=root/"archive.zip"
        with ZipFile(path,"x") as z:
            for p in files:
                z.writestr(ZipInfo(str(p.relative_to(ROOT))),p.read_bytes())
            z.writestr(ZipInfo(str(LIST.relative_to(ROOT))),raw.encode())
        with ZipFile(path) as z:
            z.extractall(root)
        sp.run([sys.executable,"-u","-B","verify_depth.py"],cwd=root/HERE.relative_to(ROOT),check=True)
        if not LIST.exists():
            with LIST.open("x") as f:
                f.write(raw)
        with dest.open("xb") as out,path.open("rb") as src:
            shutil.copyfileobj(src,out)
        assert digest(dest)==digest(path)
    print(len(files),digest(LIST),dest.stat().st_size,digest(dest))


if __name__=="__main__":
    if sys.argv[1]=="collect":
        collect(sys.argv[2:])
    else:
        seal(Path(sys.argv[1]))
