/* ZRT-14: hierarchical-shrunk 224-byte table trained on 4.0M TWIC-free search37-excluded test80 quiet rows over X1_WISE_4T
 * Standalone 68000-native Zero-Ray Tactical Residual (ZRT-14):
 *   - 224 bytes static int16_t table (8 phase buckets x 14 features), ZERO heap, ZERO MULS,
 *     ZERO ray scans, ZERO pwlist scan, ZERO bounds checks (uses Board's sq_pad_lo/hi[64])!
 *   - Pure function of (Board, side_to_move) -> 100% EvalTT compatible (runs only on EvalTT misses)!
 *   - Clamped to [-320, +320] cp to preserve static mate-safety bounds.
 */
#ifndef HERACLES_ZRT_EVAL_V2_H
#define HERACLES_ZRT_EVAL_V2_H

#include <stdint.h>
#include "board.h"

/* Feature indices (from side-to-move perspective):
 *  0.. 3: enemy N, B, R, Q attacked by our pawn
 *  4.. 7: our   N, B, R, Q attacked by enemy pawn
 *  8..10: enemy B, R, Q attacked by our knight (per knight-victim edge)
 * 11..13: our   B, R, Q attacked by enemy knight (per knight-victim edge)
 */
static const int16_t ZRT14_W[8][14] = {
    {    0,    0,    0,    0,    0,    0,    0,    0,    0,    0,    0,    0,    0,    0 },
    {   37,   48,   32,   14,  -35,  -34,  -30,  -32,   24,   49,   51,  -21,  -28,  -31 },
    {   38,   50,   33,   14,  -32,  -33,  -30,  -32,   23,   45,   51,  -16,  -20,  -31 },
    {   42,   51,   33,   14,  -38,  -36,  -30,  -31,   31,   46,   51,  -27,  -25,  -26 },
    {   40,   43,   35,   12,  -29,  -32,  -29,  -30,   28,   48,   50,  -27,  -32,  -26 },
    {   41,   49,   33,   15,  -37,  -41,  -30,  -29,   24,   51,   48,  -27,  -32,  -29 },
    {   36,   47,   30,   15,  -42,  -40,  -34,  -30,   33,   49,   53,  -24,  -35,  -34 },
    {   36,   46,   33,   12,  -34,  -42,  -31,  -37,   24,   48,   52,  -28,  -35,  -36 },
};

static const int8_t ZRT14_KOFF[8] = { -33, -31, -18, -14, 14, 18, 31, 33 };

static inline int eval_zrt14(const Board *b, int bkt)
{
    const int16_t *w = ZRT14_W[bkt];
    const uint8_t *sq = b->sq;
    const uint8_t us = b->side;
    const uint8_t th = us ^ 1;
    const uint8_t us_p = us ? BP : WP;
    const uint8_t th_p = us ? WP : BP;
    const int us_up = us ? -16 : 16;
    const uint8_t us_base = us ? 8 : 0;
    const uint8_t th_base = us ? 0 : 8;
    int sum = 0;
    int i, k;

    /* 1. Enemy non-pawns (skip King at idx 0): pawn attacks by us + knight attacks by them */
    for (i = 1; i < b->npcount[th]; i++) {
        int s = b->nplist[th][i];
        int pt = (int)sq[s] - th_base; /* 2=N, 3=B, 4=R, 5=Q */
        if (pt >= 2 && pt <= 5) {
            if (sq[s - us_up - 1] == us_p || sq[s - us_up + 1] == us_p)
                sum += w[pt - 2];
            if (pt == 2) {
                for (k = 0; k < 8; k++) {
                    int v = (int)sq[s + ZRT14_KOFF[k]] - us_base;
                    if (v >= 3 && v <= 5) sum += w[11 + (v - 3)];
                }
            }
        }
    }

    /* 2. Our non-pawns (skip King at idx 0): pawn attacks by them + knight attacks by us */
    for (i = 1; i < b->npcount[us]; i++) {
        int s = b->nplist[us][i];
        int pt = (int)sq[s] - us_base; /* 2=N, 3=B, 4=R, 5=Q */
        if (pt >= 2 && pt <= 5) {
            if (sq[s + us_up - 1] == th_p || sq[s + us_up + 1] == th_p)
                sum += w[4 + (pt - 2)];
            if (pt == 2) {
                for (k = 0; k < 8; k++) {
                    int v = (int)sq[s + ZRT14_KOFF[k]] - th_base;
                    if (v >= 3 && v <= 5) sum += w[8 + (v - 3)];
                }
            }
        }
    }

    if (sum > 320) sum = 320;
    else if (sum < -320) sum = -320;
    return sum;
}

#endif /* HERACLES_ZRT_EVAL_V2_H */
