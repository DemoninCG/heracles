/*
 * Heracles 3.5 §15: Generalized Variable-Width NNUE in Quiescence Trainer (OpenMP C99)
 * Jointly trains H_fast + H_slow = H_tot (e.g., 64+48=112, 64+80=144, 80+64=144, 80+80=160)
 * on exact BIG20, sharing L1 readout weights w1[0..H_fast-1] between fast and full heads,
 * with separate phase biases b1_fast[8] and b1_full[8]!
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <math.h>
#include <omp.h>

#define MAX_PIECES 32
#define MAX_HTOT   192
#define N_BUCKETS  8
#define EVAL_SCALE 400.0f

static const double K_SIG = 0.005756462732;
static const uint8_t PHASE_WT[7] = { 0, 0, 1, 1, 2, 4, 0 };
static const int16_t MAT_BASE[7] = { 0, 60, 215, 225, 330, 625, 0 };
static const uint8_t PHASE_TO_BKT[25] = {
    0, 1, 1, 1, 2, 2, 2, 3,
    3, 3, 4, 4, 4, 5, 5, 5,
    6, 6, 6, 6, 7, 7, 7, 7, 7
};

typedef struct {
    uint16_t wf[MAX_PIECES], bf[MAX_PIECES];
    uint8_t  nf, stm, bucket;
    int16_t  mat_w;
    float    target;
} Pos;

static Pos   *g_pos = NULL;
static size_t g_npos = 0, g_ntrain = 0;

static int parse_epd(const char *line, Pos *out)
{
    uint8_t sqs[MAX_PIECES], pcs[MAX_PIECES];
    int nf = 0, rank = 7, file = 0, wk = -1, bk = -1, phase = 0;
    const char *p = line;
    while (*p && *p != ' ') {
        char ch = *p++;
        if (ch == '/') { rank--; file = 0; }
        else if (ch >= '1' && ch <= '8') file += (ch - '0');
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
            sqs[nf] = (uint8_t)s; pcs[nf] = pc; nf++;
            if (pc == 6) wk = s; else if (pc == 14) bk = s;
            phase += PHASE_WT[pc & 7]; file++;
        }
    }
    if (wk < 0 || bk < 0) return 0;
    if (*p == ' ') p++;
    int stm = (*p == 'b') ? 1 : 0;
    const char *bar = strchr(p, '|');
    if (!bar) return 0;
    int w_cp = 0, wdl = 1;
    if (sscanf(bar + 1, "%d | %d", &w_cp, &wdl) != 2) return 0;
    double sig_nn = 1.0 / (1.0 + exp(-K_SIG * (double)w_cp));
    float target = (wdl < 0) ? (float)sig_nn : (float)(0.88 * sig_nn + 0.12 * (0.5 * (double)wdl));

    int wf = ((wk & 7) >= 4) ? 7 : 0, bf = ((bk & 7) >= 4) ? 7 : 0;
    int mat_w = 0;
    for (int i = 0; i < nf; i++) {
        int c = pcs[i] >> 3, pt = (pcs[i] & 7) - 1, s = sqs[i];
        out->wf[i] = (uint16_t)((c * 6 + pt) * 64 + (s ^ wf));
        out->bf[i] = (uint16_t)(((c ^ 1) * 6 + pt) * 64 + ((s ^ 56) ^ bf));
        mat_w += (c == 0) ? MAT_BASE[pt + 1] : -MAT_BASE[pt + 1];
    }
    if (phase > 24) phase = 24;
    out->nf = (uint8_t)nf; out->stm = (uint8_t)stm; out->bucket = PHASE_TO_BKT[phase];
    out->mat_w = (int16_t)mat_w; out->target = target;
    return 1;
}

static uint64_t g_rng = 0x9E3779B97F4A7C15ULL;
static inline uint64_t xorshift64(void) {
    uint64_t x = g_rng; x ^= x >> 12; x ^= x << 25; x ^= x >> 27;
    g_rng = x; return x * 0x2545F4914F6CDD1DULL;
}
static inline float randf(void) { return (float)((xorshift64() >> 40) * (1.0 / 16777216.0)); }

static inline void adam(float *w, float *m, float *v, float g, float lr,
                        float b1, float b2, float bc1, float bc2, float wd, float lim) {
    float mv = b1 * (*m) + (1.0f - b1) * g;
    float vv = b2 * (*v) + (1.0f - b2) * g * g;
    *m = mv; *v = vv;
    float nw = (*w) - lr * ((mv * bc1) / (sqrtf(vv * bc2) + 1e-8f) + wd * (*w));
    if (nw > lim) nw = lim; else if (nw < -lim) nw = -lim;
    *w = nw;
}

int main(int argc, char **argv)
{
    const char *inputs[16]; int n_in = 0;
    const char *save_path = NULL;
    int H_FAST = 64, H_TOT = 112;
    int epochs = 40, batch = 16384;
    float lr_init = 0.004f, lr_min = 0.0002f, wd = 5e-5f, w_fast = 0.25f;
    uint64_t seed = 1;

    for (int i = 1; i < argc; i++) {
        if ((!strcmp(argv[i], "--data") || !strcmp(argv[i], "--extra")) && i + 1 < argc) inputs[n_in++] = argv[++i];
        else if (!strcmp(argv[i], "--H-fast") && i + 1 < argc) H_FAST = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--H-tot") && i + 1 < argc) H_TOT = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--epochs") && i + 1 < argc) epochs = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--w-fast") && i + 1 < argc) w_fast = (float)atof(argv[++i]);
        else if (!strcmp(argv[i], "--seed") && i + 1 < argc) seed = (uint64_t)atoll(argv[++i]);
        else if (!strcmp(argv[i], "--save") && i + 1 < argc) save_path = argv[++i];
    }
    if (!n_in || H_FAST <= 0 || H_TOT > MAX_HTOT || H_FAST > H_TOT) return 1;

    g_rng = 0x9E3779B97F4A7C15ULL ^ (seed * 0xBF58476D1CE4E5B9ULL);
    for (int i = 0; i < 16; i++) xorshift64();

    size_t cap = 0;
    for (int i = 0; i < n_in; i++) {
        FILE *f = fopen(inputs[i], "r"); if (!f) return 1;
        char buf[512];
        while (fgets(buf, sizeof(buf), f)) {
            if (g_npos >= cap) { cap = cap ? cap * 3 / 2 : 2000000; g_pos = realloc(g_pos, cap * sizeof(Pos)); }
            if (parse_epd(buf, &g_pos[g_npos])) g_npos++;
        }
        fclose(f);
    }
    uint64_t sv = g_rng; g_rng = 0x123456789ABCDEF0ULL;
    for (size_t i = g_npos - 1; i > 0; i--) {
        size_t j = (size_t)(xorshift64() % (i + 1));
        Pos t = g_pos[i]; g_pos[i] = g_pos[j]; g_pos[j] = t;
    }
    g_rng = sv;
    g_ntrain = (g_npos * 95) / 100;
    printf("§15 Split-Q Trainer: H_fast=%d H_tot=%d w_fast=%.2f epochs=%d seed=%llu (train=%zu val=%zu)\n",
           H_FAST, H_TOT, w_fast, epochs, (unsigned long long)seed, g_ntrain, g_npos - g_ntrain);
    fflush(stdout);

    size_t sz_w0 = (size_t)768 * H_TOT, sz_w1 = (size_t)N_BUCKETS * 2 * H_TOT;
    float *w0 = calloc(sz_w0, 4), *m0 = calloc(sz_w0, 4), *v0 = calloc(sz_w0, 4);
    float *b0 = calloc(H_TOT, 4), *mb0 = calloc(H_TOT, 4), *vb0 = calloc(H_TOT, 4);
    float *w1 = calloc(sz_w1, 4), *m1 = calloc(sz_w1, 4), *v1 = calloc(sz_w1, 4);
    float *b1_full = calloc(8, 4), *mb1 = calloc(8, 4), *vb1 = calloc(8, 4);
    float *b1_fast = calloc(8, 4), *mbf = calloc(8, 4), *vbf = calloc(8, 4);

    float s0 = 1.0f / sqrtf(32.0f), s1 = 1.0f / sqrtf((float)(2 * H_TOT));
    for (size_t i = 0; i < sz_w0; i++) w0[i] = (randf() * 2.0f - 1.0f) * s0;
    for (size_t i = 0; i < sz_w1; i++) w1[i] = (randf() * 2.0f - 1.0f) * s1;

    int nt = omp_get_max_threads();
    float **tw0 = calloc(nt, sizeof(float*)), **tb0 = calloc(nt, sizeof(float*));
    float **tw1 = calloc(nt, sizeof(float*)), **tb1 = calloc(nt, sizeof(float*)), **tbf = calloc(nt, sizeof(float*));
    for (int t = 0; t < nt; t++) {
        tw0[t] = calloc(sz_w0, 4); tb0[t] = calloc(H_TOT, 4);
        tw1[t] = calloc(sz_w1, 4); tb1[t] = calloc(8, 4); tbf[t] = calloc(8, 4);
    }

    size_t *ord = malloc(g_ntrain * sizeof(size_t));
    for (size_t i = 0; i < g_ntrain; i++) ord[i] = i;

    const float w0_clamp = 127.0f / 64.0f, k_scale = (float)(K_SIG * EVAL_SCALE), w_full = 1.0f - w_fast;
    int step = 0;
    double t0 = omp_get_wtime();

    for (int ep = 1; ep <= epochs; ep++) {
        for (size_t i = g_ntrain - 1; i > 0; i--) {
            size_t j = (size_t)(xorshift64() % (i + 1));
            size_t t = ord[i]; ord[i] = ord[j]; ord[j] = t;
        }
        float prog = (float)(ep - 1) / (float)(epochs > 1 ? epochs - 1 : 1);
        float lr = lr_min + 0.5f * (lr_init - lr_min) * (1.0f + cosf(3.14159265f * prog));

        for (size_t bs = 0; bs < g_ntrain; bs += (size_t)batch) {
            size_t be = bs + (size_t)batch; if (be > g_ntrain) be = g_ntrain;
            float inv = 1.0f / (float)(be - bs);

            #pragma omp parallel
            {
                int tid = omp_get_thread_num();
                float *gw0 = tw0[tid], *gb0 = tb0[tid], *gw1 = tw1[tid], *gb1 = tb1[tid], *gbf = tbf[tid];
                memset(gw0, 0, sz_w0 * 4); memset(gb0, 0, (size_t)H_TOT * 4);
                memset(gw1, 0, sz_w1 * 4); memset(gb1, 0, 32); memset(gbf, 0, 32);

                #pragma omp for schedule(static)
                for (size_t bi = bs; bi < be; bi++) {
                    const Pos *pos = &g_pos[ord[bi]];
                    int nf = pos->nf, bkt = pos->bucket;
                    const uint16_t *fu = pos->stm == 0 ? pos->wf : pos->bf;
                    const uint16_t *ft = pos->stm == 0 ? pos->bf : pos->wf;
                    float au[MAX_HTOT], at[MAX_HTOT];
                    for (int j = 0; j < H_TOT; j++) { au[j] = b0[j]; at[j] = b0[j]; }
                    for (int i = 0; i < nf; i++) {
                        const float *su = &w0[(size_t)fu[i] * H_TOT], *st = &w0[(size_t)ft[i] * H_TOT];
                        for (int j = 0; j < H_TOT; j++) { au[j] += su[j]; at[j] += st[j]; }
                    }
                    float auc[MAX_HTOT], atc[MAX_HTOT], su2[MAX_HTOT], st2[MAX_HTOT];
                    for (int j = 0; j < H_TOT; j++) {
                        float x = au[j]; x = x <= 0 ? 0 : (x >= 1 ? 1 : x); auc[j] = x; su2[j] = x * x;
                        float y = at[j]; y = y <= 0 ? 0 : (y >= 1 ? 1 : y); atc[j] = y; st2[j] = y * y;
                    }
                    const float *w1u = &w1[(size_t)bkt * 2 * H_TOT], *w1t = w1u + H_TOT;
                    float sum_fast = 0.0f, sum_slow = 0.0f;
                    for (int j = 0; j < H_FAST; j++) sum_fast += w1u[j] * su2[j] + w1t[j] * st2[j];
                    for (int j = H_FAST; j < H_TOT; j++) sum_slow += w1u[j] * su2[j] + w1t[j] * st2[j];

                    float out_fast = b1_fast[bkt] + sum_fast;
                    float out_full = b1_full[bkt] + sum_fast + sum_slow;
                    float mat = (float)pos->mat_w * (1.0f / EVAL_SCALE);
                    float wf_w = (pos->stm == 0 ? out_full : -out_full) + mat;
                    float wq_w = (pos->stm == 0 ? out_fast : -out_fast) + mat;
                    float sf = 1.0f / (1.0f + expf(-k_scale * wf_w));
                    float sq = 1.0f / (1.0f + expf(-k_scale * wq_w));
                    float df = w_full * 2.0f * (sf - pos->target) * sf * (1.0f - sf) * k_scale;
                    float dq = w_fast * 2.0f * (sq - pos->target) * sq * (1.0f - sq) * k_scale;
                    if (pos->stm == 1) { df = -df; dq = -dq; }

                    gb1[bkt] += df;
                    gbf[bkt] += dq;
                    float *gw1u = &gw1[(size_t)bkt * 2 * H_TOT], *gw1t = gw1u + H_TOT;
                    float d_au[MAX_HTOT], d_at[MAX_HTOT];
                    float db = df + dq;
                    for (int j = 0; j < H_FAST; j++) {
                        gw1u[j] += db * su2[j]; gw1t[j] += db * st2[j];
                        float x = auc[j], y = atc[j];
                        d_au[j] = (x > 0 && x < 1) ? (db * w1u[j] * 2.0f * x) : 0.0f;
                        d_at[j] = (y > 0 && y < 1) ? (db * w1t[j] * 2.0f * y) : 0.0f;
                        gb0[j] += d_au[j] + d_at[j];
                    }
                    for (int j = H_FAST; j < H_TOT; j++) {
                        gw1u[j] += df * su2[j]; gw1t[j] += df * st2[j];
                        float x = auc[j], y = atc[j];
                        d_au[j] = (x > 0 && x < 1) ? (df * w1u[j] * 2.0f * x) : 0.0f;
                        d_at[j] = (y > 0 && y < 1) ? (df * w1t[j] * 2.0f * y) : 0.0f;
                        gb0[j] += d_au[j] + d_at[j];
                    }
                    for (int i = 0; i < nf; i++) {
                        float *gu = &gw0[(size_t)fu[i] * H_TOT], *gt = &gw0[(size_t)ft[i] * H_TOT];
                        for (int j = 0; j < H_TOT; j++) { gu[j] += d_au[j]; gt[j] += d_at[j]; }
                    }
                }
            }
            step++;
            float b1 = 0.9f, b2 = 0.999f;
            float bc1 = 1.0f / (1.0f - powf(b1, (float)step)), bc2 = 1.0f / (1.0f - powf(b2, (float)step));
            #pragma omp parallel for schedule(static)
            for (size_t i = 0; i < sz_w0; i++) {
                float g = 0; for (int t = 0; t < nt; t++) g += tw0[t][i];
                if (g != 0 || m0[i] != 0) adam(&w0[i], &m0[i], &v0[i], g * inv, lr, b1, b2, bc1, bc2, wd, w0_clamp);
            }
            for (int j = 0; j < H_TOT; j++) {
                float g = 0; for (int t = 0; t < nt; t++) g += tb0[t][j];
                adam(&b0[j], &mb0[j], &vb0[j], g * inv, lr, b1, b2, bc1, bc2, 0.0f, 4.0f);
            }
            for (size_t i = 0; i < sz_w1; i++) {
                float g = 0; for (int t = 0; t < nt; t++) g += tw1[t][i];
                adam(&w1[i], &m1[i], &v1[i], g * inv, lr, b1, b2, bc1, bc2, wd, 4.0f);
            }
            for (int b = 0; b < 8; b++) {
                float g = 0, gf = 0; for (int t = 0; t < nt; t++) { g += tb1[t][b]; gf += tbf[t][b]; }
                adam(&b1_full[b], &mb1[b], &vb1[b], g * inv, lr, b1, b2, bc1, bc2, 0.0f, 4.0f);
                adam(&b1_fast[b], &mbf[b], &vbf[b], gf * inv, lr, b1, b2, bc1, bc2, 0.0f, 4.0f);
            }
        }
        if (ep == 1 || ep % 5 == 0 || ep == epochs) {
            double vf = 0.0, vq = 0.0;
            #pragma omp parallel for reduction(+:vf,vq) schedule(static)
            for (size_t i = g_ntrain; i < g_npos; i++) {
                const Pos *pos = &g_pos[i]; int nf = pos->nf, bkt = pos->bucket;
                const uint16_t *fu = pos->stm == 0 ? pos->wf : pos->bf, *ft = pos->stm == 0 ? pos->bf : pos->wf;
                float au[MAX_HTOT], at[MAX_HTOT];
                for (int j = 0; j < H_TOT; j++) { au[j] = b0[j]; at[j] = b0[j]; }
                for (int k = 0; k < nf; k++) {
                    const float *su = &w0[(size_t)fu[k] * H_TOT], *st = &w0[(size_t)ft[k] * H_TOT];
                    for (int j = 0; j < H_TOT; j++) { au[j] += su[j]; at[j] += st[j]; }
                }
                const float *w1u = &w1[(size_t)bkt * 2 * H_TOT], *w1t = w1u + H_TOT;
                float sf_s = 0.0f, sl_s = 0.0f;
                for (int j = 0; j < H_TOT; j++) {
                    float x = au[j]; x = x <= 0 ? 0 : (x >= 1 ? 1 : x);
                    float y = at[j]; y = y <= 0 ? 0 : (y >= 1 ? 1 : y);
                    float contrib = w1u[j] * x * x + w1t[j] * y * y;
                    if (j < H_FAST) sf_s += contrib; else sl_s += contrib;
                }
                double c_full = (double)(b1_full[bkt] + sf_s + sl_s) * EVAL_SCALE;
                double c_fast = (double)(b1_fast[bkt] + sf_s) * EVAL_SCALE;
                if (pos->stm == 1) { c_full = -c_full; c_fast = -c_fast; }
                c_full += pos->mat_w; c_fast += pos->mat_w;
                double d1 = 1.0 / (1.0 + exp(-K_SIG * c_full)) - pos->target;
                double d2 = 1.0 / (1.0 + exp(-K_SIG * c_fast)) - pos->target;
                vf += d1 * d1; vq += d2 * d2;
            }
            double nval = (double)(g_npos - g_ntrain);
            printf("Epoch %2d/%d | lr=%.5f | val_full=%.6f | val_fast=%.6f | %.1fs\n",
                   ep, epochs, lr, vf / nval, vq / nval, omp_get_wtime() - t0);
            fflush(stdout);
        }
    }
    if (save_path) {
        FILE *f = fopen(save_path, "wb");
        int32_t hdr[4] = { 0x51533533, H_FAST, H_TOT, 8 }; /* '35SQ' */
        fwrite(hdr, 4, 4, f);
        fwrite(w0, 4, sz_w0, f); fwrite(b0, 4, H_TOT, f);
        fwrite(w1, 4, sz_w1, f); fwrite(b1_full, 4, 8, f); fwrite(b1_fast, 4, 8, f);
        fclose(f);
        printf("Saved splitq model to %s\n", save_path);
    }
    return 0;
}
