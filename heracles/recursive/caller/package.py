"""Collect finished logs and generated probes, then publish only after a clean read."""
from pathlib import Path
import os
import shutil
import statistics
import subprocess as sp
import sys
import tempfile
from zipfile import ZipFile, ZipInfo

from paths import DEPTH, HERE, OUT, WORK, digest, lab
from limit import gentle

ROOT=lab.HERE.parents[1]
INDEX=HERE/"SHA256SUMS"


def collect(ids):
    def keep(src,name):
        dest=OUT/name
        if not dest.exists():
            with dest.open("xb") as f,src.open("rb") as g:
                shutil.copyfileobj(g,f)
        assert digest(src)==digest(dest)
    for name in ("caller.c","whole.c","reverse.c"):
        keep(WORK/name,name)
    for pid in ids:
        group=f"heracles-recursive-job-{int(pid)}.scope"
        assert group not in Path("/proc/self/cgroup").read_text()
        keep(lab.WORK/"thermal"/(group+".tsv"),f"thermal-{pid}.tsv")
    temps=[]
    pauses=0
    for p in sorted(OUT.glob("thermal-*.tsv")):
        active=False
        for row in p.read_text().splitlines():
            _,value,status=row.split()
            if value!="None":
                temps.append(int(value))
            pauses+=active and status=="cooling"
            active=status=="running"
    print(len(temps),pauses,sum(x>=80000 for x in temps),statistics.mean(temps),max(temps))


def inputs():
    yield from (p for p in HERE.iterdir() if p.suffix in (".md",".h",".py",".pgn"))
    yield from OUT.iterdir()
    yield from (lab.HERE/p for p in (
        "ORIGIN.md","lab.py","R01.md","trace.c","cool.py","control/common.py","control/study.py",
        "control/thermal.py","cost/guarded_podman.py","reply/verify.py","reply/base.py",
        "reply/evidence/X01-search.c","reply/evidence/build.json","state/SHA256SUMS",
        "state/audit.py","state/automata.py","state/encode.py","state/policy.py",
        "state/inputs.py","state/evidence/byte.h","state/evidence/machines.json",
        "depth/SHA256SUMS","depth/README.md","depth/R17.md","depth/R18.md","depth/R19.md",
        "depth/branch.h","depth/depth_io.py","depth/budget.py","depth/verify_depth.py",
        "depth/evidence/depth.c","depth/evidence/policies.json"))
    for split in lab.SPLITS:
        for base in (lab.HERE,lab.HERE/"state",DEPTH):
            yield base/"evidence"/(split+".json.gz")


def publish(dest):
    files=sorted(inputs())
    assert len(files)==len(set(files)) and not dest.exists()
    assert all(p.is_file() and p.is_relative_to(ROOT) and p.resolve()==p for p in files)
    listing="".join(f"{digest(p)}  {os.path.relpath(p,HERE)}\n" for p in files)
    if INDEX.exists():
        assert INDEX.read_text()==listing
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as directory:
        root=Path(directory)
        path=root/"study.zip"
        with ZipFile(path,"x") as z:
            for p in files:
                z.writestr(ZipInfo(str(p.relative_to(ROOT))),p.read_bytes())
            z.writestr(ZipInfo(str(INDEX.relative_to(ROOT))),listing.encode())
        with ZipFile(path) as z:
            z.extractall(root)
        sp.run([sys.executable,"-B","-u","check.py"],cwd=root/HERE.relative_to(ROOT),check=True)
        if not INDEX.exists():
            with INDEX.open("x") as f:
                f.write(listing)
        with dest.open("xb") as out,path.open("rb") as src:
            shutil.copyfileobj(src,out)
        assert digest(dest)==digest(path)
    print(len(files),digest(INDEX),dest.stat().st_size,digest(dest))


if __name__=="__main__":
    gentle()
    if sys.argv[1]=="collect":
        collect(sys.argv[2:])
    else:
        publish(Path(sys.argv[1]))
