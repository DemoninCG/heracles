"""Make an isolated instrumented 3.6 Simple with incremental release evaluation."""

import os
from pathlib import Path
import subprocess
import sys

from positions import HERE

CONT = HERE.parent / "continuations"
sys.path.append(str(CONT))
from build import ENGINE, NET, OUT as PREVIOUS, SIMPLE

OUT = HERE / "build"
EXE = OUT / ("live.exe" if os.name == "nt" else "live")


def replace(code, old, new):
    if code.count(old) != 1:
        raise ValueError("Hook not unique: " + old)
    return code.replace(old, new)


def source():
    code = (SIMPLE / "search.c").read_text(encoding="utf8")
    # Wrap actual calls (including TT returns, scouts, nulls and exclusions).
    for name in ("search", "quiescence"):
        signature = "static int " + name + "(Board *"
        offset = code.rindex(signature)
        code = code[:offset] + code[offset:].replace(signature, "static int body_" + name + "(Board *", 1)
    code = replace(code, "Result choose_move(", "static Result body_choose(")
    code = replace(code, "if (cached != NO_EVAL) return cached;",
                   "if (cached != NO_EVAL) return observe_stand(b, cached, alpha, beta, ply, true);")
    code = replace(code, "    return eval_position(b);\n}", """    bool hit = tracking && cached_eval(b) != NO_EVAL;
    return observe_stand(b, read_eval(b, alpha, beta, ply, true), alpha, beta, ply, hit);
}""")
    code = replace(code, "if (proves_bound(entry, score, alpha, beta)) return score;",
                   "if (proves_bound(entry, score, alpha, beta)) { mark_tt(); return score; }")
    code = replace(code, "proves_bound(entry, stored, alpha, beta)) return stored;",
                   "proves_bound(entry, stored, alpha, beta)) { mark_tt(); return stored; }")
    code = replace(code, "raw = eval_position(b);",
                   "raw = read_eval(b, alpha, beta, ply, false); mark_main();")
    # Carry already seen competitors through real moves and null passes.
    code = replace(code, "int ply, int stand)\n{", "int ply, int stand, int prior)\n{")
    for m in ("hash", "move"):
        code = replace(code, f"tactical_reply(b, {m}, alpha, beta, ply, stand);",
                       f"tactical_reply(b, {m}, alpha, beta, ply, stand, best);")
    code = replace(code, "    int score = -quiescence(b,",
                   "    if (sampling_threshold || bit_model) tactical_in[ply+1] = move;\n"
                   "    inherit(ply, prior);\n    int score = -quiescence(b,")
    code = replace(code, "    if (depth <= 0) return quiescence(b, alpha, beta, ply, check, !check);",
                   """    if (depth <= 0) {
        if (bit_model) tactical_in[ply] = ply ? path[ply-1].move : MV_NONE;
        return quiescence(b, alpha, beta, ply, check, !check);
    }""")
    code = replace(code, "            int score = quiescence(b, alpha, beta, ply, false, false);",
                   "            if (bit_model) tactical_in[ply] = ply ? path[ply-1].move : MV_NONE;\n"
                   "            int score = quiescence(b, alpha, beta, ply, false, false);")
    code = replace(code, "    path[ply].move = move;",
                   "    inherit(ply, n->legal ? n->best : -SCORE_INF);\n    path[ply].move = move;")
    code = replace(code, "            make_null_move(b, &undo);",
                   "            inherit(ply, -SCORE_INF);\n            make_null_move(b, &undo);")
    code = replace(code, "    ++n->legal;",
                   "    if (!ply && buying) root_response(move, score);\n    ++n->legal;")
    code = replace(code, "            score = search(b, alpha, beta, 0,",
                   "            if (buying) new_attempt();\n            score = search(b, alpha, beta, 0,")
    code = replace(code, "        if (turn.best) result",
                   "        if (buying) finished_attempt(turn.best, score);\n        if (turn.best) result")
    return code


def build(exe=EXE):
    OUT.mkdir(exist_ok=True)
    (OUT / "live_search.inc").write_text(source(), encoding="utf8")
    if not (PREVIOUS / "sf_teacher.o").exists():
        subprocess.run([sys.executable, "-B", CONT / "build.py", "--sf-only"], check=True)
    cc, cxx = os.getenv("CC", "gcc"), os.getenv("CXX", "g++")
    objs = []
    for file in [HERE / "live.c", ENGINE / "board.c", ENGINE / "movegen.c", ENGINE / "nnue.c"]:
        obj = OUT / ("live_" + file.stem + ".o")
        subprocess.run([cc, "-std=c11", "-O3", "-march=native", "-fwrapv", "-Wall", "-Wextra",
                        "-I", OUT, "-I", SIMPLE, "-I", ENGINE, "-DHERACLES_V33", "-DC3=3",
                        "-DQ_MARGIN=31", "-c", file, "-o", obj], check=True)
        objs.append(obj)
    opts = ["-static", "-Wl,--stack,33554432"] if os.name == "nt" else []
    subprocess.run([cxx, *opts, *objs, *sorted(PREVIOUS.glob("sf_*.o")), "-o", exe, "-lpthread"],
                   check=True)
    print(exe)


if __name__ == "__main__":
    build()
