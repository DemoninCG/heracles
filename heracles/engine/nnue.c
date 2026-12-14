#include "nnue.h"
#include "nnue_data.h"
#include <string.h>

/* Packed SWAR-32: lo in bits 0..15, hi in bits 16..31 (borrow-safe exact signed 16-bit pair) */
#define NNUE_PACK(lo, hi) \
    ((int32_t)(((uint32_t)(int32_t)(hi) << 16) + (uint32_t)(int32_t)(lo)))

/* Expanded 0x88-native SWAR-32 L0 weights in RAM (128 KB for H=32, 192 KB for H=48).
 * Pre-doubled (2*w) so accumulator values are even byte offsets 0,2,...,126 into OUT_LUT! */
static int32_t  g_nnue_w0[16][128][NNUE_H2];
static uint8_t *g_nnue_wrow[16];
static uint16_t g_nnue_sqoff[128];
static int32_t  g_nnue_b0[NNUE_H2];

#define W0_PTR(pc, sq) ((const int32_t *)(g_nnue_wrow[(pc)] + g_nnue_sqoff[(sq)]))

/* Zero-multiply SCReLU output LUT in RAM: [bucket 0..7][neuron 0..2H-1][q 0..63]
 * 64 KB for H=32, 96 KB for H=48. Stored in 1/16th centipawn units; >> 4 = exact cp. */
static int16_t  g_nnue_lut[NNUE_N_BUCKETS][2 * NNUE_H][64];

/* Lazy accumulator stack indexed by b->nnue_ply */
NnueAcc g_nnue_acc[MAX_PLY + 4];

/* Map game phase (0..24) to NNUE output bucket (0..7) — exact match to train_nnue.c! */
static const uint8_t NNUE_PHASE_BKT[25] = {
    0, 1, 1, 1, 2, 2, 2, 3,
    3, 3, 4, 4, 4, 5, 5, 5,
    6, 6, 6, 6, 7, 7, 7, 7, 7
};

static int g_nnue_ready = 0;

#ifdef __m68k__
extern void nnue_upd_quiet_m68k(int32_t *dst, const int32_t *src,
                                const int32_t *w_sub, const int32_t *w_add);
extern void nnue_upd_cap_m68k(int32_t *dst, const int32_t *src,
                              const int32_t *w_sub1, const int32_t *w_add,
                              const int32_t *w_sub2);
extern int32_t nnue_eval_m68k(const int32_t *acc_us, const int32_t *acc_th,
                              const int16_t *lut_bkt, int32_t bias);
#endif

static void nnue_huff_decode(int8_t *out, uint32_t raw_len)
{
    uint16_t first_code[16];
    uint16_t first_sym[16];
    uint16_t code = 0;
    uint16_t idx = 0;
    uint32_t out_i = 0;
    uint32_t byte_i = 0;
    uint32_t bitbuf = 0;
    int      nbits = 0;
    int      bits;

    first_code[0] = 0;
    first_sym[0]  = 0;
    for (bits = 1; bits <= 15; bits++) {
        code = (uint16_t)((code + NNUE_HUFF_BLCNT[bits - 1]) << 1);
        first_code[bits] = code;
        first_sym[bits]  = idx;
        idx = (uint16_t)(idx + NNUE_HUFF_BLCNT[bits]);
    }

    while (out_i < raw_len) {
        uint16_t c = 0;
        for (bits = 1; bits <= 15; bits++) {
            uint8_t cnt;
            if (nbits == 0) {
                bitbuf = (byte_i < NNUE_L0_COMP_LEN) ? (uint32_t)NNUE_L0_COMP[byte_i++] : 0u;
                nbits = 8;
            }
            nbits--;
            c = (uint16_t)((c << 1) | ((bitbuf >> nbits) & 1u));
            cnt = NNUE_HUFF_BLCNT[bits];
            if (cnt != 0 && c >= first_code[bits] && (uint16_t)(c - first_code[bits]) < (uint16_t)cnt) {
                out[out_i++] = (int8_t)NNUE_HUFF_SYMS[first_sym[bits] + (c - first_code[bits])];
                break;
            }
        }
    }
}

void nnue_init(void)
{
    static int8_t raw_l0[NNUE_L0_RAW_LEN];
    int pc12, s64, j, b, n, q;
    uint32_t pos = 0;

    if (g_nnue_ready) return;
    g_nnue_ready = 1;

    /* 1. Decode Canonical Huffman L0 weights and expand into 0x88-indexed pre-doubled SWAR-32 RAM table */
    nnue_huff_decode(raw_l0, NNUE_L0_RAW_LEN);
    memset(g_nnue_w0, 0, sizeof(g_nnue_w0));
    for (j = 0; j < 16; j++) g_nnue_wrow[j] = (uint8_t *)g_nnue_w0[j];
    for (j = 0; j < 128; j++) g_nnue_sqoff[j] = (uint16_t)(j * (NNUE_H2 * 4));

    for (pc12 = 0; pc12 < 12; pc12++) {
        int col = pc12 / 6;
        int pt  = (pc12 % 6) + 1;
        int pc  = (col << 3) | pt;
        for (s64 = 0; s64 < 64; s64++) {
            uint8_t sq88;
            int32_t *dst;
            if (pt == PT_PAWN && (s64 < 8 || s64 >= 56)) continue;
            sq88 = SQ88_TBL[s64];
            dst = g_nnue_w0[pc][sq88];
            for (j = 0; j < NNUE_H2; j++) {
                int16_t lo = (int16_t)((int16_t)raw_l0[pos + (uint32_t)(j * 2)] << 1);
                int16_t hi = (int16_t)((int16_t)raw_l0[pos + (uint32_t)(j * 2 + 1)] << 1);
                dst[j] = NNUE_PACK(lo, hi);
            }
            pos += (uint32_t)NNUE_H;
        }
    }

    /* 2. Pre-double L0 biases into SWAR-32 */
    for (j = 0; j < NNUE_H2; j++) {
        int16_t lo = (int16_t)(NNUE_B0[j * 2] << 1);
        int16_t hi = (int16_t)(NNUE_B0[j * 2 + 1] << 1);
        g_nnue_b0[j] = NNUE_PACK(lo, hi);
    }

    /* 3. Build zero-multiply SCReLU RAM-LUT for all 8 phase buckets */
    for (b = 0; b < NNUE_N_BUCKETS; b++) {
        for (n = 0; n < 2 * NNUE_H; n++) {
            int32_t w1 = (int32_t)NNUE_W1[b * (2 * NNUE_H) + n];
            int16_t *row = g_nnue_lut[b][n];
            for (q = 0; q < 64; q++) {
                int32_t num = w1 * (int32_t)(q * q);
                int32_t val = (num >= 0) ? ((num + 2048) >> 12) : -((-num + 2048) >> 12);
                row[q] = (int16_t)val;
            }
        }
    }
}

void nnue_refresh_slot(const Board *b, int ply)
{
    NnueAcc *acc = &g_nnue_acc[ply];
    uint8_t w_xor = (b->nplist[WHITE][0] & 4u) ? 0x07u : 0x00u;
    uint8_t b_xor = (b->nplist[BLACK][0] & 4u) ? 0x77u : 0x70u;
    int c, i, j;

    memcpy(acc->w, g_nnue_b0, sizeof(acc->w));
    memcpy(acc->b, g_nnue_b0, sizeof(acc->b));

    for (c = 0; c < 2; c++) {
        /* Non-pawns */
        const uint8_t *np = b->nplist[c];
        int cnt = (int)b->npcount[c];
        for (i = 0; i < cnt; i++) {
            uint8_t sq = np[i];
            uint8_t pc = b->sq[sq];
            const int32_t *ww = W0_PTR(pc, sq ^ w_xor);
            const int32_t *wb = W0_PTR(pc ^ 8u, sq ^ b_xor);
            for (j = 0; j < NNUE_H2; j++) {
                acc->w[j] += ww[j];
                acc->b[j] += wb[j];
            }
        }
        /* Pawns */
        {
            const uint8_t *pw = b->pwlist[c];
            int pcnt = (int)b->pwcount[c];
            uint8_t ppc = MAKE_PC(c, PT_PAWN);
            uint8_t bpc = (uint8_t)(ppc ^ 8u);
            for (i = 0; i < pcnt; i++) {
                uint8_t sq = pw[i];
                const int32_t *ww = W0_PTR(ppc, sq ^ w_xor);
                const int32_t *wb = W0_PTR(bpc, sq ^ b_xor);
                for (j = 0; j < NNUE_H2; j++) {
                    acc->w[j] += ww[j];
                    acc->b[j] += wb[j];
                }
            }
        }
    }

    acc->w_xor = w_xor;
    acc->b_xor = b_xor;
    acc->dirty = 0;
}

static inline void nnue_apply_step(const NnueAcc *prev, NnueAcc *cur)
{
    uint8_t w_xor = prev->w_xor;
    uint8_t b_xor = prev->b_xor;
    const int32_t *wf = W0_PTR(cur->mv_pc, cur->mv_from ^ w_xor);
    const int32_t *wt = W0_PTR(cur->mv_to_pc, cur->mv_to ^ w_xor);
    const int32_t *bf = W0_PTR(cur->mv_pc ^ 8u, cur->mv_from ^ b_xor);
    const int32_t *bt = W0_PTR(cur->mv_to_pc ^ 8u, cur->mv_to ^ b_xor);
    int j;

    if (cur->cap_pc == PC_EMPTY) {
#ifdef __m68k__
        nnue_upd_quiet_m68k(cur->w, prev->w, wf, wt);
        nnue_upd_quiet_m68k(cur->b, prev->b, bf, bt);
#else
        for (j = 0; j < NNUE_H2; j++) {
            cur->w[j] = prev->w[j] - wf[j] + wt[j];
            cur->b[j] = prev->b[j] - bf[j] + bt[j];
        }
#endif
        if (cur->rk_pc != PC_EMPTY) {
            const int32_t *wrf = W0_PTR(cur->rk_pc, cur->rk_from ^ w_xor);
            const int32_t *wrt = W0_PTR(cur->rk_pc, cur->rk_to ^ w_xor);
            const int32_t *brf = W0_PTR(cur->rk_pc ^ 8u, cur->rk_from ^ b_xor);
            const int32_t *brt = W0_PTR(cur->rk_pc ^ 8u, cur->rk_to ^ b_xor);
            for (j = 0; j < NNUE_H2; j++) {
                cur->w[j] = cur->w[j] - wrf[j] + wrt[j];
                cur->b[j] = cur->b[j] - brf[j] + brt[j];
            }
        }
    } else {
        const int32_t *wc = W0_PTR(cur->cap_pc, cur->cap_sq ^ w_xor);
        const int32_t *bc = W0_PTR(cur->cap_pc ^ 8u, cur->cap_sq ^ b_xor);
#ifdef __m68k__
        nnue_upd_cap_m68k(cur->w, prev->w, wf, wt, wc);
        nnue_upd_cap_m68k(cur->b, prev->b, bf, bt, bc);
#else
        for (j = 0; j < NNUE_H2; j++) {
            cur->w[j] = prev->w[j] - wf[j] + wt[j] - wc[j];
            cur->b[j] = prev->b[j] - bf[j] + bt[j] - bc[j];
        }
#endif
    }

    cur->w_xor = w_xor;
    cur->b_xor = b_xor;
    cur->dirty = 0;
}

static const NnueAcc *nnue_sync(const Board *b)
{
    int ply = (int)b->nnue_ply;
    int p, k;

    if (ply < 0) {
        /* Standalone eval outside search (e.g. UCI eval command) */
        nnue_refresh_slot(b, 0);
        return &g_nnue_acc[0];
    }

    if (g_nnue_acc[ply].dirty == 0) {
        return &g_nnue_acc[ply];
    }

    /* Walk back at most 10 plies to find a clean ancestor without mirror crossing */
    p = ply;
    while (p > 0 && g_nnue_acc[p].dirty == 1 && (ply - p) < 10) {
        p--;
    }

    if (g_nnue_acc[p].dirty != 0) {
        nnue_refresh_slot(b, ply);
        return &g_nnue_acc[ply];
    }

    for (k = p + 1; k <= ply; k++) {
        nnue_apply_step(&g_nnue_acc[k - 1], &g_nnue_acc[k]);
    }
    return &g_nnue_acc[ply];
}

Score nnue_eval_board(const Board *b)
{
    const NnueAcc *acc = nnue_sync(b);
    const int32_t *acc_us = (b->side == WHITE) ? acc->w : acc->b;
    const int32_t *acc_th = (b->side == WHITE) ? acc->b : acc->w;
    int p = b->phase;
    int bkt;
    int32_t sum;

    if (p < 0) p = 0;
    else if (p > 24) p = 24;
    bkt = (int)NNUE_PHASE_BKT[p];

#ifdef __m68k__
    sum = nnue_eval_m68k(acc_us, acc_th, &g_nnue_lut[bkt][0][0], (int32_t)NNUE_B1[bkt]);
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
                if (lo > 126) lo = 126;
                sum += lut_u[j * 2][lo >> 1];
            }
            if (hi > 0) {
                if (hi > 126) hi = 126;
                sum += lut_u[j * 2 + 1][hi >> 1];
            }
        }
        for (j = 0; j < NNUE_H2; j++) {
            uint32_t vt = (uint32_t)acc_th[j];
            int16_t lo = (int16_t)vt;
            int16_t hi = (int16_t)((vt + 0x8000u) >> 16);
            if (lo > 0) {
                if (lo > 126) lo = 126;
                sum += lut_t[j * 2][lo >> 1];
            }
            if (hi > 0) {
                if (hi > 126) hi = 126;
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
