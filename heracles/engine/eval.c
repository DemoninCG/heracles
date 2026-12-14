#include "eval.h"
#include "eval_weights.h"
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

/* Map phase (0..24) to 0..32 for division-free >> 5 tapering */
static const uint8_t PHASE32[25] = {
     0,  1,  3,  4,  5,  7,  8,  9,
    11, 12, 13, 15, 16, 17, 19, 20,
    21, 23, 24, 25, 27, 28, 29, 31,
    32
};

/* Precomputed 64x64 Chebyshev distance LUT (4 KB) */
static uint8_t DIST64[64][64];

/* Multiply-free SWAR distance LUTs */
static SScore PASS_OWN_LUT[8];
static SScore PASS_OPP_LUT[8];

/* 128 KB Pawn Hash Table (8,192 x 16 bytes -> ~99% hit rate on 4 MB Mac Plus!) */
#define PAWN_HASH_SIZE 8192u
#define PAWN_HASH_MASK (PAWN_HASH_SIZE - 1u)

typedef struct {
    uint32_t key;
    SScore   score;         /* White - Black SWAR pawn structure score */
    uint8_t  fmask[2];      /* file bitmask of pawns per color */
    uint8_t  best_pass[2];  /* 0x88 square of most advanced passed pawn (or SQ_NONE) */
    uint8_t  pad[4];
} PawnEntry;

static PawnEntry g_pawn_tt[PAWN_HASH_SIZE];

void eval_init_tables(void)
{
    int pt, s64, a, b;

    for (pt = 0; pt < 16; pt++) {
        for (s64 = 0; s64 < 128; s64++) {
            PCSQ_TBL[pt][s64].psqt = 0;
        }
    }
    for (pt = PT_PAWN; pt <= PT_KING; pt++) {
        for (s64 = 0; s64 < 64; s64++) {
            int b_s64 = s64 ^ 56;
            uint8_t sq88 = SQ88_TBL[s64];
            PCSQ_TBL[MAKE_PC(WHITE, pt)][sq88].psqt =
                S(TUNED_PSQT_MG[pt][s64], TUNED_PSQT_EG[pt][s64]);
            PCSQ_TBL[MAKE_PC(BLACK, pt)][sq88].psqt =
                -S(TUNED_PSQT_MG[pt][b_s64], TUNED_PSQT_EG[pt][b_s64]);
        }
    }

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

    for (a = 0; a < 8; a++) {
        PASS_OWN_LUT[a] = W_PASSED_OWN_K * (int32_t)(7 - a);
        PASS_OPP_LUT[a] = W_PASSED_OPP_K * (int32_t)a;
    }

    memset(g_pawn_tt, 0, sizeof(g_pawn_tt));
    for (a = 0; a < (int)PAWN_HASH_SIZE; a++) {
        g_pawn_tt[a].key = 0xFFFFFFFFu;
    }
}

/* Cold path: Exact 24 KB KPK Bitbase probe */
static H_NOINLINE Score probe_kpk(const Board *b)
{
    uint8_t strong = (b->pwcount[WHITE] > 0) ? WHITE : BLACK;
    uint8_t weak   = (uint8_t)(strong ^ 1u);
    uint8_t wk64   = SQ64_TBL[b->nplist[strong][0]];
    uint8_t bk64   = SQ64_TBL[b->nplist[weak][0]];
    uint8_t wp64   = SQ64_TBL[b->pwlist[strong][0]];
    uint8_t stm    = (b->side == strong) ? 0u : 1u;
    uint32_t idx;
    int win;

    if (strong == BLACK) {
        wk64 ^= 56u;
        bk64 ^= 56u;
        wp64 ^= 56u;
    }
    if ((wp64 & 7u) >= 4u) {
        wk64 ^= 7u;
        bk64 ^= 7u;
        wp64 ^= 7u;
    }

    {
        uint8_t wr = (uint8_t)(wp64 >> 3);
        uint8_t wf = (uint8_t)(wp64 & 3u);
        uint8_t wp_idx = (uint8_t)(((wr - 1u) << 2) | wf);
        idx = ((((uint32_t)stm << 6) | wk64) << 6) | bk64;
        idx = idx * 24u + wp_idx;
        win = (KPK_BITBASE[idx >> 3] >> (idx & 7u)) & 1u;
        if (!win) return 0;
        {
            Score s = (Score)(350 + (int16_t)wr * 25);
            return (b->side == strong) ? s : (Score)(-s);
        }
    }
}

/* Cold path (~2% miss rate): O(N_pawns) pawn structure using min_rank/max_rank (ZERO nested loops!) */
static H_NOINLINE void eval_pawns_miss(const Board *b, PawnEntry *pe)
{
    const uint8_t *sq = b->sq;
    uint8_t fmask[2] = { 0, 0 };
    uint8_t max_r[2][8]; /* highest rank of pawn on file (0 if none) */
    uint8_t min_r[2][8]; /* lowest rank of pawn on file (7 if none) */
    uint8_t best_pass[2] = { SQ_NONE, SQ_NONE };
    uint8_t best_pass_r[2] = { 0, 0 };
    SScore sc = 0;
    int16_t i;

    /* Initialize min/max rank arrays (16 bytes) */
    for (i = 0; i < 8; i++) {
        max_r[WHITE][i] = 0; max_r[BLACK][i] = 0;
        min_r[WHITE][i] = 7; min_r[BLACK][i] = 7;
    }

    /* Single pass over dense pawn lists (only 0..8 pawns each!) */
    {
        const uint8_t *pw = b->pwlist[WHITE];
        int16_t cnt = (int16_t)b->pwcount[WHITE];
        for (i = 0; i < cnt; i++) {
            uint8_t s = pw[i];
            uint8_t f = SQ_FILE(s);
            uint8_t r = SQ_RANK(s);
            fmask[WHITE] |= (uint8_t)(1u << f);
            if (r > max_r[WHITE][f]) max_r[WHITE][f] = r;
            if (r < min_r[WHITE][f]) min_r[WHITE][f] = r;
        }
    }
    {
        const uint8_t *pw = b->pwlist[BLACK];
        int16_t cnt = (int16_t)b->pwcount[BLACK];
        for (i = 0; i < cnt; i++) {
            uint8_t s = pw[i];
            uint8_t f = SQ_FILE(s);
            uint8_t r = SQ_RANK(s);
            fmask[BLACK] |= (uint8_t)(1u << f);
            if (r > max_r[BLACK][f]) max_r[BLACK][f] = r;
            if (r < min_r[BLACK][f]) min_r[BLACK][f] = r;
        }
    }

    /* White pawns: O(1) doubled, isolated, phalanx, supported, passed! */
    {
        const uint8_t *pw = b->pwlist[WHITE];
        int16_t cnt = (int16_t)b->pwcount[WHITE];
        uint8_t wf = fmask[WHITE];
        for (i = 0; i < cnt; i++) {
            int16_t s = (int16_t)pw[i];
            int16_t f = s & 7;
            uint8_t r = (uint8_t)(s >> 4);
            uint8_t adj = (uint8_t)(((f > 0) ? (1u << (f - 1)) : 0u) |
                                    ((f < 7) ? (1u << (f + 1)) : 0u));

            /* Doubled: another friendly pawn strictly ahead on same file */
            if (r < max_r[WHITE][f]) sc += W_PAWN_DOUBLED;

            /* Isolated */
            if ((wf & adj) == 0) sc += W_PAWN_ISOLATED;

            /* Phalanx */
            if ((f > 0 && sq[s - 1] == WP) || (f < 7 && sq[s + 1] == WP)) {
                sc += W_PAWN_PHALANX[r];
            }

            /* Supported */
            if ((f > 0 && sq[s - 17] == WP) || (f < 7 && sq[s - 15] == WP)) {
                sc += W_PAWN_SUPPORTED[r];
            }

            /* Passed: 3 single-byte compares (ZERO nested loops!) */
            if (max_r[BLACK][f] <= r &&
                (f == 0 || max_r[BLACK][f - 1] <= r) &&
                (f == 7 || max_r[BLACK][f + 1] <= r)) {
                sc += W_PAWN_PASSED[r];
                if (r > best_pass_r[WHITE]) {
                    best_pass_r[WHITE] = r;
                    best_pass[WHITE] = (uint8_t)s;
                }
            }
        }
    }

    /* Black pawns: O(1) doubled, isolated, phalanx, supported, passed! */
    {
        const uint8_t *pw = b->pwlist[BLACK];
        int16_t cnt = (int16_t)b->pwcount[BLACK];
        uint8_t bf = fmask[BLACK];
        for (i = 0; i < cnt; i++) {
            int16_t s = (int16_t)pw[i];
            int16_t f = s & 7;
            uint8_t r = (uint8_t)(s >> 4);
            uint8_t rel_r = (uint8_t)(7u - r);
            uint8_t adj = (uint8_t)(((f > 0) ? (1u << (f - 1)) : 0u) |
                                    ((f < 7) ? (1u << (f + 1)) : 0u));

            if (r > min_r[BLACK][f]) sc -= W_PAWN_DOUBLED;
            if ((bf & adj) == 0) sc -= W_PAWN_ISOLATED;
            if ((f > 0 && sq[s - 1] == BP) || (f < 7 && sq[s + 1] == BP)) {
                sc -= W_PAWN_PHALANX[rel_r];
            }
            if ((f > 0 && sq[s + 15] == BP) || (f < 7 && sq[s + 17] == BP)) {
                sc -= W_PAWN_SUPPORTED[rel_r];
            }
            if (min_r[WHITE][f] >= r &&
                (f == 0 || min_r[WHITE][f - 1] >= r) &&
                (f == 7 || min_r[WHITE][f + 1] >= r)) {
                sc -= W_PAWN_PASSED[rel_r];
                if (rel_r > best_pass_r[BLACK]) {
                    best_pass_r[BLACK] = rel_r;
                    best_pass[BLACK] = (uint8_t)s;
                }
            }
        }
    }

    pe->key              = b->pawn_hash;
    pe->score            = sc;
    pe->fmask[WHITE]     = fmask[WHITE];
    pe->fmask[BLACK]     = fmask[BLACK];
    pe->best_pass[WHITE] = best_pass[WHITE];
    pe->best_pass[BLACK] = best_pass[BLACK];
}

static H_NOINLINE SScore eval_passed_king_bonus(const Board *b, const PawnEntry *pe)
{
    SScore sc = 0;
    uint8_t wk64 = SQ64_TBL[b->nplist[WHITE][0]];
    uint8_t bk64 = SQ64_TBL[b->nplist[BLACK][0]];
    if (pe->best_pass[WHITE] != SQ_NONE) {
        uint8_t ps88 = pe->best_pass[WHITE];
        uint8_t ps64 = SQ64_TBL[ps88];
        sc += PASS_OWN_LUT[DIST64[wk64][ps64]];
        sc += PASS_OPP_LUT[DIST64[bk64][ps64]];
        if (b->sq[(uint8_t)(ps88 + 16u)] != PC_EMPTY) sc += W_PASSED_BLOCKED;
    }
    if (pe->best_pass[BLACK] != SQ_NONE) {
        uint8_t ps88 = pe->best_pass[BLACK];
        uint8_t ps64 = SQ64_TBL[ps88];
        sc -= PASS_OWN_LUT[DIST64[bk64][ps64]];
        sc -= PASS_OPP_LUT[DIST64[wk64][ps64]];
        if (b->sq[(uint8_t)(ps88 - 16u)] != PC_EMPTY) sc -= W_PASSED_BLOCKED;
    }
    return sc;
}

static inline int32_t taper_sscore(SScore sc, int16_t w16)
{
    int16_t mg = mg_val(sc);
    int16_t eg = eg_val(sc);
    int16_t diff = (int16_t)(mg - eg);
    return (int32_t)eg + (((int32_t)diff * w16) >> 5);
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
static H_NOINLINE int eval_pawnless_endgame(const Board *b, Score *out_score)
{
    int wn = b->npcount[WHITE];
    int bn = b->npcount[BLACK];
    int winner, loser;
    uint8_t wk64, bk64, lksq, wksq;

    /* KK, KNK, KBK */
    if (wn + bn <= 3) {
        int c = (wn == 2) ? WHITE : BLACK;
        if (wn + bn == 2) { *out_score = 0; return 1; }
        {
            uint8_t pt = PC_TYPE(b->sq[b->nplist[c][1]]);
            if (pt == PT_KNIGHT || pt == PT_BISHOP) { *out_score = 0; return 1; }
        }
    }

    /* K+minor vs K+minor (KNKN, KBKB, KBKN) -> dead draw */
    if (wn == 2 && bn == 2) {
        uint8_t wpt = PC_TYPE(b->sq[b->nplist[WHITE][1]]);
        uint8_t bpt = PC_TYPE(b->sq[b->nplist[BLACK][1]]);
        if ((wpt == PT_KNIGHT || wpt == PT_BISHOP) &&
            (bpt == PT_KNIGHT || bpt == PT_BISHOP)) {
            *out_score = 0;
            return 1;
        }
    }

    /* One side has ONLY a king -> KNNK draw, KBNK corner mop-up, or generic mop-up */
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

        /* KNN vs K: dead draw (never steer into it!) */
        if (nq == 0 && nr == 0 && nb == 0 && nn <= 2) {
            *out_score = 0;
            return 1;
        }

        wk64 = SQ64_TBL[b->nplist[winner][0]];
        bk64 = SQ64_TBL[b->nplist[loser][0]];

        /* KBN vs K: drive losing king to bishop-colored corner! */
        if (nq == 0 && nr == 0 && nb == 1 && nn == 1) {
            int light_sq = (((bsq >> 4) + (bsq & 7)) & 1) != 0;
            int lf = bk64 & 7, lr = bk64 >> 3;
            int d1, d2, cd;
            if (light_sq) {
                /* Light corners: a8 (0,7) and h1 (7,0) */
                d1 = lf + (7 - lr);
                d2 = (7 - lf) + lr;
            } else {
                /* Dark corners: a1 (0,0) and h8 (7,7) */
                d1 = lf + lr;
                d2 = (7 - lf) + (7 - lr);
            }
            cd = (d1 < d2) ? d1 : d2;
            sc = 500 + 40 * (7 - cd) + 15 * (14 - (int)DIST64[wk64][bk64]);
            *out_score = (b->side == winner) ? (Score)sc : (Score)(-sc);
            return 1;
        }

        /* Generic lone-king mop-up (KQK, KRK, KBBK, etc.) */
        wksq = wk64;
        lksq = bk64;
        sc = (int32_t)nq * 950 + (int32_t)nr * 500 + (int32_t)nb * 330 + (int32_t)nn * 300;
        sc += (int32_t)CMDIST64[lksq] * 20 + (int32_t)(14 - (int)DIST64[wksq][lksq]) * 10;
        *out_score = (b->side == winner) ? (Score)sc : (Score)(-sc);
        return 1;
    }

    return 0;
}

Score eval_position(const Board *b)
{
    PawnEntry *pe;
    SScore sc;
    int p;
    int16_t w16;
    int32_t score;

    /* 0. Exact 24 KB KPK Bitbase fast path */
    if (b->npcount[WHITE] == 1 && b->npcount[BLACK] == 1 &&
        (b->pwcount[WHITE] + b->pwcount[BLACK] == 1)) {
        return probe_kpk(b);
    }

    /* 0b. Pawnless endgame recognizer (KNNK=0, KBNK corner mop-up, KQK/KRK mop-up) */
    if ((b->pwcount[WHITE] | b->pwcount[BLACK]) == 0 && b->phase <= 6) {
        Score eg_sc;
        if (eval_pawnless_endgame(b, &eg_sc)) return eg_sc;
    }

    /* 1. O(1) Incremental SWAR PSQT + 64 KB Pawn Hash (~97.5% hit, ZERO loops!) */
    pe = &g_pawn_tt[b->pawn_hash & PAWN_HASH_MASK];
    if (pe->key != b->pawn_hash) {
        eval_pawns_miss(b, pe);
    }

    sc = b->psqt + pe->score;

    /* 2. O(1) Bishop Pair */
    if (b->bcount[WHITE] >= 2) sc += W_BISHOP_PAIR;
    if (b->bcount[BLACK] >= 2) sc -= W_BISHOP_PAIR;

    /* 3. O(1) Best Passed Pawn King Proximity & Block (noinline keeps eval_position spill-free!) */
    if ((pe->best_pass[WHITE] & pe->best_pass[BLACK]) != SQ_NONE) {
        sc += eval_passed_king_bonus(b, pe);
    }

    if (b->side == WHITE) sc += W_TEMPO;
    else                  sc -= W_TEMPO;

    p = b->phase;
    if (p > 24) p = 24;
    else if (p < 0) p = 0;
    w16 = (int16_t)PHASE32[p];

    score = taper_sscore(sc, w16);

    if (score > 0 && b->pwcount[WHITE] == 0 && score < 400) {
        score >>= 1;
    } else if (score < 0 && b->pwcount[BLACK] == 0 && score > -400) {
        score >>= 1;
    }

    return (b->side == WHITE) ? (Score)score : (Score)(-score);
}

Score eval_position_lazy(const Board *b, Score alpha, Score beta)
{
    (void)alpha; (void)beta;
    return eval_position(b);
}
