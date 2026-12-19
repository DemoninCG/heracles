#!/usr/bin/env python3
"""D37. Replace only J's boot-time difference table constructor."""
from pathlib import Path
import shutil
import sys
import tempfile
import time

from joint_build import (HERE, HOME, OUT, PILOT, build, checked, digest, identify, load,
                         manifest, save)
from loom_check import verify

NAME = "d37-P"
LOCK = PILOT/"spool.md"
DATA = PILOT/"spool"
NOMINEE = PILOT/"loom/result.json"
J = PILOT/"joint"
SPARE = 131072


def pins():
    assert digest(LOCK)=="72a6a7a46285fd367b07b4c69ea3b03f06e89420cff2f112aae17490a53ecbe1"
    assert digest(NOMINEE)=="dd9373fce4a698963201eb56a438b448e9f05a4f41bbec24002f87aacf4fdfed"
    paths = (LOCK,NOMINEE,Path(__file__),HERE/"spool.h",HERE/"loom_check.py",
             HERE/"edge_boot.h",HERE/"joint_build.py",HOME/"trials/build.py",J/"J.json")
    return {str(p.relative_to(HOME)):digest(p) for p in paths}


def size():
    r = load(NOMINEE)
    layout = r["layout"]
    width = layout["width"]
    directory = 4096+128+width*2
    words = directory+24*3904
    assert r["advance"] and r["pick"]=="SF" and layout["bytes"]==4*(147072-words)>=SPARE
    return dict(width=width,directory=directory,words=words,bytes=4*words+SPARE,spare=SPARE)


def replace(nnue):
    r = load(NOMINEE)
    layout = r["layout"]
    assert verify(layout)==r["checks"]
    spec = size()
    old = (HERE/"edge_boot.h").read_text()
    start = "#define EDGE_WORDS 147072\n#define EDGE_DIRECTORY 53376\n"
    target = start+old
    s = nnue.read_text()
    assert s.count(target)==1
    start = old.index("    uint32_t *root = edge_memory")
    end = old.index("#endif",old.index("edge_bank = root;"))
    offsets = layout["offsets"]
    table = ",\n".join("    "+", ".join(map(str,offsets[i:i+12])) for i in range(0,384,12))
    intro = f"""#define EDGE_WIDTH {spec['width']}
#define EDGE_WORDS {spec['words']}
#define EDGE_DIRECTORY {spec['directory']}
static const int16_t edge_offset[384] = {{
{table}
}};
"""
    packed = intro+old[:start]+(HERE/"spool.h").read_text()+old[end:]
    nnue.write_text(s.replace(target,packed))


def checked_disk():
    rec = load(DATA/"build.json")
    assert rec["inputs"]==pins() and rec["size"]==size() and rec["name"]==NAME
    src = OUT/NAME
    assert all(rec[k]==v for k,v in identify(src).items())
    assert rec["nnue"]==digest(src/"heracles/engine/nnue.c")
    return src,rec


def run():
    t0 = time.monotonic()
    cfg = pins()
    parent,j = checked("J")
    DATA.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory(dir=OUT) as temp:
        tree = Path(temp)
        for folder in ("engine","mac"):
            shutil.copytree(parent/"heracles"/folder,tree/folder)
        replace(tree/"engine/nnue.c")
        build.HOME = tree
        try:
            build.build(NAME,manifest(parent)["flags"],True)
        finally:
            build.HOME = HOME
    src = OUT/NAME
    a,b = (manifest(p)["source"] for p in (src,parent))
    assert a.keys()==b.keys() and [k for k in a if a[k]!=b[k]]==["heracles/engine/nnue.c"]
    rec = identify(src)
    assert all(rec[k]==j[k] for k in ("uci","asm","header"))
    rec.update(inputs=cfg,parent=j["application"],size=size(),nnue=a["heracles/engine/nnue.c"],
               slot="P",seconds=round(time.monotonic()-t0,3))
    save(DATA/"build.json",rec)
    print(rec["application"],rec["size"],rec["seconds"],"s")


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=1:
        raise SystemExit("use spool_build.py with assertions")
    run()
