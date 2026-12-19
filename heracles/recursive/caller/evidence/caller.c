/* R01. Signed producer IDs travel with values (including TT bounds), not
 * moves. Index 0 is unknown, terminal, non-neural or from before the fork. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "board.c"
#include "movegen.c"
#include "nnue.c"
#include "search.h"

enum { BYTES=2097152 };

static int probing;
static void log_eval(void *);
static void log_tt(void *);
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

/* Decompressed 24 KB KPK Win/Draw Bitbase (unpacked from ~8 KB LZSS at startup!) */
static uint8_t g_kpk_bitbase[KPK_RAW_SIZE];

/* 256 KB Eval Cache (65,536 x 4 B): skips lazy NNUE update + output on ~40% of probes! */
#define EVAL_TT_SIZE 65536u
#define EVAL_TT_MASK (EVAL_TT_SIZE - 1u)

typedef struct {
    uint16_t key16;
    int16_t  score;
} EvalEntry;

EvalEntry g_eval_tt[EVAL_TT_SIZE];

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

    memset(g_eval_tt, 0, sizeof(g_eval_tt));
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
        win = (g_kpk_bitbase[idx >> 3] >> (idx & 7u)) & 1u;
        if (!win) return 0;
        {
            Score s = (Score)(350 + (int16_t)wr * 25);
            return (b->side == strong) ? s : (Score)(-s);
        }
    }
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

    /* 1. 256 KB Eval Cache probe (~35 cycles on 68000, skips lazy NNUE update + output!) */
    {
        uint16_t k16 = (uint16_t)(b->hash_hi | 1u);
        ee = &g_eval_tt[b->hash & EVAL_TT_MASK];
        if (ee->key16 == k16) {
            return (Score)ee->score;
        }

        /* 2. 68K-NNUE evaluation (SWAR-32 lazy accumulator + zero-multiply SCReLU RAM-LUT) */
        sc = nnue_eval_board(b);

        /* 3. Cold-path endgame scaling (phase <= 6 only) */
        if (b->phase <= 6) {
            int32_t sc_w = (b->side == WHITE) ? (int32_t)sc : -(int32_t)sc;
            sc_w = apply_endgame_scaling(b, sc_w, (int)b->phase);
            sc = (b->side == WHITE) ? (Score)sc_w : (Score)(-sc_w);
        }

        if (probing) log_eval(ee);
        ee->key16 = k16;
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

#include "tt.h"
#include <stdlib.h>
#include <string.h>

typedef struct {
    TTEntry e[2];
} TTBucket;

#ifdef __m68k__
#include "board.h"
#include <stddef.h>
/* Exposed to imprint in m68k_hot.S. Only the producer's representation
 * changes; the stored flags/age, index and replacement policy are 3.2's. */
TTBucket *g_tt;
uint32_t g_mask;
uint8_t g_age;
_Static_assert(sizeof(TTBucket)==16 && offsetof(TTEntry,key16)==0 &&
    offsetof(TTEntry,move)==2 && offsetof(TTEntry,score)==4 &&
    offsetof(TTEntry,depth)==6 && offsetof(TTEntry,flags_age)==7 &&
    offsetof(Board,hash)==440 && offsetof(Board,hash_hi)==444 &&
    TT_EXACT==1 && TT_LOWER==2 && TT_UPPER==3 && SCORE_MATE_IN_MAX==28872 &&
    MAX_PLY==64, "packed 3.2 TT writer");
#else
static TTBucket *g_tt = NULL;
static uint32_t  g_mask = 0;
static uint8_t   g_age = 0;
#endif
static uint32_t  g_nbuckets = 0;
static int       g_owned = 0;

int tt_init_buf(void *buf, uint32_t bytes)
{
    uint32_t nb = 1;
    if (!buf || bytes < sizeof(TTBucket)) return 0;

    if (g_owned && g_tt) {
        free(g_tt);
    }
    g_owned = 0;

    while ((nb << 1) * (uint32_t)sizeof(TTBucket) <= bytes && nb < 0x1000000u) {
        nb <<= 1;
    }

    g_tt = (TTBucket *)buf;
    g_nbuckets = nb;
    g_mask = nb - 1u;
    g_age = 0;
    tt_clear();
    return 1;
}

int tt_init(uint32_t bytes)
{
    uint32_t nb = 1;
    void *mem;
    if (bytes < sizeof(TTBucket)) return 0;

    while ((nb << 1) * (uint32_t)sizeof(TTBucket) <= bytes && nb < 0x1000000u) {
        nb <<= 1;
    }

    mem = malloc((size_t)nb * sizeof(TTBucket));
    if (!mem) return 0;

    if (g_owned && g_tt) {
        free(g_tt);
    }
    g_tt = (TTBucket *)mem;
    g_nbuckets = nb;
    g_mask = nb - 1u;
    g_age = 0;
    g_owned = 1;
    tt_clear();
    return 1;
}

void tt_free(void)
{
    if (g_owned && g_tt) {
        free(g_tt);
    }
    g_tt = NULL;
    g_nbuckets = 0;
    g_mask = 0;
    g_owned = 0;
}

void tt_clear(void)
{
    if (g_tt && g_nbuckets) {
        memset(g_tt, 0, (size_t)g_nbuckets * sizeof(TTBucket));
    }
}

void tt_new_age(void)
{
#ifdef __m68k__
    g_age += 4;  /* modulo 64, already shifted into bits 7..2 */
#else
    g_age = (uint8_t)((g_age + 1u) & 63u);
#endif
}

uint32_t tt_size_bytes(void)
{
    return g_nbuckets * (uint32_t)sizeof(TTBucket);
}

TTEntry *tt_probe(uint32_t hash, uint16_t hash_hi)
{
    TTBucket *b;
    if (!g_tt) return NULL;
    b = &g_tt[hash & g_mask];
    if (b->e[0].key16 == hash_hi && TT_FLAG(&b->e[0]) != TT_NONE) return &b->e[0];
    if (b->e[1].key16 == hash_hi && TT_FLAG(&b->e[1]) != TT_NONE) return &b->e[1];
    return NULL;
}

#ifndef __m68k__
void tt_store(uint32_t hash, uint16_t hash_hi, HMove move, Score score,
              int depth, uint8_t flag, int ply)
{
    TTBucket *b;
    TTEntry *slot;
    if (!g_tt) return;
    b = &g_tt[hash & g_mask];
    if (probing) log_tt(b);

    /* 1. Exact key match: overwrite (preserve old move if new move is MV_NONE) */
    if (b->e[0].key16 == hash_hi && TT_FLAG(&b->e[0]) != TT_NONE) {
        slot = &b->e[0];
        if (move == MV_NONE) move = slot->move;
        /* Protect deeper same-age entries (including against depth-0 qsearch TT_EXACT!) */
        if (TT_AGE(slot) == g_age &&
            ((flag == TT_EXACT && depth < slot->depth) ||
             (flag != TT_EXACT && depth + 2 < slot->depth))) {
            slot->move = move;
            return;
        }
    } else if (b->e[1].key16 == hash_hi && TT_FLAG(&b->e[1]) != TT_NONE) {
        slot = &b->e[1];
        if (move == MV_NONE) move = slot->move;
        if (TT_AGE(slot) == g_age &&
            ((flag == TT_EXACT && depth < slot->depth) ||
             (flag != TT_EXACT && depth + 2 < slot->depth))) {
            slot->move = move;
            return;
        }
    } else if (TT_FLAG(&b->e[0]) == TT_NONE) {
        slot = &b->e[0];
    } else if (TT_FLAG(&b->e[1]) == TT_NONE) {
        slot = &b->e[1];
    } else {
        /* 2-way replacement: prefer older generation, else shallower depth */
        int old0 = (TT_AGE(&b->e[0]) != g_age);
        int old1 = (TT_AGE(&b->e[1]) != g_age);
        if (old0 != old1) {
            slot = old0 ? &b->e[0] : &b->e[1];
        } else {
            slot = (b->e[0].depth <= b->e[1].depth) ? &b->e[0] : &b->e[1];
        }
    }

    slot->key16     = hash_hi;
    slot->move      = move;
    slot->score     = tt_score_from_search(score, ply);
    slot->depth     = (int8_t)(depth < -127 ? -127 : (depth > 127 ? 127 : depth));
    slot->flags_age = (uint8_t)((g_age << 2) | (flag & 3u));
}
#endif

#include "book.c"
#include "search.h"
#include "movegen.h"
#include "nnue.h"
#include "eval.h"
#include "tt.h"
#include "book.h"
#include <string.h>

#if defined(__GNUC__)
#define S_NOINLINE __attribute__((noinline))
#else
#define S_NOINLINE
#endif

#define MV_STRIDE 256

/* A context is a colored piece on the previous destination. A response
 * is a colored piece headed to the next destination, not its origin. */
typedef struct {
    int16_t value[64];
    uint8_t tag[64];
} ReplyRow;


typedef struct {
    SearchLimits lim;
    uint32_t     start_ticks;
    uint32_t     nodes;
    int          stopped;
    HMove        killers[MAX_PLY][2];
    HMove        countermove[2][64][64];
    int16_t      history[2][64][64];
    int16_t      cap_hist[16][64][8]; /* [att_pc 0..15][to64][vic_pt 0..7] = 16 KB, power-of-2 stride! */
    Score        eval_stack[MAX_PLY];
    HMove        move_stack[MAX_PLY];
    HMove        child_best[MAX_PLY]; /* Best move returned by child (for NMP threat-escape!) */
    Score        last_move_score;     /* Previous turn root score (for score-trend TM) */
    HMove        root_best;
    Score        root_score;
    HMove        root_best_ok;
    Score        root_score_ok;
    uint32_t     root_best_nodes;
    int          root_depth;
    HMove        mv_buf[MAX_PLY][MV_STRIDE];
    int16_t      sc_buf[MAX_PLY][MV_STRIDE];
    ReplyRow     reply[64];
} SearchCtx;

/* Zero-MUL lookup tables for hot search margins on Motorola 68000 (70-cyc MULS -> 14-cyc LUT!) */
static const int16_t RFP_MARGIN[7]     = { 0, 75, 150, 225, 300, 375, 450 };
static const int16_t RAZOR_MARGIN[3]   = { 150, 300, 450 };
static const int16_t FUT_MARGIN[5]     = { 90, 200, 310, 420, 530 };
static const int16_t HIST_PRUNE_LIM[4] = { 0, -1500, -3000, -4500 };
static const int16_t SEE_Q_MARGIN[5]   = { 0, -50, -100, -150, -200 };
static const int16_t SEE_C_MARGIN[5]   = { 0, -80, -160, -240, -320 };
static const int16_t LAZY_PAD[5]       = { 450, 510, 570, 630, 690 };
static const int16_t LMP_IMP[5]        = { 3, 4, 7, 12, 19 };
static const int16_t LMP_NOIMP[5]      = { 2, 3, 4, 7, 10 };
static const int16_t HIST_BONUS[16]    = {
    0, 16, 64, 144, 256, 400, 576, 784, 1024, 1200, 1200, 1200, 1200, 1200, 1200, 1200
};
static const uint8_t NMP_BASE_R[32]    = {
    3,3,3, 4,4,4, 5,5,5, 6,6,6, 7,7,7, 8,8,8, 9,9,9, 10,10,10, 11,11,11, 12,12,12, 13,13
};

static SearchCtx g_ctx;

/* Precomputed LMR reduction table [depth 0..63][move_idx 0..63] */
static uint8_t LMR_TBL[64][64];
static int lmr_ready = 0;

static int16_t ilog256(int x)
{
    static const int16_t LN256[64] = {
          0,    0,  177,  281,  355,  412,  459,  498,
        532,  562,  589,  614,  636,  657,  676,  693,
        710,  725,  740,  754,  767,  779,  791,  803,
        814,  824,  834,  844,  853,  862,  871,  879,
        887,  895,  903,  910,  917,  924,  931,  938,
        944,  951,  957,  963,  969,  975,  980,  986,
        991,  996, 1002, 1007, 1012, 1017, 1021, 1026,
       1031, 1035, 1040, 1044, 1049, 1053, 1057, 1061
    };
    if (x < 1) return 0;
    if (x > 63) x = 63;
    return LN256[x];
}

static void init_lmr_table(void)
{
    int d, m;
    if (lmr_ready) return;
    lmr_ready = 1;
    for (d = 0; d < 64; d++) {
        for (m = 0; m < 64; m++) {
            if (d < 3 || m < 2) {
                LMR_TBL[d][m] = 0;
            } else {
                int32_t prod = (int32_t)ilog256(d) * (int32_t)ilog256(m);
                int32_t r = (192 + (prod / 576)) >> 8;
                if (r < 1) r = 1;
                if (r > d - 2) r = d - 2;
                LMR_TBL[d][m] = (uint8_t)r;
            }
        }
    }
}

void search_clear_state(void)
{
    init_lmr_table();
    memset(g_ctx.killers, 0, sizeof(g_ctx.killers));
    memset(g_ctx.countermove, 0, sizeof(g_ctx.countermove));
    memset(g_ctx.history, 0, sizeof(g_ctx.history));
    memset(g_ctx.reply, 0, sizeof(g_ctx.reply));
    memset(g_ctx.cap_hist, 0, sizeof(g_ctx.cap_hist));
    g_ctx.last_move_score = SCORE_NONE;
}

void search_alloc_time(uint32_t rem_ticks, uint32_t inc_ticks, int moves_to_go,
                       uint32_t fixed_ticks, uint32_t *out_soft, uint32_t *out_hard)
{
    uint32_t soft, hard;

    if (fixed_ticks > 0u) {
        /* Fixed time per move: soft = 125% so 72% predictive cutoff spends ~90% of budget */
        soft = fixed_ticks + (fixed_ticks >> 2);
        hard = fixed_ticks;
        if (soft < 12u) soft = 12u;
        if (hard < 12u) hard = 12u;
    } else if (moves_to_go > 0) {
        /* Cyclic tournament clock (e.g., 40/2): reserve safety margin and divide evenly */
        uint32_t buf = rem_ticks >> 4;
        uint32_t usable;
        if (buf > 120u) buf = 120u;
        usable = (rem_ticks > buf) ? (rem_ticks - buf) : rem_ticks;
        soft = usable / (uint32_t)(moves_to_go + 2) + (inc_ticks * 3u) / 4u;
        hard = soft * 2u;
        if (hard > (usable * 3u) / 5u) hard = (usable * 3u) / 5u;
        if (soft < 12u) soft = 12u;
        if (hard < soft) hard = soft;
    } else {
        /* Sudden death / Fischer clock (e.g., Game/15m) */
        uint32_t max_soft = (rem_ticks * 35u) / 100u;
        uint32_t max_hard = (rem_ticks * 65u) / 100u;
        soft = rem_ticks / 26u + (inc_ticks * 3u) / 4u;
        if (soft > max_soft) soft = max_soft;
        if (soft < 12u) soft = 12u;
        hard = soft * 2u;
        if (hard > max_hard) hard = max_hard;
        if (hard < 18u) hard = 18u;
        if (hard < soft) hard = soft;
    }

    if (out_soft) *out_soft = soft;
    if (out_hard) *out_hard = hard;
}

static S_NOINLINE void check_time_slow(void)
{
    if (g_ctx.lim.max_nodes && g_ctx.nodes >= g_ctx.lim.max_nodes) {
        g_ctx.stopped = 1;
        return;
    }
    if (g_ctx.lim.hard_ticks && g_ctx.lim.ticks_fn) {
        uint32_t elapsed = g_ctx.lim.ticks_fn() - g_ctx.start_ticks;
        if (elapsed >= g_ctx.lim.hard_ticks) {
            g_ctx.stopped = 1;
            return;
        }
    }
    if ((g_ctx.nodes & 511u) == 0 && g_ctx.lim.poll_fn && g_ctx.lim.poll_fn()) {
        g_ctx.stopped = 1;
    }
}

/* Every entry charges once. No recursive call is made after a stop.
 * On the Plus, only commit complete blocks of 64. The slow path always
 * sees an exact count; other readers include the pending block. */
#ifdef __m68k__
uint8_t pulse_phase;
static inline __attribute__((always_inline)) int charge_node(void)
{
    __asm__ goto ("subq.b #1,pulse_phase\n\tbeq.w %l[poll]" : : : "cc", "memory" : poll);
    return 0;
poll:
    pulse_phase = 64;
    g_ctx.nodes += 64u;
    check_time_slow();
    return g_ctx.stopped;
}

static inline uint32_t node_count(void) { return g_ctx.nodes + (64u - pulse_phase); }
#else
static inline int charge_node(void)
{
    if ((++g_ctx.nodes & 63u) == 0) check_time_slow();
    return g_ctx.stopped;
}

static inline uint32_t node_count(void) { return g_ctx.nodes; }
#endif

static inline void save_bound(const Board *b, HMove m, Score s, int depth, uint8_t flag, int ply)
{
#ifdef __m68k__
    extern void imprint(const Board *, HMove, Score, uint16_t, uint16_t);
    imprint(b, m, s, (uint16_t)((depth << 8) | flag), (uint16_t)ply);
#else
    tt_store(b->hash, b->hash_hi, m, s, depth, flag, ply);
#endif
}

/* History gravity update using 16-bit MULS.W on 68000 */
static inline void update_history(int16_t *h, int16_t bonus)
{
    int16_t hv = *h;
    int16_t abs_b = (bonus < 0) ? (int16_t)(-bonus) : bonus;
    int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
    if (val > 8000) val = 8000;
    else if (val < -8000) val = -8000;
    *h = (int16_t)val;
}


static inline int16_t reply_value(const ReplyRow *row, uint8_t prior, uint8_t pc, HMove m)
{
    int t = MV_TO64(m);
    return row->tag[t] == (prior | pc) ? row->value[t] : 0;
}

/* Host observer. A single fork per process, so no restore of the log. */
typedef struct {
    char *text;
    unsigned n, cap, ages;
} Word;
static Word words[64][64];
static unsigned active, queries, blank;

static void append(Word *w, int ch)
{
    if (w->n+2>w->cap) {
        w->cap=w->cap ? 2*w->cap : 32;
        w->text=realloc(w->text,w->cap);
        assert(w->text);
    }
    w->text[w->n++]=(char)ch;
    w->text[w->n]=0;
}

static void write_word(ReplyRow *row,int t,uint8_t tag,int bonus)
{
    Word *w=&words[row-g_ctx.reply][t];
    if (row->tag[t]!=tag) w->n=0;
    w->ages=0;
    int b=abs(bonus),d=1;
    while (d<=9 && HIST_BONUS[d]!=b) d++;
    assert(d<=9);
    append(w,(bonus>0 ? 'a' : 'A')+d-1);
}

static void age_word(int f,int t)
{
    Word *w=&words[f][t];
    if (!w->n) return;
    if (++w->ages==7) {
        assert(!g_ctx.reply[f].value[t]);
        w->n=0;
    } else append(w,'.');
}

static void see(ReplyRow *row,uint8_t prior,uint8_t pc,HMove m,int h,int r,int max)
{
    int t=MV_TO64(m);
    Word *w=&words[row-g_ctx.reply][t];
    int c=reply_value(row,prior,pc,m);
    queries++;
    if (row->tag[t]!=(prior|pc) || !w->n) {
        assert(!c);
        blank++;
    } else {
        printf("%s %d %d %d %d\n",w->text,h,r,max,c);
    }
}

static inline void learn_reply(ReplyRow *row, uint8_t prior, const Board *b, HMove m, int16_t bonus)
{
    int t = MV_TO64(m);
    uint8_t tag = prior | b->sq[MV_FROM88(m)];
    if (active!=2) write_word(row,t,tag,bonus);
    if (row->tag[t] != tag) {
        row->tag[t] = tag;
        row->value[t] = 0;
    }
    update_history(&row->value[t], bonus);
}

static int is_insufficient_material(const Board *b)
{
    if (b->pwcount[WHITE] || b->pwcount[BLACK]) return 0;
    {
        int total = (int)b->npcount[WHITE] + (int)b->npcount[BLACK];
        if (total == 2) return 1;
        if (total == 3) {
            int c = (b->npcount[WHITE] == 2) ? WHITE : BLACK;
            uint8_t pt = PC_TYPE(b->sq[b->nplist[c][1]]);
            if (pt == PT_KNIGHT || pt == PT_BISHOP) return 1;
        }
    }
    return 0;
}

static inline int16_t score_tactical(const Board *b, HMove m)
{
    int16_t sc = 0;
    if (MV_IS_CAP(m)) {
        uint8_t att_pc = b->sq[MV_FROM88(m)];
        uint8_t att_pt = PC_TYPE(att_pc);
        uint8_t to88   = MV_TO88(m);
        uint8_t vic_pt = (MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[to88]);
        sc = (int16_t)(((int16_t)vic_pt << 8) - ((int16_t)att_pt << 3));
        sc = (int16_t)(sc + (g_ctx.cap_hist[att_pc][SQ64_TBL[to88]][vic_pt] >> 5));
    }
    if (MV_IS_PROMO(m)) {
        sc = (int16_t)(sc + (int16_t)((int16_t)MV_PROMO_PT(m) << 8));
    }
    return sc;
}

#ifdef __m68k__
extern HMove    pick_best_move_m68k(HMove *moves, int16_t *scores, int n, int start);
extern uint32_t score_quiets_part_m68k(HMove *moves, int16_t *scores, int cnt, const int16_t *hist_us);
#define pick_best_move pick_best_move_m68k
#define score_quiets_part score_quiets_part_m68k
#else
static inline HMove pick_best_move(HMove *moves, int16_t *scores, int n, int start)
{
    int best_i = start;
    int16_t best_s = scores[start];
    int i;
    HMove tmp_m;
    int16_t tmp_s;

    for (i = start + 1; i < n; i++) {
        if (scores[i] > best_s) {
            best_s = scores[i];
            best_i = i;
        }
    }
    if (best_i != start) {
        tmp_m = moves[start]; moves[start] = moves[best_i]; moves[best_i] = tmp_m;
        tmp_s = scores[start]; scores[start] = scores[best_i]; scores[best_i] = tmp_s;
    }
    return moves[start];
}

static uint32_t score_quiets_part(HMove *moves, int16_t *scores, int cnt, const int16_t *hist_us)
{
    int pos_end = 0;
    int neg_start = cnt;
    int i = 0;
    while (i < neg_start) {
        HMove qm = moves[i];
        int16_t sc = hist_us[(MV_FROM64(qm) << 6) | MV_TO64(qm)];
        if (sc > 0) {
            if (i != pos_end) {
                moves[i] = moves[pos_end];
                moves[pos_end] = qm;
            }
            scores[pos_end++] = sc;
            i++;
        } else if (sc < 0) {
            neg_start--;
            moves[i] = moves[neg_start];
            moves[neg_start] = qm;
            scores[neg_start] = sc;
        } else {
            i++;
        }
    }
    return ((uint32_t)neg_start << 16) | (uint32_t)pos_end;
}
#endif

/* Both entry points share the first four arguments. On the 68000 the
 * two following words alias Q's mode. Only unchecked depth zero (never
 * a root) can skip the large alpha-beta frame. Checked nodes may extend. */
S_NOINLINE Score ab_entry(Board *, Score, Score, int, int16_t, int16_t, int);
S_NOINLINE Score q_entry(Board *, Score, Score, int, int);
#ifdef __m68k__
extern Score via_gate(Board *, Score, Score, int, int16_t, int16_t, int);
#else
static inline Score via_gate(Board *b, Score a, Score z, int ply, int16_t d, int16_t check, int allow)
{
    if (!d && !check) return q_entry(b, a, z, ply, 0);
    return ab_entry(b, a, z, ply, d, check, allow);
}
#endif

/* Host-only R17. Save touched buckets before their FIRST write during
 * a trial. Don't undo a reduced search before its own full-depth retry. */
enum { BUCKETS=BYTES/sizeof(TTBucket) };
static struct {
    unsigned nt, ne;
    unsigned t[BUCKETS], e[EVAL_TT_SIZE];
    unsigned char tt_seen[BUCKETS], eval_seen[EVAL_TT_SIZE];
    TTBucket tt[BUCKETS], all_tt[BUCKETS];
    EvalEntry eval[EVAL_TT_SIZE], all_eval[EVAL_TT_SIZE];
    SearchCtx ctx;
    Board board;
    NnueAcc acc[MAX_PLY+4];
    uint8_t age;
    int full;
} undo_log;

static void log_tt(void *addr)
{
    unsigned i=(TTBucket *)addr-g_tt;
    assert(i<BUCKETS);
    if (!undo_log.tt_seen[i]) {
        undo_log.tt_seen[i]=1;
        undo_log.t[undo_log.nt++]=i;
        undo_log.tt[i]=g_tt[i];
    }
}

static void log_eval(void *addr)
{
    unsigned i=(EvalEntry *)addr-g_eval_tt;
    assert(i<EVAL_TT_SIZE);
    if (!undo_log.eval_seen[i]) {
        undo_log.eval_seen[i]=1;
        undo_log.e[undo_log.ne++]=i;
        undo_log.eval[i]=g_eval_tt[i];
    }
}

static void enter(Board *b,int full)
{
    assert(!probing && !undo_log.ne && !undo_log.nt && active && !g_ctx.stopped);
    assert(sizeof *g_tt==16 && g_mask+1==BUCKETS);
    undo_log.ctx=g_ctx;
    undo_log.board=*b;
    undo_log.age=g_age;
    memcpy(undo_log.acc,g_nnue_acc,sizeof g_nnue_acc);
    undo_log.full=full;
    if (full) {
        memcpy(undo_log.all_tt,g_tt,BYTES);
        memcpy(undo_log.all_eval,g_eval_tt,sizeof g_eval_tt);
    }
    probing=1;
}

static void reset_branch(Board *b)
{
    while (undo_log.nt) {
        unsigned i=undo_log.t[--undo_log.nt];
        g_tt[i]=undo_log.tt[i];
        undo_log.tt_seen[i]=0;
    }
    while (undo_log.ne) {
        unsigned i=undo_log.e[--undo_log.ne];
        g_eval_tt[i]=undo_log.eval[i];
        undo_log.eval_seen[i]=0;
    }
    assert(g_age==undo_log.age && b->hash==undo_log.board.hash &&
           b->hash_hi==undo_log.board.hash_hi && b->ply==undo_log.board.ply);
    *b=undo_log.board;
    g_ctx=undo_log.ctx;
    memcpy(g_nnue_acc,undo_log.acc,sizeof g_nnue_acc);
    if (undo_log.full) {
        assert(!memcmp(undo_log.all_tt,g_tt,BYTES));
        assert(!memcmp(undo_log.all_eval,g_eval_tt,sizeof g_eval_tt));
    }
}

static unsigned permute(unsigned x)
{
    x^=x>>16; x*=0x7feb352dU; x^=x>>15; x*=0x846ca68bU;
    return x^(x>>16);
}

/* R20. Locate on pass 1. On pass 2 fork BEFORE entering the caller,
 * then let ab_entry itself run the prefix, retry, siblings and updates.
 * A recursive probe cannot request a second fork. */
enum { LIMIT=98304 };
typedef struct {
    int first, final, child, best, score, suffix, later;
} Result;
typedef struct {
    unsigned at, hash;
    int high, ply, move, beta, legal, cap, h, r, action;
    int n;
    char seen[MV_STRIDE+1];
    Result original;
} Caller;
static Caller callers[LIMIT];
static unsigned salt, trial_key, selected, visited;
static int trial_action, entered;
static Result trial;

static unsigned rank_at(unsigned start)
{
    return permute(salt^start^0xc01dcafeU);
}

static Result *observe(Board *b, unsigned start, ReplyRow *row, uint8_t prior,
                       uint8_t pc, HMove m, int h, int r, int cap, int ply,
                       int legal, Score alpha, Score beta)
{
    assert(beta==alpha+1 && cap>=1 && cap<=4 && start<node_count());
    if (probing) {
        if (trial_key!=start || node_count()!=callers[start].at) return NULL;
        Caller *x=callers+start;
        assert(!entered && x->hash==b->hash && x->high==b->hash_hi && x->ply==ply);
        assert(x->legal==legal && x->move==m && x->beta==beta && x->cap==cap);
        assert(x->h==h && x->r==r);
        entered=1;
        return &trial;
    }
    assert(active==1 && start<LIMIT);
    Caller *x=callers+start;
    unsigned z=blank, rank=rank_at(start), slot=1+(rank&63);
    if (slot==64) slot+=rank>>24;
    see(row,prior,pc,m,h,r,cap);
    assert(x->n<MV_STRIDE);
    x->seen[x->n++]=z==blank ? '1' : '0';
    if ((unsigned)x->n!=slot) return NULL;
    assert(!x->at);
    selected++;
    x->at=node_count(); x->hash=b->hash; x->high=b->hash_hi; x->ply=ply;
    x->legal=legal; x->move=m; x->beta=beta; x->cap=cap; x->h=h; x->r=r;
    printf("@ %u %u %u %u %d %d %d %u %u %d %d %d %d %d",start,slot,queries,
           z==blank ? queries-blank : 0,h,r,cap,x->at,x->hash,x->high,ply,m,beta,legal);
    if (!(rank&4032))
        for (int k=0;k<=ply;k++) printf(" %u",g_ctx.move_stack[k]);
    putchar('\n');
    return &x->original;
}

static void sweep(Board *b, Score alpha, Score beta, int ply, int depth, int check, int allow)
{
    unsigned start=node_count();
    Caller *x=callers+start;
    assert(x->at && !check && ply==x->ply && beta==x->beta && alpha+1==beta);
    Result *o=&x->original;
    int child=0, parent=0;
    printf("! %u %d %d",start,depth,o->suffix ? 2 : o->child ? 1 : 0);
    enter(b,!(rank_at(start)&4032));
    trial_key=start;
    for (int a=0;a<=x->cap+2;a++) {
        int extra=a>x->cap ? a-x->cap : 0;
        if (extra && child!=3) break;
        trial_action=extra ? -extra : a;
        trial=(Result){0};
        entered=0;
        g_ctx.lim.max_nodes=0;
        int sc=ab_entry(b,alpha,beta,ply,depth,check,allow);
        assert(entered && !g_ctx.stopped && trial.child>0 && sc==trial.score);
        assert(trial.suffix>=trial.child && node_count()==x->at+trial.suffix);
        if (extra) {
            assert(trial.first==trial.final);
            printf(" %d %d",trial.final,trial.child);
        } else {
            child|=1<<(trial.final>=beta);
            parent|=1<<(sc>=beta);
            printf(" %d %d %d %d %d %d %d",trial.first,trial.final,trial.child,
                   trial.best,trial.score,trial.suffix,trial.later);
            if (a==x->action) {
                assert((x->at+trial.child<LIMIT)==!!o->child);
                assert((x->at+trial.suffix<LIMIT)==!!o->suffix);
                if (o->child) {
                    assert(trial.first==o->first && trial.final==o->final && trial.child==o->child);
                }
                if (o->suffix) {
                    assert(sc==o->score && trial.best==o->best && trial.later==o->later);
                    assert(trial.suffix==o->suffix);
                }
            }
        }
        reset_branch(b);
    }
    trial_key=~0u;
    if (parent==3) {
        for (int extra=1;extra<=2;extra++) {
            g_ctx.lim.max_nodes=0;
            int score=ab_entry(b,alpha,beta,ply,depth+extra,check,allow);
            assert(!g_ctx.stopped && node_count()>start);
            printf(" %d %u",score,node_count()-start);
            reset_branch(b);
        }
    }
    probing=0;
    visited++;
    putchar('\n');
}


/* Modes 1 and 2 are make_move_search's legal / gives-check results. */
Score q_entry(Board *b, Score alpha, Score beta, int ply, int mode)
{
    int q_in_chk = mode == 2;
    Score stand_pat = -SCORE_INF, best = -SCORE_INF, sc;
    Score orig_alpha = alpha;
    TTEntry *tte;
    HMove tt_move = MV_NONE;
    HMove best_move = MV_NONE;
    HMove *moves;
    int16_t *scores;
    int n, i, legal = 0;
    Undo u;

    if (!mode) {
        /* Preserve AB's first poll, early returns and mate clamp. The Q
         * window starts AFTER the clamp, and Q still has its own poll. */
        if (charge_node()) return 0;
        if (is_repetition_or_fifty(b) || is_insufficient_material(b)) return 0;
        Score mate_lo = (Score)(-SCORE_MATE + ply);
        Score mate_hi = (Score)(SCORE_MATE - ply - 1);
        if (alpha < mate_lo) alpha = mate_lo;
        if (beta > mate_hi) beta = mate_hi;
        if (alpha >= beta) return alpha;
        if (ply >= MAX_PLY - 1) return eval_position(b);
        orig_alpha = alpha;
    }
    if (charge_node()) return 0;

    if (ply >= MAX_PLY - 1) return eval_position(b);

    tte = tt_probe(b->hash, b->hash_hi);
    if (tte) {
        Score ts = tt_score_to_search(tte->score, ply);
        uint8_t fl = TT_FLAG(tte);
        tt_move = tte->move;
        if (fl == TT_EXACT) return ts;
        if (fl == TT_LOWER && ts >= beta) return ts;
        if (fl == TT_UPPER && ts <= alpha) return ts;
    }

    moves  = g_ctx.mv_buf[ply];
    scores = g_ctx.sc_buf[ply];

    if (q_in_chk) {
        if (is_repetition_or_fifty(b)) return 0;
        n = movegen_all(b, moves);
        if (n == 0) return (Score)(-SCORE_MATE + ply);
        if (n > 1) {
            uint8_t us = b->side;
            for (i = 0; i < n; i++) {
                HMove m = moves[i];
                if (m == tt_move) scores[i] = 30000;
                else if (MV_IS_TACTICAL(m)) scores[i] = (int16_t)(16000 + score_tactical(b, m));
                else scores[i] = g_ctx.history[us][MV_FROM64(m)][MV_TO64(m)];
            }
        }
    } else {
        stand_pat = eval_position_lazy(b, alpha, beta);
        if (stand_pat >= beta) return stand_pat;
        if (stand_pat > alpha) alpha = stand_pat;
        best = stand_pat;

        /* Fast path: try tactical TT move BEFORE generating all captures! */
        if (tt_move != MV_NONE && MV_IS_TACTICAL(tt_move) && is_pseudo_legal(b, tt_move)) {
            int ok_tt = 1;
            if (!MV_IS_PROMO(tt_move)) {
                uint8_t vic_pt = (MV_FLAGS(tt_move) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(tt_move)]);
                if (stand_pat + PIECE_VAL_MG[vic_pt] + 180 < alpha) {
                    ok_tt = 0;
                } else {
                    uint8_t att_pt = PC_TYPE(b->sq[MV_FROM88(tt_move)]);
                    if (vic_pt < att_pt && !see_ge(b, tt_move, 0)) ok_tt = 0;
                }
            }
            if (ok_tt) {
                int mk = make_move_search(b, tt_move, &u, 0);
                if (mk) {
                    sc = (Score)(-q_entry(b, (Score)(-beta), (Score)(-alpha), ply + 1, mk));
                    unmake_move(b, &u);
                    if (g_ctx.stopped) return 0;
                    if (sc > best) {
                        best = sc;
                        best_move = tt_move;
                        if (sc > alpha) {
                            alpha = sc;
                            if (alpha >= beta) {
                                save_bound(b, best_move, best, 0, TT_LOWER, ply);
                                return best;
                            }
                        }
                    }
                }
            }
        }

        {
            /* Determine minimum victim piece type that could possibly beat alpha (delta filter!) */
            int16_t need = (int16_t)(alpha - stand_pat - 180);
            int min_vic = PT_PAWN;
            if (need > PIECE_VAL_MG[PT_QUEEN])      min_vic = PT_KING;  /* promos only! */
            else if (need > PIECE_VAL_MG[PT_ROOK])  min_vic = PT_QUEEN;
            else if (need > PIECE_VAL_MG[PT_BISHOP]) min_vic = PT_ROOK;
            else if (need > PIECE_VAL_MG[PT_PAWN])  min_vic = PT_KNIGHT;

            n = movegen_tactical_q(b, moves, min_vic);
        }
        if (n == 0) return best;

        if (n > 1) {
            for (i = 0; i < n; i++) {
                scores[i] = (moves[i] == tt_move) ? -30000 : score_tactical(b, moves[i]);
            }
        }
    }

    for (i = 0; i < n; i++) {
        HMove m = (n > 1) ? pick_best_move(moves, scores, n, i) : moves[0];
        if (!q_in_chk && m == tt_move) continue;

        if (!q_in_chk && !MV_IS_PROMO(m)) {
            uint8_t vic_pt = (MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)]);
            if (stand_pat + PIECE_VAL_MG[vic_pt] + 180 < alpha) continue;
            {
                uint8_t att_pt = PC_TYPE(b->sq[MV_FROM88(m)]);
                if (vic_pt < att_pt && !see_ge(b, m, 0)) continue;
            }
        }

        {
            int mk = make_move_search(b, m, &u, q_in_chk);
            if (!mk) continue;
            legal++;
            sc = (Score)(-q_entry(b, (Score)(-beta), (Score)(-alpha), ply + 1, mk));
        }
        unmake_move(b, &u);

        if (g_ctx.stopped) return 0;
        if (sc > best) {
            best = sc;
            best_move = m;
            if (sc > alpha) {
                alpha = sc;
                if (alpha >= beta) {
                    save_bound(b, best_move, best, 0, TT_LOWER, ply);
                    return best;
                }
            }
        }
    }

    if (q_in_chk && legal == 0) {
        return (Score)(-SCORE_MATE + ply);
    }

    if (best > orig_alpha) {
        save_bound(b, best_move, best, 0, TT_EXACT, ply);
    }
    return best;
}

/* Staged MovePicker helper for alphabeta */
enum {
    STG_TT = 0,
    STG_GEN_TACT,
    STG_GOOD_TACT,
    STG_KILLER0,
    STG_KILLER1,
    STG_COUNTERMOVE,
    STG_GEN_QUIET,
    STG_QUIET,
    STG_BAD_TACT,
    STG_DONE
};

Score ab_entry(Board *b, Score alpha, Score beta, int ply, int16_t depth, int16_t in_chk, int allow_null)
{
    unsigned start=node_count();
    Result *observed=NULL;
    if (active==2 && !probing) {
        assert(start<LIMIT);
        if (callers[start].at) sweep(b,alpha,beta,ply,depth,in_chk,allow_null);
    }
    int pv_node = (beta - alpha > 1);
    int improving, mate_threat = 0;
    Score orig_alpha = alpha;
    Score static_eval, eval;
    TTEntry *tte;
    HMove tt_move = MV_NONE;
    HMove best_move = MV_NONE;
    HMove k0 = MV_NONE, k1 = MV_NONE, cm = MV_NONE;
    Score best_score = -SCORE_INF;
    HMove *moves = g_ctx.mv_buf[ply];
    int16_t *scores = g_ctx.sc_buf[ply];
    HMove bad_caps[32];
    int n_bad = 0, bad_i = 0;
    HMove quiets_tried[64];
    int n_quiets = 0;
    HMove tacts_tried[32];
    uint8_t tacts_att[32];
    uint8_t tacts_vic[32];
    int n_tacts = 0;
    ReplyRow *row = NULL;
    uint8_t prior = 0;
    int eligible;
    int stage = STG_TT;
    int idx = 0, cnt = 0;
    int q_pos_end = 0, q_neg_start = 0, q_spec_end = 0;
    int legal = 0;
    int skip_quiets = 0;
    uint8_t threat_sq = SQ_NONE;
    Undo u;

    if (charge_node()) return 0;

    if (ply > 0) {
        if (is_repetition_or_fifty(b) || is_insufficient_material(b)) return 0;
        {
            Score mate_lo = (Score)(-SCORE_MATE + ply);
            Score mate_hi = (Score)(SCORE_MATE - ply - 1);
            if (alpha < mate_lo) alpha = mate_lo;
            if (beta > mate_hi) beta = mate_hi;
            if (alpha >= beta) return alpha;
        }
    }

    if (ply >= MAX_PLY - 1) return eval_position(b);

    if (in_chk && ply < g_ctx.root_depth * 2) depth++;

    if (depth <= 0) {
        return q_entry(b, alpha, beta, ply, in_chk + 1);
    }

    if (ply + 1 < MAX_PLY) {
        g_ctx.killers[ply + 1][0] = MV_NONE;
        g_ctx.killers[ply + 1][1] = MV_NONE;
    }

    tte = tt_probe(b->hash, b->hash_hi);
    if (tte) {
        tt_move = tte->move;
        if (ply > 0 && !pv_node && tte->depth >= depth) {
            Score ts = tt_score_to_search(tte->score, ply);
            uint8_t fl = TT_FLAG(tte);
            if (fl == TT_EXACT) return ts;
            if (fl == TT_LOWER && ts >= beta) return ts;
            if (fl == TT_UPPER && ts <= alpha) return ts;
        }
    }

    if (in_chk) {
        static_eval = SCORE_NONE;
        eval = SCORE_NONE;
        g_ctx.eval_stack[ply] = SCORE_NONE;
        improving = 0;
    } else {
        int was_lazy = 0;
        if (!pv_node && depth <= 4 && b->phase > 4) {
            int16_t mat_stm = (b->side == WHITE) ? b->mat : (int16_t)(-b->mat);
            int16_t pad = LAZY_PAD[depth];
            if (mat_stm >= beta + pad || mat_stm <= alpha - pad) {
                static_eval = (Score)mat_stm;
                was_lazy = 1;
            }
        }
        if (!was_lazy) {
            static_eval = eval_position(b);
            g_ctx.eval_stack[ply] = static_eval;
            improving = (ply >= 2 && g_ctx.eval_stack[ply - 2] != SCORE_NONE &&
                         static_eval > g_ctx.eval_stack[ply - 2]);
        } else {
            g_ctx.eval_stack[ply] = SCORE_NONE;
            improving = 0;
        }
        eval = static_eval;
        if (tte) {
            Score ts = tt_score_to_search(tte->score, ply);
            uint8_t fl = TT_FLAG(tte);
            if (fl == TT_EXACT || (fl == TT_LOWER && ts > eval) || (fl == TT_UPPER && ts < eval)) {
                eval = ts;
            }
        }
    }

    /* Whole-node pruning (ZERO MULS on 68000!) */
    if (!pv_node && !in_chk) {
        if (depth <= 6 && beta < SCORE_MATE_IN_MAX && beta > -SCORE_MATE_IN_MAX) {
            int16_t rfp_margin = (int16_t)(RFP_MARGIN[depth] - (improving ? 20 : 0));
            if (eval - rfp_margin >= beta) {
                return eval;
            }
        }

        if (depth <= 2 && alpha > -SCORE_MATE_IN_MAX && eval + RAZOR_MARGIN[depth] <= alpha) {
            Score qsc = q_entry(b, alpha, beta, ply, 1);
            if (g_ctx.stopped) return 0;
            if (qsc <= alpha) return qsc;
        }

        if (allow_null && depth >= 3 && eval >= beta && has_non_pawn_material(b, b->side)) {
            int extra = (eval - beta) >> 8;
            int R;
            int nd;
            Score nsc;
            if (extra > 3) extra = 3;
            R = (int)NMP_BASE_R[depth < 32 ? depth : 31] + extra;
            nd = depth - 1 - R;
            if (nd < 0) nd = 0;

            g_ctx.move_stack[ply] = MV_NONE;
            g_ctx.child_best[ply + 1] = MV_NONE;
            make_null_move(b, &u);
            nsc = (Score)(-via_gate(b, (Score)(-beta), (Score)(-beta + 1), ply + 1, nd, 0, 0));
            unmake_null_move(b, &u);

            if (g_ctx.stopped) return 0;
            if (nsc >= beta) {
                if (nsc >= SCORE_MATE_IN_MAX) nsc = beta;
                return nsc;
            }
            if (g_ctx.child_best[ply + 1] != MV_NONE) {
                threat_sq = MV_TO88(g_ctx.child_best[ply + 1]);
            }
            if (nsc <= -SCORE_MATE_IN_MAX) {
                mate_threat = 1;
            }
        }
    }

    /* IIR */
    if (depth >= 4 && tt_move == MV_NONE) {
        depth--;
    }

    k0 = g_ctx.killers[ply][0];
    k1 = g_ctx.killers[ply][1];
    if (ply > 0 && g_ctx.move_stack[ply - 1] != MV_NONE) {
        HMove pm = g_ctx.move_stack[ply - 1];
        cm = g_ctx.countermove[b->side ^ 1u][MV_FROM64(pm)][MV_TO64(pm)];
        row = &g_ctx.reply[MV_TO64(pm)];
        prior = (uint8_t)(b->sq[MV_TO88(pm)] << 4);
    }
    eligible = row && !pv_node && !in_chk && depth <= 6 &&
                 beta < SCORE_MATE_IN_MAX && beta > -SCORE_MATE_IN_MAX;

    /* Staged move loop */
    for (;;) {
        HMove m = MV_NONE;
        int is_bad_cap = 0;
        int16_t m_hist = 0;
        int have_hist = 0;

        /* Pick next move from current stage */
        while (m == MV_NONE) {
            if (stage == STG_TT) {
                stage = STG_GEN_TACT;
                if (tt_move != MV_NONE && is_pseudo_legal(b, tt_move)) {
                    m = tt_move;
                }
            } else if (stage == STG_GEN_TACT) {
                int j;
                cnt = movegen_tactical(b, moves);
                for (j = 0; j < cnt; j++) {
                    scores[j] = score_tactical(b, moves[j]);
                }
                idx = 0;
                stage = STG_GOOD_TACT;
            } else if (stage == STG_GOOD_TACT) {
                if (idx >= cnt) {
                    stage = STG_KILLER0;
                } else {
                    HMove cand = pick_best_move(moves, scores, cnt, idx++);
                    if (cand == tt_move) continue;
                    /* Lazy SEE: only check when victim < attacker and not promotion */
                    if (!MV_IS_PROMO(cand)) {
                        uint8_t att_pt = PC_TYPE(b->sq[MV_FROM88(cand)]);
                        uint8_t vic_pt = (MV_FLAGS(cand) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(cand)]);
                        if (vic_pt < att_pt && !see_ge(b, cand, 0)) {
                            if (n_bad < 32) bad_caps[n_bad++] = cand;
                            continue;
                        }
                    }
                    m = cand;
                }
            } else if (stage == STG_KILLER0) {
                stage = STG_KILLER1;
                if (!skip_quiets && k0 != MV_NONE && k0 != tt_move &&
                    !MV_IS_TACTICAL(k0) && is_pseudo_legal(b, k0)) {
                    m = k0;
                }
            } else if (stage == STG_KILLER1) {
                stage = STG_COUNTERMOVE;
                if (!skip_quiets && k1 != MV_NONE && k1 != tt_move && k1 != k0 &&
                    !MV_IS_TACTICAL(k1) && is_pseudo_legal(b, k1)) {
                    m = k1;
                }
            } else if (stage == STG_COUNTERMOVE) {
                stage = STG_GEN_QUIET;
                if (!skip_quiets && cm != MV_NONE && cm != tt_move && cm != k0 && cm != k1 &&
                    !MV_IS_TACTICAL(cm) && is_pseudo_legal(b, cm)) {
                    m = cm;
                }
            } else if (stage == STG_GEN_QUIET) {
                int prune_quiets = 0;
                if (!skip_quiets && !pv_node && !in_chk && !mate_threat && legal > 0 &&
                    depth <= 4 && best_score > -SCORE_MATE_IN_MAX) {
                    int lmp_lim = improving ? (int)LMP_IMP[depth] : (int)LMP_NOIMP[depth];
                    if (n_quiets >= lmp_lim || static_eval + FUT_MARGIN[depth] <= alpha) {
                        prune_quiets = 1;
                    }
                }
                if (skip_quiets) {
                    stage = STG_BAD_TACT;
                } else if (prune_quiets) {
                    /* Fast path: skip movegen_quiet unless a threat-escape or 7th-rank pawn push may exist */
                    uint8_t us_c = b->side;
                    uint8_t rank6 = (us_c == WHITE) ? 0x50u : 0x20u;
                    int pi, has_r6 = 0;
                    for (pi = 0; pi < (int)b->pwcount[us_c]; pi++) {
                        if ((b->pwlist[us_c][pi] & 0x70u) == rank6) { has_r6 = 1; break; }
                    }
                    if (threat_sq == SQ_NONE && !has_r6) {
                        skip_quiets = 1;
                        stage = STG_BAD_TACT;
                    } else {
                        int ti, n_sp = 0;
                        cnt = movegen_quiet(b, moves);
                        for (ti = 0; ti < cnt; ti++) {
                            HMove qm = moves[ti];
                            uint8_t f88 = MV_FROM88(qm);
                            uint8_t t88 = MV_TO88(qm);
                            if ((threat_sq != SQ_NONE && f88 == threat_sq) ||
                                (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
                                moves[n_sp] = qm;
                                scores[n_sp++] = 10000;
                            }
                        }
                        cnt = n_sp;
                        q_spec_end = n_sp;
                        q_pos_end = n_sp;
                        q_neg_start = n_sp;
                        idx = 0;
                        stage = (cnt > 0) ? STG_QUIET : STG_BAD_TACT;
                    }
                } else {
                    uint8_t us = b->side;
                    q_spec_end = 0;
                    cnt = movegen_quiet(b, moves);
                    if (cnt > 0) {
                        uint8_t rank6 = (us == WHITE) ? 0x50u : 0x20u;
                        int pi, has_r6 = 0;
                        for (pi = 0; pi < (int)b->pwcount[us]; pi++) {
                            if ((b->pwlist[us][pi] & 0x70u) == rank6) { has_r6 = 1; break; }
                        }
                        if (threat_sq != SQ_NONE || has_r6) {
                            /* Pull special quiets (threat-escape & 7th-rank pushes) to [0..q_spec_end-1] BEFORE DNF partition! */
                            int ti;
                            for (ti = 0; ti < cnt; ti++) {
                                HMove qm = moves[ti];
                                uint8_t f88 = MV_FROM88(qm);
                                uint8_t t88 = MV_TO88(qm);
                                if ((threat_sq != SQ_NONE && f88 == threat_sq) ||
                                    (has_r6 && PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u))) {
                                    moves[ti] = moves[q_spec_end];
                                    moves[q_spec_end] = qm;
                                    scores[q_spec_end++] = 10000;
                                }
                            }
                        }
                        if (cnt > q_spec_end) {
                            uint32_t part = score_quiets_part(moves + q_spec_end, scores + q_spec_end,
                                                              cnt - q_spec_end, &g_ctx.history[us][0][0]);
                            q_pos_end   = q_spec_end + (int)(part & 0xFFFFu);
                            q_neg_start = q_spec_end + (int)(part >> 16);
                        } else {
                            q_pos_end   = q_spec_end;
                            q_neg_start = q_spec_end;
                        }
                    } else {
                        q_pos_end = 0;
                        q_neg_start = 0;
                    }
                    idx = 0;
                    stage = STG_QUIET;
                }
            } else if (stage == STG_QUIET) {
                if (idx >= cnt || skip_quiets) {
                    stage = STG_BAD_TACT;
                } else {
                    HMove cand;
                    if (idx < q_pos_end) {
                        cand = pick_best_move(moves, scores, q_pos_end, idx);
                        m_hist = scores[idx++];
                    } else if (idx < q_neg_start) {
                        cand = moves[idx++];
                        m_hist = 0;
                    } else {
                        cand = pick_best_move(moves, scores, cnt, idx);
                        m_hist = scores[idx++];
                    }
                    have_hist = 1;
                    if (cand == tt_move || cand == k0 || cand == k1 || cand == cm) continue;
                    m = cand;
                }
            } else if (stage == STG_BAD_TACT) {
                if (bad_i >= n_bad) {
                    stage = STG_DONE;
                    break;
                }
                m = bad_caps[bad_i++];
                is_bad_cap = 1;
            } else {
                break;
            }
        }

        if (m == MV_NONE) break;

        {
            int is_tact = MV_IS_TACTICAL(m);
            uint8_t moved_pc = b->sq[MV_FROM88(m)];
            int is_special_quiet = (!is_tact) && (
                (threat_sq != SQ_NONE && MV_FROM88(m) == threat_sq) ||
                (PC_TYPE(moved_pc) == PT_PAWN && ((MV_TO88(m) & 0x70u) == 0x60u || (MV_TO88(m) & 0x70u) == 0x10u))
            );
            Score sc;

            /* Move-loop pruning (non-PV, not in check, no mate threat, after >= 1 legal move) */
            if (!pv_node && !in_chk && !mate_threat && legal > 0 && best_score > -SCORE_MATE_IN_MAX) {
                if (!is_tact) {
                    if (!is_special_quiet && depth <= 4) {
                        int lmp_lim = improving ? (int)LMP_IMP[depth] : (int)LMP_NOIMP[depth];
                        if (n_quiets >= lmp_lim) {
                            if (stage == STG_QUIET && idx > q_spec_end) skip_quiets = 1;
                            continue;
                        }
                        if (static_eval + FUT_MARGIN[depth] <= alpha) {
                            if (stage == STG_QUIET && idx > q_spec_end) skip_quiets = 1;
                            continue;
                        }
                        if (depth <= 3 && legal >= 4) {
                            int16_t hval = have_hist ? m_hist : g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)];
                            if (hval < HIST_PRUNE_LIM[depth]) continue;
                        }
                        if (!see_ge(b, m, SEE_Q_MARGIN[depth])) {
                            continue;
                        }
                    }
                } else if (is_bad_cap && depth <= 4) {
                    if (!see_ge(b, m, SEE_C_MARGIN[depth])) continue;
                }
            }

            {
                uint8_t cap_vic = MV_IS_CAP(m) ? ((MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)])) : 0;
                uint32_t nodes_before = (ply == 0) ? node_count() : 0u;
                int mk = make_move_search(b, m, &u, in_chk);
                if (!mk) continue;
                legal++;
                g_ctx.move_stack[ply] = m;
                {
                    int child_chk = mk - 1;
                    if (legal == 1) {
                        sc = (Score)(-via_gate(b, (Score)(-beta), (Score)(-alpha), ply + 1, depth - 1, child_chk, 1));
                    } else {
                        Result *here=NULL;
                        int R = 0;
                        if (depth >= 3 && legal >= 3 && !is_tact && !in_chk && !is_special_quiet) {
                            int d_idx = (depth < 64) ? depth : 63;
                            int m_idx = (legal < 64) ? legal : 63;
                            R = (int)LMR_TBL[d_idx][m_idx];
                            if (pv_node) R--;
                            if (!improving) R++;
                            if (mate_threat) R--;
                            if (m == k0 || m == k1 || m == cm) R--;
                            /* History-modulated LMR (shift by 11 = /2048, zero division!) */
                            {
                                int16_t hval = have_hist ? m_hist : g_ctx.history[b->side ^ 1u][MV_FROM64(m)][MV_TO64(m)];
                                if (eligible && (active==1 || probing)) {
                                    here=observe(b,start,row,prior,moved_pc,m,hval,R-child_chk,
                                                 depth-2,ply,legal,alpha,beta);
                                    if (here) observed=here;
                                }
                                R -= (int)(hval >> 11);
                            }
                            if (child_chk) R--;
                            if (R < 0) R = 0;
                            if (R > depth - 2) R = depth - 2;
                            if (here) {
                                if (probing) {
                                    assert(R==callers[start].action);
                                    R=trial_action;
                                } else callers[start].action=R;
                            }
                        }

                        sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1 - R, child_chk, 1));

                        if (here) here->first=sc;
                        if (R > 0 && sc > alpha && !g_ctx.stopped) {
                            sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1, child_chk, 1));
                        }
                        if (here && !g_ctx.stopped) {
                            here->final=sc;
                            here->child=node_count()-callers[start].at;
                        }
                        if (sc > alpha && sc < beta && !g_ctx.stopped) {
                            sc = (Score)(-via_gate(b, (Score)(-beta), (Score)(-alpha), ply + 1, depth - 1, child_chk, 1));
                        }
                    }
                }

                unmake_move(b, &u);
                if (g_ctx.stopped) return 0;

                if (sc > best_score) {
                    best_score = sc;
                    best_move = m;
                    if (ply == 0) {
                        g_ctx.root_best = m;
                        g_ctx.root_score = sc;
                        g_ctx.root_best_nodes = node_count() - nodes_before;
                        if (sc > alpha) {
                            g_ctx.root_best_ok = m;
                            g_ctx.root_score_ok = sc;
                        }
                    }
                    if (sc > alpha) {
                        alpha = sc;
                        if (alpha >= beta) {
                            int16_t bonus = HIST_BONUS[depth < 16 ? depth : 15];
                            int q;
                            if (!is_tact) {
                                if (m != g_ctx.killers[ply][0]) {
                                    g_ctx.killers[ply][1] = g_ctx.killers[ply][0];
                                    g_ctx.killers[ply][0] = m;
                                }
                                if (ply > 0 && g_ctx.move_stack[ply - 1] != MV_NONE) {
                                    HMove pm = g_ctx.move_stack[ply - 1];
                                    g_ctx.countermove[b->side ^ 1u][MV_FROM64(pm)][MV_TO64(pm)] = m;
                                }
                                update_history(&g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)], bonus);
                                if (row) learn_reply(row, prior, b, m, bonus);
                                for (q = 0; q < n_quiets; q++) {
                                    HMove qm = quiets_tried[q];
                                    update_history(&g_ctx.history[b->side][MV_FROM64(qm)][MV_TO64(qm)], (int16_t)(-bonus));
                                    if (row) learn_reply(row, prior, b, qm, (int16_t)(-bonus));
                                }
                            } else if (cap_vic >= PT_PAWN && cap_vic <= PT_KING) {
                                update_history(&g_ctx.cap_hist[moved_pc][MV_TO64(m)][cap_vic], bonus);
                            }
                            for (q = 0; q < n_tacts; q++) {
                                update_history(&g_ctx.cap_hist[tacts_att[q]][MV_TO64(tacts_tried[q])][tacts_vic[q]], (int16_t)(-bonus));
                            }
                            break;
                        }
                    }
                }

                if (!is_tact) {
                    if (n_quiets < 64) quiets_tried[n_quiets++] = m;
                } else if (cap_vic >= PT_PAWN && cap_vic <= PT_KING && n_tacts < 32) {
                    tacts_tried[n_tacts] = m;
                    tacts_att[n_tacts] = moved_pc;
                    tacts_vic[n_tacts] = cap_vic;
                    n_tacts++;
                }
            }
        }
    }

    if (legal == 0) {
        return in_chk ? (Score)(-SCORE_MATE + ply) : 0;
    }

    {
        uint8_t flag;
        if (best_score <= orig_alpha) flag = TT_UPPER;
        else if (best_score >= beta)  flag = TT_LOWER;
        else                          flag = TT_EXACT;
        save_bound(b, best_move, best_score, depth, flag, ply);
    }
    if (observed) {
        observed->best=best_move;
        observed->score=best_score;
        observed->suffix=node_count()-callers[start].at;
        observed->later=legal-callers[start].legal;
    }
    g_ctx.child_best[ply] = best_move;

    return best_score;
}

void search_go(Board *b, const SearchLimits *lim, SearchResult *res)
{
    int d, max_d;
    HMove legal_moves[MAX_MOVES];
    int n_legal;
    Score prev_score = 0;
    HMove prev_best = MV_NONE;
    int stable_iters = 0;

    init_lmr_table();
    memset(res, 0, sizeof(*res));

    /* Instant GM Opening Book probe when enabled */
    if (lim->use_book) {
        HMove bm = book_probe(b);
        if (bm != MV_NONE) {
            res->best_move = bm;
            res->score = 0;
            res->depth = 0;
            res->nodes = 0;
            res->from_book = 1;
            return;
        }
    }
    g_ctx.lim = *lim;
    g_ctx.nodes = 0;
#ifdef __m68k__
    pulse_phase = 64;
#endif
    g_ctx.stopped = 0;
    g_ctx.root_best = MV_NONE;
    g_ctx.root_score = 0;
    g_ctx.start_ticks = lim->ticks_fn ? lim->ticks_fn() : 0;

    tt_new_age();

    {
        int c, f, t;
        for (c = 0; c < 2; c++)
            for (f = 0; f < 64; f++)
                for (t = 0; t < 64; t++)
                    g_ctx.history[c][f][t] >>= 2;
        for (f = 0; f < 64; f++)
            for (t = 0; t < 64; t++)
                { g_ctx.reply[f].value[t] /= 4; if (active!=2) age_word(f,t); }
    }
    memset(g_ctx.killers, 0, sizeof(g_ctx.killers));

    n_legal = movegen_legal(b, legal_moves);
    if (n_legal == 0) {
        res->best_move = MV_NONE;
        res->score = in_check(b, b->side) ? (Score)(-SCORE_MATE) : 0;
        return;
    }
    res->best_move = legal_moves[0];
    if (n_legal == 1 && lim->max_depth == 0) {
        res->score = eval_position(b);
        res->depth = 1;
        res->nodes = 1;
        return;
    }

    max_d = (lim->max_depth > 0 && lim->max_depth < MAX_PLY) ? lim->max_depth : (MAX_PLY - 1);

    /* Activate lazy 68K-NNUE accumulator stack at root ply 0 */
    b->acc = &g_nnue_acc[0];
    nnue_refresh_slot(b, b->acc);

    for (d = 1; d <= max_d; d++) {
        Score alpha = -SCORE_INF;
        Score beta  =  SCORE_INF;
        Score delta = 25;
        Score sc;
        uint32_t elapsed;
        uint32_t soft_lim = lim->soft_ticks;
        int failed_low = 0;
        g_ctx.root_depth = d;
        g_ctx.root_best_ok = MV_NONE;
        g_ctx.root_score_ok = -SCORE_INF;
        g_ctx.root_best_nodes = 0;
        {
        uint32_t iter_nodes_start = node_count();

        if (d >= 4 && prev_score > -SCORE_MATE_IN_MAX && prev_score < SCORE_MATE_IN_MAX) {
            alpha = (Score)(prev_score - delta);
            beta  = (Score)(prev_score + delta);
        }

        {
            int root_chk = in_check(b, b->side);
            for (;;) {
                sc = via_gate(b, alpha, beta, 0, d, root_chk, 1);
                if (g_ctx.stopped) break;

                if (sc <= alpha) {
                    failed_low = 1;
                    alpha = (Score)(alpha - delta);
                    if (alpha < -SCORE_INF) alpha = -SCORE_INF;
                    delta = (Score)(delta * 2 + delta / 2);
                    if (delta > 1000) alpha = -SCORE_INF;
                } else if (sc >= beta) {
                    beta = (Score)(beta + delta);
                    if (beta > SCORE_INF) beta = SCORE_INF;
                    delta = (Score)(delta * 2 + delta / 2);
                    if (delta > 1000) beta = SCORE_INF;
                } else {
                    break;
                }
            }
        }

        elapsed = lim->ticks_fn ? (lim->ticks_fn() - g_ctx.start_ticks) : 0;

        if (g_ctx.stopped && d > 1) {
            /* Salvage partial iteration if a new root move completed and beat prev_score */
            if (g_ctx.root_best_ok != MV_NONE && g_ctx.root_best_ok != res->best_move &&
                g_ctx.root_score_ok >= prev_score) {
                res->best_move = g_ctx.root_best_ok;
                res->score = g_ctx.root_score_ok;
            }
            break;
        }

        if (g_ctx.root_best != MV_NONE) {
            Score tm_prev = prev_score;
            int score_drop = (d >= 3 && sc + 25 < prev_score);
            if (g_ctx.root_best == prev_best && !score_drop && !failed_low) {
                stable_iters++;
            } else {
                stable_iters = 0;
            }
            prev_best = g_ctx.root_best;
            res->best_move = g_ctx.root_best;
            res->score = sc;
            res->depth = d;
            prev_score = sc;

            /* Dynamic soft time limit: fail-low / stability / root best-move node dominance + score trend! */
            if (soft_lim > 0 && d >= 4) {
                uint32_t iter_nodes = node_count() - iter_nodes_start;
                if (failed_low || score_drop) {
                    soft_lim = (soft_lim * 173u) >> 7; /* +35% on fail-low / score drop */
                    if (lim->hard_ticks && soft_lim > lim->hard_ticks) soft_lim = lim->hard_ticks;
                } else if (d >= 5 && iter_nodes > 256u && g_ctx.root_best_nodes * 4u >= iter_nodes * 3u && stable_iters >= 2) {
                    soft_lim = (soft_lim * 82u) >> 7;  /* -36% easy/dominant bestmove */
                } else if (stable_iters >= 3) {
                    soft_lim = (soft_lim * 96u) >> 7;  /* -25% stable bestmove */
                } else if (d >= 5 && iter_nodes > 256u && g_ctx.root_best_nodes * 5u < iter_nodes * 2u) {
                    soft_lim = (soft_lim * 154u) >> 7; /* +20% contested root moves */
                    if (lim->hard_ticks && soft_lim > lim->hard_ticks) soft_lim = lim->hard_ticks;
                }
                /* Score-trend multiplier (Obsidian/Alexandria, 32-bit shift math, 0 extra search cycles) */
                if (sc < SCORE_MATE_IN_MAX && sc > -SCORE_MATE_IN_MAX) {
                    int32_t lastm = (g_ctx.last_move_score != SCORE_NONE) ? (int32_t)g_ctx.last_move_score : (int32_t)sc;
                    int32_t f = 110 + ((((int32_t)tm_prev - sc) * 41) >> 5) + (((lastm - sc) * 51) >> 4);
                    if (f < 104) f = 104;
                    else if (f > 192) f = 192;
                    soft_lim = (soft_lim * (uint32_t)f) >> 7;
                    if (lim->hard_ticks && soft_lim > lim->hard_ticks) soft_lim = lim->hard_ticks;
                }
            }
        }

        if (lim->info_fn) {
            lim->info_fn(d, res->score, node_count(), elapsed, res->best_move);
        }

        if (g_ctx.stopped) break;
        if (sc > SCORE_MATE_IN_MAX || sc < -SCORE_MATE_IN_MAX) break;
        /* Predictive stop: ~2.2x branching per ply -> stop past ~72% soft to avoid wasting hard limit */
        if (soft_lim) {
            uint32_t cutoff = (d >= 3 && !failed_low) ? ((soft_lim * 92u) >> 7) : soft_lim;
            if (elapsed >= cutoff) break;
        }
        }
    }

    b->acc = NULL;
    g_ctx.last_move_score = (res->score < SCORE_MATE_IN_MAX && res->score > -SCORE_MATE_IN_MAX) ? res->score : SCORE_NONE;

    res->nodes = node_count();
    res->elapsed_ticks = lim->ticks_fn ? (lim->ticks_fn() - g_ctx.start_ticks) : 0;
    res->stopped = g_ctx.stopped;

    if (res->best_move != MV_NONE) {
        Undo u;
        if (make_move(b, res->best_move, &u)) {
            TTEntry *tte = tt_probe(b->hash, b->hash_hi);
            if (tte && tte->move != MV_NONE) {
                res->ponder_move = tte->move;
            }
            unmake_move(b, &u);
        }
    }
}

/* This driver runs one leg per process. Restore the board (including
 * piece-list order), both caches, age, histories, stack and search context. */
static struct {
    Board b;
    SearchCtx ctx;
    TTBucket table[BYTES/16];
    EvalEntry eval[EVAL_TT_SIZE];
    NnueAcc acc[MAX_PLY+4];
    uint8_t age;
} warm;
static Board live;

static void snapshot(void)
{
    warm.b=live; warm.ctx=g_ctx; warm.age=g_age;
    memcpy(warm.table,g_tt,BYTES);
    memcpy(warm.eval,g_eval_tt,sizeof g_eval_tt);
    memcpy(warm.acc,g_nnue_acc,sizeof g_nnue_acc);
}

static void restore(void)
{
    live=warm.b; g_ctx=warm.ctx; g_age=warm.age;
    memcpy(g_tt,warm.table,BYTES);
    memcpy(g_eval_tt,warm.eval,sizeof g_eval_tt);
    memcpy(g_nnue_acc,warm.acc,sizeof g_nnue_acc);
}


static void probe(void)
{
    SearchLimits lim={.max_nodes=LIMIT};
    SearchResult r,t;
    static TTBucket end_tt[BUCKETS];
    static EvalEntry end_eval[EVAL_TT_SIZE];
    static SearchCtx end_ctx;
    snapshot();
    active=1;
    search_go(&live,&lim,&r);
    for (unsigned i=0;i<LIMIT;i++)
        if (callers[i].n) printf("^ %u %s\n",i,callers[i].seen);
    memcpy(end_tt,g_tt,BYTES);
    memcpy(end_eval,g_eval_tt,sizeof g_eval_tt);
    end_ctx=g_ctx;
    restore();
    active=2;
    search_go(&live,&lim,&t);
    assert(selected==visited && t.best_move==r.best_move && t.score==r.score);
    assert(t.nodes==r.nodes && t.depth==r.depth);
    assert(!memcmp(end_tt,g_tt,BYTES) && !memcmp(end_eval,g_eval_tt,sizeof g_eval_tt));
    assert(!memcmp(&end_ctx,&g_ctx,sizeof g_ctx));
    char u[8];
    move_to_str(r.best_move,u);
    printf("%s %d %d %u %u %u %u\n",u,r.score,r.depth,r.nodes,queries,blank,visited);
}


int main(int argc,char **argv)
{
    assert(argc==2);
    salt=strtoul(argv[1],0,10);
    char line[128];
    board_init_tables();
    assert(tt_init(BYTES));
    search_clear_state();
    while (fgets(line,sizeof line,stdin)) {
        if (line[0]=='!') board_set_startpos(&live);
        else if (line[0]=='+') {
            HMove m=move_from_str(&live,line+1);
            Undo u;
            assert(m && make_move(&live,m,&u));
        } else if (line[0]=='*') probe();
        else {
            SearchLimits lim={0};
            SearchResult r;
            int s,d;
            unsigned n;
            char want[8],got[8];
            assert(sscanf(line,"? %u%d%7s%d%d%u",&lim.max_nodes,&lim.max_depth,want,&s,&d,&n)==6);
            search_go(&live,&lim,&r);
            move_to_str(r.best_move,got);
            assert(!strcmp(want,got) && r.score==s && r.depth==d && r.nodes==n);
        }
    }
    tt_free();
    return ferror(stdout);
}
