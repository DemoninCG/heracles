#include "eval.h"
#include "nnue.h"
#ifdef HERACLES_KPK_DTZ
#include "kpk_dtz_data.h"
#else
#include "kpk_data.h"
#endif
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

/* Decompressed KPK bitbase (WDL in the default build). */
static uint8_t g_kpk_bitbase[KPK_RAW_SIZE];

/* 768 KiB, 48-bit identity including 16 index bits. Keep the six-byte
 * layout in sync with .ev_mg in m68k_hot.S. A zero tag is always a miss. */
typedef struct {
    uint16_t upper;
    uint16_t hi;
    int16_t  score;
} EvalEntry;

#if defined(TT_TRAIL) || defined(TT_WITNESS)
/* Reclaim the second way in the highest 10923 sets to fund 64 KiB of
 * reversible paths. Never fold two different index bits onto one key. */
#define SINGLE_START 54613u
EvalEntry g_eval_tt[65536 + SINGLE_START];
#else
EvalEntry g_eval_tt[131072];
#endif

void eval_clear_cache(void)
{
    memset(g_eval_tt, 0, sizeof(g_eval_tt));
}

static int g_eval_ready = 0;

static void kpk_lzss_decompress(void)
{
    uint32_t out_i = 0;
    uint32_t in_i  = 0;

    while (out_i < KPK_RAW_SIZE && in_i < KPK_COMP_SIZE) {
        uint8_t flags = KPK_COMP_DATA[in_i++];
        int bit;
        for (bit = 0; bit < 8; bit++) {
            if (out_i >= KPK_RAW_SIZE || in_i >= KPK_COMP_SIZE) break;
            if (flags & (uint8_t)(1u << bit)) {
                uint8_t b0 = KPK_COMP_DATA[in_i++];
                uint8_t b1 = KPK_COMP_DATA[in_i++];
                uint32_t dist = ((uint32_t)(b1 & 0xF0u) << 4) | (uint32_t)b0;
                uint32_t len  = (uint32_t)(b1 & 0x0Fu) + 3u;
                uint32_t src  = out_i - dist;
                uint32_t k;
                for (k = 0; k < len && out_i < KPK_RAW_SIZE; k++) {
                    g_kpk_bitbase[out_i++] = g_kpk_bitbase[src + k];
                }
            } else {
                g_kpk_bitbase[out_i++] = KPK_COMP_DATA[in_i++];
            }
        }
    }
}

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

    kpk_lzss_decompress();
    nnue_init();

    eval_clear_cache();
}

static uint32_t kpk_index(const Board *b, uint8_t strong)
{
    uint8_t weak   = (uint8_t)(strong ^ 1u);
    uint8_t wk64   = SQ64_TBL[b->nplist[strong][0]];
    uint8_t bk64   = SQ64_TBL[b->nplist[weak][0]];
    uint8_t wp64   = SQ64_TBL[b->pwlist[strong][0]];
    uint8_t stm    = (b->side == strong) ? 0u : 1u;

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
        uint8_t wp_idx = (uint8_t)(((wp64 >> 3) - 1u) * 4u + (wp64 & 3u));
        uint32_t kings = ((uint32_t)wk64 << 6) | bk64;
#ifdef HERACLES_KPK_DTZ
        return ((((uint32_t)wp_idx << 1) | stm) << 12) | kings;
#else
        return (((uint32_t)stm << 12) | kings) * 24u + wp_idx;
#endif
    }
}

#ifdef HERACLES_KPK_DTZ
int kpk_dtz(const Board *b)
{
    uint8_t strong = b->pwcount[WHITE] ? WHITE : BLACK;
    int distance = g_kpk_bitbase[kpk_index(b, strong)];
    return b->side == strong ? distance : -distance;
}
#endif

/* Cold path: exact KPK win/draw with a heuristic preference for advanced pawns. */
static H_NOINLINE Score probe_kpk(const Board *b)
{
    uint8_t strong = b->pwcount[WHITE] ? WHITE : BLACK;
    uint32_t idx = kpk_index(b, strong);
    Score s;
#ifdef HERACLES_KPK_DTZ
    if (!g_kpk_bitbase[idx]) return 0;
#else
    if (!((g_kpk_bitbase[idx >> 3] >> (idx & 7u)) & 1u)) return 0;
#endif
    s = (Score)(350 + (int16_t)REL_RANK(strong, b->pwlist[strong][0]) * 25);
    return b->side == strong ? s : (Score)(-s);
}

#ifdef HERACLES_SMALL_WDL
int kpk_wdl(const Board *b)
{
    Score score = probe_kpk(b);
    return (score > 0) - (score < 0);
}
#endif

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

/* Cold path: Opposite-colored bishops, Rule of the Square & pawnless drawishness */
static H_NOINLINE int32_t apply_endgame_scaling(const Board *b, int32_t score_w, int p)
{
    /* 1. Opposite-Colored Bishops scaling */
    if (p <= 6) {
        int i, wbc = 0, bbc = 0;
        uint8_t wb = SQ_NONE, bb = SQ_NONE;
        for (i = 1; i < (int)b->npcount[WHITE]; i++) {
            uint8_t s = b->nplist[WHITE][i];
            if (PC_TYPE(b->sq[s]) == PT_BISHOP) { wb = s; wbc++; }
        }
        if (wbc == 1) {
            for (i = 1; i < (int)b->npcount[BLACK]; i++) {
                uint8_t s = b->nplist[BLACK][i];
                if (PC_TYPE(b->sq[s]) == PT_BISHOP) { bb = s; bbc++; }
            }
            if (bbc == 1) {
                int c0 = ((wb >> 4) + (wb & 7)) & 1;
                int c1 = ((bb >> 4) + (bb & 7)) & 1;
                if (c0 != c1) {
                    if (b->npcount[WHITE] == 2 && b->npcount[BLACK] == 2) {
                        score_w = (score_w * 5) >> 3;
                    } else {
                        score_w = (score_w * 6) >> 3;
                    }
                }
            }
        }
    }

    /* 2. Rule of the Square (unstoppable passer in pure pawn endgame) */
    if (b->npcount[BLACK] == 1 && b->pwcount[WHITE] > 0) {
        int i, j;
        uint8_t bk64 = SQ64_TBL[b->nplist[BLACK][0]];
        for (i = 0; i < (int)b->pwcount[WHITE]; i++) {
            uint8_t s = b->pwlist[WHITE][i];
            int f = s & 7, r = s >> 4;
            int passed = 1;
            for (j = 0; j < (int)b->pwcount[BLACK]; j++) {
                uint8_t bs = b->pwlist[BLACK][j];
                int bf = bs & 7, br = bs >> 4;
                if (br > r && bf >= f - 1 && bf <= f + 1) { passed = 0; break; }
            }
            if (passed) {
                uint8_t promo64 = (uint8_t)(56u | (uint8_t)f);
                int p_dist = 7 - r - ((r == 1) ? 1 : 0);
                int k_dist = (int)DIST64[bk64][promo64] - ((b->side == BLACK) ? 1 : 0);
                if (p_dist < k_dist) { score_w += 400; break; }
            }
        }
    }
    if (b->npcount[WHITE] == 1 && b->pwcount[BLACK] > 0) {
        int i, j;
        uint8_t wk64 = SQ64_TBL[b->nplist[WHITE][0]];
        for (i = 0; i < (int)b->pwcount[BLACK]; i++) {
            uint8_t s = b->pwlist[BLACK][i];
            int f = s & 7, r = s >> 4;
            int passed = 1;
            for (j = 0; j < (int)b->pwcount[WHITE]; j++) {
                uint8_t ws = b->pwlist[WHITE][j];
                int wf = ws & 7, wr = ws >> 4;
                if (wr < r && wf >= f - 1 && wf <= f + 1) { passed = 0; break; }
            }
            if (passed) {
                uint8_t promo64 = (uint8_t)f;
                int p_dist = r - ((r == 6) ? 1 : 0);
                int k_dist = (int)DIST64[wk64][promo64] - ((b->side == WHITE) ? 1 : 0);
                if (p_dist < k_dist) { score_w -= 400; break; }
            }
        }
    }

    /* 3. Pawnless low-advantage drawishness */
    if (score_w > 0 && b->pwcount[WHITE] == 0 && score_w < 400) {
        score_w >>= 1;
        if (b->npcount[WHITE] == 2 && b->npcount[BLACK] == 2) score_w >>= 1;
    } else if (score_w < 0 && b->pwcount[BLACK] == 0 && score_w > -400) {
        score_w >>= 1;
        if (b->npcount[WHITE] == 2 && b->npcount[BLACK] == 2) score_w >>= 1;
    }

    return score_w;
}

#ifdef __m68k__
Score eval_position_eg_c(const Board *b)
#else
Score eval_position(const Board *b)
#endif
{
    EvalEntry *ee;
    Score sc;

    /* 0. Exact KPK bitbase */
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

    /* Probe before touching the lazy accumulator. */
    {
        uint16_t upper = (uint16_t)(b->hash >> 16);
#if defined(TT_TRAIL) || defined(TT_WITNESS)
        unsigned idx = b->hash & 65535u;
        ee = &g_eval_tt[idx < SINGLE_START ? idx * 2 : idx + SINGLE_START];
#elif defined(EVAL_DIRECT)
        ee = &g_eval_tt[b->hash & 131071u];
#else
        ee = &g_eval_tt[2u * (b->hash & 65535u)];
#endif
        if (upper || b->hash_hi) {
            if (ee->upper == upper && ee->hi == b->hash_hi) return ee->score;
#ifndef EVAL_DIRECT
#if defined(TT_TRAIL) || defined(TT_WITNESS)
            if (idx < SINGLE_START)
#endif
            if (ee[1].upper == upper && ee[1].hi == b->hash_hi) {
                EvalEntry hit = ee[1];
                ee[1] = ee[0];
                ee[0] = hit;
                return hit.score;
            }
#endif
        }

        /* 2. 68K-NNUE evaluation (SWAR-32 lazy accumulator + zero-multiply SCReLU RAM-LUT) */
        sc = nnue_eval_board(b);

        /* 3. Cold-path endgame scaling (phase <= 6 only) */
        if (b->phase <= 6) {
            int32_t sc_w = (b->side == WHITE) ? (int32_t)sc : -(int32_t)sc;
            sc_w = apply_endgame_scaling(b, sc_w, (int)b->phase);
            sc = (b->side == WHITE) ? (Score)sc_w : (Score)(-sc_w);
        }

#ifndef EVAL_DIRECT
#if defined(TT_TRAIL) || defined(TT_WITNESS)
        if (idx < SINGLE_START)
#endif
        ee[1] = ee[0];
#endif
        ee->upper = upper;
        ee->hi = b->hash_hi;
        ee->score = (int16_t)sc;
        return sc;
    }
}

Score eval_position_lazy(const Board *b, Score alpha, Score beta)
{
    /* Fast material-bound lazy cutoff: skips NNUE completely on huge imbalances in qsearch/low-depth! */
    if (b->phase > 4) {
        int16_t mat_stm = (b->side == WHITE) ? b->mat : (int16_t)(-b->mat);
        if (mat_stm >= beta + 450 || mat_stm <= alpha - 450) {
            return (Score)mat_stm;
        }
    }
    return eval_position(b);
}
