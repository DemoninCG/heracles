/* Unified stacking C11 search driver for research/bigdata/ architectures.
 * Supports:
 *   - H / H+C           (Heracles 3.6 baseline, optionally + 5-table RAM corrhist)
 *   - ALL / ALL+C       (main model everywhere)
 *   - MAIN:d:g[+C]      (main model at depth>=d with gain g inheritance)
 *   - MAING:d:g:M[+C]   (depth-1 window-gated main model)
 *   - Optional 5th arg <base.plut> replaces H3.6 as the fast qsearch/base evaluator!
 * Leaves play_big.c, play_big.exe, play_hybrid.exe, and research/simple/ untouched.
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

extern int big_load(const char *path);
extern int big_eval_raw(const uint8_t sq[], const uint8_t pc[], int nf, int side, int wk, int bk, int bkt, int mat_white);
extern int base_plut_load(const char *path);
extern int base_plut_eval_raw(const uint8_t sq[], const uint8_t pc[], int nf, int side, int wk, int bk, int bkt, int mat_white);

static bool g_has_big = false;
static bool g_has_base_plut = false;
static bool g_full = false;
static char g_mode = 'H';
static int g_from_depth = 1;
static float g_gain = 0.5f;
static int g_gate_margin = 0;
int g_corr_mode = 0; /* 0 = exact H3.6 2-table, 3 = replicated HH-5tbl-main+q */
static unsigned g_calls = 0;

static void extract_board_lists(const Board *b, uint8_t sq[32], uint8_t pc[32], int *nf_out, int *wk_out, int *bk_out, int *bkt_out) {
    static const int bucket[25] = {0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7};
    int nf = 0, wk = 0, bk = 0;
    for (int side = 0; side < 2; ++side) {
        int base = side * 6;
        int np = b->npcount[side];
        const uint8_t *nl = b->nplist[side];
        for (int i = 0; i < np; ++i) {
            uint8_t s88 = nl[i];
            int s64 = ((s88 & 0x70) >> 1) | (s88 & 7);
            int p = b->sq[s88];
            int c = base + (p & 7) - 1;
            sq[nf] = (uint8_t)s64;
            pc[nf] = (uint8_t)c;
            if (c == 5) wk = s64;
            else if (c == 11) bk = s64;
            ++nf;
        }
        int pw = b->pwcount[side];
        const uint8_t *pl = b->pwlist[side];
        for (int i = 0; i < pw; ++i) {
            uint8_t s88 = pl[i];
            int s64 = ((s88 & 0x70) >> 1) | (s88 & 7);
            sq[nf] = (uint8_t)s64;
            pc[nf] = (uint8_t)base;
            ++nf;
        }
    }
    *nf_out = nf; *wk_out = wk; *bk_out = bk;
    *bkt_out = bucket[clamp(b->phase, 0, 24)];
}

static int eval_big_board(const Board *b) {
    uint8_t sq[32], pc[32];
    int nf, wk, bk, bkt;
    extract_board_lists(b, sq, pc, &nf, &wk, &bk, &bkt);
    return big_eval_raw(sq, pc, nf, b->side, wk, bk, bkt, b->mat);
}

static int eval_base_plut_board(const Board *b) {
    uint8_t sq[32], pc[32];
    int nf, wk, bk, bkt;
    extract_board_lists(b, sq, pc, &nf, &wk, &bk, &bkt);
    return base_plut_eval_raw(sq, pc, nf, b->side, wk, bk, bkt, b->mat);
}

static uint64_t mix64(uint64_t x) {
    x += UINT64_C(0x9e3779b97f4a7c15);
    x = (x ^ (x >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
    x = (x ^ (x >> 27)) * UINT64_C(0x94d049bb133111eb);
    return x ^ (x >> 31);
}

enum { BIG_MEMO = 1 << 18 };
static struct { uint64_t key; int val; } g_memo[BIG_MEMO];
static float g_debt[MAX_PLY + 8], g_tempo[2];

static int ask_big(const Board *b) {
    uint64_t key = b->hash | ((uint64_t)b->hash_hi << 32);
    unsigned at = (unsigned)(mix64(key) & (BIG_MEMO - 1));
    if (g_memo[at].key != key) {
        ++g_calls;
        g_memo[at].key = key;
        g_memo[at].val = eval_big_board(b);
    }
    return g_memo[at].val;
}

static float strip_tempo(const Board *b, float r) {
    g_tempo[b->side] += (clamp((int)r, -200, 200) - g_tempo[b->side]) / 256.0f;
    return r - 0.5f * (g_tempo[0] + g_tempo[1]);
}

static void pass_on(int ply) { g_debt[ply + 1] = g_debt[ply]; }

static int inherit_eval(const Board *b, int ply, int depth, int v, int alpha, int beta) {
    if (g_mode != 'M' || !g_has_big) return v;
    if (abs(v) >= SCORE_MATE_IN_MAX || !(b->pwcount[0] + b->pwcount[1]) || b->phase <= 2) return v;
    int sign = (b->side == WHITE) ? 1 : -1;
    if (depth >= g_from_depth && depth > 0) {
        if (g_gate_margin > 0 && depth == 1 && (v < alpha - g_gate_margin || v > beta + g_gate_margin)) {
            return clamp(v + (int)lrintf(g_gain * sign * g_debt[ply]), -20000, 20000);
        }
        float r = strip_tempo(b, (float)(ask_big(b) - v));
        g_debt[ply] = sign * (float)clamp((int)lrintf(r), -300, 300);
        return clamp(v + (int)lrintf(r), -20000, 20000);
    }
    return clamp(v + (int)lrintf(g_gain * sign * g_debt[ply]), -20000, 20000);
}

static Score base_eval(const Board *b) {
    if (g_full && g_has_big && !in_check(b, b->side)) {
        ++g_calls;
        return (Score)eval_big_board(b);
    }
    if (g_has_base_plut && !in_check(b, b->side)) {
        return (Score)eval_base_plut_board(b);
    }
    return nnue_eval_board(b);
}

#include "tt.c"
#define nnue_eval_board base_eval
#include "eval.c"
#undef nnue_eval_board
#include "stack_history.inc"

void clear_evaluation(void) { memset(g_eval_tt, 0, sizeof g_eval_tt); }
int cached_eval(const Board *b) {
    const EvalEntry *entry = &g_eval_tt[b->hash & EVAL_TT_MASK];
    return entry->key16 == (b->hash_hi | 1u) ? entry->score : NO_EVAL;
}
static void forget(void) { tt_clear(); clear_evaluation(); clear_history(); }

#include "stack_search.inc"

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
    if (argc < 3) {
        fprintf(stderr, "Usage: play_stack <main_model|none> <nodes> [mode[+C]] [base.plut|none]\n");
        return 1;
    }
    nnue_init();
    if (strcmp(argv[1], "none") != 0) {
        if (!big_load(argv[1])) { fprintf(stderr, "Failed to load %s\n", argv[1]); return 2; }
        g_has_big = true;
    }
    unsigned cap = (unsigned)strtoul(argv[2], NULL, 10);
    if (!cap || cap % 64 || !tt_init(1u << 20)) return 2;

    if (argc >= 4) {
        char mbuf[128];
        strncpy(mbuf, argv[3], sizeof(mbuf) - 1);
        mbuf[sizeof(mbuf) - 1] = 0;
        char *plus = strstr(mbuf, "+C");
        if (plus) { g_corr_mode = 3; *plus = 0; }
        if (mbuf[0] == 'A') { g_mode = 'A'; g_full = true; }
        else if (strncmp(mbuf, "MAING:", 6) == 0) {
            g_mode = 'M';
            sscanf(mbuf, "MAING:%d:%f:%d", &g_from_depth, &g_gain, &g_gate_margin);
        } else if (mbuf[0] == 'M') {
            g_mode = 'M';
            sscanf(mbuf, "MAIN:%d:%f", &g_from_depth, &g_gain);
        }
    }
    if (argc >= 5 && strcmp(argv[4], "none") != 0) {
        if (!base_plut_load(argv[4])) { fprintf(stderr, "Failed to load base plut %s\n", argv[4]); return 3; }
        g_has_base_plut = true;
    }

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
            memset(g_memo, 0, sizeof g_memo);
            g_tempo[0] = g_tempo[1] = 0.0f;
            printf("ready\n");
        } else {
            load_line(&b, input);
            memset(g_debt, 0, sizeof g_debt);
            g_calls = 0;
            Result r = body_choose(&b, cap, 0, NULL);
            move_to_str(r.move, text);
            printf("[\"%s\",%d,%d,%u,%u]\n", text, r.score, r.depth, (unsigned)r.nodes, g_calls);
        }
        fflush(stdout);
    }
    return 0;
}
