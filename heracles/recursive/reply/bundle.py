"""R10–12 evidence package. Verify in a clean extraction before publishing."""
from hashlib import sha256
from pathlib import Path
import gzip
import json
import os
import shutil
import subprocess as sp
import sys
import tempfile
from zipfile import ZipFile, ZipInfo

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
BUILD=HERE.parents[1]/"build/recursive"
LIST=HERE/"SHA256SUMS"
assert __debug__


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def inputs():
    yield from (p for p in HERE.iterdir() if p.suffix in {".py",".h",".c",".md",".pgn"})
    yield from (p for p in (HERE/"evidence").rglob("*") if p.is_file())
    old=HERE.parent/"control/SHA256SUMS"
    assert digest(old)=="dc718b8bad884568896ccc1eddf09b8a655fc1099468f532bb78b7187ea9db2f"
    yield old
    for text in old.read_text().splitlines():
        sha,name=text.split("  ",1)
        p=(old.parent/name).resolve()
        assert digest(p)==sha,name
        if name in ("thermal.py","study.py","common.py","../ORIGIN.md","../R01.md",
                    "../SHA256SUMS","../trace.c","../lab.py","../price.py",
                    "../evidence/fit.json.gz","../evidence/tune.json.gz","../evidence/check.json.gz"):
            yield p
    yield HERE.parents[1]/"discovery/round.py"


def logs(scope_ids):
    for n in scope_ids:
        source=BUILD/"thermal"/f"heracles-recursive-job-{int(n)}.scope.tsv"
        dest=HERE/"evidence"/f"thermal-{int(n)}.tsv"
        if not dest.exists():
            shutil.copyfile(source,dest)
        assert digest(dest)==digest(source)


def sources():
    folder=HERE/"evidence"
    r=json.loads(gzip.decompress((folder/"follow-check.json.gz").read_bytes()))
    pins=json.loads((folder/"build.json").read_text())["inputs"]
    for name,out,h in [("X/search.c","X01-search.c",pins["search.c"]),
                       ("collect.c","collect.c",r["collector"]),("follow.c","follow-driver.c",r["generated"])]:
        source=BUILD/"reply"/name
        assert digest(source)==h
        if not (folder/out).exists():
            shutil.copyfile(source,folder/out)
        assert digest(folder/out)==h


def package(out):
    files=sorted(inputs())
    assert len(files)==len(set(files))
    assert all(p.is_relative_to(ROOT) and p.resolve()==p for p in files)
    raw="".join(f"{digest(p)}  {os.path.relpath(p,HERE)}\n" for p in files)
    if LIST.exists():
        assert LIST.read_text()==raw
    assert not out.exists()
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        folder=Path(tmp)
        archive=folder/"records.zip"
        with ZipFile(archive,"x") as z:
            for p in files:
                z.writestr(ZipInfo(str(p.relative_to(ROOT))),p.read_bytes())
            z.writestr(ZipInfo(str(LIST.relative_to(ROOT))),raw.encode())
        with ZipFile(archive) as z:
            z.extractall(folder)
        sp.run([sys.executable,"-B","verify.py"],cwd=folder/HERE.relative_to(ROOT),check=True)
        if not LIST.exists():
            with LIST.open("x") as f:
                f.write(raw)
        shutil.copyfile(archive,out)
        assert digest(archive)==digest(out)
    print(len(files),"hashes;",digest(LIST),out.stat().st_size,digest(out))


if __name__=="__main__":
    if sys.argv[1]=="logs":
        logs(sys.argv[2:])
    elif sys.argv[1]=="sources":
        sources()
    else:
        package(Path(sys.argv[1]))
