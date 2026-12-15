/*
 * Fast 12-thread C/OpenMP 68K-NNUE Trainer for Heracles 3.0 (Macintosh Plus MC68000).
 *
 * Architecture:
 *   Dual-perspective (K * 768 -> H) x 2 -> B phase output buckets -> 1
 *   - Optional horizontal king-mirroring (king always on files a..d!)
 *   - Optional king buckets K (1 = mirror only, 2 = castled/back vs active, 4 = 2x2)
 *   - SCReLU activation: clamp(x, 0, 1)^2
 *   - Quantization-aware weight clamping for exact int8_t (QA=64) storage & RAM-LUT execution!
 *   - Optional direct linear PSQT skip head (8 buckets)
 *
 * Compile:
 *   gcc -O3 -march=native -fopenmp -o train_nnue train_nnue.c -lm
 */

#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <math.h>
#include <time.h>
#include <omp.h>

#define MAX_PIECES 32
#define MAX_FEATS  48
#define MAX_BUCKETS 16
#define QA         64       /* int8_t weight scale: 1.0 -> 64, range [-1.984, +1.984] */
#define QA_MAX     63       /* RAM-LUT entries 0..63 (64 int16_t = 128 bytes/neuron!) */
#define QB         64       /* output weight scale */
#define EVAL_SCALE 400.0f   /* network output 1.0 -> 400 cp */

static const double K_SIG = 0.005756462732; /* ln(10)/400 matching texel_tune.c */
static const uint8_t PHASE_WT[7] = { 0, 0, 1, 1, 2, 4, 0 };
static const int16_t MAT_BASE[7] = { 0, 60, 215, 225, 330, 625, 0 };

/* Map phase 0..24 -> output bucket 0..7 */
static const uint8_t PHASE_TO_BKT[25] = {
    0, 1, 1, 1, 2, 2, 2, 3,
    3, 3, 4, 4, 4, 5, 5, 5,
    6, 6, 6, 6, 7, 7, 7, 7, 7
};

typedef struct {
    uint16_t wf[MAX_FEATS];  /* White perspective feature indices */
    uint16_t bf[MAX_FEATS];  /* Black perspective feature indices */
    uint8_t  nf;             /* number of active features (<=48) */
    uint8_t  stm;            /* 0 = WHITE, 1 = BLACK */
    uint8_t  bucket;         /* 0..7 phase bucket */
    int16_t  mat_w;          /* linear material balance (White - Black) in cp */
    float    target;         /* blended WDL + Patricia sigmoid (from White POV!) */
    float    weight;         /* sample loss weight (1.0 for base, extra_weight for extra) */
} Position;

static Position *g_pos = NULL;
static size_t    g_npos = 0;
static size_t    g_ntrain = 0;

/* King bucket mapping:
 * kb_mode 0: own king zone (K=2 castled vs center/active; K=4 2x2)
 * kb_mode 1: oppwing (K=2 same-wing vs opposite-wing: (wk&4) != (bk&4))
 * kb_mode 2: zone_opp (K=4: (own_king_center << 1) | opp_wing) */
static inline int king_bucket(int sq_m, int opp_wing, int n_kb, int kb_mode)
{
    if (n_kb <= 1) return 0;
    int f = sq_m & 7;
    int r = sq_m >> 3;
    if (kb_mode == 1) {
        return opp_wing;
    }
    if (kb_mode == 2 && n_kb == 4) {
        int kc = (f <= 2 && r <= 1) ? 0 : 1;
        return (kc << 1) | opp_wing;
    }
    if (n_kb == 2) {
        return (f <= 2 && r <= 1) ? 0 : 1;
    }
    if (n_kb == 4) {
        int rb = (r <= 1) ? 0 : 1;
        int fb = (f <= 1) ? 0 : 1;
        return (rb << 1) | fb;
    }
    return 0;
}

static int parse_epd_line(const char *line, Position *out, int mirror, int n_kb, int kb_mode, int out_oppwing, int use_passers, float sample_weight)
{
    uint8_t sqs[MAX_PIECES];
    uint8_t pcs[MAX_PIECES];
    int nf = 0;
    int rank = 7, file = 0;
    const char *p = line;
    int wk = -1, bk = -1;
    int w_has_q = 0, b_has_q = 0;
    int phase = 0;

    while (*p && *p != ' ') {
        char ch = *p++;
        if (ch == '/') { rank--; file = 0; }
        else if (ch >= '1' && ch <= '8') { file += (ch - '0'); }
        else {
            uint8_t pc = 0;
            switch (ch) {
            case 'P': pc = 1; break; case 'N': pc = 2; break; case 'B': pc = 3; break;
            case 'R': pc = 4; break; case 'Q': pc = 5; break; case 'K': pc = 6; break;
            case 'p': pc = 9; break; case 'n': pc = 10; break; case 'b': pc = 11; break;
            case 'r': pc = 12; break; case 'q': pc = 13; break; case 'k': pc = 14; break;
            default: return 0;
            }
            if (rank < 0 || file > 7 || nf >= MAX_PIECES) return 0;
            int s = (rank << 3) | file;
            sqs[nf] = (uint8_t)s;
            pcs[nf] = pc;
            nf++;
            if (pc == 6) wk = s;
            else if (pc == 14) bk = s;
            else if (pc == 5) w_has_q = 1;
            else if (pc == 13) b_has_q = 1;
            phase += PHASE_WT[pc & 7];
            file++;
        }
    }
    if (wk < 0 || bk < 0) return 0;
    if (*p == ' ') p++;
    int stm = (*p == 'b') ? 1 : 0;

    const char *bar = strchr(p, '|');
    float target = 0.5f;
    if (bar) {
        int w_cp = 0, wdl = 1;
        if (sscanf(bar + 1, "%d | %d", &w_cp, &wdl) != 2) return 0;
        double sig_nn = 1.0 / (1.0 + exp(-K_SIG * (double)w_cp));
        if (wdl < 0) {
            target = (float)sig_nn; /* pure search-eval label (no game WDL) */
        } else {
            double wdl_f = 0.5 * (double)wdl;
            target = (float)(0.88 * sig_nn + 0.12 * wdl_f);
        }
    } else if (strstr(p, "1-0")) {
        target = 1.0f;
    } else if (strstr(p, "0-1")) {
        target = 0.0f;
    } else if (strstr(p, "1/2-1/2")) {
        target = 0.5f;
    } else {
        return 0;
    }

    int w_flip = (mirror && ((wk & 7) >= 4)) ? 7 : 0;
    int b_flip = (mirror && ((bk & 7) >= 4)) ? 7 : 0;
    int opp_wing = (((wk & 4) != (bk & 4)) ? 1 : 0);
    int w_kb   = (kb_mode == 3 && n_kb == 2) ? b_has_q : king_bucket(wk ^ w_flip, opp_wing, n_kb, kb_mode);
    int b_kb   = (kb_mode == 3 && n_kb == 2) ? w_has_q : king_bucket((bk ^ 56) ^ b_flip, opp_wing, n_kb, kb_mode);
    int base_feat = use_passers ? 864 : 768;
    int mat_w  = 0;
    int out_nf = nf;

    for (int i = 0; i < nf; i++) {
        int c  = pcs[i] >> 3;
        int pt = (pcs[i] & 7) - 1; /* 0..5 */
        int s  = sqs[i];
        int ws = s ^ w_flip;
        int bs = (s ^ 56) ^ b_flip;
        out->wf[i] = (uint16_t)(w_kb * base_feat + (c * 6 + pt) * 64 + ws);
        out->bf[i] = (uint16_t)(b_kb * base_feat + ((c ^ 1) * 6 + pt) * 64 + bs);
        mat_w += (c == 0) ? MAT_BASE[pt + 1] : -MAT_BASE[pt + 1];
    }

    if (use_passers) {
        uint8_t wp_f[10] = {0}, bp_f[10] = {0};
        for (int i = 0; i < nf; i++) {
            if (pcs[i] == 1) wp_f[(sqs[i] & 7) + 1] |= (uint8_t)(1u << (sqs[i] >> 3));
            else if (pcs[i] == 9) bp_f[(sqs[i] & 7) + 1] |= (uint8_t)(1u << (sqs[i] >> 3));
        }
        for (int i = 0; i < nf; i++) {
            if (pcs[i] == 1) {
                int s = sqs[i], r = s >> 3, f = (s & 7) + 1;
                uint8_t above = (uint8_t)(0xFEu << r);
                if (((bp_f[f - 1] | bp_f[f] | bp_f[f + 1]) & above) == 0 && out_nf < MAX_FEATS) {
                    int ws = s ^ w_flip;
                    int bs = (s ^ 56) ^ b_flip;
                    out->wf[out_nf] = (uint16_t)(w_kb * base_feat + 768 + (ws - 8));
                    out->bf[out_nf] = (uint16_t)(b_kb * base_feat + 768 + 48 + (bs - 8));
                    out_nf++;
                }
            } else if (pcs[i] == 9) {
                int s = sqs[i], r = s >> 3, f = (s & 7) + 1;
                uint8_t below = (uint8_t)((1u << r) - 1u);
                if (((wp_f[f - 1] | wp_f[f] | wp_f[f + 1]) & below) == 0 && out_nf < MAX_FEATS) {
                    int ws = s ^ w_flip;
                    int bs = (s ^ 56) ^ b_flip;
                    out->wf[out_nf] = (uint16_t)(w_kb * base_feat + 768 + 48 + (ws - 8));
                    out->bf[out_nf] = (uint16_t)(b_kb * base_feat + 768 + (bs - 8));
                    out_nf++;
                }
            }
        }
    }

    if (phase > 24) phase = 24;
    out->nf     = (uint8_t)out_nf;
    out->stm    = (uint8_t)stm;
    {
        int pb = PHASE_TO_BKT[phase];
        if (out_oppwing == 1) pb += opp_wing * 8;
        else if (out_oppwing == 2 && pb >= 4 && opp_wing) pb += 4;
        out->bucket = (uint8_t)pb;
    }
    out->mat_w  = (int16_t)mat_w;
    out->target = target;
    out->weight = sample_weight;
    return 1;
}

static uint64_t g_rng = 0x9E3779B97F4A7C15ULL;
static inline uint64_t xorshift64(void)
{
    uint64_t x = g_rng;
    x ^= x >> 12; x ^= x << 25; x ^= x >> 27;
    g_rng = x;
    return x * 0x2545F4914F6CDD1DULL;
}
static inline float randf(void) { return (float)((xorshift64() >> 40) * (1.0 / 16777216.0)); }

typedef struct {
    int n_kb;
    int kb_mode;
    int n_buckets;
    int factorized;
    int H;
    int base_feat; /* 768 or 864 (+96 passed pawns) */
    int n_feat;    /* n_kb * base_feat */
    int use_passers;
    int use_psqt;
    int mirror;
    int mat_skip;
    int bipolar;   /* 1 = Bipolar SCReLU: w1_pos*clamp(x,0,1)^2 + w1_neg*clamp(-x,0,1)^2 */

    float *w0;     /* [n_feat * H] (or delta if factorized) */
    float *w0_sh;  /* [base_feat * H] shared base if factorized */
    float *b0;     /* [H] */
    float *w1;     /* [n_buckets * (bipolar ? 4 : 2) * H] */
    float *b1;     /* [n_buckets] */
    float *psqt;   /* [n_feat * n_buckets] if use_psqt */

    /* Adam moments */
    float *m_w0, *v_w0;
    float *m_w0_sh, *v_w0_sh;
    float *m_b0, *v_b0;
    float *m_w1, *v_w1;
    float *m_b1, *v_b1;
    float *m_psqt, *v_psqt;
} Net;

static void net_init(Net *net, int n_kb, int kb_mode, int n_buckets, int factorized, int H, int use_psqt, int mirror, int mat_skip, int bipolar, int use_passers)
{
    net->n_kb = n_kb;
    net->kb_mode = kb_mode;
    net->n_buckets = n_buckets;
    net->factorized = (factorized && n_kb > 1) ? 1 : 0;
    net->H = H;
    net->use_passers = use_passers;
    net->base_feat = use_passers ? 864 : 768;
    net->n_feat = n_kb * net->base_feat;
    net->use_psqt = use_psqt;
    net->mirror = mirror;
    net->mat_skip = mat_skip;
    net->bipolar = bipolar;

    size_t sz_w0 = (size_t)net->n_feat * H;
    size_t sz_sh = (size_t)net->base_feat * H;
    size_t sz_w1 = (size_t)n_buckets * (bipolar ? 4 : 2) * H;
    size_t sz_pq = (size_t)net->n_feat * n_buckets;

    net->w0 = calloc(sz_w0, sizeof(float));
    net->b0 = calloc(H, sizeof(float));
    net->w1 = calloc(sz_w1, sizeof(float));
    net->b1 = calloc(n_buckets, sizeof(float));
    net->m_w0 = calloc(sz_w0, sizeof(float));
    net->v_w0 = calloc(sz_w0, sizeof(float));
    net->m_b0 = calloc(H, sizeof(float));
    net->v_b0 = calloc(H, sizeof(float));
    net->m_w1 = calloc(sz_w1, sizeof(float));
    net->v_w1 = calloc(sz_w1, sizeof(float));
    net->m_b1 = calloc(n_buckets, sizeof(float));
    net->v_b1 = calloc(n_buckets, sizeof(float));

    if (net->factorized) {
        net->w0_sh   = calloc(sz_sh, sizeof(float));
        net->m_w0_sh = calloc(sz_sh, sizeof(float));
        net->v_w0_sh = calloc(sz_sh, sizeof(float));
    } else {
        net->w0_sh = net->m_w0_sh = net->v_w0_sh = NULL;
    }

    if (use_psqt) {
        net->psqt   = calloc(sz_pq, sizeof(float));
        net->m_psqt = calloc(sz_pq, sizeof(float));
        net->v_psqt = calloc(sz_pq, sizeof(float));
    } else {
        net->psqt = net->m_psqt = net->v_psqt = NULL;
    }

    float s0 = 1.0f / sqrtf(32.0f);
    if (net->factorized) {
        for (size_t i = 0; i < sz_sh; i++) net->w0_sh[i] = (randf() * 2.0f - 1.0f) * s0;
        /* deltas start at 0 so shared base learns immediately! */
    } else {
        for (size_t i = 0; i < sz_w0; i++) net->w0[i] = (randf() * 2.0f - 1.0f) * s0;
    }
    float s1 = 1.0f / sqrtf((float)(2 * H));
    for (size_t i = 0; i < sz_w1; i++) {
        net->w1[i] = (randf() * 2.0f - 1.0f) * s1;
    }
}

static void net_free(Net *net)
{
    free(net->w0); free(net->w0_sh); free(net->b0); free(net->w1); free(net->b1);
    free(net->m_w0); free(net->v_w0); free(net->m_w0_sh); free(net->v_w0_sh);
    free(net->m_b0); free(net->v_b0);
    free(net->m_w1); free(net->v_w1); free(net->m_b1); free(net->v_b1);
    free(net->psqt); free(net->m_psqt); free(net->v_psqt);
}

static inline void adam_step(float *w, float *m, float *v, float g, float lr,
                             float b1, float b2, float bc1, float bc2, float wd, float clamp_lim)
{
    float mv = b1 * (*m) + (1.0f - b1) * g;
    float vv = b2 * (*v) + (1.0f - b2) * g * g;
    *m = mv;
    *v = vv;
    float mhat = mv * bc1;
    float vhat = vv * bc2;
    float nw = (*w) - lr * (mhat / (sqrtf(vhat) + 1e-8f) + wd * (*w));
    if (clamp_lim > 0.0f) {
        if (nw > clamp_lim) nw = clamp_lim;
        else if (nw < -clamp_lim) nw = -clamp_lim;
    }
    *w = nw;
}

static double eval_mse_float(const Net *net, size_t start, size_t end)
{
    double sum_sq = 0.0;
    int H = net->H;
    int use_psqt = net->use_psqt;
    int nb = net->n_buckets;
    int fact = net->factorized;

    #pragma omp parallel for reduction(+:sum_sq) schedule(static)
    for (size_t idx = start; idx < end; idx++) {
        const Position *pos = &g_pos[idx];
        float acc_us[128], acc_th[128];
        const uint16_t *f_us = (pos->stm == 0) ? pos->wf : pos->bf;
        const uint16_t *f_th = (pos->stm == 0) ? pos->bf : pos->wf;
        int nf = pos->nf;
        int bkt = pos->bucket;

        for (int j = 0; j < H; j++) {
            acc_us[j] = net->b0[j];
            acc_th[j] = net->b0[j];
        }
        float pq_out = 0.0f;
        for (int i = 0; i < nf; i++) {
            const float *wu = &net->w0[(size_t)f_us[i] * H];
            const float *wt = &net->w0[(size_t)f_th[i] * H];
            if (fact) {
                const float *su = &net->w0_sh[(size_t)(f_us[i] % net->base_feat) * H];
                const float *st = &net->w0_sh[(size_t)(f_th[i] % net->base_feat) * H];
                for (int j = 0; j < H; j++) {
                    acc_us[j] += wu[j] + su[j];
                    acc_th[j] += wt[j] + st[j];
                }
            } else {
                for (int j = 0; j < H; j++) {
                    acc_us[j] += wu[j];
                    acc_th[j] += wt[j];
                }
            }
            if (use_psqt) {
                pq_out += net->psqt[(size_t)f_us[i] * nb + bkt]
                        - net->psqt[(size_t)f_th[i] * nb + bkt];
            }
        }

        int w1_stride = net->bipolar ? (4 * H) : (2 * H);
        const float *w1_u = &net->w1[(size_t)bkt * w1_stride];
        const float *w1_t = w1_u + H;
        const float *w1_un = w1_u + 2 * H;
        const float *w1_tn = w1_u + 3 * H;
        float out = net->b1[bkt] + 0.5f * pq_out;
        for (int j = 0; j < H; j++) {
            float au = acc_us[j];
            if (au > 0.0f) {
                if (au > 1.0f) au = 1.0f;
                out += w1_u[j] * (au * au);
            } else if (net->bipolar && au < 0.0f) {
                float an = -au;
                if (an > 1.0f) an = 1.0f;
                out += w1_un[j] * (an * an);
            }
            float at = acc_th[j];
            if (at > 0.0f) {
                if (at > 1.0f) at = 1.0f;
                out += w1_t[j] * (at * at);
            } else if (net->bipolar && at < 0.0f) {
                float an = -at;
                if (an > 1.0f) an = 1.0f;
                out += w1_tn[j] * (an * an);
            }
        }

        double cp_w = (double)out * EVAL_SCALE;
        if (pos->stm == 1) cp_w = -cp_w;
        if (net->mat_skip) cp_w += (double)pos->mat_w;
        double sig = 1.0 / (1.0 + exp(-K_SIG * cp_w));
        double d = sig - (double)pos->target;
        sum_sq += d * d;
    }
    return sum_sq / (double)(end - start);
}

static inline float net_w0_eff(const Net *net, int feat, int j)
{
    float v = net->w0[(size_t)feat * net->H + j];
    if (net->factorized) v += net->w0_sh[(size_t)(feat % net->base_feat) * net->H + j];
    return v;
}

/* Exact 68000 integer + RAM-LUT quantized MSE verification! */
static double eval_mse_quant(const Net *net, size_t start, size_t end, int w0_bits)
{
    int H = net->H;
    int n_feat = net->n_feat;
    int nb = net->n_buckets;
    int bip = net->bipolar;
    int lut_row = bip ? 128 : 64;
    int max_q = (1 << (w0_bits - 1)) - 1;
    int8_t *qw0 = malloc((size_t)n_feat * H);
    int16_t *qb0 = malloc((size_t)H * sizeof(int16_t));
    int16_t *lut = malloc((size_t)nb * 2 * H * lut_row * sizeof(int16_t));
    int16_t *qb1 = malloc((size_t)nb * sizeof(int16_t));
    int16_t *qpsqt = net->use_psqt ? malloc((size_t)n_feat * nb * sizeof(int16_t)) : NULL;

    /* Quantize merged L0 to int8_t with scale QA=64 (optionally clipped to w0_bits) */
    for (int f = 0; f < n_feat; f++) {
        for (int j = 0; j < H; j++) {
            int q = (int)lrintf(net_w0_eff(net, f, j) * QA);
            if (q > max_q) q = max_q;
            if (q < -max_q) q = -max_q;
            qw0[(size_t)f * H + j] = (int8_t)q;
        }
    }
    for (int j = 0; j < H; j++) {
        int q = (int)lrintf(net->b0[j] * QA);
        if (q > 30000) q = 30000;
        if (q < -30000) q = -30000;
        qb0[j] = (int16_t)q;
    }
    /* Quantize output weights into 68000 RAM-LUT directly in 1/16th centipawn units! */
    int w1_stride = bip ? (4 * H) : (2 * H);
    for (int b = 0; b < nb; b++) {
        qb1[b] = (int16_t)lrintf(net->b1[b] * EVAL_SCALE * 16.0f);
        for (int n = 0; n < 2 * H; n++) {
            float wp = net->w1[(size_t)b * w1_stride + n];
            float wn = bip ? net->w1[(size_t)b * w1_stride + 2 * H + n] : 0.0f;
            int16_t *row = &lut[((size_t)b * 2 * H + n) * lut_row];
            if (!bip) {
                for (int q = 0; q < 64; q++) {
                    float a = (float)q / (float)QA;
                    int iv = (int)lrintf(wp * (a * a) * EVAL_SCALE * 16.0f);
                    if (iv > 30000) iv = 30000;
                    if (iv < -30000) iv = -30000;
                    row[q] = (int16_t)iv;
                }
            } else {
                /* Centered 128-entry LUT: index q + 64 for q in [-64..+63] */
                for (int q = -64; q < 64; q++) {
                    int qc = (q < -63) ? -63 : q;
                    float a = (float)abs(qc) / (float)QA;
                    float w = (qc >= 0) ? wp : wn;
                    int iv = (int)lrintf(w * (a * a) * EVAL_SCALE * 16.0f);
                    if (iv > 30000) iv = 30000;
                    if (iv < -30000) iv = -30000;
                    row[q + 64] = (int16_t)iv;
                }
            }
        }
    }
    if (net->use_psqt) {
        for (size_t i = 0; i < (size_t)n_feat * nb; i++) {
            int iv = (int)lrintf(net->psqt[i] * 0.5f * EVAL_SCALE * 16.0f);
            if (iv > 30000) iv = 30000;
            if (iv < -30000) iv = -30000;
            qpsqt[i] = (int16_t)iv;
        }
    }

    double sum_sq = 0.0;
    #pragma omp parallel for reduction(+:sum_sq) schedule(static)
    for (size_t idx = start; idx < end; idx++) {
        const Position *pos = &g_pos[idx];
        int16_t acc_us[128], acc_th[128];
        const uint16_t *f_us = (pos->stm == 0) ? pos->wf : pos->bf;
        const uint16_t *f_th = (pos->stm == 0) ? pos->bf : pos->wf;
        int nf = pos->nf;
        int bkt = pos->bucket;

        for (int j = 0; j < H; j++) {
            acc_us[j] = qb0[j];
            acc_th[j] = qb0[j];
        }
        int32_t sum = qb1[bkt];
        for (int i = 0; i < nf; i++) {
            const int8_t *wu = &qw0[(size_t)f_us[i] * H];
            const int8_t *wt = &qw0[(size_t)f_th[i] * H];
            for (int j = 0; j < H; j++) {
                acc_us[j] += wu[j];
                acc_th[j] += wt[j];
            }
            if (qpsqt) {
                sum += qpsqt[(size_t)f_us[i] * nb + bkt]
                     - qpsqt[(size_t)f_th[i] * nb + bkt];
            }
        }
        const int16_t *lut_u = &lut[(size_t)bkt * 2 * H * lut_row];
        const int16_t *lut_t = lut_u + (size_t)H * lut_row;
        if (!bip) {
            for (int j = 0; j < H; j++) {
                int16_t au = acc_us[j];
                if (au > 0) {
                    if (au > QA_MAX) au = QA_MAX;
                    sum += lut_u[j * 64 + au];
                }
                int16_t at = acc_th[j];
                if (at > 0) {
                    if (at > QA_MAX) at = QA_MAX;
                    sum += lut_t[j * 64 + at];
                }
            }
        } else {
            for (int j = 0; j < H; j++) {
                int16_t au = acc_us[j];
                if (au > QA_MAX) au = QA_MAX;
                else if (au < -QA_MAX) au = -QA_MAX;
                sum += lut_u[j * 128 + 64 + au];

                int16_t at = acc_th[j];
                if (at > QA_MAX) at = QA_MAX;
                else if (at < -QA_MAX) at = -QA_MAX;
                sum += lut_t[j * 128 + 64 + at];
            }
        }
        int32_t cp = sum >> 4;
        double cp_w = (double)((pos->stm == 0) ? cp : -cp);
        if (net->mat_skip) cp_w += (double)pos->mat_w;
        double sig = 1.0 / (1.0 + exp(-K_SIG * cp_w));
        double d = sig - (double)pos->target;
        sum_sq += d * d;
    }

    free(qw0); free(qb0); free(lut); free(qb1); free(qpsqt);
    return sum_sq / (double)(end - start);
}

/* Estimate compressed size using simple per-symbol Shannon entropy (bits) of quantized int8 L0 weights */
static double estimate_entropy_bytes(const Net *net, int w0_bits)
{
    size_t counts[256] = {0};
    int H = net->H;
    int max_q = (1 << (w0_bits - 1)) - 1;
    size_t total = 0;
    for (int kb = 0; kb < net->n_kb; kb++) {
        for (int pc = 0; pc < 12; pc++) {
            int pt = pc % 6;
            for (int sq = 0; sq < 64; sq++) {
                if (pt == 0 && (sq < 8 || sq >= 56)) continue; /* pawns never on rank 1/8 */
                int f = kb * net->base_feat + pc * 64 + sq;
                for (int j = 0; j < H; j++) {
                    int q = (int)lrintf(net_w0_eff(net, f, j) * QA);
                    if (q > max_q) q = max_q;
                    if (q < -max_q) q = -max_q;
                    counts[(uint8_t)(int8_t)q]++;
                    total++;
                }
            }
        }
        if (net->use_passers) {
            for (int pf = 0; pf < 96; pf++) {
                int f = kb * net->base_feat + 768 + pf;
                for (int j = 0; j < H; j++) {
                    int q = (int)lrintf(net_w0_eff(net, f, j) * QA);
                    if (q > max_q) q = max_q;
                    if (q < -max_q) q = -max_q;
                    counts[(uint8_t)(int8_t)q]++;
                    total++;
                }
            }
        }
    }
    double bits = 0.0;
    for (int i = 0; i < 256; i++) {
        if (counts[i] > 0) {
            double p = (double)counts[i] / (double)total;
            bits -= (double)counts[i] * log2(p);
        }
    }
    return bits / 8.0;
}

static void save_model_bin(const Net *net, const char *path)
{
    FILE *fp = fopen(path, "wb");
    if (!fp) { perror("fopen"); return; }
    /* Header: magic, n_kb, H, use_psqt (or flags), mirror;
     * Keep magic 0x484E4E33 for standard 8-bucket models, use 0x484E4E34 for extended (kb_mode/n_buckets) */
    int nb = net->n_buckets;
    int w1_stride = net->bipolar ? (4 * net->H) : (2 * net->H);
    if (net->use_passers || net->kb_mode == 3) {
        int32_t hdr[8] = { 0x484E4E37, net->n_kb, net->H, net->use_psqt, net->mirror, net->kb_mode, nb, net->use_passers };
        fwrite(hdr, sizeof(int32_t), 8, fp);
    } else if (net->bipolar) {
        int32_t hdr[7] = { 0x484E4E35, net->n_kb, net->H, net->use_psqt, net->mirror, net->kb_mode, nb };
        fwrite(hdr, sizeof(int32_t), 7, fp);
    } else if (net->kb_mode == 0 && nb == 8) {
        int32_t hdr[5] = { 0x484E4E33, net->n_kb, net->H, net->use_psqt, net->mirror };
        fwrite(hdr, sizeof(int32_t), 5, fp);
    } else {
        int32_t hdr[7] = { 0x484E4E34, net->n_kb, net->H, net->use_psqt, net->mirror, net->kb_mode, nb };
        fwrite(hdr, sizeof(int32_t), 7, fp);
    }
    if (net->factorized) {
        size_t sz = (size_t)net->n_feat * net->H;
        float *merged = malloc(sz * sizeof(float));
        const float w0_clamp = 127.0f / (float)QA;
        for (int f = 0; f < net->n_feat; f++) {
            for (int j = 0; j < net->H; j++) {
                float v = net_w0_eff(net, f, j);
                if (v > w0_clamp) v = w0_clamp;
                else if (v < -w0_clamp) v = -w0_clamp;
                merged[(size_t)f * net->H + j] = v;
            }
        }
        fwrite(merged, sizeof(float), sz, fp);
        free(merged);
    } else {
        fwrite(net->w0, sizeof(float), (size_t)net->n_feat * net->H, fp);
    }
    fwrite(net->b0, sizeof(float), net->H, fp);
    fwrite(net->w1, sizeof(float), (size_t)nb * w1_stride, fp);
    fwrite(net->b1, sizeof(float), nb, fp);
    if (net->use_psqt) {
        fwrite(net->psqt, sizeof(float), (size_t)net->n_feat * nb, fp);
    }
    fclose(fp);
    printf("Saved float model to %s\n", path);
}

int main(int argc, char **argv)
{
    const char *data_path = "heracles/tuner/data/patricia_1400k_d4.epd";
    const char *extra_paths[8];
    float extra_weights[8];
    int n_extra = 0;
    const char *save_path = NULL;
    float extra_weight = 1.0f;
    int H = 64;
    int n_kb = 1;
    int kb_mode = 0;
    int factorized = 0;
    int out_oppwing = 0;
    int mirror = 1;
    int use_psqt = 0;
    int mat_skip = 0;
    int bipolar = 0;
    int use_passers = 0;
    int epochs = 30;
    int qat_epochs = 0;
    int batch_size = 8192;
    float lr_init = 0.004f;
    float lr_min  = 0.0002f;
    float wd      = 1e-4f;

    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--data") && i + 1 < argc) data_path = argv[++i];
        else if (!strcmp(argv[i], "--extra") && i + 1 < argc && n_extra < 8) {
            extra_paths[n_extra] = argv[++i];
            extra_weights[n_extra] = extra_weight;
            n_extra++;
        }
        else if (!strcmp(argv[i], "--extra-w") && i + 2 < argc && n_extra < 8) {
            extra_paths[n_extra] = argv[++i];
            extra_weights[n_extra] = (float)atof(argv[++i]);
            n_extra++;
        }
        else if (!strcmp(argv[i], "--extra-weight") && i + 1 < argc) {
            extra_weight = (float)atof(argv[++i]);
            if (n_extra > 0) extra_weights[n_extra - 1] = extra_weight;
        }
        else if (!strcmp(argv[i], "--save") && i + 1 < argc) save_path = argv[++i];
        else if (!strcmp(argv[i], "--H") && i + 1 < argc) H = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--kb") && i + 1 < argc) n_kb = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--kb-mode") && i + 1 < argc) kb_mode = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--fact")) factorized = 1;
        else if (!strcmp(argv[i], "--out-oppwing")) out_oppwing = 1;
        else if (!strcmp(argv[i], "--out-mg-opp")) out_oppwing = 2;
        else if (!strcmp(argv[i], "--nomirror")) mirror = 0;
        else if (!strcmp(argv[i], "--psqt")) use_psqt = 1;
        else if (!strcmp(argv[i], "--matskip")) mat_skip = 1;
        else if (!strcmp(argv[i], "--bipolar")) bipolar = 1;
        else if (!strcmp(argv[i], "--passers")) use_passers = 1;
        else if (!strcmp(argv[i], "--qexperts")) { n_kb = 2; kb_mode = 3; factorized = 1; }
        else if (!strcmp(argv[i], "--epochs") && i + 1 < argc) epochs = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--qat") && i + 1 < argc) qat_epochs = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--batch") && i + 1 < argc) batch_size = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--lr") && i + 1 < argc) lr_init = (float)atof(argv[++i]);
        else if (!strcmp(argv[i], "--wd") && i + 1 < argc) wd = (float)atof(argv[++i]);
    }
    int n_buckets = (out_oppwing == 1) ? 16 : (out_oppwing == 2 ? 12 : 8);

    printf("68K-NNUE Trainer: K=%d(m=%d,fact=%d) H=%d B=%d bip=%d pass=%d mirror=%d psqt=%d matskip=%d epochs=%d(qat=%d) batch=%d lr=%.4f\n",
           n_kb, kb_mode, factorized, H, n_buckets, bipolar, use_passers, mirror, use_psqt, mat_skip, epochs, qat_epochs, batch_size, lr_init);

    FILE *fp = fopen(data_path, "r");
    if (!fp) { perror("open data"); return 1; }
    size_t cap = 6000000;
    g_pos = malloc(cap * sizeof(Position));
    char line[512];
    while (fgets(line, sizeof(line), fp)) {
        if (g_npos >= cap) {
            cap *= 2;
            g_pos = realloc(g_pos, cap * sizeof(Position));
        }
        if (parse_epd_line(line, &g_pos[g_npos], mirror, n_kb, kb_mode, out_oppwing, use_passers, 1.0f)) {
            g_npos++;
        }
    }
    fclose(fp);
    printf("Loaded base %s: %zu positions\n", data_path, g_npos);

    for (int ei = 0; ei < n_extra; ei++) {
        size_t before = g_npos;
        FILE *efp = fopen(extra_paths[ei], "r");
        if (!efp) { perror("open extra"); return 1; }
        while (fgets(line, sizeof(line), efp)) {
            if (g_npos >= cap) {
                cap *= 2;
                g_pos = realloc(g_pos, cap * sizeof(Position));
            }
            if (parse_epd_line(line, &g_pos[g_npos], mirror, n_kb, kb_mode, out_oppwing, use_passers, extra_weights[ei])) {
                g_npos++;
            }
        }
        fclose(efp);
        printf("Loaded extra %s (w=%.2f): +%zu -> %zu total\n",
               extra_paths[ei], extra_weights[ei], g_npos - before, g_npos);
    }

    /* Shuffle positions deterministically (same 95%/5% train/val split) */
    g_rng = 0x123456789ABCDEF0ULL;
    for (size_t i = g_npos - 1; i > 0; i--) {
        size_t j = (size_t)(xorshift64() % (i + 1));
        Position tmp = g_pos[i]; g_pos[i] = g_pos[j]; g_pos[j] = tmp;
    }
    g_ntrain = (size_t)(g_npos * 0.95);
    printf("Loaded %zu positions (train=%zu, val=%zu)\n", g_npos, g_ntrain, g_npos - g_ntrain);

    Net net;
    net_init(&net, n_kb, kb_mode, n_buckets, factorized, H, use_psqt, mirror, mat_skip, bipolar, use_passers);

    int n_threads = omp_get_max_threads();
    size_t sz_w0 = (size_t)net.n_feat * H;
    size_t sz_sh = (size_t)net.base_feat * H;
    size_t sz_w1 = (size_t)n_buckets * (bipolar ? 4 : 2) * H;
    size_t sz_pq = (size_t)net.n_feat * n_buckets;

    float **tg_w0 = malloc((size_t)n_threads * sizeof(float *));
    float **tg_sh = malloc((size_t)n_threads * sizeof(float *));
    float **tg_b0 = malloc((size_t)n_threads * sizeof(float *));
    float **tg_w1 = malloc((size_t)n_threads * sizeof(float *));
    float **tg_b1 = malloc((size_t)n_threads * sizeof(float *));
    float **tg_pq = malloc((size_t)n_threads * sizeof(float *));
    for (int t = 0; t < n_threads; t++) {
        tg_w0[t] = calloc(sz_w0, sizeof(float));
        tg_sh[t] = net.factorized ? calloc(sz_sh, sizeof(float)) : NULL;
        tg_b0[t] = calloc(H, sizeof(float));
        tg_w1[t] = calloc(sz_w1, sizeof(float));
        tg_b1[t] = calloc(n_buckets, sizeof(float));
        tg_pq[t] = use_psqt ? calloc(sz_pq, sizeof(float)) : NULL;
    }

    size_t *order = malloc(g_ntrain * sizeof(size_t));
    for (size_t i = 0; i < g_ntrain; i++) order[i] = i;

    int step = 0;
    double t0 = omp_get_wtime();
    const float w0_clamp = 127.0f / (float)QA; /* 1.984375 -> exact int8_t! */
    const float k_scale = (float)(K_SIG * EVAL_SCALE);

    float *q_w0_buf = malloc(sz_w0 * sizeof(float));
    float *q_b0_buf = malloc((size_t)H * sizeof(float));

    for (int ep = 1; ep <= epochs; ep++) {
        int use_qat = (qat_epochs > 0 && ep > epochs - qat_epochs && !net.factorized);
        /* Shuffle training order */
        for (size_t i = g_ntrain - 1; i > 0; i--) {
            size_t j = (size_t)(xorshift64() % (i + 1));
            size_t tmp = order[i]; order[i] = order[j]; order[j] = tmp;
        }

        /* Cosine LR schedule */
        float progress = (float)(ep - 1) / (float)(epochs > 1 ? epochs - 1 : 1);
        float lr = lr_min + 0.5f * (lr_init - lr_min) * (1.0f + cosf(3.14159265f * progress));

        double ep_loss = 0.0;
        for (size_t bstart = 0; bstart < g_ntrain; bstart += (size_t)batch_size) {
            size_t bend = bstart + (size_t)batch_size;
            if (bend > g_ntrain) bend = g_ntrain;
            float inv_bs = 1.0f / (float)(bend - bstart);

            const float *fw_w0 = net.w0;
            const float *fw_b0 = net.b0;
            if (use_qat) {
                const float inv_qa = 1.0f / (float)QA;
                for (size_t i = 0; i < sz_w0; i++) q_w0_buf[i] = roundf(net.w0[i] * (float)QA) * inv_qa;
                for (int j = 0; j < H; j++) q_b0_buf[j] = roundf(net.b0[j] * (float)QA) * inv_qa;
                fw_w0 = q_w0_buf;
                fw_b0 = q_b0_buf;
            }

            #pragma omp parallel reduction(+:ep_loss)
            {
                int tid = omp_get_thread_num();
                float *gw0 = tg_w0[tid];
                float *gsh = tg_sh[tid];
                float *gb0 = tg_b0[tid];
                float *gw1 = tg_w1[tid];
                float *gb1 = tg_b1[tid];
                float *gpq = tg_pq[tid];
                memset(gw0, 0, sz_w0 * sizeof(float));
                if (net.factorized) memset(gsh, 0, sz_sh * sizeof(float));
                memset(gb0, 0, (size_t)H * sizeof(float));
                memset(gw1, 0, sz_w1 * sizeof(float));
                memset(gb1, 0, (size_t)n_buckets * sizeof(float));
                if (use_psqt) memset(gpq, 0, sz_pq * sizeof(float));

                #pragma omp for schedule(static)
                for (size_t bi = bstart; bi < bend; bi++) {
                    const Position *pos = &g_pos[order[bi]];
                    float acc_us[128], acc_th[128];
                    const uint16_t *f_us = (pos->stm == 0) ? pos->wf : pos->bf;
                    const uint16_t *f_th = (pos->stm == 0) ? pos->bf : pos->wf;
                    int nf = pos->nf;
                    int bkt = pos->bucket;

                    for (int j = 0; j < H; j++) {
                        acc_us[j] = fw_b0[j];
                        acc_th[j] = fw_b0[j];
                    }
                    float pq_out = 0.0f;
                    for (int i = 0; i < nf; i++) {
                        const float *wu = &fw_w0[(size_t)f_us[i] * H];
                        const float *wt = &fw_w0[(size_t)f_th[i] * H];
                        if (net.factorized) {
                            const float *su = &net.w0_sh[(size_t)(f_us[i] % net.base_feat) * H];
                            const float *st = &net.w0_sh[(size_t)(f_th[i] % net.base_feat) * H];
                            for (int j = 0; j < H; j++) {
                                acc_us[j] += wu[j] + su[j];
                                acc_th[j] += wt[j] + st[j];
                            }
                        } else {
                            for (int j = 0; j < H; j++) {
                                acc_us[j] += wu[j];
                                acc_th[j] += wt[j];
                            }
                        }
                        if (use_psqt) {
                            pq_out += net.psqt[(size_t)f_us[i] * n_buckets + bkt]
                                    - net.psqt[(size_t)f_th[i] * n_buckets + bkt];
                        }
                    }

                    int w1_stride = bipolar ? (4 * H) : (2 * H);
                    const float *w1_u  = &net.w1[(size_t)bkt * w1_stride];
                    const float *w1_t  = w1_u + H;
                    const float *w1_un = w1_u + 2 * H;
                    const float *w1_tn = w1_u + 3 * H;
                    float out = net.b1[bkt] + 0.5f * pq_out;
                    float au_c[128], at_c[128];
                    if (!bipolar) {
                        for (int j = 0; j < H; j++) {
                            float au = acc_us[j];
                            if (au <= 0.0f) au = 0.0f;
                            else if (au >= 1.0f) au = 1.0f;
                            au_c[j] = au;
                            out += w1_u[j] * (au * au);

                            float at = acc_th[j];
                            if (at <= 0.0f) at = 0.0f;
                            else if (at >= 1.0f) at = 1.0f;
                            at_c[j] = at;
                            out += w1_t[j] * (at * at);
                        }
                    } else {
                        for (int j = 0; j < H; j++) {
                            float au = acc_us[j];
                            if (au > 1.0f) au = 1.0f;
                            else if (au < -1.0f) au = -1.0f;
                            au_c[j] = au;
                            out += ((au >= 0.0f) ? w1_u[j] : w1_un[j]) * (au * au);

                            float at = acc_th[j];
                            if (at > 1.0f) at = 1.0f;
                            else if (at < -1.0f) at = -1.0f;
                            at_c[j] = at;
                            out += ((at >= 0.0f) ? w1_t[j] : w1_tn[j]) * (at * at);
                        }
                    }

                    float out_w = (pos->stm == 0) ? out : -out;
                    if (mat_skip) out_w += (float)pos->mat_w * (1.0f / EVAL_SCALE);
                    float sig = 1.0f / (1.0f + expf(-k_scale * out_w));
                    float diff = sig - pos->target;
                    ep_loss += (double)(diff * diff);

                    /* d(loss)/d(out) = 2 * weight * diff * sig * (1 - sig) * k_scale * sgn */
                    float d_out = 2.0f * pos->weight * diff * sig * (1.0f - sig) * k_scale;
                    if (pos->stm == 1) d_out = -d_out;

                    gb1[bkt] += d_out;
                    float *gw1_u  = &gw1[(size_t)bkt * w1_stride];
                    float *gw1_t  = gw1_u + H;
                    float *gw1_un = gw1_u + 2 * H;
                    float *gw1_tn = gw1_u + 3 * H;
                    float d_au[128], d_at[128];
                    if (!bipolar) {
                        for (int j = 0; j < H; j++) {
                            float au = au_c[j];
                            gw1_u[j] += d_out * (au * au);
                            d_au[j] = (au > 0.0f && au < 1.0f) ? (d_out * w1_u[j] * 2.0f * au) : 0.0f;

                            float at = at_c[j];
                            gw1_t[j] += d_out * (at * at);
                            d_at[j] = (at > 0.0f && at < 1.0f) ? (d_out * w1_t[j] * 2.0f * at) : 0.0f;

                            gb0[j] += d_au[j] + d_at[j];
                        }
                    } else {
                        for (int j = 0; j < H; j++) {
                            float au = au_c[j];
                            if (au >= 0.0f) {
                                gw1_u[j] += d_out * (au * au);
                                d_au[j] = (au > 0.0f && au < 1.0f) ? (d_out * w1_u[j] * 2.0f * au) : 0.0f;
                            } else {
                                gw1_un[j] += d_out * (au * au);
                                d_au[j] = (au > -1.0f) ? (d_out * w1_un[j] * 2.0f * au) : 0.0f;
                            }

                            float at = at_c[j];
                            if (at >= 0.0f) {
                                gw1_t[j] += d_out * (at * at);
                                d_at[j] = (at > 0.0f && at < 1.0f) ? (d_out * w1_t[j] * 2.0f * at) : 0.0f;
                            } else {
                                gw1_tn[j] += d_out * (at * at);
                                d_at[j] = (at > -1.0f) ? (d_out * w1_tn[j] * 2.0f * at) : 0.0f;
                            }

                            gb0[j] += d_au[j] + d_at[j];
                        }
                    }
                    float d_pq = 0.5f * d_out;
                    for (int i = 0; i < nf; i++) {
                        float *gwu = &gw0[(size_t)f_us[i] * H];
                        float *gwt = &gw0[(size_t)f_th[i] * H];
                        for (int j = 0; j < H; j++) {
                            gwu[j] += d_au[j];
                            gwt[j] += d_at[j];
                        }
                        if (net.factorized) {
                            float *gsu = &gsh[(size_t)(f_us[i] % net.base_feat) * H];
                            float *gst = &gsh[(size_t)(f_th[i] % net.base_feat) * H];
                            for (int j = 0; j < H; j++) {
                                gsu[j] += d_au[j];
                                gst[j] += d_at[j];
                            }
                        }
                        if (use_psqt) {
                            gpq[(size_t)f_us[i] * n_buckets + bkt] += d_pq;
                            gpq[(size_t)f_th[i] * n_buckets + bkt] -= d_pq;
                        }
                    }
                }
            }

            /* Reduce gradients & Adam update */
            step++;
            float b1 = 0.9f, b2 = 0.999f;
            float bc1 = 1.0f / (1.0f - powf(b1, (float)step));
            float bc2 = 1.0f / (1.0f - powf(b2, (float)step));

            #pragma omp parallel for schedule(static)
            for (size_t i = 0; i < sz_w0; i++) {
                float g = 0.0f;
                for (int t = 0; t < n_threads; t++) g += tg_w0[t][i];
                if (g != 0.0f || net.m_w0[i] != 0.0f) {
                    float wd_eff = net.factorized ? (wd * 3.0f) : wd;
                    adam_step(&net.w0[i], &net.m_w0[i], &net.v_w0[i], g * inv_bs, lr, b1, b2, bc1, bc2, wd_eff, w0_clamp);
                }
            }
            if (net.factorized) {
                #pragma omp parallel for schedule(static)
                for (size_t i = 0; i < sz_sh; i++) {
                    float g = 0.0f;
                    for (int t = 0; t < n_threads; t++) g += tg_sh[t][i];
                    if (g != 0.0f || net.m_w0_sh[i] != 0.0f) {
                        adam_step(&net.w0_sh[i], &net.m_w0_sh[i], &net.v_w0_sh[i], g * inv_bs, lr, b1, b2, bc1, bc2, wd, w0_clamp);
                    }
                }
            }
            for (int j = 0; j < H; j++) {
                float g = 0.0f;
                for (int t = 0; t < n_threads; t++) g += tg_b0[t][j];
                adam_step(&net.b0[j], &net.m_b0[j], &net.v_b0[j], g * inv_bs, lr, b1, b2, bc1, bc2, 0.0f, 4.0f);
            }
            for (size_t i = 0; i < sz_w1; i++) {
                float g = 0.0f;
                for (int t = 0; t < n_threads; t++) g += tg_w1[t][i];
                adam_step(&net.w1[i], &net.m_w1[i], &net.v_w1[i], g * inv_bs, lr, b1, b2, bc1, bc2, wd, 4.0f);
            }
            for (int b = 0; b < n_buckets; b++) {
                float g = 0.0f;
                for (int t = 0; t < n_threads; t++) g += tg_b1[t][b];
                adam_step(&net.b1[b], &net.m_b1[b], &net.v_b1[b], g * inv_bs, lr, b1, b2, bc1, bc2, 0.0f, 4.0f);
            }
            if (use_psqt) {
                #pragma omp parallel for schedule(static)
                for (size_t i = 0; i < sz_pq; i++) {
                    float g = 0.0f;
                    for (int t = 0; t < n_threads; t++) g += tg_pq[t][i];
                    if (g != 0.0f || net.m_psqt[i] != 0.0f) {
                        adam_step(&net.psqt[i], &net.m_psqt[i], &net.v_psqt[i], g * inv_bs, lr, b1, b2, bc1, bc2, 0.0f, 4.0f);
                    }
                }
            }
        }

        if (ep == 1 || ep % 5 == 0 || ep == epochs) {
            double val_mse = eval_mse_float(&net, g_ntrain, g_npos);
            printf("Epoch %2d/%d | lr=%.5f | train=%.6f | val=%.6f | %.1fs\n",
                   ep, epochs, lr, ep_loss / (double)g_ntrain, val_mse, omp_get_wtime() - t0);
            fflush(stdout);
        }
    }

    double val_f  = eval_mse_float(&net, g_ntrain, g_npos);
    double val_q8 = eval_mse_quant(&net, g_ntrain, g_npos, 8);
    double val_q7 = eval_mse_quant(&net, g_ntrain, g_npos, 7);
    double val_q6 = eval_mse_quant(&net, g_ntrain, g_npos, 6);
    double ent8   = estimate_entropy_bytes(&net, 8);
    double ent7   = estimate_entropy_bytes(&net, 7);
    double ent6   = estimate_entropy_bytes(&net, 6);

    printf("\n=== SUMMARY (K=%d H=%d mirror=%d psqt=%d) ===\n", n_kb, H, mirror, use_psqt);
    printf("  Float val MSE:     %.6f\n", val_f);
    printf("  8-bit LUT val MSE: %.6f  (L0 entropy ~ %.1f KB, raw %.1f KB)\n",
           val_q8, ent8 / 1024.0, (double)(n_kb * 736 * H) / 1024.0);
    printf("  7-bit LUT val MSE: %.6f  (L0 entropy ~ %.1f KB)\n", val_q7, ent7 / 1024.0);
    printf("  6-bit LUT val MSE: %.6f  (L0 entropy ~ %.1f KB)\n", val_q6, ent6 / 1024.0);

    if (save_path) save_model_bin(&net, save_path);

    for (int t = 0; t < n_threads; t++) {
        free(tg_w0[t]); free(tg_sh[t]); free(tg_b0[t]); free(tg_w1[t]); free(tg_b1[t]); free(tg_pq[t]);
    }
    free(tg_w0); free(tg_sh); free(tg_b0); free(tg_w1); free(tg_b1); free(tg_pq);
    free(q_w0_buf); free(q_b0_buf);
    free(order);
    net_free(&net);
    free(g_pos);
    return 0;
}
