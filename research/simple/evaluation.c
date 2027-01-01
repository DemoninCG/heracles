/* Full-board, scalar version of the 3.6 neural evaluation. No stack of
 * accumulators, incremental updates, or precomputed activation curves. */
#include "policy.h"
#include "nnue_data_v33.h"

/* Reuse the shipped file decoder. Unpack its pairs once at startup so
 * the rest of this file works entirely in training order and units. */
static int32_t g_nnue_w0[12][64][NNUE_H2];
static uint8_t *g_nnue_wrow[16];
#define NNUE_PACK S
#include "rice.h"

static int16_t weight[16][64][NNUE_H];

void nnue_init(void)
{
    rice_unpack();
    for (int row = 0; row < 12; ++row) {
        int piece = MAKE_PC(row / 6, row % 6 + 1);
        for (int sq = 0; sq < 64; ++sq) {
            for (int i = 0; i < NNUE_H2; ++i) {
                int32_t pair = g_nnue_w0[row][sq][i];
                weight[piece][sq][2*i] = mg_val(pair) / 4;
                weight[piece][sq][2*i+1] = eg_val(pair) / 4;
            }
        }
    }
}

static int perspective(const Board *b, int side, int offset)
{
    /* Normalize as White with our king on files a-d. */
    int flip = (side == BLACK ? 56 : 0) ^ (SQ_FILE(b->nplist[side][0]) >= 4 ? 7 : 0);
    int hidden[NNUE_H];
    for (int i = 0; i < NNUE_H; ++i) hidden[i] = NNUE_B0[i];
    for (int sq = 0; sq < 64; ++sq) {
        int piece = b->sq[SQ_FROM_64(sq)];
        if (!piece) continue;
        if (side == BLACK) piece ^= 8;
        for (int i = 0; i < NNUE_H; ++i)
            hidden[i] += weight[piece][sq ^ flip][i];
    }

    /* Round each neuron's contribution separately, ties away from zero. */
    int sum = 0;
    for (int i = 0; i < NNUE_H; ++i) {
        int j = offset + i;
        int q = clamp(hidden[i], 0, 127);
        int hinge = q > 64 ? q - 64 : 0;
        int value = NNUE_W1[j]*q*q + NNUE_U1[j]*128*q + NNUE_H1[j]*hinge*hinge;
        sum += (value + (value < 0 ? -8192 : 8192)) / 16384;
    }
    return sum;
}

Score nnue_eval_board(const Board *b)
{
    static const int bucket[] = {0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7};
    int head = bucket[clamp(b->phase, 0, 24)];
    int offset = head * 2 * NNUE_H;
    int sum = NNUE_B1[head] + perspective(b, b->side, offset)
                            + perspective(b, b->side ^ 1, offset + NNUE_H);
    return material(b) + (sum >> 4);
}

/* Keep the original ending rules and 512 KiB cache. Whether a score
 * is already cached affects the decision to skip a quiet evaluation. */
#include "eval.c"

void clear_evaluation(void)
{
    memset(g_eval_tt, 0, sizeof g_eval_tt);
}

int cached_eval(const Board *b)
{
    const EvalEntry *entry = &g_eval_tt[b->hash & EVAL_TT_MASK];
    return entry->key16 == (b->hash_hi | 1u) ? entry->score : NO_EVAL;
}
