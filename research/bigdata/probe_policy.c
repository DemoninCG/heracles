/* Timebox 1 (Frontier 1): Exact Policy Move-Ordering & Selective Pruning (LMR/LMP) Oracle
 * inside Heracles 3.6 Simple (linking in-process Stockfish 19 static NNUE via sf_*.o).
 *
 * Modes (argv[3]):
 *   H            : exact Heracles 3.6 baseline (verified bit-identical to simple.exe)
 *   PORD:<d>     : pure SF19 1-ply policy quiet move ordering at depth >= d (zero LMR/LMP change)
 *   PLMR:<d>     : SF19 1-ply policy ordering + policy-guided LMR & LMP at depth >= d
 *   PLMR2:<d>    : stronger policy-guided LMR/LMP (top-1 ext/unreduced, rank>=4 +1, rank>=10 +2)
 *   PQORD:<d>    : policy ordering at depth >= d + tactical capture ordering by SF19 1-ply
 */
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "policy.h"
#include "nnue.h"
#include "nnue_data_v33.h"

extern void open_teacher(const char *weights);
extern int teacher_raw(const char *fen);

static int g_pol_mode = 0;   /* 0=H, 1=PORD, 2=PLMR, 3=PLMR2, 4=PQORD, 5=PBLEND, 6=PBLENDLMR */
static int g_pol_depth = 2;
static unsigned g_pol_nodes = 0;
static unsigned g_sf_calls = 0;

/* Memoize SF19 static eval by 64-bit board hash (256K entries -> fast across re-searches) */
enum { SF_MEMO = 1 << 18 };
static struct { uint64_t key; int val; } g_sf_memo[SF_MEMO];

static uint64_t mix64(uint64_t x) {
    x += UINT64_C(0x9e3779b97f4a7c15);
    x = (x ^ (x >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
    x = (x ^ (x >> 27)) * UINT64_C(0x94d049bb133111eb);
    return x ^ (x >> 31);
}

static int sf19_eval_board(const Board *b) {
    uint64_t key = b->hash | ((uint64_t)b->hash_hi << 32);
    unsigned at = (unsigned)(mix64(key) & (SF_MEMO - 1));
    if (g_sf_memo[at].key == key) return g_sf_memo[at].val;
    char fen[192];
    board_to_fen(b, fen, sizeof fen);
    size_t n = strlen(fen) - 3;
    snprintf(fen + n, sizeof fen - n, "%u %u", (unsigned)b->halfmove, b->ply / 2u + 1);
    int v = clamp((teacher_raw(fen) * 2) / 7, -20000, 20000);
    ++g_sf_calls;
    g_sf_memo[at].key = key;
    g_sf_memo[at].val = v;
    return v;
}

/* Per-ply policy rank array for current node's quiet moves (populated in children()) */
static int g_cur_pol_rank[MAX_PLY + 4];
static bool g_cur_has_pol[MAX_PLY + 4];

#include "tt.c"
#include "eval.c"
#include "../simple/history.c"

void clear_evaluation(void) { memset(g_eval_tt, 0, sizeof g_eval_tt); }
int cached_eval(const Board *b) {
    const EvalEntry *entry = &g_eval_tt[b->hash & EVAL_TT_MASK];
    return entry->key16 == (b->hash_hi | 1u) ? entry->score : NO_EVAL;
}
static void forget(void) { tt_clear(); clear_evaluation(); clear_history(); }

/* Score and sort quiet moves using SF19 1-ply policy + SEE safety filter */
static void order_quiets_policy(Board *b, MoveList *list, int ply, int depth, bool check) {
    g_cur_has_pol[ply] = false;
    if (!g_pol_mode || check || depth < g_pol_depth || list->count <= 1) {
        order_quiets(b, list, ply);
        return;
    }
    ++g_pol_nodes;
    g_cur_has_pol[ply] = true;
    int pol_score[256];
    int hist_score[256];
    /* Keep Heracles history score for LMR/history pruning compatibility! */
    order_quiets(b, list, ply);
    for (int i = 0; i < list->count; ++i) {
        HMove m = list->move[i];
        hist_score[i] = list->score[i];
        Undo undo;
        if (!make_move(b, m, &undo)) {
            pol_score[i] = -30000;
            continue;
        }
        int sc;
        if (in_check(b, b->side)) {
            /* Checking quiet move: bonus if safe, penalty if losing piece */
            unmake_move(b, &undo);
            sc = see_ge(b, m, 0) ? 1500 : -800;
        } else {
            sc = -sf19_eval_board(b);
            unmake_move(b, &undo);
            if (!see_ge(b, m, 0)) sc -= 900; /* 1-ply static SF19 safety guard */
        }
        pol_score[i] = sc;
    }
    if (g_pol_mode == 5 || g_pol_mode == 6) {
        /* Blend SF19 1-ply policy prior (relative to median/best) WITH Heracles in-tree history! */
        int best_p = -30000;
        for (int i = 0; i < list->count; ++i) if (pol_score[i] > best_p) best_p = pol_score[i];
        for (int i = 0; i < list->count; ++i) {
            int rel_cp = clamp(pol_score[i] - best_p, -600, 0);
            /* Heracles history scale is ~[-16384..+16384]; 1 cp policy ~ 25 hist units */
            pol_score[i] = hist_score[i] + rel_cp * 25;
        }
    }
    /* Insertion sort descending by pol_score while preserving each move's hist_score in list->score! */
    for (int i = 1; i < list->count; ++i) {
        HMove mv = list->move[i];
        int ps = pol_score[i];
        int hs = hist_score[i];
        int j = i - 1;
        while (j >= 0 && pol_score[j] < ps) {
            list->move[j + 1] = list->move[j];
            pol_score[j + 1] = pol_score[j];
            hist_score[j + 1] = hist_score[j];
            --j;
        }
        list->move[j + 1] = mv;
        pol_score[j + 1] = ps;
        hist_score[j + 1] = hs;
    }
    for (int i = 0; i < list->count; ++i) list->score[i] = hist_score[i];
}

static void order_tactics_policy(Board *b, MoveList *list, HMove hash, bool check, int depth) {
    order_tactics(b, list, hash, check);
    if (g_pol_mode != 4 || check || depth < g_pol_depth || list->count <= 1) return;
    int pol_score[256];
    for (int i = 0; i < list->count; ++i) {
        HMove m = list->move[i];
        if (m == hash) { pol_score[i] = 30000; continue; }
        Undo undo;
        if (!make_move(b, m, &undo)) { pol_score[i] = -30000; continue; }
        int sc;
        if (in_check(b, b->side)) {
            unmake_move(b, &undo);
            sc = see_ge(b, m, 0) ? 2000 : -500;
        } else {
            sc = -sf19_eval_board(b);
            unmake_move(b, &undo);
            if (!see_ge(b, m, 0)) sc -= 600;
        }
        pol_score[i] = sc;
    }
    for (int i = 1; i < list->count; ++i) {
        HMove mv = list->move[i];
        int ps = pol_score[i];
        int j = i - 1;
        while (j >= 0 && pol_score[j] < ps) {
            list->move[j + 1] = list->move[j];
            pol_score[j + 1] = pol_score[j];
            --j;
        }
        list->move[j + 1] = mv;
        pol_score[j + 1] = ps;
    }
}

static int policy_lmr_adjust(int ply, int depth, int r) {
    if (!(g_pol_mode == 2 || g_pol_mode == 3 || g_pol_mode == 6) || !g_cur_has_pol[ply]) return r;
    int rk = g_cur_pol_rank[ply];
    if (rk < 0) return r;
    if (g_pol_mode == 2 || g_pol_mode == 6) {
        if (rk <= 1) r -= 1;
        else if (rk >= 12) r += 2;
        else if (rk >= 5) r += 1;
    } else if (g_pol_mode == 3) {
        if (rk == 0) r -= 2;
        else if (rk <= 2) r -= 1;
        else if (rk >= 10) r += 2;
        else if (rk >= 4) r += 1;
    }
    return clamp(r, 0, depth - 2);
}

static bool policy_lmp_override(int ply, bool base_enough) {
    if (!(g_pol_mode == 2 || g_pol_mode == 3 || g_pol_mode == 6) || !g_cur_has_pol[ply]) return base_enough;
    int rk = g_cur_pol_rank[ply];
    if (rk < 0) return base_enough;
    if (rk <= 1) return false; /* Never LMP-prune top-2 policy moves */
    return base_enough;
}

#include "policy_search.inc"

static void load_line(Board *b, char *line) {
    line[strcspn(line, "\r\n")] = 0;
    char *history = strchr(line, '\t');
    if (history) *history++ = 0;
    if (!board_set_fen(b, line)) abort();
    if (history) for (char *s = strtok(history, " "); s; s = strtok(NULL, " ")) {
        Undo undo;
        HMove m = move_from_str(b, s);
        if (!m || !make_move(b, m, &undo)) abort();
    }
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "Usage: probe_policy <sf19.nnue|none> <nodes> <H|PORD:d|PLMR:d|PLMR2:d|PQORD:d>\n");
        return 1;
    }
    nnue_init();
    unsigned cap = (unsigned)strtoul(argv[2], NULL, 10);
    if (!cap || cap % 64 || !tt_init(1u << 20)) return 2;

    if (strncmp(argv[3], "PORD:", 5) == 0) { g_pol_mode = 1; g_pol_depth = atoi(argv[3] + 5); }
    else if (strncmp(argv[3], "PLMR2:", 6) == 0) { g_pol_mode = 3; g_pol_depth = atoi(argv[3] + 6); }
    else if (strncmp(argv[3], "PLMR:", 5) == 0) { g_pol_mode = 2; g_pol_depth = atoi(argv[3] + 5); }
    else if (strncmp(argv[3], "PQORD:", 6) == 0) { g_pol_mode = 4; g_pol_depth = atoi(argv[3] + 6); }
    else if (strncmp(argv[3], "PBLENDLMR:", 10) == 0) { g_pol_mode = 6; g_pol_depth = atoi(argv[3] + 10); }
    else if (strncmp(argv[3], "PBLEND:", 7) == 0) { g_pol_mode = 5; g_pol_depth = atoi(argv[3] + 7); }
    else { g_pol_mode = 0; }

    if (g_pol_mode > 0 && strcmp(argv[1], "none") != 0) open_teacher(argv[1]);

    Board b;
    board_set_startpos(&b);
    forget();
    char input[8192], text[8];
    printf("ready\n");
    fflush(stdout);
    while (fgets(input, sizeof input, stdin)) {
        if (!strncmp(input, "quit", 4)) break;
        if (!strncmp(input, "new", 3)) {
            forget();
            memset(g_sf_memo, 0, sizeof g_sf_memo);
            printf("ready\n");
        } else {
            load_line(&b, input);
            memset(g_cur_has_pol, 0, sizeof g_cur_has_pol);
            g_pol_nodes = 0;
            g_sf_calls = 0;
            Result r = body_choose(&b, cap, 0, NULL);
            move_to_str(r.move, text);
            printf("[\"%s\",%d,%d,%u,%u]\n", text, r.score, r.depth, (unsigned)r.nodes, g_pol_nodes);
        }
        fflush(stdout);
    }
    return 0;
}
