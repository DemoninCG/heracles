"""Build Timebox 1 Policy & LMR Oracle binary (probe_policy.exe) linked with in-process SF19."""
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ENGINE = ROOT / "heracles/engine"
SIMPLE = ROOT / "research/simple"
OUT = HERE / "build"
TEACHER = ROOT / "research/continuations/build"


def make_policy_search_inc():
    s = (SIMPLE / "search.c").read_text(encoding="utf8")

    def rep(old, new):
        if s.count(old) != 1:
            raise ValueError(f"Hook not unique: {old!r}")
        return s.replace(old, new)

    s = rep("Result choose_move(", "static Result body_choose(")
    s = rep("    return clamp(r, 0, n->depth - 2);\n}",
            "    r = clamp(r, 0, n->depth - 2);\n    return policy_lmr_adjust(n->ply, n->depth, r);\n}")
    s = rep("    if (enough_quiets(n) || n->prune_quiets) {",
            "    if (policy_lmp_override(n->ply, enough_quiets(n)) || n->prune_quiets) {")
    s = rep("    order_tactics(b, &list, MV_NONE, false);",
            "    order_tactics_policy(b, &list, MV_NONE, false, n->depth);")
    s = rep("    order_quiets(b, &list, n->ply);\n    n->end_quiets = false;\n    for (int i = 0; i < list.count && !n->end_quiets; ++i) {",
            "    order_quiets_policy(b, &list, n->ply, n->depth, n->check);\n    n->end_quiets = false;\n    for (int i = 0; i < list.count && !n->end_quiets; ++i) {\n        g_cur_pol_rank[n->ply] = i;")
    s = rep("    if (n->prune_quiets && can_prune(n)) {",
            "    g_cur_pol_rank[n->ply] = -1;\n    g_cur_has_pol[n->ply] = false;\n    if (n->prune_quiets && can_prune(n)) {")
    # Also ensure non-quiet / killer / counter moves never inherit stale policy rank
    s = rep("    if (n->hash && is_pseudo_legal(b, n->hash) &&",
            "    g_cur_pol_rank[n->ply] = -1;\n    g_cur_has_pol[n->ply] = false;\n    if (n->hash && is_pseudo_legal(b, n->hash) &&")
    return s


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "policy_search.inc").write_text(make_policy_search_inc(), encoding="utf8")
    objs = [str(OUT / f"pb_{name}.o") for name in ("board", "movegen", "nnue")]
    subprocess.run([
        os.getenv("CC", "gcc"), "-std=gnu11", "-O3", "-march=native", "-fwrapv",
        "-ffast-math", "-I", str(OUT), "-I", str(SIMPLE), "-I", str(ENGINE),
        "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
        "-c", str(HERE / "probe_policy.c"), "-o", str(OUT / "pp_main.o"),
    ], check=True)
    sf_objs = sorted(str(p) for p in TEACHER.glob("sf_*.o"))
    assert len(sf_objs) > 10, "Missing compiled Stockfish teacher objects in research/continuations/build"
    subprocess.run([
        os.getenv("CXX", "g++"), "-static", "-Wl,--stack,33554432",
        str(OUT / "pp_main.o"), *objs, *sf_objs,
        "-o", str(OUT / "probe_policy.exe"), "-lpthread",
    ], check=True)
    print(f"Built {OUT / 'probe_policy.exe'}")


if __name__ == "__main__":
    build()
