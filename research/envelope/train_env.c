/* Fast OpenMP AVX2 trainer for all conventional ROM-floppy baseline architectures (M0..M5). */
#include <math.h>
#include <omp.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <process.h>
#else
#include <unistd.h>
#endif

#include "env_format.h"
#include "env_arch.h"

/* Target scale: SF19 (sf_v/3.5) * 0.75 matches Heracles 3.6 piece values [112,364,383,560,1084]
 * within 2% and matches Heracles 3.6's search margins & b->mat skip connection cleanly!
 * KS_MAIN = ln(10)/550 matches Heracles 3.6 train40.c (KS/1.57 * soft=1.14) on engine cp. */
static const double SF_TO_H = 0.75;
static const double KS = 0.004186518351;      /* ln(10) / 550 */
static const double KS_WIDE = 0.001439115683; /* ln(10) / 1600 */

typedef struct {
    uint16_t fv[2][96];
    uint8_t  nfv[2];
    uint8_t  stm, bkt, split, src;
    int16_t  mat, sf_eval, h_eval;
    float    t;      /* sigmoid(KS * sf_eval) */
    float    t_wide; /* sigmoid(KS_WIDE * sf_eval) prevents cp blowup on >600 cp boards */
} TrainItem;

/* Packed parameter layout for Adam (w0 separate because dynamic size) */
typedef struct {
    float *w0;
    float b0[ENV_MAX_H];
    float w1[ENV_NB][2][ENV_MAX_H];
    float u1[ENV_NB][2][ENV_MAX_H];
    float h1[ENV_NB][2][ENV_MAX_H];
    float b1[ENV_NB];
    float w2[2][ENV_MAX_H][ENV_L2];
    float b2[ENV_L2];
    float w2_out[ENV_NB][2 * ENV_L2];
    float w3[ENV_NB][2 * ENV_L2][ENV_L3];
    float b3[ENV_NB][ENV_L3];
    float w3_out[ENV_NB][2 * ENV_L3];
} Params;

static size_t tail_floats(void) {
    return (sizeof(Params) - sizeof(float *)) / sizeof(float);
}

static void params_alloc(Params *p, size_t w0_n) {
    memset(p, 0, sizeof(*p));
    p->w0 = (float *)calloc(w0_n, sizeof(float));
}
static void params_zero(Params *p, size_t w0_n) {
    memset(p->w0, 0, w0_n * sizeof(float));
    memset(&p->b0, 0, sizeof(Params) - sizeof(float *));
}
static void params_free(Params *p) { free(p->w0); p->w0 = NULL; }

static uint64_t rng_s = 0x9E3779B97F4A7C15ULL;
static inline uint64_t xs64(void) {
    uint64_t x = rng_s;
    x ^= x >> 12; x ^= x << 25; x ^= x >> 27;
    rng_s = x;
    return x * 0x2545F4914F6CDD1DULL;
}
static inline float randf(void) { return (float)((xs64() >> 40) * (1.0 / 16777216.0)); }

static void params_to_net(const Params *p, EnvNet *n) {
    size_t w0_n = (size_t)n->in_dim * (size_t)n->H;
    memcpy(n->w0, p->w0, w0_n * sizeof(float));
    memcpy(n->b0, p->b0, sizeof(n->b0));
    memcpy(n->w1, p->w1, sizeof(n->w1));
    memcpy(n->u1, p->u1, sizeof(n->u1));
    memcpy(n->h1, p->h1, sizeof(n->h1));
    memcpy(n->b1, p->b1, sizeof(n->b1));
    memcpy(n->w2, p->w2, sizeof(n->w2));
    memcpy(n->b2, p->b2, sizeof(n->b2));
    memcpy(n->w2_out, p->w2_out, sizeof(n->w2_out));
    memcpy(n->w3, p->w3, sizeof(n->w3));
    memcpy(n->b3, p->b3, sizeof(n->b3));
    memcpy(n->w3_out, p->w3_out, sizeof(n->w3_out));
}

static float eval_item(
    const Params *p, const TrainItem *q, int H, int head_type, int qat_l1, int qat_w0,
    float a[2][ENV_MAX_H], float h2[ENV_L2], float z2[2 * ENV_L2], float h3[ENV_L3], int *out_act
) {
    int act = 0;
    for (int v = 0; v < 2; ++v) {
        if (qat_w0) {
            for (int j = 0; j < H; ++j) a[v][j] = rintf(p->b0[j] * 128.0f) * (1.0f / 128.0f);
        } else {
            memcpy(a[v], p->b0, (size_t)H * sizeof(float));
        }
        int nf = q->nfv[v];
        const uint16_t *idx = q->fv[v];
        for (int i = 0; i < nf; ++i) {
            const float *row = p->w0 + (size_t)idx[i] * (size_t)H;
            if (qat_w0) {
                for (int j = 0; j < H; ++j) a[v][j] += env_cbq(row[j]);
            } else {
                for (int j = 0; j < H; ++j) a[v][j] += row[j];
            }
        }
        for (int j = 0; j < H; ++j) {
            float x = a[v][j];
            if (x < 0.0f) x = 0.0f;
            else if (x > 1.0f) x = 1.0f;
            a[v][j] = x;
            if (x > 0.0f) ++act;
        }
    }
    if (out_act) *out_act = act;

    int us = q->stm, th = us ^ 1, b = q->bkt;
    float o = p->b1[b];
    const float *wu = p->w1[b][0], *wt = p->w1[b][1];
    const float *uu = p->u1[b][0], *ut = p->u1[b][1];
    const float *hu = p->h1[b][0], *ht = p->h1[b][1];
    for (int j = 0; j < H; ++j) {
        float x = a[us][j], y = a[th][j];
        float hx = x > 0.5f ? x - 0.5f : 0.0f;
        float hy = y > 0.5f ? y - 0.5f : 0.0f;
        o += wu[j] * x * x + wt[j] * y * y
           + uu[j] * x + ut[j] * y
           + hu[j] * hx * hx + ht[j] * hy * hy;
    }

    if (head_type >= HEAD_L2_16) {
        memcpy(h2, p->b2, ENV_L2 * sizeof(float));
        for (int j = 0; j < H; ++j) {
            float x = qat_l1 ? env_q3(a[us][j]) : a[us][j];
            if (x > 0.0f) {
                const float *w = p->w2[0][j];
                for (int k = 0; k < ENV_L2; ++k) h2[k] += x * w[k];
            }
            float y = qat_l1 ? env_q3(a[th][j]) : a[th][j];
            if (y > 0.0f) {
                const float *w = p->w2[1][j];
                for (int k = 0; k < ENV_L2; ++k) h2[k] += y * w[k];
            }
        }
        for (int k = 0; k < ENV_L2; ++k) {
            float x = h2[k] < 0.0f ? 0.0f : (h2[k] > 1.0f ? 1.0f : h2[k]);
            z2[k] = x;
            z2[ENV_L2 + k] = x * x;
        }
        if (head_type == HEAD_L2_16) {
            const float *wo = p->w2_out[b];
            for (int k = 0; k < 2 * ENV_L2; ++k) o += wo[k] * z2[k];
        } else {
            memcpy(h3, p->b3[b], ENV_L3 * sizeof(float));
            for (int i = 0; i < 2 * ENV_L2; ++i) {
                float zi = z2[i];
                if (zi == 0.0f) continue;
                const float *w = p->w3[b][i];
                for (int k = 0; k < ENV_L3; ++k) h3[k] += zi * w[k];
            }
            const float *wo = p->w3_out[b];
            for (int k = 0; k < ENV_L3; ++k) {
                float x = h3[k] < 0.0f ? 0.0f : (h3[k] > 1.0f ? 1.0f : h3[k]);
                o += wo[k] * x + wo[ENV_L3 + k] * x * x;
            }
        }
    }
    return o;
}

static void eval_val(
    const Params *p, const TrainItem *items, const uint32_t *val_idx, size_t nv,
    int H, int head_type, int qat_l1, int qat_w0,
    double *out_mse, double *out_hmse, double *out_act, double *out_cp_rmse
) {
    double mse = 0, hmse = 0, cp2 = 0;
    long long act_sum = 0;
#pragma omp parallel for reduction(+:mse,hmse,cp2,act_sum) schedule(static)
    for (size_t ii = 0; ii < nv; ++ii) {
        const TrainItem *q = &items[val_idx[ii]];
        float a[2][ENV_MAX_H], h2[ENV_L2], z2[2 * ENV_L2], h3[ENV_L3];
        int act = 0;
        float o = eval_item(p, q, H, head_type, qat_l1, qat_w0, a, h2, z2, h3, &act);
        double ow = (q->stm ? -o : o) * ENV_SCALE + (double)q->mat;
        double sg = 1.0 / (1.0 + exp(-KS * ow));
        double d = sg - (double)q->t;
        mse += d * d;
        double hs = 1.0 / (1.0 + exp(-KS * (double)q->h_eval));
        double dh = hs - (double)q->t;
        hmse += dh * dh;
        double cd = ow - SF_TO_H * (double)q->sf_eval;
        cp2 += cd * cd;
        act_sum += act;
    }
    *out_mse = mse / (double)nv;
    *out_hmse = hmse / (double)nv;
    *out_act = (double)act_sum / (double)nv;
    *out_cp_rmse = sqrt(cp2 / (double)nv);
}

int main(int argc, char **argv) {
    const char *data_path = NULL, *save_path = NULL, *init_path = NULL;
    int feat_mode = FEAT_PLAIN, head_type = HEAD_LINEAR, H = 112;
    int epochs = 30, bs = 8192, avg_ep = 5, threads = 3;
    int qat_l1 = 1, qat_w0 = 0;
    float lr0 = 0.0025f, lr1 = 0.00005f, wd = 5e-4f, wd_delta = 1.5e-2f, sparse_l = 0.5e-6f;
    uint64_t seed = 1;
    size_t max_rows = 0;

    for (int i = 1; i < argc; ++i) {
#define OPT(s) (!strcmp(argv[i], s))
        if (OPT("--data")) data_path = argv[++i];
        else if (OPT("--save")) save_path = argv[++i];
        else if (OPT("--init")) init_path = argv[++i];
        else if (OPT("--feat")) {
            const char *v = argv[++i];
            if (!strcmp(v, "plain")) feat_mode = FEAT_PLAIN;
            else if (!strcmp(v, "kb4p")) feat_mode = FEAT_KB4_PAWN;
            else if (!strcmp(v, "kb8")) feat_mode = FEAT_KB8;
            else if (!strcmp(v, "plain+t")) feat_mode = FEAT_PLAIN | FEAT_THREAT_BIT;
            else if (!strcmp(v, "kb8+t")) feat_mode = FEAT_KB8 | FEAT_THREAT_BIT;
            else { fprintf(stderr, "Unknown --feat %s\n", v); return 1; }
        } else if (OPT("--head")) {
            const char *v = argv[++i];
            if (!strcmp(v, "linear")) head_type = HEAD_LINEAR;
            else if (!strcmp(v, "l2")) head_type = HEAD_L2_16;
            else if (!strcmp(v, "l2l3")) head_type = HEAD_L2_L3;
            else { fprintf(stderr, "Unknown --head %s\n", v); return 1; }
        } else if (OPT("--H")) H = atoi(argv[++i]);
        else if (OPT("--epochs")) epochs = atoi(argv[++i]);
        else if (OPT("--batch")) bs = atoi(argv[++i]);
        else if (OPT("--avg")) avg_ep = atoi(argv[++i]);
        else if (OPT("--lr")) lr0 = (float)atof(argv[++i]);
        else if (OPT("--lrmin")) lr1 = (float)atof(argv[++i]);
        else if (OPT("--wd")) wd = (float)atof(argv[++i]);
        else if (OPT("--wd-delta")) wd_delta = (float)atof(argv[++i]);
        else if (OPT("--sparse")) sparse_l = (float)atof(argv[++i]);
        else if (OPT("--qat-l1")) qat_l1 = atoi(argv[++i]);
        else if (OPT("--qat-w0")) qat_w0 = atoi(argv[++i]);
        else if (OPT("--threads")) threads = atoi(argv[++i]);
        else if (OPT("--seed")) seed = strtoull(argv[++i], NULL, 10);
        else if (OPT("--max-rows")) max_rows = strtoull(argv[++i], NULL, 10);
        else { fprintf(stderr, "Unknown arg %s\n", argv[i]); return 1; }
    }
    if (!data_path) { fprintf(stderr, "Need --data\n"); return 1; }
    if (H > ENV_MAX_H) { fprintf(stderr, "H > %d\n", ENV_MAX_H); return 1; }

    omp_set_num_threads(threads);

    /* Load binary EnvPos dataset */
    FILE *f = fopen(data_path, "rb");
    if (!f) { perror(data_path); return 1; }
    fseek(f, 0, SEEK_END);
    size_t fsz = (size_t)ftell(f);
    rewind(f);
    size_t N = fsz / sizeof(EnvPos);
    if (max_rows && max_rows < N) N = max_rows;
    EnvPos *raw = (EnvPos *)malloc(N * sizeof(EnvPos));
    if (!raw || fread(raw, sizeof(EnvPos), N, f) != N) { fprintf(stderr, "Read error\n"); return 1; }
    fclose(f);

    double t_load = omp_get_wtime();
    TrainItem *items = (TrainItem *)malloc(N * sizeof(TrainItem));
    if (!items) { fprintf(stderr, "OOM items\n"); return 1; }

#pragma omp parallel for schedule(static)
    for (size_t i = 0; i < N; ++i) {
        const EnvPos *r = &raw[i];
        TrainItem *q = &items[i];
        uint8_t att[2][64];
        if (feat_mode & FEAT_THREAT_BIT) env_attack_maps(r->sq, r->pc, r->nf, att);
        q->nfv[0] = (uint8_t)env_extract_view(feat_mode, 0, r->sq, r->pc, r->nf, r->wk, r->bk, att, q->fv[0]);
        q->nfv[1] = (uint8_t)env_extract_view(feat_mode, 1, r->sq, r->pc, r->nf, r->wk, r->bk, att, q->fv[1]);
        q->stm = r->stm;
        q->bkt = r->bkt;
        q->split = r->split;
        q->src = r->src;
        q->mat = r->mat;
        q->sf_eval = r->sf_eval;
        q->h_eval = r->h_eval;
        double sf_h = SF_TO_H * (double)r->sf_eval;
        q->t = (float)(1.0 / (1.0 + exp(-KS * sf_h)));
        q->t_wide = (float)(1.0 / (1.0 + exp(-KS_WIDE * sf_h)));
    }
    free(raw);

    size_t n_tr = 0, n_va = 0;
    for (size_t i = 0; i < N; ++i) { if (items[i].split) ++n_va; else ++n_tr; }
    uint32_t *tr_idx = (uint32_t *)malloc(n_tr * sizeof(uint32_t));
    uint32_t *va_idx = (uint32_t *)malloc(n_va * sizeof(uint32_t));
    size_t it = 0, iv = 0;
    for (size_t i = 0; i < N; ++i) { if (items[i].split) va_idx[iv++] = (uint32_t)i; else tr_idx[it++] = (uint32_t)i; }

    int in_dim = env_total_dim(feat_mode);
    size_t w0_n = (size_t)in_dim * (size_t)H;
    size_t tf_n = tail_floats();
    printf("feat=%d head=%d H=%d in_dim=%d (w0=%.1fK) train=%zu val=%zu threads=%d qat_l1=%d qat_w0=%d prep=%.1fs\n",
           feat_mode, head_type, H, in_dim, w0_n / 1000.0, n_tr, n_va, threads, qat_l1, qat_w0, omp_get_wtime() - t_load);
    fflush(stdout);

    Params W, M, V, AVG;
    params_alloc(&W, w0_n);
    params_alloc(&M, w0_n);
    params_alloc(&V, w0_n);
    params_alloc(&AVG, w0_n);

    rng_s = 0x9E3779B97F4A7C15ULL ^ (seed * 0xBF58476D1CE4E5B9ULL);
    for (int i = 0; i < 16; ++i) xs64();
    /* Initialize shared L0 weights; leave king-bucket deltas near zero so factorized training starts cleanly */
    float s0 = 1.0f / sqrtf(32.0f);
    for (int f0 = 0; f0 < ENV_N_PLAIN; ++f0)
        for (int j = 0; j < H; ++j)
            W.w0[(size_t)f0 * H + j] = (randf() * 2.0f - 1.0f) * s0;
    /* Small init for threat weights if present */
    if (feat_mode & FEAT_THREAT_BIT) {
        int tb = env_base_dim(feat_mode);
        for (int f0 = tb; f0 < in_dim; ++f0)
            for (int j = 0; j < H; ++j)
                W.w0[(size_t)f0 * H + j] = (randf() * 2.0f - 1.0f) * (s0 * 0.25f);
    }
    float s1 = 0.5f / sqrtf((float)(2 * H));
    for (int b = 0; b < ENV_NB; ++b)
        for (int v = 0; v < 2; ++v)
            for (int j = 0; j < H; ++j)
                W.w1[b][v][j] = (randf() * 2.0f - 1.0f) * s1;
    if (head_type >= HEAD_L2_16) {
        float s2 = 0.5f / sqrtf((float)(2 * H));
        for (int v = 0; v < 2; ++v)
            for (int j = 0; j < H; ++j)
                for (int k = 0; k < ENV_L2; ++k)
                    W.w2[v][j][k] = (randf() * 2.0f - 1.0f) * s2;
        float s2o = 0.5f / sqrtf((float)(2 * ENV_L2));
        for (int b = 0; b < ENV_NB; ++b) {
            for (int k = 0; k < 2 * ENV_L2; ++k) W.w2_out[b][k] = (randf() * 2.0f - 1.0f) * s2o;
            for (int i = 0; i < 2 * ENV_L2; ++i)
                for (int k = 0; k < ENV_L3; ++k)
                    W.w3[b][i][k] = (randf() * 2.0f - 1.0f) * s2o;
            for (int k = 0; k < 2 * ENV_L3; ++k)
                W.w3_out[b][k] = (randf() * 2.0f - 1.0f) * (0.5f / sqrtf((float)(2 * ENV_L3)));
        }
    }

    if (init_path) {
        EnvNet base;
        if (!env_net_load(&base, init_path)) { fprintf(stderr, "Cannot load --init %s\n", init_path); return 1; }
        if (base.H != H) { fprintf(stderr, "--init H=%d != %d\n", base.H, H); return 1; }
        int copy_rows = base.in_dim < in_dim ? base.in_dim : in_dim;
        memcpy(W.w0, base.w0, (size_t)copy_rows * (size_t)H * sizeof(float));
        memcpy(W.b0, base.b0, sizeof(W.b0));
        memcpy(W.w1, base.w1, sizeof(W.w1));
        memcpy(W.u1, base.u1, sizeof(W.u1));
        memcpy(W.h1, base.h1, sizeof(W.h1));
        memcpy(W.b1, base.b1, sizeof(W.b1));
        /* Keep new L2/threat weights near zero so warm-start begins at exact base function */
        if (head_type >= HEAD_L2_16 && base.head_type == HEAD_LINEAR) {
            memset(W.w2_out, 0, sizeof(W.w2_out));
            memset(W.w3_out, 0, sizeof(W.w3_out));
        }
        if (feat_mode & FEAT_THREAT_BIT) {
            int tb = env_base_dim(feat_mode);
            memset(W.w0 + (size_t)tb * (size_t)H, 0, (size_t)(in_dim - tb) * (size_t)H * sizeof(float));
        }
        printf("Warm-started from %s (copied %d/%d L0 rows)\n", init_path, copy_rows, in_dim);
        env_net_free(&base);
    }

    Params *G = (Params *)malloc((size_t)threads * sizeof(Params));
    for (int t = 0; t < threads; ++t) params_alloc(&G[t], w0_n);

    const float ks = (float)(KS * ENV_SCALE);
    const float ks_w = (float)(KS_WIDE * ENV_SCALE);
    const float spt = 0.10f;
    long step = 0, navg = 0;
    long steps = (long)((n_tr + (size_t)bs - 1) / (size_t)bs);
    double t0 = omp_get_wtime();

    for (int ep = 1; ep <= epochs; ++ep) {
        /* Shuffle training order */
        for (size_t i = n_tr - 1; i > 0; --i) {
            size_t j = (size_t)(xs64() % (i + 1));
            uint32_t tmp = tr_idx[i]; tr_idx[i] = tr_idx[j]; tr_idx[j] = tmp;
        }
        double tr_loss = 0.0;
        float lr = lr0;

        for (long s = 0; s < steps; ++s) {
            size_t a0 = (size_t)s * (size_t)bs;
            size_t a1 = a0 + (size_t)bs;
            if (a1 > n_tr) a1 = n_tr;
            float inv_b = 1.0f / (float)(a1 - a0);
            float prog = (float)((ep - 1) * steps + s) / (float)(epochs * steps);
            lr = lr1 + 0.5f * (lr0 - lr1) * (1.0f + cosf(3.14159265f * prog));
            ++step;
            float c1 = 1.0f / (1.0f - powf(0.9f, (float)step));
            float c2 = 1.0f / (1.0f - powf(0.999f, (float)step));
            int av_on = avg_ep > 0 && ep > epochs - avg_ep;
            if (av_on) ++navg;
            float am = av_on ? (1.0f / (float)navg) : 0.0f;

#pragma omp parallel reduction(+:tr_loss)
            {
                int tid = omp_get_thread_num();
                Params *d = &G[tid];
#pragma omp for schedule(static)
                for (size_t bi = a0; bi < a1; ++bi) {
                    const TrainItem *q = &items[tr_idx[bi]];
                    float a[2][ENV_MAX_H], h2[ENV_L2], z2[2 * ENV_L2], h3[ENV_L3];
                    float o = eval_item(&W, q, H, head_type, qat_l1, qat_w0, a, h2, z2, h3, NULL);
                    int us = q->stm, th = us ^ 1, b = q->bkt;
                    float ow = (us ? -o : o) + (float)q->mat / ENV_SCALE;
                    float sg = 1.0f / (1.0f + expf(-ks * ow));
                    float df = sg - q->t;
                    float sgw = 1.0f / (1.0f + expf(-ks_w * ow));
                    float dfw = sgw - q->t_wide;
                    tr_loss += (double)(df * df);
                    float D = 2.0f * (0.80f * df * sg * (1.0f - sg) * ks
                                    + 0.20f * dfw * sgw * (1.0f - sgw) * ks_w);
                    if (us) D = -D;

                    d->b1[b] += D;
                    float da[2][ENV_MAX_H];
                    memset(da, 0, sizeof(da));

                    /* Skip/linear head gradient */
                    for (int v = 0; v < 2; ++v) {
                        int w = v ^ us; /* 0 = us, 1 = them */
                        float *gw = d->w1[b][w], *gu = d->u1[b][w], *gh = d->h1[b][w];
                        const float *ww = W.w1[b][w], *uu = W.u1[b][w], *hh = W.h1[b][w];
                        for (int j = 0; j < H; ++j) {
                            float x = a[v][j];
                            if (x <= 0.0f) continue;
                            float hx = x > 0.5f ? x - 0.5f : 0.0f;
                            gw[j] += D * x * x;
                            gu[j] += D * x;
                            gh[j] += D * hx * hx;
                            if (x < 1.0f) {
                                da[v][j] += D * (2.0f * ww[j] * x + uu[j] + 2.0f * hh[j] * hx);
                                if (sparse_l > 0.0f && x < spt) da[v][j] += sparse_l / spt;
                            }
                        }
                    }

                    /* Optional sparse L2 / L3 head gradient (straight-through through q3!) */
                    if (head_type >= HEAD_L2_16) {
                        float dz2[2 * ENV_L2];
                        memset(dz2, 0, sizeof(dz2));
                        if (head_type == HEAD_L2_16) {
                            float *gwo = d->w2_out[b];
                            const float *wo = W.w2_out[b];
                            for (int k = 0; k < 2 * ENV_L2; ++k) {
                                gwo[k] += D * z2[k];
                                dz2[k] = D * wo[k];
                            }
                        } else {
                            float dh3[ENV_L3];
                            float *gwo = d->w3_out[b];
                            const float *wo = W.w3_out[b];
                            for (int k = 0; k < ENV_L3; ++k) {
                                float x = h3[k] < 0.0f ? 0.0f : (h3[k] > 1.0f ? 1.0f : h3[k]);
                                gwo[k] += D * x;
                                gwo[ENV_L3 + k] += D * x * x;
                                dh3[k] = (x > 0.0f && x < 1.0f) ? D * (wo[k] + 2.0f * wo[ENV_L3 + k] * x) : 0.0f;
                                d->b3[b][k] += dh3[k];
                            }
                            for (int i = 0; i < 2 * ENV_L2; ++i) {
                                float zi = z2[i];
                                if (zi == 0.0f) continue;
                                float *gw3 = d->w3[b][i];
                                const float *w3 = W.w3[b][i];
                                float acc = 0.0f;
                                for (int k = 0; k < ENV_L3; ++k) {
                                    gw3[k] += zi * dh3[k];
                                    acc += w3[k] * dh3[k];
                                }
                                dz2[i] = acc;
                            }
                        }

                        float dh2[ENV_L2];
                        for (int k = 0; k < ENV_L2; ++k) {
                            float x = z2[k];
                            dh2[k] = (x > 0.0f && x < 1.0f) ? (dz2[k] + 2.0f * x * dz2[ENV_L2 + k]) : 0.0f;
                            d->b2[k] += dh2[k];
                        }

                        for (int j = 0; j < H; ++j) {
                            float xu = qat_l1 ? env_q3(a[us][j]) : a[us][j];
                            if (xu > 0.0f) {
                                float *gw2 = d->w2[0][j];
                                const float *w2 = W.w2[0][j];
                                float acc = 0.0f;
                                for (int k = 0; k < ENV_L2; ++k) {
                                    gw2[k] += xu * dh2[k];
                                    acc += w2[k] * dh2[k];
                                }
                                if (a[us][j] > 0.0f && a[us][j] < 1.0f) da[us][j] += acc;
                            }
                            float xt = qat_l1 ? env_q3(a[th][j]) : a[th][j];
                            if (xt > 0.0f) {
                                float *gw2 = d->w2[1][j];
                                const float *w2 = W.w2[1][j];
                                float acc = 0.0f;
                                for (int k = 0; k < ENV_L2; ++k) {
                                    gw2[k] += xt * dh2[k];
                                    acc += w2[k] * dh2[k];
                                }
                                if (a[th][j] > 0.0f && a[th][j] < 1.0f) da[th][j] += acc;
                            }
                        }
                    }

                    /* Backprop into L0 */
                    for (int v = 0; v < 2; ++v) {
                        for (int j = 0; j < H; ++j) d->b0[j] += da[v][j];
                        int nf = q->nfv[v];
                        const uint16_t *idx = q->fv[v];
                        for (int i = 0; i < nf; ++i) {
                            float *row = d->w0 + (size_t)idx[i] * (size_t)H;
                            for (int j = 0; j < H; ++j) row[j] += da[v][j];
                        }
                    }
                }

                /* Reduce and Adam-update w0 */
                size_t plain_end = (size_t)ENV_N_PLAIN * (size_t)H;
                size_t base_end = (size_t)env_base_dim(feat_mode) * (size_t)H;
#pragma omp for schedule(static)
                for (size_t blk = 0; blk < (w0_n + 1023) / 1024; ++blk) {
                    size_t x0 = blk * 1024, x1 = x0 + 1024;
                    if (x1 > w0_n) x1 = w0_n;
                    float sum[1024];
                    memset(sum, 0, (x1 - x0) * sizeof(float));
                    for (int t = 0; t < threads; ++t) {
                        float *gh = G[t].w0 + x0;
                        for (size_t i = 0; i < x1 - x0; ++i) sum[i] += gh[i];
                        memset(gh, 0, (x1 - x0) * sizeof(float));
                    }
                    float *w = W.w0 + x0, *m = M.w0 + x0, *v = V.w0 + x0, *av = AVG.w0 + x0;
                    for (size_t i = 0; i < x1 - x0; ++i) {
                        size_t gi = x0 + i;
                        float cur_wd = (gi >= plain_end && gi < base_end) ? wd_delta : wd;
                        float y = sum[i] * inv_b;
                        m[i] = 0.9f * m[i] + 0.1f * y;
                        v[i] = 0.999f * v[i] + 0.001f * y * y;
                        float nw = w[i] - lr * (m[i] * c1 / (sqrtf(v[i] * c2) + 1e-8f) + cur_wd * w[i]);
                        if (nw > 1.98f) nw = 1.98f; else if (nw < -1.98f) nw = -1.98f;
                        w[i] = nw;
                        if (av_on) av[i] += (nw - av[i]) * am;
                    }
                }

                /* Reduce and Adam-update tail parameters */
#pragma omp for schedule(static)
                for (size_t blk = 0; blk < (tf_n + 1023) / 1024; ++blk) {
                    size_t x0 = blk * 1024, x1 = x0 + 1024;
                    if (x1 > tf_n) x1 = tf_n;
                    float sum[1024];
                    memset(sum, 0, (x1 - x0) * sizeof(float));
                    for (int t = 0; t < threads; ++t) {
                        float *gh = (float *)&G[t].b0 + x0;
                        for (size_t i = 0; i < x1 - x0; ++i) sum[i] += gh[i];
                        memset(gh, 0, (x1 - x0) * sizeof(float));
                    }
                    float *w = (float *)&W.b0 + x0, *m = (float *)&M.b0 + x0;
                    float *v = (float *)&V.b0 + x0, *av = (float *)&AVG.b0 + x0;
                    for (size_t i = 0; i < x1 - x0; ++i) {
                        float y = sum[i] * inv_b;
                        m[i] = 0.9f * m[i] + 0.1f * y;
                        v[i] = 0.999f * v[i] + 0.001f * y * y;
                        float nw = w[i] - lr * (m[i] * c1 / (sqrtf(v[i] * c2) + 1e-8f) + wd * w[i]);
                        if (nw > 2.98f) nw = 2.98f; else if (nw < -2.98f) nw = -2.98f;
                        w[i] = nw;
                        if (av_on) av[i] += (nw - av[i]) * am;
                    }
                }
            }
        }

        if (ep == 1 || ep % 5 == 0 || ep == epochs) {
            double vmse, hmse, act, cpr;
            eval_val(&W, items, va_idx, n_va, H, head_type, qat_l1, qat_w0, &vmse, &hmse, &act, &cpr);
            double gap_closed = 100.0 * (1.0 - vmse / hmse);
            printf("ep %2d lr %.5f tr %.6f val %.6f (H112 %.6f, gap %+5.1f%%) cp_rmse %5.1f act %5.1f %.1fs",
                   ep, lr, tr_loss / (double)n_tr, vmse, hmse, gap_closed, cpr, act, omp_get_wtime() - t0);
            if (navg > 0) {
                double amse, ahmse, aact, acpr;
                eval_val(&AVG, items, va_idx, n_va, H, head_type, qat_l1, qat_w0, &amse, &ahmse, &aact, &acpr);
                printf(" | avg %.6f (gap %+5.1f%%)", amse, 100.0 * (1.0 - amse / ahmse));
            }
            printf("\n");
            fflush(stdout);
        }
    }

    double vm0, hm0, act0, cp0, vm1 = 1e9, hm1, act1, cp1;
    eval_val(&W, items, va_idx, n_va, H, head_type, qat_l1, qat_w0, &vm0, &hm0, &act0, &cp0);
    if (navg > 0) eval_val(&AVG, items, va_idx, n_va, H, head_type, qat_l1, qat_w0, &vm1, &hm1, &act1, &cp1);
    const Params *best = (navg > 0 && vm1 < vm0) ? &AVG : &W;
    double best_vm = (best == &AVG) ? vm1 : vm0;
    double best_act = (best == &AVG) ? act1 : act0;
    double best_cp = (best == &AVG) ? cp1 : cp0;
    printf("FINAL val_mse=%.6f h112_mse=%.6f gap_closed=%+.2f%% cp_rmse=%.2f active_l1=%.2f/%d\n",
           best_vm, hm0, 100.0 * (1.0 - best_vm / hm0), best_cp, best_act, 2 * H);
    fflush(stdout);

    if (save_path) {
        EnvNet net;
        env_net_alloc(&net, feat_mode, head_type, H);
        net.qat_l1 = qat_l1;
        net.qat_w0 = qat_w0;
        params_to_net(best, &net);
        if (!env_net_save(&net, save_path)) { fprintf(stderr, "Failed to save %s\n", save_path); return 2; }
        printf("Saved %s\n", save_path);
        fflush(stdout);
        env_net_free(&net);
    }

    for (int t = 0; t < threads; ++t) params_free(&G[t]);
    free(G);
    params_free(&W); params_free(&M); params_free(&V); params_free(&AVG);
    free(tr_idx); free(va_idx); free(items);
    fflush(stdout);
    _exit(0);
}
