"""Build a host-only observer in build/. No edits to either engine."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import subprocess


HERE = Path(__file__).resolve().parent
OUT = HERE / "build"
ENGINE = HERE.parents[1] / "heracles/engine"
SIMPLE = HERE.parent / "simple"
LOCAL = ENGINE.parent / "build/ceiling/dl"
SF = Path(os.getenv("SF19_SRC", LOCAL / "src/Stockfish-sf_19/src")).resolve()
NET = Path(os.getenv("SF19_NET", LOCAL / "nn-1a298aa575a0.nnue")).resolve()
EXE = OUT / ("observe.exe" if os.name == "nt" else "observe")
NET_HASH = "1a298aa575a085434d29027978dc36867fe9c5bcea9376654b7a8eba1e52dfc2"


def instrument():
    def replace(code, old, new):
        if code.count(old) != 1:
            raise ValueError(f"Unexpected Simple source near {old}")
        return code.replace(old, new)

    # Keep the normal endgame rules and cache on the pilot searches.
    code = (SIMPLE / "evaluation.c").read_text(encoding="utf-8")
    anchor = "Score nnue_eval_board(const Board *b)\n{"
    code = replace(code, anchor, anchor + "\n    if (use_teacher) return teacher_score(b);")
    (OUT / "eval.inc").write_text(code, encoding="utf-8")

    # Attribute all iterations and re-searches, including the interrupted one.
    code = (SIMPLE / "search.c").read_text(encoding="utf-8")
    anchor = "    path[ply].move = move;"
    code = replace(code, anchor, "    uint32_t before = turn.nodes;\n" + anchor)
    anchor = "    unmake_move(b, &undo);\n    if (turn.stopped) return true;"
    code = replace(code, anchor, """    unmake_move(b, &undo);
    if (ply <= 1) charge(ply ? path[0].move : MV_NONE, move, turn.nodes - before);
    if (turn.stopped) return true;""")
    (OUT / "search.inc").write_text(code, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-j", type=int, default=2)
    parser.add_argument("--sf-only", action="store_true")
    args = parser.parse_args()
    if not (SF / "nnue/network.cpp").exists() or not NET.exists():
        parser.error("Set SF19_SRC to Stockfish sf_19/src and SF19_NET to nn-1a298aa575a0.nnue")
    if hashlib.sha256(NET.read_bytes()).hexdigest() != NET_HASH:
        parser.error("Unexpected Stockfish network")
    OUT.mkdir(exist_ok=True)
    cxx = os.environ.get("CXX", "g++")
    cc = os.environ.get("CC", "gcc")
    args_cpp = [cxx, "-std=c++17", "-O3", "-DNDEBUG", "-DIS_64BIT", "-DUSE_POPCNT",
                "-DUSE_SSE2", "-DUSE_SSSE3", "-DUSE_SSE41", "-DUSE_AVX2",
                "-mavx2", "-mbmi", "-mpopcnt", "-DNNUE_EMBEDDING_OFF", "-I", SF,
                "-DARCH=x86-64-avx2", "-fconstexpr-ops-limit=500000000"]
    cpp = sorted(f for f in SF.rglob("*.cpp") if f.name != "main.cpp" and "universal" not in f.parts)
    cpp.append(HERE / "teacher.cpp")
    headers = max(f.stat().st_mtime for f in SF.rglob("*.h"))

    def compile_sf(src):
        obj = OUT / ("sf_" + src.stem + ".o")
        if not obj.exists() or obj.stat().st_mtime < max(headers, src.stat().st_mtime):
            subprocess.run([*args_cpp, "-c", src, "-o", obj], check=True)
        return obj

    with ThreadPoolExecutor(args.j) as pool:
        objects = list(pool.map(compile_sf, cpp))
    print("Teacher objects:", len(objects))
    if args.sf_only:
        return
    instrument()
    for src in [HERE / "observe.c", SIMPLE / "history.c", ENGINE / "board.c",
                ENGINE / "movegen.c", ENGINE / "tt.c"]:
        obj = OUT / (src.stem + ".o")
        subprocess.run([cc, "-std=c11", "-O3", "-Wall", "-Wextra", "-I", OUT,
                        "-I", SIMPLE, "-I", ENGINE, "-DHERACLES_V33", "-DC3=3",
                        "-DQ_MARGIN=31", "-c", src, "-o", obj], check=True)
        objects.append(obj)
    options = ["-static", "-Wl,--stack,33554432"] if os.name == "nt" else []
    subprocess.run([cxx, *options, *objects, "-o", EXE, "-lpthread"], check=True)
    print(EXE)


if __name__ == "__main__":
    main()
