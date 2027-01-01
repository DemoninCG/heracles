/* Drop-in Heracles 3.6 Simple UCI player loading any trained research/envelope/ .envnet model.
 * Keeps Heracles 3.6's exact search, TT, eval cache, KPK bitbase, and endgame rules unchanged;
 * swaps ONLY nnue_eval_board(). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "policy.h"
#include "env_arch.h"

static EnvNet g_net;
static int g_loaded = 0;
static int g_use_env = 0;

void env_load_model(const char *path) {
    if (g_loaded) { env_net_free(&g_net); g_loaded = 0; }
    if (!path || !strcmp(path, "H")) {
        g_use_env = 0;
        return;
    }
    if (!env_net_load(&g_net, path)) {
        fprintf(stderr, "Failed to load env model: %s\n", path);
        exit(2);
    }
    g_loaded = 1;
    g_use_env = 1;
}

/* Keep the shipped H112 decoder available as fallback/control */
#include "nnue_data_v33.h"
static int32_t g_nnue_w0[12][64][NNUE_H2];
static uint8_t *g_nnue_wrow[16];
#define NNUE_PACK S
#include "rice.h"
static int16_t h_weight[16][64][NNUE_H];

void nnue_init(void) {
    rice_unpack();
    for (int row = 0; row < 12; ++row) {
        int piece = MAKE_PC(row / 6, row % 6 + 1);
        for (int sq = 0; sq < 64; ++sq) {
            for (int i = 0; i < NNUE_H2; ++i) {
                int32_t pair = g_nnue_w0[row][sq][i];
                h_weight[piece][sq][2 * i] = mg_val(pair) / 4;
                h_weight[piece][sq][2 * i + 1] = eg_val(pair) / 4;
            }
        }
    }
    const char *env_path = getenv("ENV_MODEL");
    if (env_path && *env_path) env_load_model(env_path);
}

static int h_perspective(const Board *b, int side, int offset) {
    int flip = (side == BLACK ? 56 : 0) ^ (SQ_FILE(b->nplist[side][0]) >= 4 ? 7 : 0);
    int hidden[NNUE_H];
    for (int i = 0; i < NNUE_H; ++i) hidden[i] = NNUE_B0[i];
    for (int sq = 0; sq < 64; ++sq) {
        int piece = b->sq[SQ_FROM_64(sq)];
        if (!piece) continue;
        if (side == BLACK) piece ^= 8;
        for (int i = 0; i < NNUE_H; ++i) hidden[i] += h_weight[piece][sq ^ flip][i];
    }
    int sum = 0;
    for (int i = 0; i < NNUE_H; ++i) {
        int j = offset + i;
        int q = clamp(hidden[i], 0, 127);
        int hinge = q > 64 ? q - 64 : 0;
        int value = NNUE_W1[j] * q * q + NNUE_U1[j] * 128 * q + NNUE_H1[j] * hinge * hinge;
        sum += (value + (value < 0 ? -8192 : 8192)) / 16384;
    }
    return sum;
}

Score nnue_eval_board(const Board *b) {
    static const int bucket[25] = {0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7};
    int bkt = bucket[clamp(b->phase, 0, 24)];
    if (!g_use_env) {
        int offset = bkt * 2 * NNUE_H;
        int sum = NNUE_B1[bkt] + h_perspective(b, b->side, offset)
                               + h_perspective(b, b->side ^ 1, offset + NNUE_H);
        return material(b) + (sum >> 4);
    }

    uint8_t sq[32], pc[32];
    int nf = 0, wk = 0, bk = 0;
    for (int s = 0; s < 64; ++s) {
        int p = b->sq[SQ_FROM_64(s)];
        if (!p) continue;
        int c = (p >> 3) & 1;
        int pt = (p & 7) - 1;
        sq[nf] = (uint8_t)s;
        pc[nf] = (uint8_t)(c * 6 + pt);
        if (c == 0 && pt == 5) wk = s;
        if (c == 1 && pt == 5) bk = s;
        ++nf;
    }
    float sc = env_forward_stm(&g_net, sq, pc, nf, b->side, wk, bk, bkt, b->mat, NULL);
    int isc = (int)lrintf(sc);
    return (Score)clamp(isc, -20000, 20000);
}

#include "eval.c"

void clear_evaluation(void) {
    memset(g_eval_tt, 0, sizeof g_eval_tt);
}

int cached_eval(const Board *b) {
    const EvalEntry *entry = &g_eval_tt[b->hash & EVAL_TT_MASK];
    return entry->key16 == (b->hash_hi | 1u) ? entry->score : NO_EVAL;
}
