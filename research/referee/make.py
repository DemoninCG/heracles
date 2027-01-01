"""Build the referee player: bigdata's policy player plus controls it lacked.

    python -B research/referee/make.py

Everything is patched from bigdata's own sources, so `POLB:2:2+RC` here plays
the published games move for move. New:

  ORD:T:2   bigdata's oracle: sort quiets by Stockfish's evaluation of each child
  ORD:N:2   the same code with Heracles' own evaluation in place of Stockfish's
  ORD:Z:2   the same code with every evaluation set to zero, which leaves the
            oracle's exchange guard and its bonus for checks
  +S        512 KiB transposition table and 256 KiB evaluation cache, roughly
            what is left of a 4 MiB machine after RAM1C's tables

The fifth field of an answer is the nodes sorted, the sixth the evaluations
the sort asked for.
"""

import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BIG = ROOT / "research/bigdata"
ENGINE = ROOT / "heracles/engine"
SIMPLE = ROOT / "research/simple"
OUT = HERE / "build"
EXE = OUT / "player.exe"

ORACLE = r"""
extern void open_teacher(const char *weights);
extern int teacher_raw(const char *fen);
static char g_judge;            /* T, N, Z or 0 */
static unsigned g_evals;
enum { SF_MEMO = 1 << 18 };
static struct { uint64_t key; int val; } g_sf_memo[SF_MEMO];

static uint64_t mix64(uint64_t x) {
    x += UINT64_C(0x9e3779b97f4a7c15);
    x = (x ^ (x >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
    x = (x ^ (x >> 27)) * UINT64_C(0x94d049bb133111eb);
    return x ^ (x >> 31);
}

static int judge(const Board *b) {
    if (g_judge == 'Z') return 0;
    ++g_evals;
    if (g_judge == 'N') {       /* never stored: a cached value changes the frontier rule */
        int seen = cached_eval(b);
        return seen != NO_EVAL ? seen : nnue_eval_board(b);
    }
    uint64_t key = b->hash | ((uint64_t)b->hash_hi << 32);
    unsigned at = (unsigned)(mix64(key) & (SF_MEMO - 1));
    if (g_sf_memo[at].key == key) return g_sf_memo[at].val;
    char fen[192];
    board_to_fen(b, fen, sizeof fen);
    size_t n = strlen(fen) - 3;
    snprintf(fen + n, sizeof fen - n, "%u %u", (unsigned)b->halfmove, b->ply / 2u + 1);
    int v = clamp((teacher_raw(fen) * 2) / 7, -20000, 20000);
    g_sf_memo[at].key = key;
    g_sf_memo[at].val = v;
    return v;
}

/* bigdata/probe_policy.c, PORD, with the source of the evaluation left open */
static void order_quiets_oracle(Board *b, MoveList *list, int ply) {
    ++g_pol_calls;
    int value[256], hist[256];
    order_quiets(b, list, ply);
    for (int i = 0; i < list->count; ++i) {
        HMove m = list->move[i];
        hist[i] = list->score[i];
        Undo undo;
        if (!make_move(b, m, &undo)) { value[i] = -30000; continue; }
        int sc;
        if (in_check(b, b->side)) {
            unmake_move(b, &undo);
            sc = see_ge(b, m, 0) ? 1500 : -800;
        } else {
            sc = -judge(b);
            unmake_move(b, &undo);
            if (!see_ge(b, m, 0)) sc -= 900;
        }
        value[i] = sc;
    }
    for (int i = 1; i < list->count; ++i) {
        HMove mv = list->move[i];
        int ps = value[i], hs = hist[i], j = i - 1;
        for (; j >= 0 && value[j] < ps; --j) {
            list->move[j + 1] = list->move[j];
            value[j + 1] = value[j];
            hist[j + 1] = hist[j];
        }
        list->move[j + 1] = mv;
        value[j + 1] = ps;
        hist[j + 1] = hs;
    }
    for (int i = 0; i < list->count; ++i) list->score[i] = hist[i];
}
"""


def patch(text, pairs):
    for old, new in pairs:
        if text.count(old) != 1:
            raise ValueError(f"{text.count(old)} matches: {old!r}")
        text = text.replace(old, new)
    return text


def main():
    OUT.mkdir(exist_ok=True)
    player = patch((BIG / "play_policy68k.c").read_text(encoding="utf8"), [
        ('#include "eval.c"\n', '#include "eval_sized.inc"\n'),
        ("static void order_quiets_pol68k(", ORACLE + "\nstatic void order_quiets_pol68k("),
        ("    g_cur_has_pol[ply] = false;\n    if (!g_pol_mode || !g_has_pol",
         "    g_cur_has_pol[ply] = false;\n"
         "    if (g_judge && !check && depth >= g_pol_depth && list->count > 1) {\n"
         "        order_quiets_oracle(b, list, ply);\n        return;\n    }\n"
         "    if (!g_pol_mode || !g_has_pol"),
        ('    if (strcmp(argv[1], "none") != 0) {', '    if (strcmp(argv[1], "none") && !strstr(argv[1], ".nnue")) {'),
        ("    if (!cap || cap % 64 || !tt_init(1u << 20)) return 2;\n",
         '    bool small = strstr(argv[3], "+S");\n'
         "    if (small) g_eval_mask = 65535u;\n"
         "    if (!cap || cap % 64 || !tt_init(small ? 1u << 19 : 1u << 20)) return 2;\n"),
        ('    if (strncmp(mbuf, "POLLMR:", 7) == 0) {',
         '    if (strncmp(mbuf, "ORD:", 4) == 0) {\n'
         "        g_judge = mbuf[4];\n        g_pol_depth = atoi(mbuf + 6);\n"
         "        if (g_judge == 'T') open_teacher(argv[1]);\n    }\n"
         '    else if (strncmp(mbuf, "POLLMR:", 7) == 0) {'),
        ("            g_pol_calls = 0;\n", "            g_pol_calls = 0;\n            g_evals = 0;\n"),
        ('%d,%d,%u,%u]\\n", text, r.score, r.depth, (unsigned)r.nodes, g_pol_calls);',
         '%d,%d,%u,%u,%u]\\n", text, r.score, r.depth, (unsigned)r.nodes, g_pol_calls, g_evals);'),
        ("            forget();\n            printf", "            forget();\n"
         "            memset(g_sf_memo, 0, sizeof g_sf_memo);\n            printf"),
    ])
    (OUT / "player.c").write_text(player, encoding="utf8")
    (OUT / "eval_sized.inc").write_text(patch((ENGINE / "eval.c").read_text(encoding="utf8"), [
        ("#define EVAL_TT_MASK (EVAL_TT_SIZE - 1u)", "static uint32_t g_eval_mask = EVAL_TT_SIZE - 1u;\n#define EVAL_TT_MASK g_eval_mask"),
    ]), encoding="utf8")
    built = BIG / "build"
    subprocess.run([os.getenv("CC", "gcc"), "-std=gnu11", "-O3", "-march=native", "-fwrapv", "-ffast-math",
                    "-I", OUT, "-I", built, "-I", SIMPLE, "-I", ENGINE, "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
                    "-c", OUT / "player.c", "-o", OUT / "player.o"], check=True)
    teacher = sorted((ROOT / "research/continuations/build").glob("sf_*.o"))
    assert len(teacher) > 10, "Stockfish objects are missing from research/continuations/build"
    subprocess.run([os.getenv("CXX", "g++"), "-static", "-Wl,--stack,33554432", OUT / "player.o",
                    *(built / f"{n}.o" for n in ("p68_eval", "pb_board", "pb_movegen", "pb_nnue")),
                    *teacher, "-o", EXE, "-lpthread"], check=True)
    print("built", EXE)


if __name__ == "__main__":
    main()
