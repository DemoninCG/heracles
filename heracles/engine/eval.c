#include "eval.h"
#include "nnue.h"
#include "kpk_data.h"
#include <string.h>

#if defined(__GNUC__)
#define H_NOINLINE __attribute__((noinline))
#else
#define H_NOINLINE
#endif

/* Reference piece values for delta pruning / MVV-LVA */
const Score PIECE_VAL_MG[8] = { 0,  95, 380, 400, 500, 1020, 0, 0 };
const Score PIECE_VAL_EG[8] = { 0, 100, 275, 290, 520,  900, 0, 0 };

/* Precomputed 64x64 Chebyshev distance LUT (4 KB) */
static uint8_t DIST64[64][64];

/* 512 KiB, four bytes per entry. The Mac probe uses the same mask and layout. */
#define EVAL_TT_SIZE 131072u
#define EVAL_TT_MASK (EVAL_TT_SIZE - 1u)

typedef struct {
    uint16_t key16;
    int16_t  score;
} EvalEntry;

EvalEntry g_eval_tt[EVAL_TT_SIZE];

static int g_eval_ready = 0;

#ifdef __m68k__
#pragma GCC push_options
#pragma GCC optimize ("Os")
#endif
void eval_init_tables(void)
{
    int a, b;
    if (g_eval_ready) return;
    g_eval_ready = 1;

    for (a = 0; a < 64; a++) {
        int fa = a & 7, ra = a >> 3;
        for (b = 0; b < 64; b++) {
            int df = (b & 7) - fa;
            int dr = (b >> 3) - ra;
            if (df < 0) df = -df;
            if (dr < 0) dr = -dr;
            DIST64[a][b] = (uint8_t)(df > dr ? df : dr);
        }
    }

    nnue_init();
#ifndef __m68k__
    memset(g_eval_tt, 0, sizeof(g_eval_tt));
#endif
}


#ifdef __m68k__
#pragma GCC pop_options
#endif
#ifdef HERACLES_SWITCHBOARD
void eval_cache_clear(void)
{
    memset(g_eval_tt, 0, sizeof(g_eval_tt));
}
#endif

/* Normalize the three 0x88 squares to a white pawn on files a-d.
 * Just 80 of the 256 file combinations have distinct win patterns.
 * The remaining tables share identical subtrees of the rank lookup. */
#ifdef __m68k__
__attribute__((optimize("Os")))
#else
static
#endif
H_NOINLINE Score probe_kpk(const Board *b)
{
    uint8_t strong = b->pwcount[WHITE] ? WHITE : BLACK;
    uint8_t pawn = b->pwlist[strong][0];
    uint8_t flip = (strong == BLACK ? 0x70 : 0) | (pawn & 4 ? 7 : 0);
    uint8_t wk = b->nplist[strong][0] ^ flip;
    uint8_t bk = b->nplist[strong ^ 1][0] ^ flip;
    uint8_t stm = b->side ^ strong;
    pawn ^= flip;
    unsigned rank = SQ_RANK(pawn);
    if (rank - 1 >= 6) return 0; /* invalid pawn on a back rank */

    unsigned files = (SQ_FILE(pawn) << 6) | (SQ_FILE(wk) << 3) | SQ_FILE(bk);
    uint8_t page = KPK_PAWN[KPK_FILES[files]][rank - 1];
    uint8_t row = KPK_KINGS[page][2 * stm + (SQ_RANK(wk) >> 2)];
    uint8_t mask = KPK_MASK[row][SQ_RANK(wk) & 3];
    if (!(mask & (1u << SQ_RANK(bk)))) return 0;
    Score s = (Score)(350 + 25 * rank);
    return stm ? (Score)-s : s;
}

static const uint8_t CMDIST64[64] = {
    6, 5, 4, 3, 3, 4, 5, 6,
    5, 4, 3, 2, 2, 3, 4, 5,
    4, 3, 2, 1, 1, 2, 3, 4,
    3, 2, 1, 0, 0, 1, 2, 3,
    3, 2, 1, 0, 0, 1, 2, 3,
    4, 3, 2, 1, 1, 2, 3, 4,
    5, 4, 3, 2, 2, 3, 4, 5,
    6, 5, 4, 3, 3, 4, 5, 6
};

/* Pawnless low-material endgame recognizer & mop-up (cold path: zero middlegame cost!) */
#ifdef __m68k__
__attribute__((optimize("Os")))
#endif
static H_NOINLINE int eval_pawnless_endgame(const Board *b, Score *out_score)
{
    int wn = b->npcount[WHITE];
    int bn = b->npcount[BLACK];
    int winner, loser;
    uint8_t wk64, bk64, lksq, wksq;

    if (wn + bn <= 3) {
        int c = (wn == 2) ? WHITE : BLACK;
        if (wn + bn == 2) { *out_score = 0; return 1; }
        {
            uint8_t pt = PC_TYPE(b->sq[b->nplist[c][1]]);
            if (pt == PT_KNIGHT || pt == PT_BISHOP) { *out_score = 0; return 1; }
        }
    }

    if (wn == 2 && bn == 2) {
        uint8_t wpt = PC_TYPE(b->sq[b->nplist[WHITE][1]]);
        uint8_t bpt = PC_TYPE(b->sq[b->nplist[BLACK][1]]);
        if ((wpt == PT_KNIGHT || wpt == PT_BISHOP) &&
            (bpt == PT_KNIGHT || bpt == PT_BISHOP)) {
            *out_score = 0;
            return 1;
        }
    }

    if (wn == 1 || bn == 1) {
        int cnt, i, nn = 0, nb = 0, nr = 0, nq = 0;
        uint8_t bsq = SQ_NONE;
        int32_t sc;

        winner = (bn == 1) ? WHITE : BLACK;
        loser  = winner ^ 1;
        cnt    = b->npcount[winner];
        for (i = 1; i < cnt; i++) {
            uint8_t sq = b->nplist[winner][i];
            uint8_t pt = PC_TYPE(b->sq[sq]);
            if (pt == PT_KNIGHT) nn++;
            else if (pt == PT_BISHOP) { nb++; bsq = sq; }
            else if (pt == PT_ROOK) nr++;
            else if (pt == PT_QUEEN) nq++;
        }

        if (nq == 0 && nr == 0 && nb == 0 && nn <= 2) {
            *out_score = 0;
            return 1;
        }

        wk64 = SQ64_TBL[b->nplist[winner][0]];
        bk64 = SQ64_TBL[b->nplist[loser][0]];

        if (nq == 0 && nr == 0 && nb == 1 && nn == 1) {
            int light_sq = (((bsq >> 4) + (bsq & 7)) & 1) != 0;
            int lf = bk64 & 7, lr = bk64 >> 3;
            int d1, d2, cd;
            if (light_sq) {
                d1 = lf + (7 - lr);
                d2 = (7 - lf) + lr;
            } else {
                d1 = lf + lr;
                d2 = (7 - lf) + (7 - lr);
            }
            cd = (d1 < d2) ? d1 : d2;
            sc = 500 + 40 * (7 - cd) + 15 * (14 - (int)DIST64[wk64][bk64]);
            *out_score = (b->side == winner) ? (Score)sc : (Score)(-sc);
            return 1;
        }

        wksq = wk64;
        lksq = bk64;
        sc = (int32_t)nq * 950 + (int32_t)nr * 500 + (int32_t)nb * 330 + (int32_t)nn * 300;
        sc += (int32_t)CMDIST64[lksq] * 20 + (int32_t)(14 - (int)DIST64[wksq][lksq]) * 10;
        *out_score = (b->side == winner) ? (Score)sc : (Score)(-sc);
        return 1;
    }

    return 0;
}

/* On the 68000 eval_position tests the piece counts and jumps directly
 * to probe_kpk or here. Since 3.6 no endgame scaling follows the network. */
#ifdef __m68k__
Score eval_position_pawnless(const Board *b)
#else
Score eval_position(const Board *b)
#endif
{
#ifndef __m68k__
    /* 0. Exact KPK bitbase */
    if (b->npcount[WHITE] == 1 && b->npcount[BLACK] == 1 &&
        (b->pwcount[WHITE] + b->pwcount[BLACK] == 1)) {
        return probe_kpk(b);
    }

    /* 0b. Pawnless endgame recognizer (KNNK=0, KBNK corner mop-up, KQK/KRK mop-up) */
    if ((b->pwcount[WHITE] | b->pwcount[BLACK]) == 0 && b->phase <= 6)
#endif
    {
        Score eg_sc;
        if (eval_pawnless_endgame(b, &eg_sc)) {
            return eg_sc;
        }
    }

#ifdef __m68k__
    /* No exact ending rule applied. Share the normal Mac probe and
     * replay path, skipping the test that brought us here. */
    extern Score eval_position_net(const Board *);
    return eval_position_net(b);
#else
    {
        uint16_t k16 = (uint16_t)(b->hash_hi | 1u);
        EvalEntry *ee = &g_eval_tt[b->hash & EVAL_TT_MASK];
        if (ee->key16 == k16) {
            return (Score)ee->score;
        }

        Score sc = nnue_eval_board(b);
        ee->key16 = k16;
        ee->score = (int16_t)sc;
        return sc;
    }
#endif
}

Score eval_position_lazy(const Board *b, Score alpha, Score beta)
{
    /* Fast material-bound lazy cutoff: skips NNUE completely on huge imbalances in qsearch/low-depth! */
    if (b->phase > 4) {
        int16_t mat_stm = (b->side == WHITE) ? b->mat : (int16_t)(-b->mat);
#ifdef HERACLES_TUNE
        extern int tp_q_lazy;
        if (mat_stm >= beta + tp_q_lazy || mat_stm <= alpha - tp_q_lazy) {
#else
        if (mat_stm >= beta + 486 || mat_stm <= alpha - 486) {
#endif
            return (Score)mat_stm;
        }
    }
    return eval_position(b);
}
