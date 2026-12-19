"""Keep experiment artifacts and publish an independently verified R24–25 archive."""
from pathlib import Path
import os
import shutil
import statistics
import subprocess as sp
import sys
import tempfile
from zipfile import ZipFile, ZipInfo

from local import CALLER, HERE, OUT, WORK, digest, lab, start

ROOT=HERE.parents[2]
INDEX=HERE/"SHA256SUMS"


def keep(src,name):
    dest=OUT/name
    if not dest.exists():
        with src.open("rb") as f,dest.open("xb") as g:
            shutil.copyfileobj(f,g)
    assert digest(src)==digest(dest)


def collect(ids):
    keep(WORK/"referee.c","referee.c")
    for pid in ids:
        name=f"heracles-recursive-job-{int(pid)}.scope"
        assert name not in Path("/proc/self/cgroup").read_text()
        keep(lab.WORK/"thermal"/(name+".tsv"),f"thermal-{pid}.tsv")
    temps=[]
    stops=0
    for log in OUT.glob("thermal-*.tsv"):
        running=False
        for row in log.read_text().splitlines():
            _,s,state=row.split()
            if s!="None":
                temps.append(int(s))
            stops+=running and state!="running"
            running=state=="running"
    print(len(temps),"samples",stops,"pauses",sum(t>=80000 for t in temps),"hot",
          statistics.mean(temps)/1000,max(temps)/1000,"C")


def inputs():
    yield from (p for p in HERE.iterdir() if p.suffix in (".py",".h",".md",".pgn"))
    yield from OUT.iterdir()
    yield CALLER/"SHA256SUMS"
    for row in (CALLER/"SHA256SUMS").read_text().splitlines():
        _,name=row.split("  ",1)
        path=(CALLER/name).resolve()
        if path.suffix in (".md",".c",".py",".h",".pgn") or path.name in ("models.json","policies.json"):
            yield path
        elif path.parent.parent.name!="depth" and path.name in {
                x+t for x in lab.SPLITS for t in ("-score.json",".json.gz")}:
            yield path


def publish(dest):
    files=sorted(inputs())
    assert not dest.exists() and len(set(files))==len(files)
    assert all(p.is_file() and p.resolve()==p and p.is_relative_to(ROOT) for p in files)
    listing="".join(digest(p)+"  "+os.path.relpath(p,HERE)+"\n" for p in files)
    if INDEX.exists():
        assert INDEX.read_text()==listing
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as folder:
        root=Path(folder)
        path=root/"study.zip"
        with ZipFile(path,"x") as z:
            for p in files:
                z.writestr(ZipInfo(str(p.relative_to(ROOT))),p.read_bytes())
            z.writestr(ZipInfo(str(INDEX.relative_to(ROOT))),listing.encode())
        with ZipFile(path) as z:
            z.extractall(root)
        sp.run([sys.executable,"-B","-u","audit.py"],cwd=root/HERE.relative_to(ROOT),check=True)
        if not INDEX.exists():
            with INDEX.open("x") as f:
                f.write(listing)
        with dest.open("xb") as f,path.open("rb") as g:
            shutil.copyfileobj(g,f)
        assert digest(dest)==digest(path)
    print(len(files),digest(INDEX),dest.stat().st_size,digest(dest))


if __name__=="__main__":
    start()
    if sys.argv[1]=="collect":
        collect(sys.argv[2:])
    else:
        publish(Path(sys.argv[1]))
