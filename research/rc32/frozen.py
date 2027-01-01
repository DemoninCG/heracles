"""Shared immutable inputs. No timings, player changes or experimental parameters."""
import gzip
import hashlib
import json
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
R, ROOT = HERE.parent, HERE.parents[1]
ENGINE = ROOT / "heracles/engine"
OUT = HERE / "build"
SRC = OUT / "inputs"
LOCK = {"pol_ram.c": "3ede6294b34864b2", "pr_history.inc": "19aea552f70ded23",
        "cr_eval.inc": "cfb9e70e2d37e129", "pol_ram.exe": "2569ded6142b084c"}
FLAGS = ["-O3", "-march=native", "-fwrapv", "-ffast-math", "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31"]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def snapshot():
    SRC.mkdir(parents=True, exist_ok=True)
    for name, prefix in LOCK.items():
        p = SRC / name
        if not p.exists():
            shutil.copyfile(R / "bigdata/build" / name, p)
        if not sha(p).startswith(prefix):
            raise RuntimeError(f"unexpected {name}: {sha(p)}")
    for src in (ENGINE, R / "simple"):
        dest = SRC / src.name
        dest.mkdir(exist_ok=True)
        for p in src.iterdir():
            if p.suffix in (".c", ".h", ".inc") and not (dest / p.name).exists():
                shutil.copyfile(p, dest / p.name)
    files = {p.relative_to(SRC).as_posix(): sha(p) for p in SRC.rglob("*") if p.is_file()}
    manifest=OUT / "inputs.json"
    if manifest.exists():
        assert json.loads(manifest.read_text())==files, "frozen input changed"
    else:
        manifest.write_text(json.dumps(files, indent=2, sort_keys=True))


def sub(s, a, b):
    if s.count(a) != 1:
        raise ValueError((a, s.count(a)))
    return s.replace(a, b)


def block(s, a, b, text=""):
    i = s.index(a)
    return s[:i] + text + s[s.index(b, i + len(a)):]


def archive(size, first, n):
    assert 0<=first<first+n<=256
    with gzip.open(R / "referee/starts.jsonl.gz", "rt") as f:
        fen = {r["id"]:r["fen"] for r in map(json.loads,f) if first<=r["id"]<first+n}
    with gzip.open(R / f"bigdata/matches/RC32E_PR976_{size}k.jsonl.gz", "rt") as f:
        hdr = json.loads(next(f))
        assert hdr["mode"] == "H+RC32+E" and hdr["book"] == "referee/starts"
        data = [r for r in map(json.loads, f) if first <= r["id"] < first+n]
    data.sort(key=lambda r:r["id"])
    assert [r["id"] for r in data]==list(range(first,first+n))
    cmd, expected = [], []
    for r in data:
        for side, (_, _, turns) in enumerate(r["games"]):
            cmd.append("new")
            expected.append(None)
            past = []
            for i,t in enumerate(turns):
                if i%2 == side:
                    cmd.append(fen[r["id"]]+("\t"+" ".join(past) if past else ""))
                    expected.append(t)
                past.append(t[0])
    return hdr["cap"], cmd, expected
