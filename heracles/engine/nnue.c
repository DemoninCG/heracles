#include "nnue.h"
#include "nnue_data.h"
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

/* Compact SWAR-32 L0 weights in RAM: [12 piece types][64 squares][NNUE_H2]
 * (48 KB for H=32, 72 KB for H=48 — saves 80-120 KB vs [16][128] with ZERO extra cycles!).
 * Pre-scaled by the LUT stride: 4*w in QA128, 2*w in QA64. */
static int32_t  g_nnue_w0[12][64][NNUE_H2];
uint8_t        *g_nnue_wrow[16];
uint16_t        g_nnue_sqoff[128];
static int32_t  g_nnue_b0[NNUE_H2];

#define W0_PTR(pc, sq) ((const int32_t *)(g_nnue_wrow[(pc)] + g_nnue_sqoff[(sq)]))

/* Zero-multiply SCReLU output LUT in RAM:
 * QA128:    [bucket][packed pair][128][low/high] (q = 0..127)
 * QA64:     [bucket][neuron 0..2H-1][64] (q = 0..63)
 * Bipolar:  [bucket][neuron 0..2H-1][128] (q = -64..+63 centered at index 64) */
#if NNUE_BIPOLAR
static int16_t        g_nnue_lut[NNUE_N_BUCKETS][2 * NNUE_H][128];
#elif NNUE_QA128
/* Interleaved pair LUT: [bucket][pair 0..H-1][q 0..127][0=lo, 1=hi] (512 B/pair, 0 extra 68k cycles!) */
static int16_t        g_nnue_lut[NNUE_N_BUCKETS][NNUE_H][128][2];
#else
static int16_t        g_nnue_lut[NNUE_N_BUCKETS][2 * NNUE_H][64];
#endif
const int16_t        *g_nnue_lut_bkt[NNUE_N_BUCKETS];
int16_t               g_nnue_b1[NNUE_N_BUCKETS];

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
extern void nnue_upd_quiet_m68k(int32_t *dst, const int32_t *src,
                                const int32_t *w_sub, const int32_t *w_add);
extern void nnue_upd_cap_m68k(int32_t *dst, const int32_t *src,
                              const int32_t *w_sub1, const int32_t *w_add,
                              const int32_t *w_sub2);
extern void nnue_apply_both_m68k(const NnueAcc *prev, NnueAcc *cur);
extern void nnue_refresh_m68k(int32_t *dst, const int32_t *b0,
                              const int32_t **ptrs, int nf);
extern int32_t nnue_eval_m68k(const int32_t *acc_us, const int32_t *acc_th,
                              const int16_t *lut_bkt, int32_t bias);
#endif

typedef struct {
    uint16_t first_code[16];
    uint16_t first_sym[16];
    uint32_t byte_i;
    uint32_t bitbuf;
    int      nbits;
} NnueHuffDec;

static void nnue_huff_init(NnueHuffDec *d)
{
    uint16_t code = 0;
    uint16_t idx = 0;
    int bits;
    d->first_code[0] = 0;
    d->first_sym[0]  = 0;
    for (bits = 1; bits <= 15; bits++) {
        code = (uint16_t)((code + NNUE_HUFF_BLCNT[bits - 1]) << 1);
        d->first_code[bits] = code;
        d->first_sym[bits]  = idx;
        idx = (uint16_t)(idx + NNUE_HUFF_BLCNT[bits]);
    }
    d->byte_i = 0;
    d->bitbuf = 0;
    d->nbits  = 0;
}

static int8_t nnue_huff_next(NnueHuffDec *d)
{
    uint16_t c = 0;
    int bits;
    for (bits = 1; bits <= 15; bits++) {
        uint8_t cnt;
        if (d->nbits == 0) {
            d->bitbuf = (d->byte_i < NNUE_L0_COMP_LEN) ? (uint32_t)NNUE_L0_COMP[d->byte_i++] : 0u;
            d->nbits = 8;
        }
        d->nbits--;
        c = (uint16_t)((c << 1) | ((d->bitbuf >> d->nbits) & 1u));
        cnt = NNUE_HUFF_BLCNT[bits];
        if (cnt != 0 && c >= d->first_code[bits] && (uint16_t)(c - d->first_code[bits]) < (uint16_t)cnt) {
            return (int8_t)NNUE_HUFF_SYMS[d->first_sym[bits] + (c - d->first_code[bits])];
        }
    }
    return 0;
}

void nnue_init(void)
{
    NnueHuffDec hd;
    int pc12, s64, j, b, n, q;

    if (g_nnue_ready) return;
    g_nnue_ready = 1;

    nnue_huff_init(&hd);
    memset(g_nnue_w0, 0, sizeof(g_nnue_w0));
    for (j = 0; j < 16; j++) g_nnue_wrow[j] = (uint8_t *)g_nnue_w0[0];
    for (j = 0; j < 128; j++) {
        uint8_t sq64 = (j & 0x88) ? 0u : SQ64_TBL[j];
        g_nnue_sqoff[j] = (uint16_t)((uint32_t)sq64 * (uint32_t)(NNUE_H2 * 4));
    }

#if NNUE_PASSERS || NNUE_QEXPERTS
    {
        static int8_t raw_kb0[NNUE_N_ROWS][64][NNUE_H];
        int kb;
        memset(g_nnue_w0_ext, 0, sizeof(g_nnue_w0_ext));
        memset(raw_kb0, 0, sizeof(raw_kb0));
        for (kb = 0; kb < NNUE_N_KB; kb++) {
            for (pc12 = 0; pc12 < 12; pc12++) {
                int pt = (pc12 % 6) + 1;
                for (s64 = 0; s64 < 64; s64++) {
                    int32_t *dst;
                    if (pt == PT_PAWN && (s64 < 8 || s64 >= 56)) continue;
                    dst = g_nnue_w0_ext[kb][pc12][s64];
                    for (j = 0; j < NNUE_H2; j++) {
#if NNUE_QA128
                        int16_t w0v = NNUE_DEC_W(&hd);
                        int16_t w1v = NNUE_DEC_W(&hd);
                        dst[j] = NNUE_PACK((int16_t)(w0v << 1), (int16_t)(w1v << 1));
#else
                        int8_t v0 = nnue_huff_next(&hd);
                        int8_t v1 = nnue_huff_next(&hd);
                        if (kb == 0) {
                            raw_kb0[pc12][s64][j * 2]     = v0;
                            raw_kb0[pc12][s64][j * 2 + 1] = v1;
                        } else {
                            v0 = (int8_t)((uint8_t)raw_kb0[pc12][s64][j * 2]     + (uint8_t)v0);
                            v1 = (int8_t)((uint8_t)raw_kb0[pc12][s64][j * 2 + 1] + (uint8_t)v1);
                        }
                        dst[j] = NNUE_PACK((int16_t)((int16_t)v0 << 1), (int16_t)((int16_t)v1 << 1));
#endif
                    }
                }
            }
#if NNUE_PASSERS
            for (pc12 = 12; pc12 < 14; pc12++) {
                for (s64 = 8; s64 < 56; s64++) {
                    int32_t *dst = g_nnue_w0_ext[kb][pc12][s64];
                    for (j = 0; j < NNUE_H2; j++) {
#if NNUE_QA128
                        int16_t w0v = NNUE_DEC_W(&hd);
                        int16_t w1v = NNUE_DEC_W(&hd);
                        dst[j] = NNUE_PACK((int16_t)(w0v << 1), (int16_t)(w1v << 1));
#else
                        int8_t v0 = nnue_huff_next(&hd);
                        int8_t v1 = nnue_huff_next(&hd);
                        if (kb == 0) {
                            raw_kb0[pc12][s64][j * 2]     = v0;
                            raw_kb0[pc12][s64][j * 2 + 1] = v1;
                        } else {
                            v0 = (int8_t)((uint8_t)raw_kb0[pc12][s64][j * 2]     + (uint8_t)v0);
                            v1 = (int8_t)((uint8_t)raw_kb0[pc12][s64][j * 2 + 1] + (uint8_t)v1);
                        }
                        dst[j] = NNUE_PACK((int16_t)((int16_t)v0 << 1), (int16_t)((int16_t)v1 << 1));
#endif
                    }
                }
            }
#endif
        }
    }
#else
    for (pc12 = 0; pc12 < 12; pc12++) {
        int col = pc12 / 6;
        int pt  = (pc12 % 6) + 1;
        int pc  = (col << 3) | pt;
        g_nnue_wrow[pc] = (uint8_t *)g_nnue_w0[pc12];
        for (s64 = 0; s64 < 64; s64++) {
            int32_t *dst;
            if (pt == PT_PAWN && (s64 < 8 || s64 >= 56)) continue;
            dst = g_nnue_w0[pc12][s64];
            for (j = 0; j < NNUE_H2; j++) {
#if NNUE_QA128
                /* Pre-quadrupled (4*w) so acc values are 4-byte offsets 0,4,...,508 into interleaved pair LUT! */
                int16_t lo = (int16_t)(NNUE_DEC_W(&hd) * 4);
                int16_t hi = (int16_t)(NNUE_DEC_W(&hd) * 4);
#else
                int16_t lo = (int16_t)(NNUE_DEC_W(&hd) << 1);
                int16_t hi = (int16_t)(NNUE_DEC_W(&hd) << 1);
#endif
                dst[j] = NNUE_PACK(lo, hi);
            }
        }
    }
#endif

    for (j = 0; j < NNUE_H2; j++) {
#if NNUE_QA128
        int16_t lo = (int16_t)(NNUE_B0[j * 2] * 4);
        int16_t hi = (int16_t)(NNUE_B0[j * 2 + 1] * 4);
#else
        int16_t lo = (int16_t)(NNUE_B0[j * 2] << 1);
        int16_t hi = (int16_t)(NNUE_B0[j * 2 + 1] << 1);
#endif
        g_nnue_b0[j] = NNUE_PACK(lo, hi);
    }

    for (b = 0; b < NNUE_N_BUCKETS; b++) {
#if NNUE_QA128 && !NNUE_BIPOLAR
        g_nnue_lut_bkt[b] = &g_nnue_lut[b][0][0][0];
        g_nnue_b1[b] = NNUE_B1[b];
        for (n = 0; n < 2 * NNUE_H; n++) {
            int32_t w1 = (int32_t)NNUE_W1[b * (2 * NNUE_H) + n];
            int pk = n >> 1;
            int ph = n & 1;
            for (q = 0; q < 128; q++) {
                int32_t num = w1 * (int32_t)(q * q);
#ifdef NNUE_RESIDUAL
                /* Four signed bends in output sixteenths. Virtual end
                 * knots at 0 and 128 are zero. Round the total only once. */
                const int8_t *d = NNUE_RESIDUAL + (b * 2 * NNUE_H + n) * 4;
                int left = q < 32 ? (q >> 4) : (1 + (q >> 5));
                int h = q < 32 ? 16 : 32;
                int t = q & (h - 1);
                int32_t p = (h - t) * (left ? d[left - 1] : 0) +
                            t * (left < 4 ? d[left] : 0);
                num += p * (q < 32 ? 1024 : 512);
#endif
                int32_t val = (num >= 0) ? ((num + 8192) >> 14) : -((-num + 8192) >> 14);
                g_nnue_lut[b][pk][q][ph] = (int16_t)val;
            }
        }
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
                int32_t num = w1 * (int32_t)(q * q);
                int32_t val = (num >= 0) ? ((num + 2048) >> 12) : -((-num + 2048) >> 12);
                row[q] = (int16_t)val;
            }
#endif
        }
#endif
    }
}

static void nnue_refresh_white(const Board *b, NnueAcc *acc)
{
    uint8_t w_xor = (b->nplist[WHITE][0] & 4u) ? 0x07u : 0x00u;
    int c, i;
#ifdef __m68k__
    const int32_t *ptrs[32];
    int nf = 0;
    for (c = 0; c < 2; c++) {
        const uint8_t *np = b->nplist[c];
        int cnt = (int)b->npcount[c];
        for (i = 0; i < cnt; i++) {
            uint8_t sq = np[i];
            ptrs[nf++] = W0_PTR(b->sq[sq], sq ^ w_xor);
        }
        {
            const uint8_t *pw = b->pwlist[c];
            int pcnt = (int)b->pwcount[c];
            uint8_t ppc = MAKE_PC(c, PT_PAWN);
            for (i = 0; i < pcnt; i++) {
                ptrs[nf++] = W0_PTR(ppc, pw[i] ^ w_xor);
            }
        }
    }
    nnue_refresh_m68k(acc->w, g_nnue_b0, ptrs, nf);
#else
    int j;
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
#endif
    acc->w_xor   = w_xor;
    acc->dirty_w = 0;
}

static void nnue_refresh_black(const Board *b, NnueAcc *acc)
{
    uint8_t b_xor = (b->nplist[BLACK][0] & 4u) ? 0x77u : 0x70u;
    int c, i;
#ifdef __m68k__
    const int32_t *ptrs[32];
    int nf = 0;
    for (c = 0; c < 2; c++) {
        const uint8_t *np = b->nplist[c];
        int cnt = (int)b->npcount[c];
        for (i = 0; i < cnt; i++) {
            uint8_t sq = np[i];
            ptrs[nf++] = W0_PTR(b->sq[sq] ^ 8u, sq ^ b_xor);
        }
        {
            const uint8_t *pw = b->pwlist[c];
            int pcnt = (int)b->pwcount[c];
            uint8_t bpc = (uint8_t)(MAKE_PC(c, PT_PAWN) ^ 8u);
            for (i = 0; i < pcnt; i++) {
                ptrs[nf++] = W0_PTR(bpc, pw[i] ^ b_xor);
            }
        }
    }
    nnue_refresh_m68k(acc->b, g_nnue_b0, ptrs, nf);
#else
    int j;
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
#endif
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
#ifdef __m68k__
        nnue_upd_quiet_m68k(cur->w, prev->w, wf, wt);
#else
        for (j = 0; j < NNUE_H2; j++) cur->w[j] = prev->w[j] - wf[j] + wt[j];
#endif
        if (cur->rk_pc != PC_EMPTY) {
            const int32_t *wrf = W0_PTR(cur->rk_pc, cur->rk_from ^ w_xor);
            const int32_t *wrt = W0_PTR(cur->rk_pc, cur->rk_to ^ w_xor);
            for (j = 0; j < NNUE_H2; j++) cur->w[j] = cur->w[j] - wrf[j] + wrt[j];
        }
    } else {
        const int32_t *wc = W0_PTR(cur->cap_pc, cur->cap_sq ^ w_xor);
#ifdef __m68k__
        nnue_upd_cap_m68k(cur->w, prev->w, wf, wt, wc);
#else
        for (j = 0; j < NNUE_H2; j++) cur->w[j] = prev->w[j] - wf[j] + wt[j] - wc[j];
#endif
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
#ifdef __m68k__
        nnue_upd_quiet_m68k(cur->b, prev->b, bf, bt);
#else
        for (j = 0; j < NNUE_H2; j++) cur->b[j] = prev->b[j] - bf[j] + bt[j];
#endif
        if (cur->rk_pc != PC_EMPTY) {
            const int32_t *brf = W0_PTR(cur->rk_pc ^ 8u, cur->rk_from ^ b_xor);
            const int32_t *brt = W0_PTR(cur->rk_pc ^ 8u, cur->rk_to ^ b_xor);
            for (j = 0; j < NNUE_H2; j++) cur->b[j] = cur->b[j] - brf[j] + brt[j];
        }
    } else {
        const int32_t *bc = W0_PTR(cur->cap_pc ^ 8u, cur->cap_sq ^ b_xor);
#ifdef __m68k__
        nnue_upd_cap_m68k(cur->b, prev->b, bf, bt, bc);
#else
        for (j = 0; j < NNUE_H2; j++) cur->b[j] = prev->b[j] - bf[j] + bt[j] - bc[j];
#endif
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

#ifdef __m68k__
    if (cur->dirty_w == 1 && cur->dirty_b == 1) {
        NnueAcc *p = cur;
        while (p > g_nnue_acc && p->dirty_w == 1 && p->dirty_b == 1 && p->rk_pc == PC_EMPTY) {
            p--;
        }
        if ((p->dirty_w | p->dirty_b) == 0) {
            NnueAcc *k;
            for (k = p + 1; k <= cur; k++) {
                nnue_apply_both_m68k(k - 1, k);
            }
            return cur;
        }
    }
#endif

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
    if (cur) {
        if ((cur->dirty_w | cur->dirty_b) == 0) {
            return cur;
        }
#ifdef __m68k__
        if (cur->dirty_w == 1 && cur->dirty_b == 1 && cur > g_nnue_acc &&
            (cur[-1].dirty_w | cur[-1].dirty_b) == 0 && cur->rk_pc == PC_EMPTY) {
            nnue_apply_both_m68k(cur - 1, cur);
            return cur;
        }
#endif
    }
    return nnue_sync_slow(b);
}

Score nnue_eval_board(const Board *b)
{
#if (NNUE_PASSERS || NNUE_QEXPERTS) && !defined(__m68k__)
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

#ifdef __m68k__
    sum = nnue_eval_m68k(acc_us, acc_th, g_nnue_lut_bkt[bkt], (int32_t)NNUE_B1[bkt]);
#else
#if NNUE_BIPOLAR
    {
        const int16_t (*lut_u)[128] = &g_nnue_lut[bkt][0];
        const int16_t (*lut_t)[128] = &g_nnue_lut[bkt][NNUE_H];
        int j;
        sum = (int32_t)NNUE_B1[bkt];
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
        sum = (int32_t)NNUE_B1[bkt];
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
        sum = (int32_t)NNUE_B1[bkt];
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
#endif

    {
        int16_t mat_stm = (b->side == WHITE) ? b->mat : (int16_t)(-b->mat);
        return (Score)((sum >> 4) + mat_stm);
    }
}
