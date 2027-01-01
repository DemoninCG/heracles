"""Build research/bigdata/build/play_big.exe using research/simple/ unmodified sources."""
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ENGINE = ROOT / "heracles/engine"
SIMPLE = ROOT / "research/simple"
ENV = ROOT / "research/envelope"
OUT = HERE / "build"


def make_search_inc():
    code = (SIMPLE / "search.c").read_text(encoding="utf8")
    def rep(old, new):
        if code.count(old) != 1:
            raise ValueError(f"Hook not unique: {old!r}")
        return code.replace(old, new)

    code = rep("Result choose_move(", "static Result body_choose(")
    code = rep("raw = eval_position(b);",
               "int plain = eval_position(b);\n            raw = inherit_eval(b, ply, depth, plain, alpha, beta);")
    code = rep("if (cached != NO_EVAL) return cached;",
               "if (cached != NO_EVAL) return inherit_eval(b, ply, 0, cached, alpha, beta);")
    code = rep("    return eval_position(b);\n}",
               "    return inherit_eval(b, ply, 0, eval_position(b), 0, 0);\n}")
    code = rep("    path[ply].move = move;\n", "    path[ply].move = move;\n    pass_on(ply);\n")
    code = rep("            make_null_move(b, &undo);",
               "            pass_on(ply);\n            make_null_move(b, &undo);")
    code = rep("    int score = -quiescence(b, -beta, -alpha, ply+1,",
               "    pass_on(ply);\n    int score = -quiescence(b, -beta, -alpha, ply+1,")
    return code


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "big_search.inc").write_text(make_search_inc(), encoding="utf8")
    objs = []
    for src in [ENGINE / "board.c", ENGINE / "movegen.c", ENGINE / "nnue.c"]:
        obj = OUT / f"pb_{src.stem}.o"
        if not obj.exists():
            subprocess.run([
                os.getenv("CC", "gcc"), "-std=gnu11", "-O3", "-march=native", "-fwrapv",
                "-ffast-math", "-I", SIMPLE, "-I", ENGINE,
                "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
                "-c", str(src), "-o", str(obj),
            ], check=True)
        objs.append(str(obj))
    subprocess.run([
        os.getenv("CC", "gcc"), "-std=gnu11", "-O3", "-march=native", "-fwrapv",
        "-ffast-math", "-I", str(OUT), "-I", str(SIMPLE), "-I", str(ENGINE),
        "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
        "-c", str(HERE / "play_big.c"), "-o", str(OUT / "pb_main.o"),
    ], check=True)
    subprocess.run([
        os.getenv("CXX", "g++"), "-std=c++20", "-O3", "-march=native", "-fwrapv",
        "-I", str(HERE), "-I", str(ENV),
        "-c", str(HERE / "big_eval.cpp"), "-o", str(OUT / "pb_eval.o"),
    ], check=True)
    subprocess.run([
        os.getenv("CXX", "g++"), "-static", "-Wl,--stack,33554432",
        str(OUT / "pb_main.o"), str(OUT / "pb_eval.o"), *objs,
        "-o", str(OUT / "play_big.exe"),
    ], check=True)
    print(f"Built {OUT / 'play_big.exe'}")


if __name__ == "__main__":
    build()
