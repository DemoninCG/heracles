"""What is 3.6's work made of? Counted on its own games at 65,536 counts.

    python -B research/referee/census.py

Decisions are unchanged (node totals are checked against the published games).
"""

import gzip
import json
import subprocess

from make import BIG, ENGINE, OUT as BUILD, ROOT, SIMPLE, patch

OUT = BUILD / "census"

COUNTERS = r"""
/* sets of positions seen during one search */
enum { SET = 1 << 18 };
static uint64_t set_all[SET], set_main[SET], set_sort[SET], set_eval[SET];
static bool fresh(uint64_t *set, const Board *b) {
    uint64_t k = ((uint64_t)b->hash_hi << 32 | b->hash) * UINT64_C(0x9e3779b97f4a7c15) | 1;
    for (unsigned i = k >> 40; ; ++i) {
        uint64_t *s = &set[i & (SET-1)];
        if (*s == k) return false;
        if (!*s) { *s = k; return true; }
    }
}
static unsigned long long
    c_main, c_main_new, c_q, c_q_new, c_front, c_front_n, c_front_solo, c_front_quiet,
    c_sort, c_sort_new, c_ev_main, c_ev_quiet, c_ev_cap, c_ev_deep, c_all_new, c_inner, c_main_deep, c_ev_front_cut;
static int q_depth;
static void report(void) {
    unsigned long long v[] = {c_main, c_main_new, c_q, c_q_new, c_front, c_front_n, c_front_solo, c_front_quiet,
        c_sort, c_sort_new, c_ev_main, c_ev_quiet, c_ev_cap, c_ev_deep, c_all_new, c_inner, c_ev_front_cut};
    printf("[");
    for (unsigned i = 0; i < sizeof v/sizeof *v; ++i) printf("%s%llu", i ? "," : "", v[i]);
    printf("]\n");
}
"""


def build():
    OUT.mkdir(exist_ok=True)
    search = patch((BIG / "build/pol68k_search.inc").read_text(encoding="utf8"), [
        ("static int quiescence(Board *b, int alpha, int beta, int ply, bool check, bool frontier)\n{\n    if (exhausted()) return 0;",
         "static int quiescence_(Board *b, int alpha, int beta, int ply, bool check, bool frontier);\n"
         "static int quiescence(Board *b, int alpha, int beta, int ply, bool check, bool frontier)\n{\n"
         "    ++c_q; c_q_new += fresh(set_all, b);\n"
         "    if (q_depth) { ++q_depth; int s = quiescence_(b, alpha, beta, ply, check, frontier); --q_depth; return s; }\n"
         "    unsigned long long before = c_q;\n    int flags = ply ? MV_FLAGS(path[ply-1].move) : 0;\n"
         "    q_depth = 1;\n    int s = quiescence_(b, alpha, beta, ply, check, frontier);\n    q_depth = 0;\n"
         "    ++c_front; c_front_n += c_q-before+1; c_front_solo += c_q == before;\n"
         "    c_front_quiet += flags == MF_QUIET || flags == MF_DBL_PAWN;\n    return s;\n}\n"
         "static int quiescence_(Board *b, int alpha, int beta, int ply, bool check, bool frontier)\n{\n    if (exhausted()) return 0;"),
        ("    path[ply+1].killer = MV_NONE;", "    ++c_main; c_main_new += fresh(set_main, b); fresh(set_all, b);\n    path[ply+1].killer = MV_NONE;"),
        ("            raw = eval_position(b);", "            if (cached_eval(b) == NO_EVAL) ++c_ev_main;\n            raw = eval_position(b);"),
        ("    int vq = eval_position(b);",
         "    if (cached_eval(b) == NO_EVAL) {\n        int f = ply ? MV_FLAGS(path[ply-1].move) : 0;\n"
         "        if (q_depth > 1) ++c_ev_deep; else if (f == MF_QUIET || f == MF_DBL_PAWN) ++c_ev_quiet; else ++c_ev_cap;\n    }\n"
         "    int vq = eval_position(b);"),
    ])
    (OUT / "census_search.inc").write_text(search, encoding="utf8")
    text = patch((BIG / "play_policy68k.c").read_text(encoding="utf8"), [
        ('#include "pol68k_search.inc"', COUNTERS + '\n#include "census_search.inc"'),
        ("            Result r = body_choose(&b, cap, 0, NULL);",
         "            memset(set_all, 0, sizeof set_all); memset(set_main, 0, sizeof set_main);\n"
         "            Result r = body_choose(&b, cap, 0, NULL);"),
        ('        if (!strncmp(input, "quit", 4)) break;',
         '        if (!strncmp(input, "quit", 4)) { report(); break; }'),
    ])
    (OUT / "census.c").write_text(text, encoding="utf8")
    built = BIG / "build"
    subprocess.run(["gcc", "-std=gnu11", "-O3", "-march=native", "-fwrapv", "-ffast-math", "-w", "-I", OUT, "-I", built,
                    "-I", SIMPLE, "-I", ENGINE, "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
                    "-c", OUT / "census.c", "-o", OUT / "census.o"], check=True)
    subprocess.run(["g++", "-static", "-Wl,--stack,33554432", OUT / "census.o",
                    *(built / f"{n}.o" for n in ("p68_eval", "pb_board", "pb_movegen", "pb_nnue")),
                    "-o", OUT / "census.exe"], check=True)


def main():
    build()
    with gzip.open(ROOT / "research/live/matches/screen.jsonl.gz", "rt") as f:
        fens = [json.loads(s)["fen"] for s in f]
    with gzip.open(BIG / "matches/TB4_RAM1C_65k.jsonl.gz", "rt") as f:
        rows = [json.loads(s) for s in f][1:13]
    p = subprocess.Popen([OUT / "census.exe", "none", "65536", "H"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         text=True, bufsize=1, creationflags=0x4000)
    p.stdout.readline()
    counts = searches = 0
    for r in rows:
        p.stdin.write("new\n")
        p.stdin.flush()
        p.stdout.readline()
        line = []
        for i, t in enumerate(r["games"][0][2]):
            if i % 2:
                p.stdin.write(fens[r["id"]]+"\t"+" ".join(line)+"\n")
                p.stdin.flush()
                a = json.loads(p.stdout.readline())
                assert a[:4] == t[:4], (a, t)
                counts += a[3]
                searches += 1
            line.append(t[0])
    p.stdin.write("quit\n")
    p.stdin.flush()
    v = json.loads(p.stdout.readline())
    (main_n, main_new, q, q_new, front, front_n, solo, front_quiet, _, _, ev_main, ev_quiet, ev_cap, ev_deep,
     *_) = v
    pc = lambda x: f"{100*x/counts:5.1f}%"
    print(f"{searches} searches, {counts/searches:,.0f} counts each; every move and count matches the published games")
    print(f"main nodes {pc(main_n)} of counts, {100*main_new/main_n:.0f}% of them positions new to this search")
    print(f"capture-search nodes {pc(q)}, {100*q_new/q:.0f}% new")
    print(f"  entries from the main search {pc(front)}, {100*front_quiet/front:.0f}% after a quiet move; "
          f"{front_n/front:.2f} nodes each, {100*solo/front:.0f}% stop at the first")
    ev = ev_main+ev_quiet+ev_cap+ev_deep
    print(f"evaluations computed {pc(ev)}: main {100*ev_main/ev:.0f}%, entry after a quiet move {100*ev_quiet/ev:.0f}%, "
          f"entry after a capture or pass {100*ev_cap/ev:.0f}%, deeper in the capture search {100*ev_deep/ev:.0f}%")


if __name__ == "__main__":
    main()
