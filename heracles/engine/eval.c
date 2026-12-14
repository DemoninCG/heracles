#include "eval.h"
#include "eval_weights.h"
#include "kpk_data.h"
#include <string.h>

#define EVAL_NONPAWN 1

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

/* Precomputed 64x64 Chebyshev distance LUT (4 KB) + 0x88 delta distance LUT (256 B) */
static uint8_t DIST64[64][64];
uint8_t DIST88_4[256]; /* pre-multiplied by 4 for direct 32-bit SScore indexing in m68k asm! */

/* Multiply-free SWAR distance LUTs */
static SScore PASS_OWN_LUT[8];
static SScore PASS_OPP_LUT[8];
typedef struct {
    SScore trop_n[8];       /*   0.. 31 */
    SScore trop_b[8];       /*  32.. 63 */
    SScore trop_r[8];       /*  64.. 95 */
    SScore trop_q[8];       /*  96..127 */
    SScore threat_n;        /* 128 */
    SScore threat_b;        /* 132 */
    SScore threat_r;        /* 136 */
    SScore threat_q;        /* 140 */
    SScore rook_open;       /* 144 */
    SScore rook_semiopen;   /* 148 */
    SScore rook_7th;        /* 152 */
    SScore knight_outpost;  /* 156 */
    SScore bishop_outpost;  /* 160 */
} NonPawnWeights;

NonPawnWeights g_np_weights;
#ifdef EVAL_NONPAWN
#ifndef __m68k__
static uint8_t DIST88[256];
static SScore TROPISM_LUT[6][8];
static const uint8_t FBIT8[8] = { 1, 2, 4, 8, 16, 32, 64, 128 };
#else
#include <stddef.h>
_Static_assert(offsetof(NonPawnWeights, trop_b)         == 32,  "trop_b");
_Static_assert(offsetof(NonPawnWeights, trop_r)         == 64,  "trop_r");
_Static_assert(offsetof(NonPawnWeights, trop_q)         == 96,  "trop_q");
_Static_assert(offsetof(NonPawnWeights, threat_n)       == 128, "threat_n");
_Static_assert(offsetof(NonPawnWeights, threat_b)       == 132, "threat_b");
_Static_assert(offsetof(NonPawnWeights, threat_r)       == 136, "threat_r");
_Static_assert(offsetof(NonPawnWeights, threat_q)       == 140, "threat_q");
_Static_assert(offsetof(NonPawnWeights, rook_open)      == 144, "rook_open");
_Static_assert(offsetof(NonPawnWeights, rook_semiopen)  == 148, "rook_semiopen");
_Static_assert(offsetof(NonPawnWeights, rook_7th)       == 152, "rook_7th");
_Static_assert(offsetof(NonPawnWeights, knight_outpost) == 156, "knight_outpost");
_Static_assert(offsetof(NonPawnWeights, bishop_outpost) == 160, "bishop_outpost");
extern SScore eval_nonpawns_m68k(const Board *b, int wf, int bf);
#endif
#endif

/* 128 KB Pawn Hash Table (4,096 x 32 bytes -> ~98.5% hit rate; precomputes O(1) kshield[2][8]!) */
#define PAWN_HASH_SIZE 4096u
#define PAWN_HASH_MASK (PAWN_HASH_SIZE - 1u)

typedef struct {
    uint32_t key;           /* 4 */
    SScore   score;         /* 4: White - Black SWAR pawn structure score */
    uint8_t  fmask[2];      /* 2: file bitmask of pawns per color */
    uint8_t  best_pass[2];  /* 2: 0x88 square of most advanced passed pawn (or SQ_NONE) */
    int8_t   kshield[2][8]; /* 16: precomputed MG 3-file king shield + open file + storm by king file */
    uint8_t  pad[4];        /* 4: exact 32-byte power-of-2 stride */
} PawnEntry;

static PawnEntry g_pawn_tt[PAWN_HASH_SIZE];

#ifdef EVAL_NONPAWN
#ifndef EVAL_LAZY_MARGIN
#define EVAL_LAZY_MARGIN 190
#endif
#endif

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

    memset(DIST88_4, 0, sizeof(DIST88_4));
#if defined(EVAL_NONPAWN) && !defined(__m68k__)
    memset(DIST88, 0, sizeof(DIST88));
#endif
    for (a = 0; a < 64; a++) {
        uint8_t s1 = SQ88_TBL[a];
        for (b = 0; b < 64; b++) {
            uint8_t s2 = SQ88_TBL[b];
            uint8_t d = DIST64[a][b];
            DIST88_4[128 + (int)s1 - (int)s2] = (uint8_t)(d << 2);
#if defined(EVAL_NONPAWN) && !defined(__m68k__)
            DIST88[128 + (int)s1 - (int)s2] = d;
#endif
        }
    }

    for (a = 0; a < 8; a++) {
        PASS_OWN_LUT[a] = W_PASSED_OWN_K * (int32_t)(7 - a);
        PASS_OPP_LUT[a] = W_PASSED_OPP_K * (int32_t)a;
#ifdef EVAL_NONPAWN
        g_np_weights.trop_n[a] = W_KING_TROPISM[PT_KNIGHT] * (int32_t)(4 - a);
        g_np_weights.trop_b[a] = W_KING_TROPISM[PT_BISHOP] * (int32_t)(4 - a);
        g_np_weights.trop_r[a] = W_KING_TROPISM[PT_ROOK]   * (int32_t)(4 - a);
        g_np_weights.trop_q[a] = W_KING_TROPISM[PT_QUEEN]  * (int32_t)(4 - a);
#ifndef __m68k__
        for (pt = 0; pt < 6; pt++) {
            TROPISM_LUT[pt][a] = W_KING_TROPISM[pt] * (int32_t)(4 - a);
        }
#endif
#endif
    }
#ifdef EVAL_NONPAWN
    g_np_weights.threat_n       = W_THREAT_PAWN[PT_KNIGHT];
    g_np_weights.threat_b       = W_THREAT_PAWN[PT_BISHOP];
    g_np_weights.threat_r       = W_THREAT_PAWN[PT_ROOK];
    g_np_weights.threat_q       = W_THREAT_PAWN[PT_QUEEN];
    g_np_weights.rook_open      = W_ROOK_OPEN;
    g_np_weights.rook_semiopen  = W_ROOK_SEMIOPEN;
    g_np_weights.rook_7th       = W_ROOK_7TH;
    g_np_weights.knight_outpost = W_KNIGHT_OUTPOST;
    g_np_weights.bishop_outpost = W_BISHOP_OUTPOST;
#endif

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

/* Cold path (~1.5% miss rate): O(N_pawns) pawn structure + precomputed O(1) kshield[2][8] */
static H_NOINLINE void eval_pawns_miss(const Board *b, PawnEntry *pe)
{
    const uint8_t *sq = b->sq;
    uint8_t fmask[2] = { 0, 0 };
    uint8_t max_r[2][8]; /* highest rank of pawn on file (0 if none) */
    uint8_t min_r[2][8]; /* lowest rank of pawn on file (7 if none) */
    uint8_t best_pass[2]   = { SQ_NONE, SQ_NONE };
    uint8_t best_pass_r[2] = { 0, 0 };
    SScore sc = 0;
    int16_t i;

    for (i = 0; i < 8; i++) {
        max_r[WHITE][i] = 0; min_r[WHITE][i] = 7;
        max_r[BLACK][i] = 0; min_r[BLACK][i] = 7;
    }

    {
        const uint8_t *pw = b->pwlist[WHITE];
        int16_t cnt = (int16_t)b->pwcount[WHITE];
        for (i = 0; i < cnt; i++) {
            uint8_t s = pw[i];
            uint8_t f = s & 7u;
            uint8_t r = s >> 4;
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
            uint8_t f = s & 7u;
            uint8_t r = s >> 4;
            fmask[BLACK] |= (uint8_t)(1u << f);
            if (r > max_r[BLACK][f]) max_r[BLACK][f] = r;
            if (r < min_r[BLACK][f]) min_r[BLACK][f] = r;
        }
    }

    /* White pawns */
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

            if (r < max_r[WHITE][f]) sc += W_PAWN_DOUBLED;
            if ((wf & adj) == 0) sc += W_PAWN_ISOLATED;
            if (sq[s - 1] == WP || sq[s + 1] == WP) {
                sc += W_PAWN_PHALANX[r];
            }
            if (sq[s - 17] == WP || sq[s - 15] == WP) {
                sc += W_PAWN_SUPPORTED[r];
            }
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

    /* Black pawns */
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
            if (sq[s - 1] == BP || sq[s + 1] == BP) {
                sc -= W_PAWN_PHALANX[rel_r];
            }
            if (sq[s + 15] == BP || sq[s + 17] == BP) {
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

    /* Precompute 3-file MG King Shield + Open File + Storm for every king file 0..7 */
    {
        int16_t wfile[8], bfile[8];
        int16_t sh1 = mg_val(W_KING_SHIELD_1);
        int16_t sh2 = mg_val(W_KING_SHIELD_2);
        int16_t opf = mg_val(W_KING_OPEN_FILE);
        int16_t stm = mg_val(W_KING_STORM);
        for (i = 0; i < 8; i++) {
            uint8_t wlr = (min_r[WHITE][i] < 7) ? min_r[WHITE][i] : 0u;
            uint8_t blr = (max_r[BLACK][i] > 0) ? max_r[BLACK][i] : 7u;
            int16_t ws = 0, bs = 0;
            if (wlr == 1u)      ws += sh1;
            else if (wlr == 2u) ws += sh2;
            else if (wlr == 0u) ws += opf;
            if (blr <= 3u)      ws += stm;

            if (blr == 6u)      bs += sh1;
            else if (blr == 5u) bs += sh2;
            else if (blr == 7u) bs += opf;
            if (wlr >= 4u)      bs += stm;

            wfile[i] = ws;
            bfile[i] = bs;
        }
        for (i = 1; i <= 6; i++) {
            int16_t ws = (int16_t)(wfile[i - 1] + wfile[i] + wfile[i + 1]);
            int16_t bs = (int16_t)(bfile[i - 1] + bfile[i] + bfile[i + 1]);
            if (ws > 127) ws = 127; else if (ws < -127) ws = -127;
            if (bs > 127) bs = 127; else if (bs < -127) bs = -127;
            pe->kshield[WHITE][i] = (int8_t)ws;
            pe->kshield[BLACK][i] = (int8_t)bs;
        }
        pe->kshield[WHITE][0] = pe->kshield[WHITE][1];
        pe->kshield[WHITE][7] = pe->kshield[WHITE][6];
        pe->kshield[BLACK][0] = pe->kshield[BLACK][1];
        pe->kshield[BLACK][7] = pe->kshield[BLACK][6];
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

#if defined(EVAL_NONPAWN) && !defined(__m68k__)
/* Fast single-pass non-pawn evaluator (Rook files/7th, Outposts, Pawn Threats, Tropism) */
static H_NOINLINE SScore eval_nonpawns(const Board *b, const PawnEntry *pe)
{
    const uint8_t *sq = b->sq;
    const uint8_t *dist_bk = DIST88 + 128 - (int)b->nplist[BLACK][0];
    const uint8_t *dist_wk = DIST88 + 128 - (int)b->nplist[WHITE][0];
    uint8_t wf = pe->fmask[WHITE];
    uint8_t bf = pe->fmask[BLACK];
    SScore sc = 0;
    int16_t i;

    /* White non-pawns */
    {
        const uint8_t *np = b->nplist[WHITE];
        int16_t cnt = (int16_t)b->npcount[WHITE];
        for (i = 1; i < cnt; i++) {
            int16_t s = (int16_t)np[i];
            uint8_t pc = sq[s];
            uint8_t dist = dist_bk[s];

            if (pc == WN) {
                sc += TROPISM_LUT[PT_KNIGHT][dist];
                if (sq[s + 15] == BP || sq[s + 17] == BP) sc += W_THREAT_PAWN[PT_KNIGHT];
                if (s >= 0x30 && s <= 0x57 && (sq[s - 17] == WP || sq[s - 15] == WP))
                    sc += W_KNIGHT_OUTPOST;
            } else if (pc == WB) {
                sc += TROPISM_LUT[PT_BISHOP][dist];
                if (sq[s + 15] == BP || sq[s + 17] == BP) sc += W_THREAT_PAWN[PT_BISHOP];
                if (s >= 0x30 && s <= 0x57 && (sq[s - 17] == WP || sq[s - 15] == WP))
                    sc += W_BISHOP_OUTPOST;
            } else if (pc == WR) {
                uint8_t fbit = FBIT8[s & 7];
                sc += TROPISM_LUT[PT_ROOK][dist];
                if (sq[s + 15] == BP || sq[s + 17] == BP) sc += W_THREAT_PAWN[PT_ROOK];
                if (!(wf & fbit)) sc += (bf & fbit) ? W_ROOK_SEMIOPEN : W_ROOK_OPEN;
                if ((s & 0x70) == 0x60) sc += W_ROOK_7TH;
            } else { /* WQ */
                sc += TROPISM_LUT[PT_QUEEN][dist];
                if (sq[s + 15] == BP || sq[s + 17] == BP) sc += W_THREAT_PAWN[PT_QUEEN];
            }
        }
    }

    /* Black non-pawns */
    {
        const uint8_t *np = b->nplist[BLACK];
        int16_t cnt = (int16_t)b->npcount[BLACK];
        for (i = 1; i < cnt; i++) {
            int16_t s = (int16_t)np[i];
            uint8_t pc = sq[s];
            uint8_t dist = dist_wk[s];

            if (pc == BN) {
                sc -= TROPISM_LUT[PT_KNIGHT][dist];
                if (sq[s - 17] == WP || sq[s - 15] == WP) sc -= W_THREAT_PAWN[PT_KNIGHT];
                if (s >= 0x20 && s <= 0x47 && (sq[s + 15] == BP || sq[s + 17] == BP))
                    sc -= W_KNIGHT_OUTPOST;
            } else if (pc == BB) {
                sc -= TROPISM_LUT[PT_BISHOP][dist];
                if (sq[s - 17] == WP || sq[s - 15] == WP) sc -= W_THREAT_PAWN[PT_BISHOP];
                if (s >= 0x20 && s <= 0x47 && (sq[s + 15] == BP || sq[s + 17] == BP))
                    sc -= W_BISHOP_OUTPOST;
            } else if (pc == BR) {
                uint8_t fbit = FBIT8[s & 7];
                sc -= TROPISM_LUT[PT_ROOK][dist];
                if (sq[s - 17] == WP || sq[s - 15] == WP) sc -= W_THREAT_PAWN[PT_ROOK];
                if (!(bf & fbit)) sc -= (wf & fbit) ? W_ROOK_SEMIOPEN : W_ROOK_OPEN;
                if ((s & 0x70) == 0x10) sc -= W_ROOK_7TH;
            } else { /* BQ */
                sc -= TROPISM_LUT[PT_QUEEN][dist];
                if (sq[s - 17] == WP || sq[s - 15] == WP) sc -= W_THREAT_PAWN[PT_QUEEN];
            }
        }
    }

    return sc;
}
#endif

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

/* Cold path: Opposite-colored bishops & unstoppable pawn endgame scaling */
static H_NOINLINE int32_t apply_endgame_scaling(const Board *b, const PawnEntry *pe, int32_t score, int p)
{
    /* 1. Opposite-Colored Bishops scaling */
    if (b->bcount[WHITE] == 1 && b->bcount[BLACK] == 1 && p <= 6) {
        int i;
        uint8_t wb = SQ_NONE, bb = SQ_NONE;
        for (i = 1; i < (int)b->npcount[WHITE]; i++) {
            if (PC_TYPE(b->sq[b->nplist[WHITE][i]]) == PT_BISHOP) { wb = b->nplist[WHITE][i]; break; }
        }
        for (i = 1; i < (int)b->npcount[BLACK]; i++) {
            if (PC_TYPE(b->sq[b->nplist[BLACK][i]]) == PT_BISHOP) { bb = b->nplist[BLACK][i]; break; }
        }
        if (wb != SQ_NONE && bb != SQ_NONE) {
            int c0 = ((wb >> 4) + (wb & 7)) & 1;
            int c1 = ((bb >> 4) + (bb & 7)) & 1;
            if (c0 != c1) {
                if (b->npcount[WHITE] == 2 && b->npcount[BLACK] == 2) {
                    score = (score * 5) >> 3; /* pure OCB */
                } else {
                    score = (score * 6) >> 3; /* OCB + rook/minor */
                }
            }
        }
    }

    /* 2. Rule of the Square (unstoppable passer in pure pawn endgame) */
    if (b->npcount[BLACK] == 1 && pe->best_pass[WHITE] != SQ_NONE) {
        uint8_t ps64 = SQ64_TBL[pe->best_pass[WHITE]];
        uint8_t bk64 = SQ64_TBL[b->nplist[BLACK][0]];
        uint8_t promo64 = (uint8_t)(56u | (ps64 & 7u));
        int p_dist = 7 - (int)(ps64 >> 3);
        int k_dist = (int)DIST64[bk64][promo64] - ((b->side == BLACK) ? 1 : 0);
        if ((ps64 >> 3) == 1u) p_dist--;
        if (p_dist < k_dist) score += 450;
    }
    if (b->npcount[WHITE] == 1 && pe->best_pass[BLACK] != SQ_NONE) {
        uint8_t ps64 = SQ64_TBL[pe->best_pass[BLACK]];
        uint8_t wk64 = SQ64_TBL[b->nplist[WHITE][0]];
        uint8_t promo64 = (uint8_t)(ps64 & 7u);
        int p_dist = (int)(ps64 >> 3);
        int k_dist = (int)DIST64[wk64][promo64] - ((b->side == WHITE) ? 1 : 0);
        if ((ps64 >> 3) == 6u) p_dist--;
        if (p_dist < k_dist) score -= 450;
    }

    /* 3. Pawnless low-advantage drawishness */
    if (score > 0 && b->pwcount[WHITE] == 0 && score < 400) {
        score >>= 1;
        if (b->npcount[WHITE] == 2 && b->npcount[BLACK] == 2) score >>= 1;
    } else if (score < 0 && b->pwcount[BLACK] == 0 && score > -400) {
        score >>= 1;
        if (b->npcount[WHITE] == 2 && b->npcount[BLACK] == 2) score >>= 1;
    }

    return score;
}

static inline Score eval_core(const Board *b, int lazy, Score alpha, Score beta)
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
        if (eval_pawnless_endgame(b, &eg_sc)) {
            return eg_sc;
        }
    }

    /* 1. Incremental SWAR PSQT + 128 KB Pawn Hash (~98.5% hit rate) */
    pe = &g_pawn_tt[b->pawn_hash & PAWN_HASH_MASK];
    if (pe->key != b->pawn_hash) {
        eval_pawns_miss(b, pe);
    }

    sc = b->psqt + pe->score;

    /* 2. O(1) Bishop Pair */
    if (b->bcount[WHITE] >= 2) sc += W_BISHOP_PAIR;
    if (b->bcount[BLACK] >= 2) sc -= W_BISHOP_PAIR;

    /* 3. Best Passed Pawn King Proximity & Block */
    if ((pe->best_pass[WHITE] & pe->best_pass[BLACK]) != SQ_NONE) {
        sc += eval_passed_king_bonus(b, pe);
    }

    p = b->phase;
    if (p > 24) p = 24;
    else if (p < 0) p = 0;

    /* 4. O(1) Precomputed 3-file Pawn-Hash King Shield + Open File + Storm (~30 cycles!) */
    if (p >= 6) {
        int16_t ks = 0;
        if (b->nplist[WHITE][0] < 0x20u)  ks += (int16_t)pe->kshield[WHITE][b->nplist[WHITE][0] & 7u];
        if (b->nplist[BLACK][0] >= 0x60u) ks -= (int16_t)pe->kshield[BLACK][b->nplist[BLACK][0] & 7u];
        sc += (SScore)((uint32_t)(int32_t)ks << 16);
    }

    if (b->side == WHITE) sc += W_TEMPO;
    else                  sc -= W_TEMPO;

    w16 = (int16_t)PHASE32[p];

#ifdef EVAL_NONPAWN
    if (p > 0) {
        if (lazy) {
            int16_t mg = mg_val(sc);
            int16_t eg = eg_val(sc);
            int16_t approx = (w16 > 24) ? mg : ((w16 < 8) ? eg : (int16_t)((mg + eg) >> 1));
            Score stm_approx = (b->side == WHITE) ? approx : (Score)(-approx);
            if (stm_approx <= alpha - EVAL_LAZY_MARGIN || stm_approx >= beta + EVAL_LAZY_MARGIN) {
                score = taper_sscore(sc, w16);
                if (p <= 6) score = apply_endgame_scaling(b, pe, score, p);
                return (b->side == WHITE) ? (Score)score : (Score)(-score);
            }
        }
#ifdef __m68k__
        sc += eval_nonpawns_m68k(b, (int)pe->fmask[WHITE], (int)pe->fmask[BLACK]);
#else
        sc += eval_nonpawns(b, pe);
#endif
    }
#else
    (void)lazy; (void)alpha; (void)beta;
#endif

    score = taper_sscore(sc, w16);

    if (p <= 6) {
        score = apply_endgame_scaling(b, pe, score, p);
    }

    return (b->side == WHITE) ? (Score)score : (Score)(-score);
}

Score eval_position(const Board *b)
{
    return eval_core(b, 0, -SCORE_INF, SCORE_INF);
}

Score eval_position_lazy(const Board *b, Score alpha, Score beta)
{
    return eval_core(b, 1, alpha, beta);
}
