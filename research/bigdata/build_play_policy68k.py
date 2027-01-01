"""Build play_policy68k.exe (~38 KiB 68000-native Quiet-Move Policy Network player)."""
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ENGINE = ROOT / "heracles/engine"
SIMPLE = ROOT / "research/simple"
ENV = ROOT / "research/envelope"
OUT = HERE / "build"


def make_pol68k_search_inc():
    s = (SIMPLE / "search.c").read_text(encoding="utf8")
    def rep(old, new):
        if s.count(old) != 1:
            raise ValueError(f"Hook not unique: {old!r}")
        return s.replace(old, new)

    s = rep("static Ply stack[MAX_PLY + 2];\nPly *const path = stack + 2;",
            "static Ply stack[MAX_PLY + 6];\nPly *const path = stack + 6;\nextern int g_ram_mode;")
    s = rep("Result choose_move(", "static Result body_choose(")
    s = rep("    return clamp(r, 0, n->depth - 2);\n}",
            "    r = clamp(r, 0, n->depth - 2);\n    return policy_lmr_adjust(n->ply, n->depth, r);\n}")
    s = rep("    if (enough_quiets(n) || n->prune_quiets) {",
            "    if (policy_lmp_override(n->ply, enough_quiets(n)) || n->prune_quiets) {")
    s = rep("    order_quiets(b, &list, n->ply);\n    n->end_quiets = false;\n    for (int i = 0; i < list.count && !n->end_quiets; ++i) {",
            "    order_quiets_pol68k(b, &list, n->ply, n->depth, n->check, only_pushes);\n    n->end_quiets = false;\n    for (int i = 0; i < list.count && !n->end_quiets; ++i) {\n        g_cur_pol_rank[n->ply] = i;")
    s = rep("    if (n->prune_quiets && can_prune(n)) {",
            "    g_cur_pol_rank[n->ply] = -1;\n    g_cur_has_pol[n->ply] = false;\n    if (n->prune_quiets && can_prune(n)) {")
    s = rep("    if (n->hash && is_pseudo_legal(b, n->hash) &&",
            "    g_cur_pol_rank[n->ply] = -1;\n    g_cur_has_pol[n->ply] = false;\n    if (n->hash && is_pseudo_legal(b, n->hash) &&")
    s = rep("    return eval_position(b);\n}",
            "    int vq = eval_position(b);\n    return (g_ram_mode >= 3) ? corrected(b, ply, vq) : vq;\n}")
    old_tr = "    Undo undo;\n    if (!make_move(b, move, &undo)) return -SCORE_INF;\n    int score = -quiescence(b, -beta, -alpha, ply+1, in_check(b, b->side), false);"
    new_tr = (
        "    Undo undo;\n    if (!make_move(b, move, &undo)) return -SCORE_INF;\n"
        "    if (g_ram_mode >= 3) { path[ply].move = move; path[ply].destination = b->sq[MV_TO88(move)] * 64 + MV_TO64(move); }\n"
        "    int score = -quiescence(b, -beta, -alpha, ply+1, in_check(b, b->side), false);"
    )
    s = rep(old_tr, new_tr)
    old_le = (
        "    if (raw != SCORE_NONE && !MV_IS_TACTICAL(n.winner) && abs(n.best) < SCORE_MATE_IN_MAX &&\n"
        "        (flag == TT_EXACT || (flag == TT_LOWER ? n.best > raw : n.best < raw)))\n"
        "        learn_error(b, ply, n.depth, n.best - raw);"
    )
    new_le = (
        "    if (raw != SCORE_NONE && !MV_IS_TACTICAL(n.winner) && abs(n.best) < SCORE_MATE_IN_MAX) {\n"
        "        int ref = (g_ram_mode >= 3) ? eval : raw;\n"
        "        if (flag == TT_EXACT || (flag == TT_LOWER ? n.best > ref : n.best < ref))\n"
        "            learn_error(b, ply, n.depth, n.best - ref);\n"
        "    }"
    )
    s = rep(old_le, new_le)
    return s


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "pol68k_search.inc").write_text(make_pol68k_search_inc(), encoding="utf8")
    objs = [str(OUT / f"pb_{name}.o") for name in ("board", "movegen", "nnue")]
    subprocess.run([
        os.getenv("CC", "gcc"), "-std=gnu11", "-O3", "-march=native", "-fwrapv",
        "-ffast-math", "-I", str(OUT), "-I", str(SIMPLE), "-I", str(ENGINE),
        "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
        "-c", str(HERE / "play_policy68k.c"), "-o", str(OUT / "p68_main.o"),
    ], check=True)
    subprocess.run([
        os.getenv("CXX", "g++"), "-std=c++20", "-O3", "-march=native", "-ffast-math", "-fwrapv",
        "-I", str(HERE), "-I", str(ENV),
        "-c", str(HERE / "policy68k_eval.cpp"), "-o", str(OUT / "p68_eval.o"),
    ], check=True)
    subprocess.run([
        os.getenv("CXX", "g++"), "-static", "-Wl,--stack,33554432",
        str(OUT / "p68_main.o"), str(OUT / "p68_eval.o"), *objs,
        "-o", str(OUT / "play_policy68k.exe"),
    ], check=True)
    print(f"Built {OUT / 'play_policy68k.exe'}")


if __name__ == "__main__":
    build()
