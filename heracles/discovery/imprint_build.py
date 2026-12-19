#!/usr/bin/env python3
"""D56. Co-produce a word-sized depth:flag, shifted age and private 68K writer."""
from pathlib import Path
import shutil
import sys
import tempfile
import time

import balance_build as parent
from balance_build import (ASM, ELF, HERE, HOME, OUT, PILOT, build, digest, edit, identify,
                           load, manifest, save)

LOCK = PILOT/"imprint.md"
DATA = PILOT/"imprint"
BASE = OUT/"d49-Y"
ARMS = "CVPA"


def pins():
    assert digest(LOCK)=="877f4564413bda25ee28d0f19b5ef064beeec37e6df8e66caf6d5c8570afcdca"
    prior = PILOT/"stamp/result.json"
    assert digest(prior)=="6b370a92502bedd652087fdd617cddb07017193f755fb5cbf9a88f36c99f1b29"
    assert load(prior)["fund_writer"] and load(prior)["fund_shortcut"]
    files = [LOCK,prior,Path(__file__),HERE/"imprint.S",HERE/"balance_build.py",HERE/"census.py",
             parent.DATA/"Y.json",HOME/"trials/build.py"]
    return {str(f.relative_to(HOME)):digest(f) for f in files}


def materialize(tree,arm):
    assert arm in ARMS
    for sub in ("engine","mac"):
        shutil.copytree(BASE/"heracles"/sub,tree/sub)
    f = tree/"engine/tt.c"
    s = f.read_text()
    a,b = s.index("static TTBucket *g_tt"),s.index("static uint32_t  g_nbuckets")
    s = s[:a]+"""#ifdef __m68k__
TTBucket *g_tt;
uint32_t g_mask;
uint8_t g_age;  /* shifted by two for the guest's private writer */
typedef char imprint_layout[(sizeof(TTBucket)==24 && offsetof(TTEntry,move)==4 &&
    offsetof(TTEntry,depth)==8 && offsetof(Board,hash_hi)==444 &&
    TT_EXACT==1 && SCORE_MATE_IN_MAX==28872 && MAX_PLY==64) ? 1 : -1];
#else
"""+s[a:b]+"#endif\n"+s[b:]
    s = edit(s,"static uint8_t   g_age = 0;","#ifndef __m68k__\nstatic uint8_t   g_age = 0;\n#endif")
    old = "    g_age = (uint8_t)((g_age + 1u) & 63u);"
    s = edit(s,old,"#ifdef __m68k__\n    g_age += 4;\n#else\n"+old+"\n#endif")
    f.write_text(edit(s,"void tt_store(","#ifndef __m68k__\nvoid tt_store(")+"\n#endif\n")
    f = tree/"engine/search.c"
    s = f.read_text()
    assert s.count("tt_store(")==4 and s.count("    tte = tt_probe(")==2
    more = ", TTBucket *, uint32_t" if arm=="A" else ""
    args = ", line, line_key" if arm=="A" else ""
    intro = f"""#ifdef __m68k__
extern void imprint(const Board *, HMove, Score, uint16_t, uint16_t{more});
#define tt_store(B,M,S,D,F,P) imprint(B,M,S,(uint16_t)(((D)<<8)|(F)),P{args})
#endif
"""
    if arm=="A":
        marker = "    tte = tt_probe(b->hash, b->hash_hi);"
        s = s.replace(marker,"""#ifdef __m68k__
    TTBucket *line = g_tt ? &g_tt[b->hash & g_mask] : NULL;
    uint32_t line_key = tt_key(b->hash, b->hash_hi);
#endif
"""+marker)
    anchor = "/* Logical requests start here. */"
    f.write_text(edit(s,anchor,intro+anchor))
    f = tree/"mac/m68k_hot.S"
    defs = (f"\n#define IM_PREFIX {int(arm!='C')}\n#define IM_PACKED {int(arm in 'PA')}\n"
            f"#define IM_CARRY {int(arm=='A')}\n")
    f.write_text(f.read_text()+defs+(HERE/"imprint.S").read_text()+"\n")


def src(arm):
    return OUT/("d56-"+arm)


def identity(arm):
    path = src(arm)
    old,new = manifest(BASE),manifest(path)
    assert old["flags"]==new["flags"] and old["source"].keys()==new["source"].keys()
    changes = {k:v for k,v in new["source"].items() if v!=old["source"][k]}
    assert set(changes)=={ASM,"heracles/engine/tt.c","heracles/engine/search.c"}
    info = identify(path)
    y = load(parent.DATA/"Y.json")
    assert info["uci"]==y["uci"] and info["header"]==y["header"] and info["free"]>=4096
    return dict(**info,inputs=pins(),slot=arm,changes=changes,parent=y["application"])


def checked(arm):
    r = load(DATA/f"{arm}.json")
    assert r==dict(identity(arm),seconds=r["seconds"])
    return src(arm),r


def compile_arm(arm):
    t = time.monotonic()
    pins()
    assert parent.checked("Y")[0]==BASE
    DATA.mkdir(exist_ok=True)
    path = DATA/f"{arm}.json"
    assert not path.exists() and not (DATA/"seal.json").exists()
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        tree = Path(tmp)
        materialize(tree,arm)
        build.HOME = tree
        try:
            build.build(src(arm).name,manifest(BASE)["flags"],True)
        finally:
            build.HOME = HOME
    r = dict(identity(arm),seconds=round(time.monotonic()-t,3))
    save(path,r)
    print(arm,r["application"],r["free"],r["seconds"],"s")


if __name__=="__main__":
    if not __debug__ or len(sys.argv)!=2 or sys.argv[1] not in tuple(ARMS):
        raise SystemExit("imprint_build.py C|V|P|A with assertions")
    compile_arm(sys.argv[1])
