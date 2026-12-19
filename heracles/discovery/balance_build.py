#!/usr/bin/env python3
"""D49. Frozen G plus a guest-only fused exchange test."""
from pathlib import Path
import shutil
import sys
import tempfile
import time

import threshold_build as parent
from threshold_build import (ASM, ELF, HERE, HOME, OUT, build, edit, identify,
                             manifest, digest, load, save)

PILOT = HERE/"pilot"
DATA = PILOT/"balance"
LOCK = PILOT/"balance.md"
BASE = OUT/"d40-G"
ARMS = ("F","X","D","Y")
BOARD = "heracles/engine/board.c"


def pins():
    assert digest(LOCK)=="34f2910e1c7a2999dea9e8306da9d514da047b90002002ee248f6a0981b882b3"
    assert digest(PILOT/"bargain/result.json")=="71550a52bd02f384607aa56aa608e73f17cf29907e6ecdb4ec50f8586f238307"
    files = [LOCK,PILOT/"bargain/result.json",parent.DATA/"G.json",Path(__file__),
             HERE/"balance.S",HERE/"threshold_build.py",HERE/"census.py",HOME/"trials/build.py"]
    return {str(p.relative_to(HOME)):digest(p) for p in files}


def tree_at(tree,arm):
    assert arm in ARMS
    for sub in ("engine","mac"):
        shutil.copytree(BASE/"heracles"/sub,tree/sub)
    path = tree/"engine/board.c"
    begin = "static const int16_t SEE_VAL[8]"
    end = "/* Fast pseudo-legal validation"
    guard = """#ifdef __m68k__
typedef char balance_layout[(offsetof(Board,sq)==64 && offsetof(Board,nplist)==256 &&
    offsetof(Board,npcount)==288 && offsetof(Board,side)==436 &&
    ATK_N==4 && ATK_B==8 && ATK_R==16 && ATK_Q==32 && ATK_K==64) ? 1 : -1];
#else
"""
    code = edit(path.read_text(),begin,guard+begin)
    path.write_text(edit(code,end,"#endif\n\n"+end))
    path = tree/"mac/m68k_hot.S"
    opts = f"\n#define BALANCE_EARLY {int(arm in 'XY')}\n#define BALANCE_DEFER {int(arm in 'DY')}\n"
    path.write_text(path.read_text()+opts+(HERE/"balance.S").read_text()+"\n")


def src(arm):
    return OUT/("d49-"+arm)


def identity(arm):
    path = src(arm)
    base,v = manifest(BASE),manifest(path)
    assert base["flags"]==v["flags"] and base["source"].keys()==v["source"].keys()
    changed = {k:h for k,h in v["source"].items() if base["source"][k]!=h}
    assert set(changed)=={BOARD,ASM}
    rec = identify(path)
    g = load(parent.DATA/"G.json")
    assert rec["uci"]==g["uci"] and rec["header"]==g["header"]
    return dict(**rec,inputs=pins(),slot=arm,changes=changed,parent=g["application"])


def checked(arm):
    r = load(DATA/f"{arm}.json")
    assert r==dict(identity(arm),seconds=r["seconds"])
    return src(arm),r


def compile_arm(arm):
    start = time.monotonic()
    pins()
    assert parent.checked("G")[0]==BASE
    DATA.mkdir(exist_ok=True)
    target = DATA/f"{arm}.json"
    assert not target.exists() and not (DATA/"seal.json").exists()
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tree = Path(tmp)
        tree_at(tree,arm)
        build.HOME = tree
        try:
            build.build(src(arm).name,manifest(BASE)["flags"],True)
        finally:
            build.HOME = HOME
    r = dict(identity(arm),seconds=round(time.monotonic()-start,3))
    save(target,r)
    print(arm,r["application"],r["free"],r["seconds"],"s")


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.argv[1] not in ARMS:
        raise SystemExit("balance_build.py F|X|D|Y with assertions")
    compile_arm(sys.argv[1])
