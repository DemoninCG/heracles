"""Seal the read-only evidence and pack it with the previous public inputs."""
from hashlib import sha256
from pathlib import Path
import os
import sys
from zipfile import ZipFile, ZipInfo

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
OLD=HERE.parent/"SHA256SUMS"
INVENTORY=HERE/"SHA256SUMS"
REVIEW=ROOT/"heracles/review/recursive"
assert __debug__


def inputs():
    yield from (p for p in HERE.iterdir() if p.suffix in {".py",".c",".h",".md",".pgn"})
    yield from (p for p in (HERE/"evidence").rglob("*") if p.is_file())
    yield ROOT/"docs/RECURSIVE_REVIEW.md"
    yield from (REVIEW/f for f in ("analysis.txt","analyze.py","jitter.c","run_jitter.py",
                                  "jitter-fit.json.gz","jitter-tune.json.gz"))
    yield OLD
    assert sha256(OLD.read_bytes()).hexdigest()=="abefd40892eea9dd07d4772d664ec7df83f3f22375286f2a61cdc2416ffa45b5"
    for line in OLD.read_text().splitlines():
        expected,path=line.split("  ",1)
        p=OLD.parent/path
        assert sha256(p.read_bytes()).hexdigest()==expected
        yield p


def bundle(output):
    files=sorted(inputs())
    assert len(files)==len(set(files))
    for name in ("fresh-result.json","precision.json","transfer-result.json","exposure.json",
                 "history.json","public.json.gz","reuse.json","shared.json","thermal-live.tsv",
                 "reads-synth.json.gz","reads-L.json.gz","reads-deep.json.gz","ordinal.json"):
        assert HERE/"evidence"/name in files,name
    records=[]
    for p in files:
        assert p.resolve()==p and p.is_relative_to(ROOT)
        records.append(f"{sha256(p.read_bytes()).hexdigest()}  {os.path.relpath(p,HERE)}\n")
    if not INVENTORY.exists():
        with INVENTORY.open("x") as f:
            f.writelines(records)
    assert INVENTORY.read_text()=="".join(records)
    files.append(INVENTORY)
    # The large ledgers already have GZIP compression. Store verbatim and
    # strip per-file host paths, permissions and modification times.
    with ZipFile(output,"x") as z:
        for p in files:
            z.writestr(ZipInfo(str(p.relative_to(ROOT))),p.read_bytes())
    with ZipFile(output) as z:
        assert len(z.namelist())==len(files)
        for p in files:
            assert z.read(str(p.relative_to(ROOT)))==p.read_bytes()
    print(len(records),"hashes;",output,output.stat().st_size,sha256(output.read_bytes()).hexdigest())


if __name__=="__main__":
    bundle(Path(sys.argv[1]))
