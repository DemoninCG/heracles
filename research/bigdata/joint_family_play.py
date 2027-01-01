"""Complete End-to-End Unified Mac Plus Player (joint_family.exe):
Runs F7 (KB8 H=96, 3-bit 4xint8 SWAR 2D-PairLUT) as the actual base evaluator +
Joint_K16_F7 / Joint_K16_F7_T3 (.jfam) as the single shared-ctx Family Pricer (FAMH: 0 make_move,
0 in_check, 3.1 lazy see_ge/family) + optional RAM1C (+RC+S, 4 MiB RAM budget!).

Modes:
  H                exact Heracles 3.6 baseline
  JFAM[+F7][+RC][+S][:D2]
    +F7 : replace Heracles 3.6 H112 base eval with F7_fcal.plut on ALL non-family nodes!
    +RC : add RAM1C (collision-free 131K 1/2/4-ply cont hist + 5-table corrhist)
    +S  : halve TT (512 KiB) + eval cache (256 KiB) to fit 4 MiB Mac Plus RAM
    :D2 : price families only at depth >= 2 (1.051x / 1.079x real MC68000 clocks!)
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import chess
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"
REF = ROOT / "research/referee"
ENGINE = ROOT / "heracles/engine"
SIMPLE = ROOT / "research/simple"
OUT = BIG / "build"
EXE = OUT / "joint_family.exe"

sys.path.insert(0, str(BIG))
from match_big import cluster_ci, elo  # noqa: E402

DRIVER_C = r"""
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "policy.h"
#include "nnue.h"
#include "nnue_data_v33.h"

typedef int (*see_fn_t)(const void *board_ctx, int move_idx);
extern int jf_load_f7(const char *path);
extern int jf_load_fam(const char *path);
extern int jf_uses_h36(void);
extern int jf_eval_f7_base(const uint8_t sq[], const uint8_t pc[], int nf, int stm, int wk, int bk, int bkt, int mat_white);
extern double jf_price_family(
    const uint8_t sq[], const uint8_t pc[], int nf,
    int stm, int wk, int bk, int bkt,
    const uint8_t mv_pt[], const uint8_t mv_fr[], const uint8_t mv_to[],
    const uint8_t mv_special[], int n_moves,
    see_fn_t see_cb, const void *board_ctx,
    int out_delta[], int8_t out_order[], uint8_t out_plain[]
);
extern double jf_price_family_h36(
    const float h36_au[112], const float h36_at[112], float h36_sc_cp,
    const uint8_t sq[], const uint8_t pc[], int nf,
    int stm, int wk, int bk, int bkt,
    const uint8_t mv_pt[], const uint8_t mv_fr[], const uint8_t mv_to[],
    const uint8_t mv_special[], int n_moves,
    see_fn_t see_cb, const void *board_ctx,
    int out_delta[], int8_t out_order[], uint8_t out_plain[]
);

static int g_family = 0;
static int g_use_f7_base = 0;
static int g_fam_min_d = 1;
static bool g_keep_child = false;
int g_ram_mode = 0;
static unsigned g_pol_calls = 0;
unsigned g_net_all = 0;

static int g_cur_pol_rank[MAX_PLY + 8];
static bool g_cur_has_pol[MAX_PLY + 8];
static int g_price[MAX_PLY + 8][256];
static bool g_priced[MAX_PLY + 8][256];
static int g_pred_store[MAX_PLY + 9];
#define g_pred (g_pred_store + 1)

static void extract_pieces(const Board *b, uint8_t sq[32], uint8_t pc[32], int *nf_o, int *wk_o, int *bk_o, int *bkt_o) {
    static const int bucket[25] = {0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7};
    int nf = 0, wk = 0, bk = 0;
    for (int side = 0; side < 2; ++side) {
        int base = side * 6;
        for (int i = 0; i < b->npcount[side]; ++i) {
            uint8_t s88 = b->nplist[side][i];
            int s64 = ((s88 & 0x70) >> 1) | (s88 & 7);
            int c = base + (b->sq[s88] & 7) - 1;
            sq[nf] = (uint8_t)s64; pc[nf] = (uint8_t)c;
            if (c == 5) wk = s64; else if (c == 11) bk = s64;
            ++nf;
        }
        for (int i = 0; i < b->pwcount[side]; ++i) {
            uint8_t s88 = b->pwlist[side][i];
            sq[nf] = (uint8_t)(((s88 & 0x70) >> 1) | (s88 & 7));
            pc[nf++] = (uint8_t)base;
        }
    }
    *nf_o = nf; *wk_o = wk; *bk_o = bk; *bkt_o = bucket[clamp(b->phase, 0, 24)];
}

static Score base_eval_dispatch(const Board *b) {
    if (g_use_f7_base && !in_check(b, b->side)) {
        uint8_t sq[32], pc[32]; int nf, wk, bk, bkt;
        extract_pieces(b, sq, pc, &nf, &wk, &bk, &bkt);
        return (Score)jf_eval_f7_base(sq, pc, nf, b->side, wk, bk, bkt, b->mat);
    }
    return nnue_eval_board(b);
}

#include "tt.c"
#define nnue_eval_board base_eval_dispatch
#include "famv2_eval_sized.inc"
#undef nnue_eval_board
#include "ramhist_history.inc"

void clear_evaluation(void) { memset(g_eval_tt, 0, sizeof g_eval_tt); }
int cached_eval(const Board *b) {
    const EvalEntry *entry = &g_eval_tt[b->hash & EVAL_TT_MASK];
    return entry->key16 == (b->hash_hi | 1u) ? entry->score : NO_EVAL;
}
static void forget(void) { tt_clear(); clear_evaluation(); clear_history(); }

static const uint8_t H36_PERM[112] = {
    1, 3, 5, 6, 9, 11, 12, 14, 16, 19, 21, 22, 25, 26, 18, 4,
    28, 13, 31, 32, 34, 37, 39, 35, 27, 40, 43, 44, 46, 47, 30, 49,
    51, 53, 50, 55, 56, 59, 60, 63, 64, 66, 69, 71, 72, 74, 77, 38,
    23, 79, 42, 81, 80, 83, 84, 86, 89, 90, 52, 78, 93, 88, 65, 8,
    62, 20, 76, 54, 94, 29, 36, 17, 96, 2, 99, 101, 10, 103, 104, 91,
    82, 41, 106, 15, 98, 97, 108, 57, 70, 107, 100, 7, 102, 73, 24, 109,
    33, 85, 111, 67, 105, 87, 58, 45, 95, 75, 48, 110, 61, 92, 68, 0
};

typedef struct { const Board *b; const MoveList *list; } SeeCtx;
static int lazy_see_cb(const void *ctx, int idx) {
    const SeeCtx *sc = (const SeeCtx *)ctx;
    return see_ge(sc->b, sc->list->move[idx], 0);
}

static void order_quiets_pol68k(Board *b, MoveList *list, int ply, int depth, bool check, bool only_pushes) {
    g_cur_has_pol[ply] = false;
    if (!g_family || check || only_pushes || depth < g_fam_min_d || list->count <= 1) {
        order_quiets(b, list, ply);
        return;
    }
    ++g_pol_calls;
    order_quiets(b, list, ply);
    int n = list->count;

    uint8_t sq[32], pc[32]; int nf, wk, bk, bkt;
    extract_pieces(b, sq, pc, &nf, &wk, &bk, &bkt);

    int hist[256], delta[256], value[256];
    uint8_t mv_pt[256], mv_fr[256], mv_to[256], mv_sp[256], plain[256];
    int8_t ord[256];
    for (int i = 0; i < n; ++i) {
        HMove m = list->move[i]; int flags = MV_FLAGS(m);
        hist[i] = list->score[i];
        mv_pt[i] = (uint8_t)((b->sq[MV_FROM88(m)] & 7) - 1);
        mv_fr[i] = (uint8_t)MV_FROM64(m);
        mv_to[i] = (uint8_t)MV_TO64(m);
        mv_sp[i] = (MV_IS_PROMO(m) || flags == MF_CASTLE_K || flags == MF_CASTLE_Q) ? 1 : 0;
    }

    SeeCtx sctx = { b, list };
    double jval;
    if (jf_uses_h36()) {
        /* Read Heracles 3.6's ALREADY-MAINTAINED H=112 accumulator + parent static eval! */
        NnueAcc tmp_acc;
        const NnueAcc *acc = b->acc;
        Score p_sc;
        if (!acc) { nnue_refresh_slot(b, &tmp_acc); acc = &tmp_acc; p_sc = nnue_eval_board(b); }
        else { p_sc = nnue_eval_board(b); }
        float raw_u[112], raw_t[112], au[112], at[112];
        const float unit = 1.0f / 128.0f;
        for (int half = 0; half < 2; ++half) {
            const int32_t *v = (half ^ b->side) ? acc->b : acc->w;
            float *dst = half ? raw_t : raw_u;
            for (int i = 0; i < 56; ++i) {
                uint32_t x = (uint32_t)v[i];
                dst[2 * i]     = unit * clamp((int16_t)x >> 2, 0, 127);
                dst[2 * i + 1] = unit * clamp((int16_t)((x + 32768u) >> 16) >> 2, 0, 127);
            }
        }
        for (int i = 0; i < 112; ++i) { au[i] = raw_u[H36_PERM[i]]; at[i] = raw_t[H36_PERM[i]]; }
        jval = jf_price_family_h36(
            au, at, (float)p_sc,
            sq, pc, nf, b->side, wk, bk, bkt,
            mv_pt, mv_fr, mv_to, mv_sp, n,
            lazy_see_cb, &sctx, delta, ord, plain
        );
    } else {
        jval = jf_price_family(
            sq, pc, nf, b->side, wk, bk, bkt,
            mv_pt, mv_fr, mv_to, mv_sp, n,
            lazy_see_cb, &sctx, delta, ord, plain
        );
    }

    double sum = 0.0; int count = 0;
    for (int i = 0; i < n; ++i) if (plain[i]) { sum += delta[i]; ++count; }
    if (!count) return;
    double level = jval - sum / count;

    int best = -30000;
    for (int i = 0; i < n; ++i) {
        if (plain[i]) { value[i] = (int)lrint(level + delta[i]); if (value[i] > best) best = value[i]; }
        else value[i] = 0;
    }
    for (int i = 0; i < n; ++i) {
        if (!plain[i]) value[i] = (ord[i] == 1) ? best + 50 : (ord[i] == 0 ? best - 20 : (int)lrint(level) - 900);
    }
    int key[256];
    for (int i = 0; i < n; ++i) key[i] = (hist[i] >= 10000) ? 1000000 : hist[i] + 40 * (value[i] - best);
    for (int i = 1; i < n; ++i) {
        HMove mv = list->move[i];
        int k = key[i], h = hist[i], v = value[i], j = i - 1;
        uint8_t p = plain[i];
        for (; j >= 0 && key[j] < k; --j) {
            list->move[j + 1] = list->move[j]; key[j + 1] = key[j];
            hist[j + 1] = hist[j]; value[j + 1] = value[j]; plain[j + 1] = plain[j];
        }
        list->move[j + 1] = mv; key[j + 1] = k; hist[j + 1] = h; value[j + 1] = v; plain[j + 1] = p;
    }
    for (int i = 0; i < n; ++i) {
        list->score[i] = hist[i];
        g_price[ply][i] = value[i];
        g_priced[ply][i] = (plain[i] != 0);
    }
    g_cur_has_pol[ply] = true;
}

static int policy_lmr_adjust(int ply, int depth, int r) { (void)ply; (void)depth; return r; }
static bool policy_lmp_override(int ply, bool base_enough) { (void)ply; return base_enough; }

#include "famv2_search.inc"

static void load_line(Board *b, char *line) {
    line[strcspn(line, "\r\n")] = 0;
    char *history = strchr(line, '\t');
    if (history) *history++ = 0;
    if (!board_set_fen(b, line)) abort();
    if (history) for (char *s = strtok(history, " "); s; s = strtok(NULL, " ")) {
        Undo undo; HMove m = move_from_str(b, s);
        if (!m || !make_move(b, m, &undo)) abort();
    }
}

int main(int argc, char **argv) {
    if (argc < 5) {
        fprintf(stderr, "Usage: joint_family <f7.plut|none> <nodes> <policy> <model.jfam|none>\n");
        return 1;
    }
    nnue_init();
    if (strcmp(argv[1], "none") != 0 && !jf_load_f7(argv[1])) { fprintf(stderr, "Failed f7: %s\n", argv[1]); return 2; }
    unsigned cap = (unsigned)strtoul(argv[2], NULL, 10);
    bool small = strstr(argv[3], "+S") != NULL;
    if (small) g_eval_mask = 65535u;
    if (!cap || cap % 64 || !tt_init(small ? (1u << 19) : (1u << 20))) return 2;

    if (strstr(argv[3], "+F7")) g_use_f7_base = 1;
    if (strstr(argv[3], "+RC")) g_ram_mode = 4;
    if (strstr(argv[3], ":D2")) g_fam_min_d = 2;
    if (strncmp(argv[3], "JFAM", 4) == 0) {
        g_family = 1;
        if (!jf_load_fam(argv[4])) { fprintf(stderr, "Failed jfam: %s\n", argv[4]); return 3; }
    }

    Board b; board_set_startpos(&b); forget();
    char input[8192], text[8];
    printf("ready\n"); fflush(stdout);
    while (fgets(input, sizeof input, stdin)) {
        if (!strncmp(input, "quit", 4)) break;
        if (!strncmp(input, "new", 3)) { forget(); printf("ready\n"); }
        else {
            load_line(&b, input);
            memset(g_cur_has_pol, 0, sizeof g_cur_has_pol);
            g_pol_calls = 0; g_net_all = 0;
            Result r = body_choose(&b, cap, 0, NULL);
            move_to_str(r.move, text);
            printf("[\"%s\",%d,%d,%u,%u,%u]\n", text, r.score, r.depth, (unsigned)r.nodes, g_pol_calls, g_net_all);
        }
        fflush(stdout);
    }
    return 0;
}
"""


def build():
    OUT.mkdir(exist_ok=True)
    (OUT / "joint_family.c").write_text(DRIVER_C, encoding="utf8")
    subprocess.run([
        os.getenv("CXX", "g++"), "-std=c++20", "-O3", "-march=native", "-ffast-math", "-fwrapv",
        "-I", str(BIG), "-I", str(ROOT / "research/envelope"),
        "-c", str(BIG / "joint_family_eval.cpp"), "-o", str(OUT / "jf_eval.o"),
    ], check=True)
    subprocess.run([
        os.getenv("CC", "gcc"), "-std=gnu11", "-O3", "-march=native", "-fwrapv", "-ffast-math",
        "-I", str(OUT), "-I", str(SIMPLE), "-I", str(ENGINE),
        "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
        "-c", str(OUT / "joint_family.c"), "-o", str(OUT / "jf_main.o"),
    ], check=True)
    objs = [str(OUT / f"pb_{n}.o") for n in ("board", "movegen", "nnue")]
    subprocess.run([
        os.getenv("CXX", "g++"), "-static", "-Wl,--stack,33554432",
        str(OUT / "jf_main.o"), str(OUT / "jf_eval.o"), *objs,
        "-o", str(EXE),
    ], check=True)
    print(f"Built {EXE}", flush=True)


def spawn(f7, cap, policy, jfam):
    p = subprocess.Popen([str(EXE), str(f7), str(cap), policy, str(jfam)],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1, creationflags=0x4000)
    assert p.stdout.readline().strip() == "ready"
    return p


def ask(p, line):
    p.stdin.write(line + "\n"); p.stdin.flush()
    out = p.stdout.readline()
    if not out: raise RuntimeError(f"Engine died on {line}")
    return out.strip()


def play_game(fen, players, chall_white):
    board = chess.Board(fen); line, turns = [], []; first = board.turn
    for p in players: assert ask(p, "new") == "ready"
    while True:
        end = board.outcome(claim_draw=True)
        if end:
            mine = end.winner is not None and (end.winner == first) == chall_white
            return [1 if end.winner is None else 2 * int(mine), end.termination.name, turns]
        if len(line) >= 400: return [1, "cap", turns]
        who = 0 if (board.turn == first) == chall_white else 1
        ans = json.loads(ask(players[who], fen + ("\t" + " ".join(line) if line else "")))
        board.push_uci(ans[0]); line.append(ans[0]); turns.append(ans)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("name", nargs="?")
    p.add_argument("policy", nargs="?")
    p.add_argument("--f7", default=str(BIG / "models/F7_fcal.plut"))
    p.add_argument("--jfam", default=str(BIG / "models/Joint_K16_F7_T3.jfam"))
    p.add_argument("--cap", type=int, default=65536)
    p.add_argument("--other", type=int, default=None)
    p.add_argument("--first", type=int, default=0)
    p.add_argument("--n", type=int, default=256)
    p.add_argument("-j", type=int, default=6)
    p.add_argument("--build", action="store_true")
    a = p.parse_args()
    if a.build or not EXE.exists():
        build()
        if a.build and not a.name: return

    other_cap = a.other or a.cap
    with gzip.open(REF / "starts.jsonl.gz", "rt") as f:
        starts = [json.loads(s) for s in f]
    cluster_map = {r["id"]: r["cluster"] for r in starts}
    items = starts[a.first:a.first + a.n]

    def work(k):
        pa = spawn(a.f7, a.cap, a.policy, a.jfam)
        pb = spawn("none", other_cap, "H", "none")
        res = []
        try:
            for s in items[k::a.j]:
                res.append({"id": s["id"], "games": [play_game(s["fen"], (pa, pb), True), play_game(s["fen"], (pa, pb), False)]})
        finally:
            for proc in (pa, pb): proc.kill()
        return res

    t0 = time.monotonic()
    with ThreadPoolExecutor(a.j) as pool:
        rows = sorted((r for part in pool.map(work, range(a.j)) for r in part), key=lambda r: r["id"])
    dt = time.monotonic() - t0

    out_path = BIG / "matches" / f"{a.name}.jsonl.gz"
    hdr = dict(name=a.name, policy=a.policy, f7=a.f7, jfam=a.jfam, cap=a.cap, other=other_cap,
               book="referee/starts", seconds=round(dt, 1))
    with gzip.open(out_path, "wt") as f:
        f.write(json.dumps(hdr) + "\n")
        for r in rows: f.write(json.dumps(r, separators=(",", ":")) + "\n")

    pairs = [sum(g[0] for g in r["games"]) / 4.0 for r in rows]
    games = [g for r in rows for g in r["games"]]
    w = Counter(g[0] for g in games)
    m, lo, hi = cluster_ci(pairs, [cluster_map[r["id"]] for r in rows])
    mine = np.array([t[2:6] for r in rows for k, g in enumerate(r["games"]) for t in g[2][k::2]], float).mean(0)
    base = np.array([t[2:6] for r in rows for k, g in enumerate(r["games"]) for t in g[2][1 - k::2]], float).mean(0)
    saved_pct = 100.0 * (1.0 - (mine[3] / max(mine[1], 1)) / (base[3] / max(base[1], 1)))
    print(f"{a.name:28s} {a.policy:>16s}@{a.cap} v H@{other_cap} | +{w[2]} ={w[1]} -{w[0]} | "
          f"{100*m:5.2f}% [{100*lo:5.2f},{100*hi:5.2f}] | {elo(m):+6.1f} [{elo(lo):+6.1f},{elo(hi):+6.1f}] | "
          f"d {mine[0]:.2f}/{base[0]:.2f} | fam {mine[2]:.0f} | ev {mine[3]:.0f}/{base[3]:.0f} (save {saved_pct:.1f}%) | {dt:.0f}s", flush=True)


if __name__ == "__main__":
    main()
