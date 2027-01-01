/* C11 search driver for research/bigdata/ .bignet models (matches research/simple/ bit-for-bit).
 * Supports: H (baseline 3.6), ALL (.bignet everywhere), MAIN:depth:gain (asymmetric I:1:0.5),
 * and settle (exact qsearch capture resolution matching research/rootwise/player.c settle). */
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
extern int pk_load(const char *path);
extern int big_eval_raw(const uint8_t sq[], const uint8_t pc[], int nf, int side, int wk, int bk, int bkt, int mat_white);
extern int pk_eval_raw(const uint8_t sq[], const uint8_t pc[], int nf, int side, int wk, int bk, int bkt);

static bool g_has_big = false;
static bool g_full = false;
static char g_mode = 'H';
static int g_from_depth = 1;
static float g_gain = 0.5f;
static int g_gate_margin = 0; /* >0: at depth==1 only call big net if alpha-M <= v <= beta+M */
static unsigned g_calls = 0;

static int eval_big_board(const Board *b) {
    static const int bucket[25] = {0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7};
    uint8_t sq[32], pc[32];
    int nf = 0, wk = 0, bk = 0;
    for (int s = 0; s < 64; ++s) {
        int p = b->sq[SQ_FROM_64(s)];
        if (!p) continue;
        sq[nf] = (uint8_t)s;
        pc[nf] = (uint8_t)(((p >> 3) & 1) * 6 + (p & 7) - 1);
        if (pc[nf] == 5) wk = s;
        if (pc[nf] == 11) bk = s;
        ++nf;
    }
    return big_eval_raw(sq, pc, nf, b->side, wk, bk, bucket[clamp(b->phase, 0, 24)], b->mat);
}

static uint64_t mix64(uint64_t x) {
    x += UINT64_C(0x9e3779b97f4a7c15);
    x = (x ^ (x >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
    x = (x ^ (x >> 27)) * UINT64_C(0x94d049bb133111eb);
    return x ^ (x >> 31);
}

enum { BIG_MEMO = 1 << 18 };
static struct { uint64_t key; int val; } g_memo[BIG_MEMO];
static float g_debt[MAX_PLY + 4], g_tempo[2];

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
        /* If window-gated at depth==1 and H3.6 is already far outside [alpha, beta],
         * skip big eval and inherit parent's depth>=2 correction for free! */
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
    return nnue_eval_board(b);
}

#include "tt.c"
#define nnue_eval_board base_eval
#include "eval.c"
#undef nnue_eval_board
#include "../simple/history.c"

void clear_evaluation(void) { memset(g_eval_tt, 0, sizeof g_eval_tt); }
int cached_eval(const Board *b) {
    const EvalEntry *entry = &g_eval_tt[b->hash & EVAL_TT_MASK];
    return entry->key16 == (b->hash_hi | 1u) ? entry->score : NO_EVAL;
}
static void forget(void) { tt_clear(); clear_evaluation(); clear_history(); }

#include "big_search.inc"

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

static int do_settle(void) {
    Board b;
    char line[256];
    board_set_startpos(&b);
    if (!tt_init(1u << 16)) return 2;
    while (fgets(line, sizeof line, stdin)) {
        load_line(&b, line);
        b.acc = &g_nnue_acc[0];
        nnue_refresh_slot(&b, b.acc);
        int h = nnue_eval_board(&b);
        int m = g_has_big ? eval_big_board(&b) : h;
        int q[2];
        for (int s = 0; s < 2; ++s) {
            g_full = (s == 1);
            tt_clear();
            memset(g_eval_tt, 0, sizeof g_eval_tt);
            turn = (Turn){0};
            q[s] = quiescence(&b, -SCORE_INF, SCORE_INF, 0, false, false);
        }
        g_full = false;
        printf("%d %d %d %d\n", h, m, q[0], q[1]);
        b.acc = NULL;
    }
    return 0;
}

int main(int argc, char **argv) {
    if (argc < 3) {
        fprintf(stderr, "Usage: play_big <model.bignet|none> <nodes|settle> [H|ALL|MAIN:depth:gain]\n");
        return 1;
    }
    nnue_init();
    if (strcmp(argv[1], "none") != 0) {
        if (!big_load(argv[1])) { fprintf(stderr, "Failed to load %s\n", argv[1]); return 2; }
        g_has_big = true;
    }
    if (strcmp(argv[2], "settle") == 0) return do_settle();

    unsigned cap = (unsigned)strtoul(argv[2], NULL, 10);
    if (!cap || cap % 64 || !tt_init(1u << 20)) return 2;
    if (argc >= 4) {
        if (argv[3][0] == 'A') { g_mode = 'A'; g_full = true; }
        else if (strncmp(argv[3], "MAING:", 6) == 0) {
            g_mode = 'M';
            sscanf(argv[3], "MAING:%d:%f:%d", &g_from_depth, &g_gain, &g_gate_margin);
        } else if (argv[3][0] == 'M') {
            g_mode = 'M';
            sscanf(argv[3], "MAIN:%d:%f", &g_from_depth, &g_gain);
        }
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
