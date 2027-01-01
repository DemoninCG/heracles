/* ZRT_FULL: trained on 1.5M TWIC-free search37-excluded test80 (filter_captures=0) over X1_WISE_4T
 * Standalone 68000-native Zero-Ray Tactical Residual (ZRT-PN):
 *   - 320 bytes static int16_t table (8 phase buckets x 20 features), ZERO heap, ZERO MULS, ZERO ray scans!
 *   - Uses Board's existing sq_pad_lo/hi[64], nplist[2][16], and pwlist[2][8] (ZERO bounds checks!).
 *   - Pure function of (Board, side_to_move) -> 100% EvalTT compatible!
 *   - Clamped to [-384, +384] cp to preserve static mate-safety bounds.
 */
#ifndef HERACLES_ZRT_EVAL_H
#define HERACLES_ZRT_EVAL_H

#include <stdint.h>
#include "board.h"

/* Feature indices (from side-to-move perspective):
 *  0.. 3: enemy N,B,R,Q attacked by our pawn
 *  4.. 7: our   N,B,R,Q attacked by enemy pawn
 *  8.. 9: enemy / our N..Q attacked by enemy pawn & NOT defended by own pawn
 * 10..11: our / their safe 1-sq pawn push threatening an enemy N..Q
 * 12..14: enemy B,R,Q attacked by our knight (per knight-victim edge)
 * 15..17: our   B,R,Q attacked by enemy knight (per knight-victim edge)
 * 18..19: enemy / our N..Q attacked by knight & NOT defended by own pawn
 */
static const int16_t ZRT_W[8][20] = {
    {    0,    0,    0,    0,    0,    0,    0,    0,    0,    0,    0,    0,    0,    0,    0,    0,    0,    0,    0,    0 },
    {  159,  168,  301,    0,  -10,    7,  -35,    0,  138,   12,    0,   12,   48,  219,    0,    1,    5,    0,   44,   -5 },
    {   74,   98,  260,  434,  -40,   -7,  -17, -561,  185,    8,    6,    4,   28,  392,  591,  -20,   -5,  -70,   16,   11 },
    {  131,  139,  206,  457,  -27,  -23,  -50,   -3,  187,    7,    7,   -4,   33,  272,  513,  -10,  -28,   14,   65,  -11 },
    {   68,  108,  211,  388,  -28,  -21,  -37,  -25,  157,   14,    4,    5,   34,  209,  481,  -24,  -34,  -36,   22,    5 },
    {   65,   83,  185,  343,  -40,  -36,  -65,  -33,  205,   14,   10,   -1,   32,   95,  416,  -21,   -4,  -22,   46,   13 },
    {   75,   92,  160,  277,  -46,  -45,  -23,  -28,  200,   15,    4,    4,   32,  163,  417,  -15,  -30,  -22,   32,    4 },
    {   57,   63,   83,  -77,  -26,  -22,  -38,  -32,  198,   18,    0,    6,   24,   68,  100,  -30,   -8,  -46,   14,    7 },
};

static const int8_t ZRT_KOFF[8] = { -33, -31, -18, -14, 14, 18, 31, 33 };

static inline int eval_zrt(const Board *b, int bkt)
{
    const int16_t *w = ZRT_W[bkt];
    const uint8_t *sq = b->sq;
    const uint8_t us = b->side;
    const uint8_t th = us ^ 1;
    const uint8_t us_p = us ? BP : WP;
    const uint8_t th_p = us ? WP : BP;
    const uint8_t us_n = us ? BN : WN;
    const uint8_t th_n = us ? WN : BN;
    const int us_up = us ? -16 : 16;  /* forward rank delta for us */
    const uint8_t us_base = us ? 8 : 0;
    const uint8_t th_base = us ? 0 : 8;
    int sum = 0;
    int i, k;

    /* 1. Enemy non-pawns (skip King at idx 0): check attacks by our pawns + our knights */
    for (i = 1; i < b->npcount[th]; i++) {
        int s = b->nplist[th][i];
        int pt = sq[s] - th_base; /* 2=N, 3=B, 4=R, 5=Q */
        if (pt >= 2 && pt <= 5) {
            int att = (sq[s - us_up - 1] == us_p) | (sq[s - us_up + 1] == us_p);
            if (att) {
                sum += w[pt - 2];
                if (sq[s + us_up - 1] != th_p && sq[s + us_up + 1] != th_p)
                    sum += w[8];
            }
        }
    }

    /* 2. Our non-pawns (skip King at idx 0): check attacks by enemy pawns */
    for (i = 1; i < b->npcount[us]; i++) {
        int s = b->nplist[us][i];
        int pt = sq[s] - us_base; /* 2=N, 3=B, 4=R, 5=Q */
        if (pt >= 2 && pt <= 5) {
            int att = (sq[s + us_up - 1] == th_p) | (sq[s + us_up + 1] == th_p);
            if (att) {
                sum += w[4 + (pt - 2)];
                if (sq[s - us_up - 1] != us_p && sq[s - us_up + 1] != us_p)
                    sum += w[9];
            }
        }
    }

    /* 3. Safe 1-step pawn push threats (us & them) */
    for (i = 0; i < b->pwcount[us]; i++) {
        int p1 = b->pwlist[us][i] + us_up;
        if (sq[p1] == PC_EMPTY && sq[p1 + us_up - 1] != th_p && sq[p1 + us_up + 1] != th_p) {
            uint8_t c1 = sq[p1 + us_up - 1], c2 = sq[p1 + us_up + 1];
            int hit = ((c1 >= th_base + 2 && c1 <= th_base + 5) ||
                       (c2 >= th_base + 2 && c2 <= th_base + 5));
            if (hit) sum += w[10];
        }
    }
    for (i = 0; i < b->pwcount[th]; i++) {
        int p1 = b->pwlist[th][i] - us_up;
        if (sq[p1] == PC_EMPTY && sq[p1 - us_up - 1] != us_p && sq[p1 - us_up + 1] != us_p) {
            uint8_t c1 = sq[p1 - us_up - 1], c2 = sq[p1 - us_up + 1];
            int hit = ((c1 >= us_base + 2 && c1 <= us_base + 5) ||
                       (c2 >= us_base + 2 && c2 <= us_base + 5));
            if (hit) sum += w[11];
        }
    }

    /* 4. Knight threats (loop over <=2 knights per side, zero bounds checks via sq_pad!) */
    for (i = 1; i < b->npcount[us]; i++) {
        int ns = b->nplist[us][i];
        if (sq[ns] != us_n) continue;
        for (k = 0; k < 8; k++) {
            int ts = ns + ZRT_KOFF[k];
            int pt = (int)sq[ts] - th_base;
            if (pt >= 2 && pt <= 5) {
                if (pt >= 3) sum += w[12 + (pt - 3)];
                if (sq[ts + us_up - 1] != th_p && sq[ts + us_up + 1] != th_p)
                    sum += w[18];
            }
        }
    }
    for (i = 1; i < b->npcount[th]; i++) {
        int ns = b->nplist[th][i];
        if (sq[ns] != th_n) continue;
        for (k = 0; k < 8; k++) {
            int ts = ns + ZRT_KOFF[k];
            int pt = (int)sq[ts] - us_base;
            if (pt >= 2 && pt <= 5) {
                if (pt >= 3) sum += w[15 + (pt - 3)];
                if (sq[ts - us_up - 1] != us_p && sq[ts - us_up + 1] != us_p)
                    sum += w[19];
            }
        }
    }

    if (sum > 384) sum = 384;
    else if (sum < -384) sum = -384;
    return sum;
}

#endif /* HERACLES_ZRT_EVAL_H */
