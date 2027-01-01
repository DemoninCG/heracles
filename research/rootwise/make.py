"""Build the root-fitted player. Edits nothing outside research/rootwise/build.

    python -B research/rootwise/make.py           # build, then check policy H against Simple
"""

import gzip
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ENGINE, SIMPLE = ROOT / "heracles/engine", ROOT / "research/simple"
sys.path.append(str(ROOT / "research/continuations"))
from build import NET, OUT as TEACHER  # noqa: E402

OUT = HERE / "build"
EXE = OUT / os.getenv("ROOTWISE_EXE", "player.exe")


def replace(code, old, new):
    if code.count(old) != 1:
        raise ValueError("Hook not unique: " + old)
    return code.replace(old, new)


def search():
    code = (SIMPLE / "search.c").read_text(encoding="utf8")
    code = replace(code, "Result choose_move(", "static Result body_choose(")
    code = replace(code, "        turn.iteration = d;\n", "        turn.iteration = d;\n        between_iterations();\n")
    # Keep the unassisted score beside the judged one, to grant each use separately.
    code = replace(code, "raw = eval_position(b);",
                   "int plain = eval_position(b);\n            raw = inherit(b, ply, depth, plain);\n"
                   "            if (uses != 7) usual = corrected(b, ply, plain);")
    code = replace(code, "            path[ply].eval = eval = corrected(b, ply, raw);\n",
                   "            path[ply].eval = eval = corrected(b, ply, raw);\n"
                   "            if (uses == 7) usual = eval;\n            if (!(uses & 4)) { path[ply].eval = usual; raw = plain; }\n")
    code = replace(code, "improving = eval > path[ply-2].eval;", "improving = path[ply].eval > path[ply-2].eval;")
    code = replace(code, "            eval = mat;\n", "            usual = eval = mat;\n")
    code = replace(code, "    int raw = SCORE_NONE, eval = SCORE_NONE;\n", "    int raw = SCORE_NONE, eval = SCORE_NONE, usual = SCORE_NONE;\n")
    code = replace(code, "        int estimate = eval;\n        if (entry && proves_bound(entry, stored, eval - 1, eval + 1)) estimate = stored;\n",
                   "        int estimate = uses & 1 ? eval : usual;\n"
                   "        if (entry && proves_bound(entry, stored, estimate - 1, estimate + 1)) estimate = stored;\n")
    code = replace(code, ".beta = beta, .eval = eval,", ".beta = beta, .eval = uses & 2 ? eval : usual,")
    code = replace(code, "futile(eval, depth-1, alpha)", "futile(uses & 2 ? eval : usual, depth-1, alpha)")
    code = replace(code, "if (cached != NO_EVAL) return cached;", "asked = beta == alpha+1 ? beta : NO_EVAL;\n        if (cached != NO_EVAL) return inherit(b, ply, 0, cached);")
    code = replace(code, "    return eval_position(b);\n}", "    asked = beta == alpha+1 ? beta : NO_EVAL;\n    return inherit(b, ply, 0, eval_position(b));\n}")
    code = replace(code, "    path[ply].move = move;\n", "    path[ply].move = move;\n    pass_on(ply);\n")
    code = replace(code, "            make_null_move(b, &undo);", "            pass_on(ply);\n            make_null_move(b, &undo);")
    code = replace(code, "    int score = -quiescence(b, -beta, -alpha, ply+1,", "    pass_on(ply);\n    int score = -quiescence(b, -beta, -alpha, ply+1,")
    return replace(code, "    if (flag == TT_UPPER && n.depth >= 2 && previous",
                   "    if (raw != SCORE_NONE && !MV_IS_TACTICAL(n.winner)) backed_up(b, n.depth, n.best, flag, raw);\n"
                   "    if (flag == TT_UPPER && n.depth >= 2 && previous")


def build():
    OUT.mkdir(exist_ok=True)
    (OUT / "rootwise_search.inc").write_text(search(), encoding="utf8")
    objects = []
    for source in [HERE / "player.c", ENGINE / "board.c", ENGINE / "movegen.c", ENGINE / "nnue.c"]:
        obj = OUT / (EXE.stem + "_" + source.stem + ".o")
        subprocess.run([os.getenv("CC", "gcc"), "-std=gnu11", "-O3", "-march=native", "-fwrapv",
                        "-ffast-math", "-Wall", "-Wextra", "-I", OUT, "-I", SIMPLE, "-I", ENGINE,
                        "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31", "-c", source, "-o", obj], check=True)
        objects.append(obj)
    subprocess.run([os.getenv("CXX", "g++"), "-static", "-Wl,--stack,33554432", *objects,
                    *sorted(TEACHER.glob("sf_*.o")), "-o", EXE, "-lpthread"], check=True)


def check():
    """Policy H must make the same decisions as Simple, move, score, depth, counts."""
    with gzip.open(ROOT / "research/live/pilot.jsonl.gz", "rt") as f:
        fens = [json.loads(line)["fen"] for line in f][:40]
    text = "".join(f"new\n{fen}\n" for fen in fens)
    ours = subprocess.run([EXE, NET, "16384", "H"], input=text, text=True, capture_output=True, check=True)
    ours = [json.loads(s)[:4] for s in ours.stdout.splitlines() if s[0] == "["]
    text = "".join(f"ucinewgame\nposition fen {fen}\ngo nodes 16384\n" for fen in fens)
    base = subprocess.run([SIMPLE / "build/simple.exe", "--trace"], input=text, text=True,
                          capture_output=True, check=True)
    want = [s.split()[-4:] for s in base.stderr.splitlines()]
    want = [[m, int(s), int(d), int(n)] for m, s, d, n in want]
    assert ours == want and len(ours) == 40, [(a, b) for a, b in zip(ours, want) if a != b][:3]
    print("Policy H reproduced Simple on", len(ours), "searches")


if __name__ == "__main__":
    build()
    check()
