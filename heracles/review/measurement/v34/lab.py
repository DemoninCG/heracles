"""Private 3.3 builds. The source of truth is the release commit, not master."""
import io
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[2]
OUT = LAB/"build/v34"
METHOD = HERE.parent/"method"
sys.path[:0] = [str(METHOD), str(METHOD/"v33")]
from common import BOOK, TUNE_DIR, book, digest, guarded as check_guard, heads, write_head

sys.path.insert(0, str(TUNE_DIR/"asm"))
import macbuild
# Legacy experiment scripts prepend more paths as they're imported. Use
# v34.<module> for names that also exist in discovery, trials or throughput.
sys.path[:0] = [str(HERE), str(HERE.parent)]


def guarded():
    # common.guarded() prepends throughput/, which has its own bench.py.
    before = sys.path[:]
    try:
        return check_guard()
    finally:
        sys.path[:] = before

REV = "ff127dd89b762efc6fc463b621bb72fa9ae68870"
RELEASE = TUNE_DIR.parent/"build/tune/v3.3"
FLAGS = {"base": [], "full": ["-DHERACLES_FEATURES=0x24"],
         "key16": ["-DHERACLES_FEATURES=0x24", "-DKEY16"],
         "fast": ["-DC3=1"], "exactq": ["-DC3=2"], "main": ["-DC3=3"],
         "scale": ["-DBLEND=1"], "blend": ["-DBLEND=2"], "pst": ["-DBLEND=3"],
         "older": [], "refresh": [], "taper": [], "big10": [],
         "older-mac": [], "refresh-mac": [],
         "np": ["-DC3=1", "-DC4"],
         "switch": ["-DHERACLES_SWITCHBOARD", "-DHERACLES_TUNE"],
         "tuned": ["-DC3=1"],
         **{f"q{margin}{suffix}": [f"-DQ_MARGIN={margin}", *extra]
            for margin in (32, 64) for suffix, extra in (("", []), ("p", ["-DQ_TABLE"]))},
         "disabled": []}


def source(root):
    raw = sp.check_output(["git", "archive", REV, "heracles/engine", "heracles/mac"], cwd=LAB.parent)
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        archive.extractall(root, filter="data")
    return root/"heracles"


def apply(src, patch, *headers):
    sp.run(["git", "apply", "--whitespace=nowarn", HERE/patch], cwd=src, check=True)
    for header in headers:
        shutil.copy(HERE/header, src/"engine")


def edit(path, before, after):
    text = path.read_text()
    assert text.count(before) == 1, before
    path.write_text(text.replace(before, after))


def make(name, mac=True):
    net = name.removesuffix("-mem").removesuffix("-mac")
    package = []
    if net == "integrated":
        package = json.loads((OUT/"I1/recipe.json").read_text())["components"]
        net = next((k for k in package if k in ("older", "refresh", "taper", "big10", "scale", "blend", "pst")), "base")
        FLAGS[name] = [f for k in package if k in FLAGS for f in FLAGS[k]]
        if name.endswith("-mem"):
            FLAGS[name].append("-DMEMDIAG")
    if net.startswith("f3-"):
        from v34.port import factors, switches
        FLAGS[name] = switches(factors(net)) + (["-DMEMDIAG"] if name.endswith("-mem") else [])
    if net.startswith("solo-"):
        FLAGS[name] = ["-DMEMDIAG"] if name.endswith("-mem") else []
    flags = ["-DHERACLES_V33", *FLAGS[name]]
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        src = source(Path(tmp))
        if name == "switch":
            assert not mac
            from search import extend
            extend(src)
        if "-DKEY16" in flags or any(f.startswith("-DC3=") for f in flags) or name == "disabled":
            apply(src, "correction.patch", "correction.h")
        if "-DC4" in flags:
            shutil.copy(HERE/"nonpawn.h", src/"engine")
            h, s = src/"engine/correction.h", src/"engine/search.c"
            edit(h, "static uint16_t corr_rescan", """static inline void gravity(int16_t *, int16_t, int16_t);
#include "nonpawn.h"
static uint16_t corr_rescan""")
            edit(h, "    correction.dest[ply+2] =", "    np_push(b, ply);\n    correction.dest[ply+2] =")
            edit(h, "    Score v = raw", "    c += np_read(b, ply, raw+(c >> 4));\n    Score v = raw")
            edit(h, "    int diff = (int)best", "    np_learn(b, ply, depth, best);\n    int diff = (int)best")
            edit(s, "    memset(&correction,", "    memset(np.value, 0, sizeof np.value);\n    memset(&correction,")
            edit(s, "    b->acc->pawn_key = corr_rescan(b);", "    b->acc->pawn_key = corr_rescan(b);\n    np_init(b);")
            edit(s, "            correction.dest[ply+2] = 0;", """            correction.dest[ply+2] = 0;
            memcpy(np.key[ply+1], np.key[ply], sizeof np.key[ply]);""")
        if net.startswith("f3-"):
            from v34.port import install
            install(src, factors(net))
        if net.startswith("solo-"):
            from v34.standalone import install
            install(src, net.removeprefix("solo-").split("+"))
        if package:
            from v34.standalone import install
            keys = [k for k in package if k in ("CONTH", "SE")]
            if keys:
                install(src, keys)
        if net == "tuned":
            from freeze import install, selected
            install(src, selected())
        if net in ("older", "refresh", "taper", "big10"):
            shutil.copy(OUT/"N1"/net/"nnue_data_v33.h", src/"engine")
            if net == "taper":
                assert not mac
                shutil.copy(HERE/"taper.h", src/"engine")
                shutil.copy(OUT/"N1"/net/"table.h", src/"engine")
                nn = src/"engine/nnue.c"
                edit(nn, "Score nnue_eval_board(const Board *b)", '#include "taper.h"\nScore nnue_eval_board(const Board *b)')
                edit(nn, "return (Score)((sum >> 4) + mat_stm);", "return tapered(b, sum, mat_stm, bkt);")
        if net in ("scale", "blend", "pst"):
            assert not mac
            for header in ("blend.h", "pesto.h"):
                shutil.copy(HERE/header, src/"engine")
            nn = src/"engine/nnue.c"
            edit(nn, "Score nnue_eval_board(const Board *b)", '#include "blend.h"\nScore nnue_eval_board(const Board *b)')
            edit(nn, "return (Score)((sum >> 4) + mat_stm);", "return blend(b, (Score)((sum >> 4) + mat_stm));")
        if "-DQ_MARGIN" in " ".join(flags):
            search = src/"engine/search.c"
            shutil.copy(HERE/"quiet.h", src/"engine")
            if "-DQ_TABLE" in flags or not package:
                shutil.copy(HERE/"pesto.h", src/"engine")
            edit(search, "/* Modes 1 and 2", '#include "quiet.h"\n/* Modes 1 and 2')
            edit(search, "eval_position_lazy(b, alpha, beta)", "quiet_stand(b, alpha, beta, ply, mode)")
            if "-DQ_TABLE" in flags:
                edit(search, "    init_lmr_table();\n    memset(res", "    init_delta();\n    init_lmr_table();\n    memset(res")
        if mac:
            # trials/build.py supplies HERACLES_FLAGS. This branch's CMake
            # and shell wrapper actually read HERACLES_CFLAGS.
            import os
            os.environ["HERACLES_CFLAGS"] = " ".join(flags)
            macbuild.WT, macbuild.OUT = src, OUT
            macbuild.make(name, flags)
        else:
            macbuild.build.HOME, macbuild.build.OUT = src, OUT
            macbuild.build.build(name, flags, False)
    manifest = json.loads((OUT/name/"manifest.json").read_text())
    if name.endswith("-mac"):
        assert manifest["uci"] == digest(OUT/net/"uci")
    return manifest


def gate():
    from gates import positions, same, sequence
    from gate_v33 import C_BINARY, C_SHA
    from handoff import application

    assert digest(C_BINARY) == C_SHA
    assert digest(BOOK) == "56324c2ea3343753801a9c310486d5cb4f4e18cf2412a858b4010b757e7031bf"
    assert digest(RELEASE/"mac.dsk") == "1177d087c6a21ac1c3c4bd6ae21aacea798bf28c066339ebd17f3b87886f32fe"
    head = OUT/"K90T8.txt"
    write_head(heads()["K90T8"], head)
    pos = positions()
    record = {"revision": REV, "reference": C_SHA, "book": digest(BOOK)}
    for name in ("base", "full"):
        path = OUT/name
        manifest = json.loads((path/"manifest.json").read_text())
        assert manifest["uci"] == digest(path/"uci")
        app = application(path)
        if name == "base":
            assert app == application(RELEASE) == "4e92d4e7c2df1d66cca13b0f806a1f250de73ceb2278050fff08235c8f11ef9d"
            assert manifest["uci"] == digest(RELEASE/"uci")
            sp.run([path/"uci", "perft"], check=True)
        setup = ["setoption name SW_ALPHARED1 value 1", f"setoption name HeadFile value {head}",
                 f"setoption name SW_CORR value {int(name == 'full')}", "ucinewgame"]
        r = same(name, sequence(path/"uci", ["ucinewgame"], pos), sequence(C_BINARY, setup, pos))
        assert r["identical"]
        record[name] = dict(**r, application=app, **{k: manifest[k] for k in ("flags", "uci", "disk", "free")})
    (OUT/"gate.json").write_text(json.dumps(record, indent=2)+"\n")


if __name__ == "__main__":
    guarded()
    for variant in sys.argv[1:]:
        if variant == "gate":
            gate()
        else:
            make(variant.removesuffix(":host"), mac=not variant.endswith(":host"))
