"""Collect R13–14 evidence and seal only after an independent clean read."""
from pathlib import Path
import os
import shutil
import subprocess as sp
import sys
import tempfile
from zipfile import ZipFile, ZipInfo

from disks import ARMS, FROZEN, H, HERE, OUT, REPLY, digest, inspect, lab, load, path, save, scope

ROOT=H.parent
LIST=HERE/"SHA256SUMS"


def collect(ids):
    scope()
    for pid in ids:
        src=lab.WORK/"thermal"/f"heracles-recursive-job-{int(pid)}.scope.tsv"
        assert not scope().endswith(src.stem)
        dest=OUT/f"thermal-{pid}.tsv"
        if not dest.exists():
            shutil.copyfile(src,dest)
        assert digest(src)==digest(dest)
    linked={}
    for k in ARMS:
        folder=path(k)
        image=(folder/"mac.dsk").read_bytes()
        build=folder/"heracles/build/cmake"
        record=load(OUT/(k+"-disk.json"))
        del record["inputs"]
        assert inspect(k)==record
        linked[k]=dict(manifest=(folder/"manifest.json").read_text(),
                       flags=(build/"CMakeFiles/Heracles.dir/flags.make").read_text(),
                       startup=image[91:91+image[90]].decode(),size=len(image),
                       block=int.from_bytes(image[1044:1048],"big"),
                       available=int.from_bytes(image[1058:1060],"big"))
    dest=OUT/"linked.json"
    if not dest.exists():
        save(dest,linked)
    assert load(dest)==linked
    for src in [lab.WORK/"cost"/"reach.c",*(lab.WORK/"cost"/(k+"-host.c")
                for k in ARMS if k not in ("X","scale"))]:
        dest=OUT/src.name
        if not dest.exists():
            shutil.copyfile(src,dest)
        assert digest(src)==digest(dest)


def inputs():
    yield from (f for f in HERE.iterdir() if f.suffix in (".py",".md",".h"))
    yield from (f for f in OUT.iterdir() if f.is_file())
    yield from (H/s for s in ("trials/probe.c","trials/build.py","match/mac_driver.py",
                              "recursive/evidence/check.json.gz","recursive/control/thermal.py",
                              "recursive/control/common.py","recursive/control/study.py","recursive/lab.py"))
    yield from (REPLY/s for s in ("SHA256SUMS","verify.py","base.py","collect.py","duel.h","R10.md","R11.md","R12.md","README.md"))
    yield from (FROZEN/s for s in ("build.json","turns.json.gz","bounds.json.gz","X01-search.c",
                                   "always.patch","joint.patch","bounded-always.patch","bounded-joint.patch",
                                   "reduce.patch","scale.patch","check.json.gz","collect.c","witnesses.json"))


def seal(dest):
    scope()
    files=sorted(inputs())
    assert len(set(files))==len(files)
    assert all(p.is_relative_to(ROOT) and p.resolve()==p for p in files)
    raw="".join(f"{digest(p)}  {os.path.relpath(p,HERE)}\n" for p in files)
    if LIST.exists():
        assert LIST.read_text()==raw
    assert not dest.exists()
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as folder:
        root=Path(folder)
        zpath=root/"records.zip"
        with ZipFile(zpath,"x") as z:
            for p in files:
                z.writestr(ZipInfo(str(p.relative_to(ROOT))),p.read_bytes())
            z.writestr(ZipInfo(str(LIST.relative_to(ROOT))),raw.encode())
        with ZipFile(zpath) as z:
            z.extractall(root)
        sp.run([sys.executable,"-B","audit.py"],cwd=root/HERE.relative_to(ROOT),check=True)
        if not LIST.exists():
            with LIST.open("x") as f:
                f.write(raw)
        with dest.open("xb") as out,zpath.open("rb") as src:
            shutil.copyfileobj(src,out)
        assert digest(dest)==digest(zpath)
    print(len(files),digest(LIST),dest.stat().st_size,digest(dest))


if __name__=="__main__":
    if sys.argv[1]=="collect":
        collect(sys.argv[2:])
    else:
        seal(Path(sys.argv[1]))
