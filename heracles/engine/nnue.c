#include "nnue.h"
#include "version.h"
#ifdef HERACLES_V33
#include "nnue_data_v33.h"   /* X01 net with the K90T8 readout head */
#else
#include "nnue_data.h"
#endif
#include <string.h>

/* Packed SWAR-32: lo in bits 0..15, hi in bits 16..31 (borrow-safe exact signed 16-bit pair) */
#define NNUE_PACK(lo, hi) \
    ((int32_t)(((uint32_t)(int32_t)(hi) << 16) + (uint32_t)(int32_t)(lo)))

#ifndef NNUE_BIPOLAR
#define NNUE_BIPOLAR 0
#endif
#ifndef NNUE_PASSERS
#define NNUE_PASSERS 0
#endif
#ifndef NNUE_QEXPERTS
#define NNUE_QEXPERTS 0
#endif
#ifndef NNUE_QA128
#define NNUE_QA128 0
#endif

#if NNUE_QA128
#define NNUE_LUT_STRIDE 128
#define NNUE_ACC_MAX    508
#define NNUE_DEC_W(hd)  NNUE_CODEBOOK[(uint8_t)nnue_huff_next(hd)]
#else
#define NNUE_LUT_STRIDE 64
#define NNUE_ACC_MAX    126
#define NNUE_DEC_W(hd)  ((int16_t)nnue_huff_next(hd))
#endif

#if NNUE_PASSERS || NNUE_QEXPERTS
#define NNUE_N_KB   (NNUE_QEXPERTS ? 2 : 1)
#define NNUE_N_ROWS (NNUE_PASSERS ? 14 : 12)
static int32_t  g_nnue_w0_ext[NNUE_N_KB][NNUE_N_ROWS][64][NNUE_H2];
#endif

/* Two signed lanes per long. The Mac loader uses scales 4 and 8, so
 * a lane needs at most one doubling to index an eight-byte LUT row. */
static int32_t  g_nnue_w0[12][64][NNUE_H2];
static int32_t  g_nnue_b0[NNUE_H2];
#ifndef __m68k__
/* The Mac indexes edge_direct with the piece and 0x88 square together. */
uint8_t        *g_nnue_wrow[16];
uint16_t        g_nnue_sqoff[128];
#define W0_PTR(pc, sq) ((const int32_t *)(g_nnue_wrow[(pc)] + g_nnue_sqoff[(sq)]))
#endif

/* Zero-multiply SCReLU output LUT in RAM:
 * Unipolar: [bucket][neuron 0..2H-1][64] (q = 0..63)
 * Bipolar:  [bucket][neuron 0..2H-1][128] (q = -64..+63 centered at index 64) */
#if NNUE_BIPOLAR
static int16_t        g_nnue_lut[NNUE_N_BUCKETS][2 * NNUE_H][128];
#elif NNUE_QA128
/* The Mac interleaves two packed pairs per tile. Dense tiles alternate
 * backward and forward around a shared pointer. The host uses one pair. */
#ifdef __m68k__
static int16_t g_nnue_lut[NNUE_N_BUCKETS][NNUE_H/2][128][4];
#else
static int16_t        g_nnue_lut[NNUE_N_BUCKETS][NNUE_H][128][2];
#endif
#else
static int16_t        g_nnue_lut[NNUE_N_BUCKETS][2 * NNUE_H][64];
#endif
const int16_t        *g_nnue_lut_bkt[NNUE_N_BUCKETS];
int16_t               g_nnue_b1[NNUE_N_BUCKETS];

/* Host evaluation reads the output bias from the RAM copy only in the
 * switchboard build, where nnue_set_head() can replace it. */
#ifdef HERACLES_SWITCHBOARD
#define NNUE_B1_RT(bkt) g_nnue_b1[bkt]
#else
#define NNUE_B1_RT(bkt) NNUE_B1[bkt]
#endif

/* Lazy accumulator stack pointed to directly by b->acc (ZERO MULU #144 indexing!) */
NnueAcc g_nnue_acc[MAX_PLY + 4];

/* Map game phase (0..24) to NNUE output bucket (0..7) — exact match to train_nnue.c! */
const uint8_t NNUE_PHASE_BKT[25] = {
    0, 1, 1, 1, 2, 2, 2, 3,
    3, 3, 4, 4, 4, 5, 5, 5,
    6, 6, 6, 6, 7, 7, 7, 7, 7
};

static int g_nnue_ready = 0;

#ifdef __m68k__
#include <stddef.h>
typedef char _chk_acc_sz[(sizeof(NnueAcc) == (NNUE_H * 4 + 16)) ? 1 : -1];
typedef char _chk_acc_b[(offsetof(NnueAcc, b) == (NNUE_H * 2)) ? 1 : -1];
typedef char _chk_acc_wx[(offsetof(NnueAcc, w_xor) == (NNUE_H * 4)) ? 1 : -1];
typedef char _chk_acc_dw[(offsetof(NnueAcc, dirty_w) == (NNUE_H * 4 + 2)) ? 1 : -1];
typedef char _chk_acc_pc[(offsetof(NnueAcc, mv_pc) == (NNUE_H * 4 + 4)) ? 1 : -1];
typedef char _chk_acc_cap[(offsetof(NnueAcc, cap_pc) == (NNUE_H * 4 + 8)) ? 1 : -1];
typedef char _chk_acc_rk[(offsetof(NnueAcc, rk_pc) == (NNUE_H * 4 + 10)) ? 1 : -1];
extern void nnue_apply_both_m68k(const NnueAcc *prev, NnueAcc *cur);
/* One exact board and hidden vector per perspective and king mirror.
 * The saved position need not be related to the current search path. */
typedef struct {
    uint8_t board[64];
    int32_t pairs[NNUE_H2];
} RefreshView;
_Static_assert(offsetof(RefreshView, pairs) == 64 && sizeof(RefreshView) == 288, "refresh layout");
RefreshView saved_view[2][2];
/* Bit 3 is clear in every valid square. Store the weights at pc:sq and
 * the edge row in its off-board twin, 32 bytes later. */
const void *edge_direct[4096];

/* Both views of (from + victim - to), in 64 sets of three entries.
 * Subtracting this row lets either sign of a preceding quiet move
 * share the existing two-row readouts.
 * A zero lifetime reserves the tag only; the second occurrence pays
 * for building the rows. A zero key cannot describe a capture. */
typedef struct {
    uint32_t key;
    uint16_t mirrors, lives;
    uint32_t *delta;
    int16_t lazy_at;             /* 256 + unsigned victim value */
    uint16_t pad;
} CaptureTag;
typedef uint32_t CaptureRow[2 * NNUE_H2];
typedef struct {
    CaptureTag tag[192];        /* one 1024-byte directory per way */
    CaptureRow delta[128];
    CaptureRow *third;
} CaptureBank;
_Static_assert(sizeof(CaptureTag) == 16 && offsetof(CaptureTag, mirrors) == 4 &&
               offsetof(CaptureTag, lives) == 6 && offsetof(CaptureTag, delta) == 8 &&
               offsetof(CaptureTag, lazy_at) == 12,
               "capture directory layout");
CaptureBank *capture_bank;

__attribute__((optimize("Os")))
static void reset_captures(void)
{
    if (!capture_bank) return;
    for (int i = 0; i < 192; ++i) {
        CaptureTag *p = &capture_bank->tag[i];
        if (i < 128) p->delta = capture_bank->delta[i];
        else p->delta = capture_bank->third ? capture_bank->third[i-128] : NULL;
        p->key = 0;
        /* A missing third way can neither match nor win the unsigned
         * minimum-life comparison. No test in the lookup is needed. */
        p->lives = p->delta ? 0 : UINT16_MAX;
    }
}

extern int32_t nnue_eval_m68k(const int32_t *acc_us, const int32_t *acc_th,
                              const int16_t *lut_bkt, int32_t bias);
#endif

#ifdef __m68k__
#pragma GCC push_options
#pragma GCC optimize ("Os")
_Static_assert(NNUE_H == 112 && NNUE_QA128 && !NNUE_BIPOLAR, "tile layout");
/* MOVEM loads D6/A0/A1/A3 in that order. White is evaluated first;
 * the side byte selects which half of the LUT it uses. */
struct NnueHead {
    int32_t limit;
    const int16_t *black, *white;
    int32_t bias;
};
_Static_assert(sizeof(struct NnueHead) == 16 && NNUE_N_BUCKETS == 8 &&
               WHITE == 0 && BLACK == 1, "side and phase heads");
struct NnueHead g_nnue_heads[2][256];
/* The low seven bits select the original neuron. Bit 7 marks a lane
 * whose bound requires a scale of four instead of eight. */
static const uint8_t nnue_src[] = {
#define HOT()
#define COLD(offset)
#define END_COLD()
#define L(r,lo,hi,dl,dh,sign) (lo) + 128*(dl), (hi) + 128*(dh),
#define W L
#define FOLD()
#include "nnue_lanes.h"
#undef FOLD
#undef W
#undef HOT
#undef COLD
#undef END_COLD
#undef L
};
_Static_assert(sizeof(nnue_src) == NNUE_H, "lane count");
#if defined(NNUE_CURVES) != defined(NNUE_LANE_CURVES)
#error "Regenerate nnue_lanes.h for this output head"
#endif
/* A1 points between two dense tiles. The first tile grows backwards:
 * encode -(q - first + 1) so that its first live index is negative
 * and the previous, inactive index is exactly zero. */
#define NNUE_BACK_PAIR(j) ((j) < 44 && !((j) & 2))
extern void rice_unpack_m68k(const uint8_t *stream, const int16_t *codebook,
                             int32_t weights[][64][NNUE_H2], const uint8_t *dst,
                             void *scratch);
extern void nnue_lut_m68k(int16_t lut[][NNUE_H2][128][4], const void *weights,
                          const uint8_t *src, const uint8_t *first);
#ifdef NNUE_CURVES
/* The first NNUE_H bytes give the first live row (capped at three)
 * across all 16 heads. The remaining bytes encode W1, U1 and H1. */
static const uint8_t curve_data[] = {
#define NNUE_CURVE_DATA
#include "nnue_lanes.h"
#undef NNUE_CURVE_DATA
};
#endif

static void rice_unpack(void)
{
    /* The stream is in training order. Invert the lane permutation,
     * preserving the scale bit, to scatter straight into the Mac table. */
    uint8_t dst[NNUE_H];
    for (int j = 0; j < NNUE_H; ++j)
        dst[nnue_src[j] & 127] = j | (nnue_src[j] & 128);
    /* The LUT is built afterwards and overwrites all eight codebooks. */
    rice_unpack_m68k(NNUE_L0_COMP, NNUE_CODEBOOK, g_nnue_w0, dst, g_nnue_lut);
}
#else
#include "rice.h"
#ifdef NNUE_CURVES
static int32_t curve_num(int i, int q)
{
    int x = q > 64 ? q - 64 : 0;
    return (int32_t)NNUE_W1[i] * (q * q) + (int32_t)NNUE_U1[i] * (q << 7)
         + (int32_t)NNUE_H1[i] * (x * x);
}
#endif
#endif

void nnue_init(void)
{
    int j, b;
#ifdef __m68k__
#ifdef NNUE_CURVES
    const uint8_t *first = curve_data;
#else
    uint8_t first[NNUE_H];
#endif
#else
    int n, q;
#endif

    if (g_nnue_ready) return;
    g_nnue_ready = 1;

#ifndef __m68k__
    memset(g_nnue_w0, 0, sizeof(g_nnue_w0));
    for (j = 0; j < 16; j++) g_nnue_wrow[j] = (uint8_t *)g_nnue_w0[0];
    for (j = 0; j < 128; j++) {
        uint8_t sq64 = (j & 0x88) ? 0u : SQ64_TBL[j];
        g_nnue_sqoff[j] = (uint16_t)((uint32_t)sq64 * (uint32_t)(NNUE_H2 * 4));
    }
#endif
    rice_unpack();
#ifdef __m68k__
    reset_captures();
    for (int i=0; i<12; ++i) {
        int pc = i < 6 ? i + 1 : i + 3;
        for (int f=0; f<64; ++f)
            edge_direct[256*pc+SQ88_TBL[f]] = g_nnue_w0[i][f];
    }
#ifndef NNUE_CURVES
    /* Omit up to three leading zero rows. An input q contributes zero
     * when abs(w1)*q*q < 8192 in every bucket and both perspectives. */
    for (j = 0; j < NNUE_H; ++j) {
        first[j] = 3;
        for (b = 0; b < 2 * NNUE_N_BUCKETS; ++b) {
            int w = NNUE_W1[b * NNUE_H + j];
            if (w < 0) w = -w;
            if (w >= 8192) { first[j] = 1; break; }
            if (w >= 2048) first[j] = 2;
        }
    }
#endif
#endif
    for (j = 0; j < NNUE_H2; j++) {
#if NNUE_QA128
#ifdef __m68k__
        unsigned l = nnue_src[2*j], h = nnue_src[2*j+1];
        int16_t lo = (NNUE_B0[l & 127] - first[l & 127]) * (l & 128 ? 4 : 8);
        int16_t hi = (NNUE_B0[h & 127] - first[h & 127]) * (h & 128 ? 4 : 8);
        if (NNUE_BACK_PAIR(j)) {
            lo = -lo - (l & 128 ? 4 : 8);
            hi = -hi - (h & 128 ? 4 : 8);
            hi += h & 128 ? 1 : 2;
        } else {
            /* Only forward tiles borrow when the low lane is inactive.
             * In either direction a lone high index ends in byte 2. */
            hi += h & 128 ? 2 : 3;
        }
#else
        int16_t lo = (int16_t)(NNUE_B0[j * 2] * 4);
        int16_t hi = (int16_t)(NNUE_B0[j * 2 + 1] * 4);
#endif
#else
        int16_t lo = (int16_t)(NNUE_B0[j * 2] << 1);
        int16_t hi = (int16_t)(NNUE_B0[j * 2 + 1] << 1);
#endif
        g_nnue_b0[j] = NNUE_PACK(lo, hi);
    }

    for (b = 0; b < NNUE_N_BUCKETS; b++) {
#if NNUE_QA128 && !NNUE_BIPOLAR
#ifdef __m68k__
        /* Mac readouts start between the first two tiles. */
        g_nnue_lut_bkt[b] = &g_nnue_lut[b][1][0][0];
#else
        g_nnue_lut_bkt[b] = &g_nnue_lut[b][0][0][0];
#endif
        g_nnue_b1[b] = NNUE_B1[b];
#ifndef __m68k__
        for (n = 0; n < 2 * NNUE_H; n++) {
            int pk = n >> 1;
            int ph = n & 1;
            int src = n;
#ifndef NNUE_CURVES
            int32_t w1 = NNUE_W1[b * (2 * NNUE_H) + src];
#endif
            for (q = 0; q < 128; q++) {
#ifdef NNUE_CURVES
                int32_t num = curve_num(b * (2 * NNUE_H) + src, q);
#else
                int32_t num = (int32_t)(int16_t)w1 * (int16_t)(q * q);
#endif
                int32_t val = (num >= 0) ? ((num + 8192) >> 14) : -((-num + 8192) >> 14);
                g_nnue_lut[b][pk][q][ph] = (int16_t)val;
            }
        }
#endif
#else
        g_nnue_lut_bkt[b] = &g_nnue_lut[b][0][0];
        g_nnue_b1[b] = NNUE_B1[b];
        for (n = 0; n < 2 * NNUE_H; n++) {
            int16_t *row = g_nnue_lut[b][n];
#if NNUE_BIPOLAR
            int32_t wp = (int32_t)NNUE_W1[b * (4 * NNUE_H) + n];
            int32_t wn = (int32_t)NNUE_W1[b * (4 * NNUE_H) + (2 * NNUE_H) + n];
            for (q = -64; q < 64; q++) {
                int32_t qc = (q < -63) ? -63 : q;
                int32_t w1 = (qc >= 0) ? wp : wn;
                int32_t num = w1 * (qc * qc);
                int32_t val = (num >= 0) ? ((num + 2048) >> 12) : -((-num + 2048) >> 12);
                row[q + 64] = (int16_t)val;
            }
#else
            int32_t w1 = (int32_t)NNUE_W1[b * (2 * NNUE_H) + n];
            for (q = 0; q < 64; q++) {
                int32_t num = (int32_t)(int16_t)w1 * (int16_t)(q * q);
                int32_t val = (num >= 0) ? ((num + 2048) >> 12) : -((-num + 2048) >> 12);
                row[q] = (int16_t)val;
            }
#endif
        }
#endif
    }
#ifdef __m68k__
#ifdef NNUE_CURVES
    nnue_lut_m68k(g_nnue_lut, curve_data + NNUE_H, nnue_src, first);
#else
    nnue_lut_m68k(g_nnue_lut, NNUE_W1, nnue_src, first);
#endif
    /* Reset the saved boards and their sums together. */
    memset(saved_view, 0, sizeof(saved_view));
    for (int v=0; v<2; ++v)
        for (int m=0; m<2; ++m)
            memcpy(saved_view[v][m].pairs, g_nnue_b0, sizeof(g_nnue_b0));
    for (j = 0; j < 256; ++j) {
        /* Promotions can push phase above 24. Keep every byte index valid. */
        b = NNUE_PHASE_BKT[j > 24 ? 24 : j];
        const int16_t *us = g_nnue_lut_bkt[b];
        const int16_t *them = &g_nnue_lut[b][NNUE_H/4 + 1][0][0];
        g_nnue_heads[WHITE][j] = (struct NnueHead){127*8, them, us, g_nnue_b1[b]};
        g_nnue_heads[BLACK][j] = (struct NnueHead){127*8, us, them, g_nnue_b1[b]};
    }
#endif
}


#ifdef __m68k__
#pragma GCC pop_options
#endif
#ifdef HERACLES_SWITCHBOARD
#if !(NNUE_QA128 && !NNUE_BIPOLAR)
#error "switchboard head install supports the QA128 pair layout only"
#endif
static uint32_t head_checksum(void)
{
    /* Order-sensitive sum over the installed head: B1 then W1, as int16. */
    uint32_t s = 0u;
    int b, n, q;
    for (b = 0; b < NNUE_N_BUCKETS; b++)
        s = s * 31u + (uint32_t)(uint16_t)g_nnue_b1[b];
    for (b = 0; b < NNUE_N_BUCKETS; b++)
        for (n = 0; n < 2 * NNUE_H; n++)
            for (q = 0; q < 128; q++)
                s = s * 31u + (uint32_t)(uint16_t)g_nnue_lut[b][n >> 1][q][n & 1];
    return s;
}

/* Same formula as nnue_init()'s QA128 output LUT; NULL restores the compiled head. */
uint32_t nnue_set_head(const int16_t *w1, const int16_t *b1)
{
    int b, n, q;
    nnue_init();
    for (b = 0; b < NNUE_N_BUCKETS; b++) {
        g_nnue_b1[b] = b1 ? b1[b] : NNUE_B1[b];
        for (n = 0; n < 2 * NNUE_H; n++) {
            int32_t w = (int32_t)(w1 ? w1[b * (2 * NNUE_H) + n] : NNUE_W1[b * (2 * NNUE_H) + n]);
            for (q = 0; q < 128; q++) {
                int32_t num = w * (int32_t)(q * q);
#ifdef NNUE_CURVES
                /* A supplied W1 is quadratic. NULL restores the entire
                 * compiled head, including its linear and hinge terms. */
                if (!w1) num = curve_num(b * (2 * NNUE_H) + n, q);
#endif
                int32_t val = (num >= 0) ? ((num + 8192) >> 14) : -((-num + 8192) >> 14);
                g_nnue_lut[b][n >> 1][q][n & 1] = (int16_t)val;
            }
        }
    }
    return head_checksum();
}

uint32_t nnue_head_checksum(void)
{
    nnue_init();
    return head_checksum();
}

void nnue_reset_acc(void)
{
    memset(g_nnue_acc, 0, sizeof(g_nnue_acc));
}
#endif

#ifndef __m68k__
/* The Mac refreshes and steps each view in m68k_hot.S. */
static void nnue_refresh_white(const Board *b, NnueAcc *acc)
{
    uint8_t w_xor = (b->nplist[WHITE][0] & 4u) ? 0x07u : 0x00u;
    int c, i, j;
    memcpy(acc->w, g_nnue_b0, sizeof(acc->w));
    for (c = 0; c < 2; c++) {
        const uint8_t *np = b->nplist[c];
        int cnt = (int)b->npcount[c];
        for (i = 0; i < cnt; i++) {
            uint8_t sq = np[i];
            const int32_t *ww = W0_PTR(b->sq[sq], sq ^ w_xor);
            for (j = 0; j < NNUE_H2; j++) acc->w[j] += ww[j];
        }
        {
            const uint8_t *pw = b->pwlist[c];
            int pcnt = (int)b->pwcount[c];
            uint8_t ppc = MAKE_PC(c, PT_PAWN);
            for (i = 0; i < pcnt; i++) {
                const int32_t *ww = W0_PTR(ppc, pw[i] ^ w_xor);
                for (j = 0; j < NNUE_H2; j++) acc->w[j] += ww[j];
            }
        }
    }
    acc->w_xor   = w_xor;
    acc->dirty_w = 0;
}

static void nnue_refresh_black(const Board *b, NnueAcc *acc)
{
    uint8_t b_xor = (b->nplist[BLACK][0] & 4u) ? 0x77u : 0x70u;
    int c, i, j;
    memcpy(acc->b, g_nnue_b0, sizeof(acc->b));
    for (c = 0; c < 2; c++) {
        const uint8_t *np = b->nplist[c];
        int cnt = (int)b->npcount[c];
        for (i = 0; i < cnt; i++) {
            uint8_t sq = np[i];
            const int32_t *wb = W0_PTR(b->sq[sq] ^ 8u, sq ^ b_xor);
            for (j = 0; j < NNUE_H2; j++) acc->b[j] += wb[j];
        }
        {
            const uint8_t *pw = b->pwlist[c];
            int pcnt = (int)b->pwcount[c];
            uint8_t bpc = (uint8_t)(MAKE_PC(c, PT_PAWN) ^ 8u);
            for (i = 0; i < pcnt; i++) {
                const int32_t *wb = W0_PTR(bpc, pw[i] ^ b_xor);
                for (j = 0; j < NNUE_H2; j++) acc->b[j] += wb[j];
            }
        }
    }
    acc->b_xor   = b_xor;
    acc->dirty_b = 0;
}

void nnue_refresh_slot(const Board *b, NnueAcc *acc)
{
    nnue_refresh_white(b, acc);
    nnue_refresh_black(b, acc);
}

static inline void apply_step_w(const NnueAcc *prev, NnueAcc *cur)
{
    uint8_t w_xor = prev->w_xor;
    const int32_t *wf = W0_PTR(cur->mv_pc, cur->mv_from ^ w_xor);
    const int32_t *wt = W0_PTR(cur->mv_to_pc, cur->mv_to ^ w_xor);
    int j;

    if (cur->cap_pc == PC_EMPTY) {
        for (j = 0; j < NNUE_H2; j++) cur->w[j] = prev->w[j] - wf[j] + wt[j];
        if (cur->rk_pc != PC_EMPTY) {
            const int32_t *wrf = W0_PTR(cur->rk_pc, cur->rk_from ^ w_xor);
            const int32_t *wrt = W0_PTR(cur->rk_pc, cur->rk_to ^ w_xor);
            for (j = 0; j < NNUE_H2; j++) cur->w[j] = cur->w[j] - wrf[j] + wrt[j];
        }
    } else {
        const int32_t *wc = W0_PTR(cur->cap_pc, cur->cap_sq ^ w_xor);
        for (j = 0; j < NNUE_H2; j++) cur->w[j] = prev->w[j] - wf[j] + wt[j] - wc[j];
    }
    cur->w_xor   = w_xor;
    cur->dirty_w = 0;
}

static inline void apply_step_b(const NnueAcc *prev, NnueAcc *cur)
{
    uint8_t b_xor = prev->b_xor;
    const int32_t *bf = W0_PTR(cur->mv_pc ^ 8u, cur->mv_from ^ b_xor);
    const int32_t *bt = W0_PTR(cur->mv_to_pc ^ 8u, cur->mv_to ^ b_xor);
    int j;

    if (cur->cap_pc == PC_EMPTY) {
        for (j = 0; j < NNUE_H2; j++) cur->b[j] = prev->b[j] - bf[j] + bt[j];
        if (cur->rk_pc != PC_EMPTY) {
            const int32_t *brf = W0_PTR(cur->rk_pc ^ 8u, cur->rk_from ^ b_xor);
            const int32_t *brt = W0_PTR(cur->rk_pc ^ 8u, cur->rk_to ^ b_xor);
            for (j = 0; j < NNUE_H2; j++) cur->b[j] = cur->b[j] - brf[j] + brt[j];
        }
    } else {
        const int32_t *bc = W0_PTR(cur->cap_pc ^ 8u, cur->cap_sq ^ b_xor);
        for (j = 0; j < NNUE_H2; j++) cur->b[j] = prev->b[j] - bf[j] + bt[j] - bc[j];
    }
    cur->b_xor   = b_xor;
    cur->dirty_b = 0;
}

/* Cold path (~0.2%): inverse backfill White perspective from cur back down to crossing slot p */
static void backfill_white(const Board *b, NnueAcc *p, NnueAcc *cur)
{
    NnueAcc *k;
    uint8_t w_xor;
    nnue_refresh_white(b, cur);
    w_xor = cur->w_xor;
    for (k = cur; k > p; k--) {
        NnueAcc *prev = k - 1;
        const int32_t *wf = W0_PTR(k->mv_pc, k->mv_from ^ w_xor);
        const int32_t *wt = W0_PTR(k->mv_to_pc, k->mv_to ^ w_xor);
        int j;
        if (k->cap_pc == PC_EMPTY) {
            for (j = 0; j < NNUE_H2; j++) prev->w[j] = k->w[j] - wt[j] + wf[j];
            if (k->rk_pc != PC_EMPTY) {
                const int32_t *wrf = W0_PTR(k->rk_pc, k->rk_from ^ w_xor);
                const int32_t *wrt = W0_PTR(k->rk_pc, k->rk_to ^ w_xor);
                for (j = 0; j < NNUE_H2; j++) prev->w[j] = prev->w[j] - wrt[j] + wrf[j];
            }
        } else {
            const int32_t *wc = W0_PTR(k->cap_pc, k->cap_sq ^ w_xor);
            for (j = 0; j < NNUE_H2; j++) prev->w[j] = k->w[j] - wt[j] + wf[j] + wc[j];
        }
        prev->w_xor   = w_xor;
        prev->dirty_w = 0;
    }
}

/* Cold path (~0.2%): inverse backfill Black perspective from cur back down to crossing slot p */
static void backfill_black(const Board *b, NnueAcc *p, NnueAcc *cur)
{
    NnueAcc *k;
    uint8_t b_xor;
    nnue_refresh_black(b, cur);
    b_xor = cur->b_xor;
    for (k = cur; k > p; k--) {
        NnueAcc *prev = k - 1;
        const int32_t *bf = W0_PTR(k->mv_pc ^ 8u, k->mv_from ^ b_xor);
        const int32_t *bt = W0_PTR(k->mv_to_pc ^ 8u, k->mv_to ^ b_xor);
        int j;
        if (k->cap_pc == PC_EMPTY) {
            for (j = 0; j < NNUE_H2; j++) prev->b[j] = k->b[j] - bt[j] + bf[j];
            if (k->rk_pc != PC_EMPTY) {
                const int32_t *brf = W0_PTR(k->rk_pc ^ 8u, k->rk_from ^ b_xor);
                const int32_t *brt = W0_PTR(k->rk_pc ^ 8u, k->rk_to ^ b_xor);
                for (j = 0; j < NNUE_H2; j++) prev->b[j] = prev->b[j] - brt[j] + brf[j];
            }
        } else {
            const int32_t *bc = W0_PTR(k->cap_pc ^ 8u, k->cap_sq ^ b_xor);
            for (j = 0; j < NNUE_H2; j++) prev->b[j] = k->b[j] - bt[j] + bf[j] + bc[j];
        }
        prev->b_xor   = b_xor;
        prev->dirty_b = 0;
    }
}

#if defined(__GNUC__)
#define NNUE_NOINLINE __attribute__((noinline))
#else
#define NNUE_NOINLINE
#endif

NNUE_NOINLINE const NnueAcc *nnue_sync_slow(const Board *b)
{
    NnueAcc *cur = b->acc;

    if (!cur) {
        nnue_refresh_slot(b, &g_nnue_acc[0]);
        return &g_nnue_acc[0];
    }

    if (cur->dirty_w) {
        NnueAcc *p = cur;
        while (p > g_nnue_acc && p->dirty_w == 1) p--;
        if (p->dirty_w == 0) {
            NnueAcc *k;
            for (k = p + 1; k <= cur; k++) apply_step_w(k - 1, k);
        } else {
            backfill_white(b, p, cur);
        }
    }

    if (cur->dirty_b) {
        NnueAcc *p = cur;
        while (p > g_nnue_acc && p->dirty_b == 1) p--;
        if (p->dirty_b == 0) {
            NnueAcc *k;
            for (k = p + 1; k <= cur; k++) apply_step_b(k - 1, k);
        } else {
            backfill_black(b, p, cur);
        }
    }
    return cur;
}

static inline const NnueAcc *nnue_sync(const Board *b)
{
    NnueAcc *cur = b->acc;
    if (cur && !(cur->dirty_w | cur->dirty_b)) return cur;
    return nnue_sync_slow(b);
}

Score nnue_eval_board(const Board *b)
{
#if NNUE_PASSERS || NNUE_QEXPERTS
    int32_t tmp_w[NNUE_H2], tmp_b[NNUE_H2];
    const int32_t *acc_us, *acc_th;
    {
        uint8_t w_xor = (b->nplist[WHITE][0] & 4u) ? 0x07u : 0x00u;
        uint8_t b_xor = (b->nplist[BLACK][0] & 4u) ? 0x77u : 0x70u;
        int w_kb = 0, b_kb = 0;
        int c, i, j;
#if NNUE_QEXPERTS
        for (i = 1; i < (int)b->npcount[BLACK]; i++) if (b->sq[b->nplist[BLACK][i]] == MAKE_PC(BLACK, PT_QUEEN)) { w_kb = 1; break; }
        for (i = 1; i < (int)b->npcount[WHITE]; i++) if (b->sq[b->nplist[WHITE][i]] == MAKE_PC(WHITE, PT_QUEEN)) { b_kb = 1; break; }
#endif
        memcpy(tmp_w, g_nnue_b0, sizeof(tmp_w));
        memcpy(tmp_b, g_nnue_b0, sizeof(tmp_b));
        for (c = 0; c < 2; c++) {
            const uint8_t *np = b->nplist[c];
            int cnt = (int)b->npcount[c];
            for (i = 0; i < cnt; i++) {
                uint8_t sq = np[i];
                uint8_t pc = b->sq[sq];
                int pt = (pc & 7) - 1;
                int wrow = c * 6 + pt;
                int brow = (c ^ 1) * 6 + pt;
                const int32_t *ww = g_nnue_w0_ext[w_kb][wrow][SQ64_TBL[sq ^ w_xor]];
                const int32_t *wb = g_nnue_w0_ext[b_kb][brow][SQ64_TBL[sq ^ b_xor]];
                for (j = 0; j < NNUE_H2; j++) { tmp_w[j] += ww[j]; tmp_b[j] += wb[j]; }
            }
            {
                const uint8_t *pw = b->pwlist[c];
                int pcnt = (int)b->pwcount[c];
                int wrow = c * 6;
                int brow = (c ^ 1) * 6;
                for (i = 0; i < pcnt; i++) {
                    uint8_t sq = pw[i];
                    const int32_t *ww = g_nnue_w0_ext[w_kb][wrow][SQ64_TBL[sq ^ w_xor]];
                    const int32_t *wb = g_nnue_w0_ext[b_kb][brow][SQ64_TBL[sq ^ b_xor]];
                    for (j = 0; j < NNUE_H2; j++) { tmp_w[j] += ww[j]; tmp_b[j] += wb[j]; }
                }
            }
        }
#if NNUE_PASSERS
        {
            uint8_t wp_f[10] = {0}, bp_f[10] = {0};
            for (i = 0; i < (int)b->pwcount[WHITE]; i++) {
                uint8_t s = b->pwlist[WHITE][i];
                wp_f[(s & 7) + 1] |= (uint8_t)(1u << (s >> 4));
            }
            for (i = 0; i < (int)b->pwcount[BLACK]; i++) {
                uint8_t s = b->pwlist[BLACK][i];
                bp_f[(s & 7) + 1] |= (uint8_t)(1u << (s >> 4));
            }
            for (i = 0; i < (int)b->pwcount[WHITE]; i++) {
                uint8_t s = b->pwlist[WHITE][i];
                int r = s >> 4, f = (s & 7) + 1;
                if (((bp_f[f - 1] | bp_f[f] | bp_f[f + 1]) & (uint8_t)(0xFEu << r)) == 0) {
                    const int32_t *ww = g_nnue_w0_ext[w_kb][12][SQ64_TBL[s ^ w_xor]];
                    const int32_t *wb = g_nnue_w0_ext[b_kb][13][SQ64_TBL[s ^ b_xor]];
                    for (j = 0; j < NNUE_H2; j++) { tmp_w[j] += ww[j]; tmp_b[j] += wb[j]; }
                }
            }
            for (i = 0; i < (int)b->pwcount[BLACK]; i++) {
                uint8_t s = b->pwlist[BLACK][i];
                int r = s >> 4, f = (s & 7) + 1;
                if (((wp_f[f - 1] | wp_f[f] | wp_f[f + 1]) & (uint8_t)((1u << r) - 1u)) == 0) {
                    const int32_t *ww = g_nnue_w0_ext[w_kb][13][SQ64_TBL[s ^ w_xor]];
                    const int32_t *wb = g_nnue_w0_ext[b_kb][12][SQ64_TBL[s ^ b_xor]];
                    for (j = 0; j < NNUE_H2; j++) { tmp_w[j] += ww[j]; tmp_b[j] += wb[j]; }
                }
            }
        }
#endif
        acc_us = (b->side == WHITE) ? tmp_w : tmp_b;
        acc_th = (b->side == WHITE) ? tmp_b : tmp_w;
    }
#else
    const NnueAcc *acc = nnue_sync(b);
    const int32_t *acc_us = (b->side == WHITE) ? acc->w : acc->b;
    const int32_t *acc_th = (b->side == WHITE) ? acc->b : acc->w;
#endif
    int p = b->phase;
    int bkt;
    int32_t sum;

    if (p < 0) p = 0;
    else if (p > 24) p = 24;
    bkt = (int)NNUE_PHASE_BKT[p];
#if NNUE_N_BUCKETS == 12
    if (bkt >= 4 && (((b->nplist[WHITE][0] ^ b->nplist[BLACK][0]) & 4u) != 0)) {
        bkt += 4;
    }
#elif NNUE_N_BUCKETS == 16
    if (((b->nplist[WHITE][0] ^ b->nplist[BLACK][0]) & 4u) != 0) {
        bkt += 8;
    }
#endif

#if NNUE_BIPOLAR
    {
        const int16_t (*lut_u)[128] = &g_nnue_lut[bkt][0];
        const int16_t (*lut_t)[128] = &g_nnue_lut[bkt][NNUE_H];
        int j;
        sum = (int32_t)NNUE_B1_RT(bkt);
        for (j = 0; j < NNUE_H2; j++) {
            uint32_t vu = (uint32_t)acc_us[j];
            int16_t lo = (int16_t)vu;
            int16_t hi = (int16_t)((vu + 0x8000u) >> 16);
            if (lo > 126) lo = 126; else if (lo < -126) lo = -126;
            if (hi > 126) hi = 126; else if (hi < -126) hi = -126;
            sum += lut_u[j * 2][64 + (lo >> 1)];
            sum += lut_u[j * 2 + 1][64 + (hi >> 1)];
        }
        for (j = 0; j < NNUE_H2; j++) {
            uint32_t vt = (uint32_t)acc_th[j];
            int16_t lo = (int16_t)vt;
            int16_t hi = (int16_t)((vt + 0x8000u) >> 16);
            if (lo > 126) lo = 126; else if (lo < -126) lo = -126;
            if (hi > 126) hi = 126; else if (hi < -126) hi = -126;
            sum += lut_t[j * 2][64 + (lo >> 1)];
            sum += lut_t[j * 2 + 1][64 + (hi >> 1)];
        }
    }
#elif NNUE_QA128
    {
        const int16_t (*lut_u)[128][2] = &g_nnue_lut[bkt][0];
        const int16_t (*lut_t)[128][2] = &g_nnue_lut[bkt][NNUE_H2];
        int j;
        sum = (int32_t)NNUE_B1_RT(bkt);
        for (j = 0; j < NNUE_H2; j++) {
            uint32_t vu = (uint32_t)acc_us[j];
            int16_t lo = (int16_t)vu;
            int16_t hi = (int16_t)((vu + 0x8000u) >> 16);
            if (lo > 0) {
                if (lo > NNUE_ACC_MAX) lo = NNUE_ACC_MAX;
                sum += lut_u[j][lo >> 2][0];
            }
            if (hi > 0) {
                if (hi > NNUE_ACC_MAX) hi = NNUE_ACC_MAX;
                sum += lut_u[j][hi >> 2][1];
            }
        }
        for (j = 0; j < NNUE_H2; j++) {
            uint32_t vt = (uint32_t)acc_th[j];
            int16_t lo = (int16_t)vt;
            int16_t hi = (int16_t)((vt + 0x8000u) >> 16);
            if (lo > 0) {
                if (lo > NNUE_ACC_MAX) lo = NNUE_ACC_MAX;
                sum += lut_t[j][lo >> 2][0];
            }
            if (hi > 0) {
                if (hi > NNUE_ACC_MAX) hi = NNUE_ACC_MAX;
                sum += lut_t[j][hi >> 2][1];
            }
        }
    }
#else
    {
        const int16_t (*lut_u)[64] = &g_nnue_lut[bkt][0];
        const int16_t (*lut_t)[64] = &g_nnue_lut[bkt][NNUE_H];
        int j;
        sum = (int32_t)NNUE_B1_RT(bkt);
        for (j = 0; j < NNUE_H2; j++) {
            uint32_t vu = (uint32_t)acc_us[j];
            int16_t lo = (int16_t)vu;
            int16_t hi = (int16_t)((vu + 0x8000u) >> 16);
            if (lo > 0) {
                if (lo > NNUE_ACC_MAX) lo = NNUE_ACC_MAX;
                sum += lut_u[j * 2][lo >> 1];
            }
            if (hi > 0) {
                if (hi > NNUE_ACC_MAX) hi = NNUE_ACC_MAX;
                sum += lut_u[j * 2 + 1][hi >> 1];
            }
        }
        for (j = 0; j < NNUE_H2; j++) {
            uint32_t vt = (uint32_t)acc_th[j];
            int16_t lo = (int16_t)vt;
            int16_t hi = (int16_t)((vt + 0x8000u) >> 16);
            if (lo > 0) {
                if (lo > NNUE_ACC_MAX) lo = NNUE_ACC_MAX;
                sum += lut_t[j * 2][lo >> 1];
            }
            if (hi > 0) {
                if (hi > NNUE_ACC_MAX) hi = NNUE_ACC_MAX;
                sum += lut_t[j * 2 + 1][hi >> 1];
            }
        }
    }
#endif

    {
        int16_t mat_stm = (b->side == WHITE) ? b->mat : (int16_t)(-b->mat);
        return (Score)((sum >> 4) + mat_stm);
    }
}
#else /* Mac: build the signed edge directory. */
#pragma GCC push_options
#pragma GCC optimize ("Os")
#define EDGE_WIDTH 4908
#define EDGE_DIRECTORY (2 * EDGE_WIDTH)
#define EDGE_WORDS (EDGE_DIRECTORY + 3216u * NNUE_H2)
/* White row bases: 64 pawn origins, then the lower 32 origins for
 * each other piece. Rotate the board 180 degrees for the upper 32:
 * opposite destinations sum to 119, so row x maps to WIDTH - 120 - x.
 * Rotate again for Black. Only impossible moves may alias a hit;
 * longer slides must always read zero and use the original weights. */
static const int16_t edge_offset[224] = {
    -1, -1, -1, -1, -1, -1, -1, -1, 755, 920, 2042, 829,
    1685, 1993, 2098, 207, 336, 1466, 1951, 1712, 1378, 1945, 1624, 11,
    128, 1829, 1561, 269, 1219, 1235, 934, 65, 0, 1714, 482, 79,
    1086, 1673, 1248, 70, 36, 1533, 1239, 1868, 1700, 1146, 1689, 177,
    -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1,
    -1, -1, -1, -1, 1, 4758, 4238, 4433, 4622, 4720, 4577, 0,
    11, 567, 4153, 1090, 714, 4279, 4447, 10, 4456, 645, 3822, 2472,
    2476, 4637, 36, 148, 4293, 470, 3726, 3135, 2454, 4616, 4563, 102,
    1199, 323, 4699, 4460, 254, 2996, 1929, 4153, 3356, 1573, 2229, 2600,
    2575, 3990, 3610, 3543, 3846, 2675, 4445, 2082, 2599, 4346, 3884, 463,
    4048, 2183, 1418, 3135, 1780, 3723, 1783, 2523, 3337, 3207, 2970, 3359,
    2712, 2796, 943, 4121, 3225, 3354, 2687, 2976, 3106, 3216, 1923, 3243,
    1189, 2855, 1946, 2029, 3099, 2753, 897, 2848, 3439, 1507, 1872, 1372,
    3411, 3045, 1783, 2157, 3771, 3916, 3582, 3693, 3714, 3878, 4234, 1197,
    4151, 3989, 4413, 4389, 507, 4303, 589, 4090, 3529, 193, 4544, 4690,
    4728, 335, 736, 3822, 1299, 3982, 4619, 4782, 0, 4505, 4175, 3747,
    8, 4468, 3379, 3495, 501, 10, 1895, 5, 3504, 3292, 4059, 2467,
    2832, 2549, 3407, 3284, 45, 2499, 2517, 2538, 3145, 3027, 2729, 3701,
    3601, 2550, 3473, 2882, 2528, 3123, 3258, 3463,
};
/* D28. Included after the original network in the Mac build only.
 * No heap pointers in NnueAcc; a missing bank costs only the dispatch. */
typedef char edge_layout[(sizeof(void *)==4 &&
    offsetof(NnueAcc,mv_from)==4*NNUE_H+5 && offsetof(NnueAcc,mv_to_pc)==4*NNUE_H+6 &&
    offsetof(NnueAcc,mv_to)==4*NNUE_H+7 && offsetof(NnueAcc,cap_sq)==4*NNUE_H+9) ? 1 : -1];
/* Assembly follows the edge row even if the optional allocation failed. */
static uint32_t edge_miss[128];

uint32_t *edge_bank;
extern uint32_t *edge_memory(uint32_t bytes);

/* One positive 0x88 difference per undirected edge. The longest
 * cached rook and bishop moves reach four squares; queens reach three. */
static const int8_t edge_steps[6][13] = {
    {15, 16, 17, 32},
    {14, 18, 31, 33},
    {15, 30, 45, 60, 17, 34, 51, 68},
    {1, 2, 3, 4, 16, 32, 48, 64},
    {1, 2, 3, 15, 30, 45, 16, 32, 48, 17, 34, 51},
    {1, 15, 16, 17}
};

extern uint32_t *edge_delta(uint32_t *out, const int32_t *to, const int32_t *from);

void init_edges(void)
{
    uint32_t *root = edge_memory(4u*EDGE_WORDS);
    if (!root) goto disable;
    uint32_t *out = root+EDGE_DIRECTORY;
    memset(root,0,4u*EDGE_DIRECTORY);
    for (int i=0; i<12; ++i) {
        int pc = i < 6 ? i + 1 : i + 3, pt = PC_TYPE(pc);
        const void **direct = edge_direct + 256*pc;
        for (int f=0; f<64; ++f) {
            int from = SQ88_TBL[f];
            int slot = i < 6 ? f : 63-f;
            int shift = pt == PT_PAWN ? edge_offset[slot] :
                        slot < 32 ? edge_offset[32*pt + slot] :
                        EDGE_WIDTH - 120 - edge_offset[32*pt + 63 - slot];
            if (shift<0) {
                /* Includes every promotion origin. */
                direct[from+8] = edge_miss;
                continue;
            }
            if (i>=6) shift = 2*EDGE_WIDTH-120-shift;
            uint32_t *row = root+shift;
            direct[from+8] = row;
            const int8_t *step = edge_steps[pt-1];
            for (; *step; ++step) {
                int d = *step;
                if (pt==PT_PAWN) {
                    if (d==32 && (slot>>3)!=1) break;
                    if (pc==WP) d = -d;
                }
                int to = from-d;
                if (to & 0x88) continue;
                if (row[to] || root+EDGE_WORDS-out<NNUE_H2) goto disable;
                const int32_t *a = direct[from], *b = direct[to];
                if (pt==PT_PAWN) {
                    row[to] = (uint32_t)(uintptr_t)out;
                    out = edge_delta(out, b, a);
                } else {
                    /* to < from: the opposite row already exists. Share
                     * the forward delta and encode its reverse by sign. */
                    uint32_t *other = (uint32_t *)direct[to+8];
                    if (other[from]) goto disable;
                    other[from] = (uint32_t)(uintptr_t)out;
                    row[to] = 0u-(uint32_t)(uintptr_t)out;
                    out = edge_delta(out, a, b);
                }
            }
        }
    }
    if (out==root+EDGE_WORDS) {
        edge_bank = root;
        /* Keeping the last 28 KiB separate leaves room for the window
         * even if that allocation has to use the largest free block. */
        capture_bank = (CaptureBank *)edge_memory(sizeof(CaptureBank));
        if (capture_bank)
            capture_bank->third = (CaptureRow *)edge_memory(64 * sizeof(CaptureRow));
        reset_captures();
        return;
    }
disable:
    for (int pc=0; pc<16; ++pc)
        for (int f=0; f<64; ++f)
            edge_direct[256*pc+SQ88_TBL[f]+8] = edge_miss;
}

#pragma GCC pop_options
#endif /* __m68k__ */
