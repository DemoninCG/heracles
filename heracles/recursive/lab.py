"""Pinned public inputs, fresh scratch builds and read-only X01 histories."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
DATA = HERE/"evidence"
WORK = Path(os.environ.get("RECURSIVE_WORK", HERE.parent/"build/recursive"))
EXACT = Path(os.environ.get("EXACT_ROOT", "/home/corban/heracles-exact"))/"heracles"
X = EXACT/"build/exact/X01"
OLD = EXACT/"exact32/evidence"
ARCHIVE, STOPS = OLD/"games.jsonl.gz", OLD/"stops.json"
sys.path.extend(str(HERE.parent/d) for d in ("discovery", "trials"))
SPLITS = dict(fit=range(640), tune=range(640,768), check=range(768,1024))
EDITS = [-48,-16,-4,0,4,16,48]
assert __debug__


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load(p):
    return json.loads(gzip.open(p).read() if p.suffix == ".gz" else p.read_bytes())


def save(p, obj):
    p.parent.mkdir(exist_ok=True, parents=True)
    raw = (json.dumps(obj, ensure_ascii=False, indent=None if p.suffix == ".gz" else 2,
                      allow_nan=False)+"\n").encode()
    if p.suffix == ".gz":
        raw = gzip.compress(raw, compresslevel=5, mtime=0)
    with p.open("xb") as f:
        f.write(raw)
    print(p.name, digest(p), flush=True)


def pins():
    files = {HERE/"ORIGIN.md":"6050ac27448456da0122117da40c70c6e4540f8f348fec48f985761a1249f6f9",
             HERE/"R01.md":"8a09b0957293c8cecc2bf6f830aaa4caf60d39464e78e7b97014a6eab1873aa8",
             ARCHIVE:"1b76b72b0f1f2262db3df77b90a42256b27306b8626a2b3ecb6d9bdbf2798b41",
             STOPS:"5c259cb4b2a4c9cfbff8f9fd00f2b909046e7bf98b267fac1cf2f4ab688fc2b2",
             X/"manifest.json":"b3184697c16948766783e76e2230b2788f4c3d9d1bd7bb20e6298b2823f303e2"}
    assert all(digest(p)==v for p,v in files.items())
    assert all(digest(X/p)==v for p,v in load(X/"manifest.json")["source"].items())
    return {p.name:v for p,v in files.items()}


def histories(split):
    stops = load(STOPS)
    with gzip.open(ARCHIVE) as stream:
        for i,line in enumerate(stream):
            if i not in SPLITS[split]:
                continue
            entry = json.loads(line)
            assert i == entry["idx"]
            for leg,g in enumerate(entry["games"]):
                moves = list(entry["prefix"])
                cmds = ["!"] + ["+"+m for m in moves]
                rows = []
                for j,t in enumerate(g["turns"][:56]):
                    if j%2 == g["white"]:
                        mode = stops[i][leg][0][j//2]
                        if j >= 4:
                            cmds.append("*")
                            rows.append([i,leg,j," ".join(moves)])
                        n,d = (0,t["depth"]) if mode=="D" else (t["nodes"],0)
                        cmds.append(f"? {n} {d} {t['move']} {t['score']} {t['depth']} {t['nodes']}")
                    cmds.append("+"+t["move"])
                    moves.append(t["move"])
                yield "\n".join(cmds)+"\n", rows


def edit(text, old, new, n=1):
    assert text.count(old) == n, (old,n,text.count(old))
    return text.replace(old,new)


def compile_c(name, src, inc, flags=()):
    exe = WORK/name
    sp.run(["gcc","-O3","-Wall","-Wextra","-std=c99","-I",str(inc), *flags, str(src),
            "-o",str(exe)], check=True)
    return exe
