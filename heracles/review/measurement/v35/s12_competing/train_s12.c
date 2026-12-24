/*
 * Heracles 3.5 §12: Competing-Moves Sibling Gap vs Pointwise H112 Trainer (OpenMP C99)
 * Trains H=112 from scratch on BIG20 anchor + competing sibling pairs:
 *   --mode pointwise : adds the 2N sibling children as pointwise MSE examples (weight --pair-w)
 *   --mode gap       : adds the N sibling pairs (A,B) with sigmoid score-gap regression
 *                      loss = pair_w * ((sig(A) - sig(B)) - (t_A - t_B))^2!
 * Also evaluates held-out sibling ordering accuracy & gap MSE on --check-pairs!
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <math.h>
#include <omp.h>

#define MAX_PIECES 32
#define H_DIM      112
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

typedef struct { Pos a, b; } Pair;

static Pos  *g_pos = NULL; static size_t g_npos = 0, g_ntrain = 0;
static Pair *g_trp = NULL; static size_t g_ntrp = 0;
static Pair *g_chp = NULL; static size_t g_nchp = 0;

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

static size_t load_pairs(const char *path, Pair **arr)
{
    FILE *f = fopen(path, "r"); if (!f) { fprintf(stderr, "Cannot open %s\n", path); exit(1); }
    char l1[512], l2[512];
    size_t cap = 4096, n = 0;
    *arr = malloc(cap * sizeof(Pair));
    while (fgets(l1, sizeof(l1), f) && fgets(l2, sizeof(l2), f)) {
        if (n >= cap) { cap *= 2; *arr = realloc(*arr, cap * sizeof(Pair)); }
        if (parse_epd(l1, &(*arr)[n].a) && parse_epd(l2, &(*arr)[n].b)) n++;
    }
    fclose(f);
    return n;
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

static inline float fwd_sig(const Pos *pos, const float *w0, const float *b0, const float *w1, const float *b1,
                            float auc[H_DIM], float atc[H_DIM], float su2[H_DIM], float st2[H_DIM])
{
    int nf = pos->nf, bkt = pos->bucket;
    const uint16_t *fu = pos->stm == 0 ? pos->wf : pos->bf, *ft = pos->stm == 0 ? pos->bf : pos->wf;
    float au[H_DIM], at[H_DIM];
    for (int j = 0; j < H_DIM; j++) { au[j] = b0[j]; at[j] = b0[j]; }
    for (int i = 0; i < nf; i++) {
        const float *su = &w0[(size_t)fu[i] * H_DIM], *st = &w0[(size_t)ft[i] * H_DIM];
        for (int j = 0; j < H_DIM; j++) { au[j] += su[j]; at[j] += st[j]; }
    }
    const float *w1u = &w1[(size_t)bkt * 2 * H_DIM], *w1t = w1u + H_DIM;
    float out = b1[bkt];
    for (int j = 0; j < H_DIM; j++) {
        float x = au[j]; x = x <= 0 ? 0 : (x >= 1 ? 1 : x); auc[j] = x; su2[j] = x * x;
        float y = at[j]; y = y <= 0 ? 0 : (y >= 1 ? 1 : y); atc[j] = y; st2[j] = y * y;
        out += w1u[j] * su2[j] + w1t[j] * st2[j];
    }
    float out_w = (pos->stm == 0 ? out : -out) + (float)pos->mat_w * (1.0f / EVAL_SCALE);
    return 1.0f / (1.0f + expf(-(float)(K_SIG * EVAL_SCALE) * out_w));
}

static inline void bwd_pos(const Pos *pos, float d_sig_w, float sig,
                           const float *w1, const float auc[H_DIM], const float atc[H_DIM],
                           const float su2[H_DIM], const float st2[H_DIM],
                           float *gw0, float *gb0, float *gw1, float *gb1)
{
    const float k_scale = (float)(K_SIG * EVAL_SCALE);
    int nf = pos->nf, bkt = pos->bucket;
    const uint16_t *fu = pos->stm == 0 ? pos->wf : pos->bf, *ft = pos->stm == 0 ? pos->bf : pos->wf;
    float d_out = d_sig_w * sig * (1.0f - sig) * k_scale;
    if (pos->stm == 1) d_out = -d_out;
    gb1[bkt] += d_out;
    const float *w1u = &w1[(size_t)bkt * 2 * H_DIM], *w1t = w1u + H_DIM;
    float *gw1u = &gw1[(size_t)bkt * 2 * H_DIM], *gw1t = gw1u + H_DIM;
    float d_au[H_DIM], d_at[H_DIM];
    for (int j = 0; j < H_DIM; j++) {
        gw1u[j] += d_out * su2[j]; gw1t[j] += d_out * st2[j];
        float x = auc[j], y = atc[j];
        d_au[j] = (x > 0 && x < 1) ? (d_out * w1u[j] * 2.0f * x) : 0.0f;
        d_at[j] = (y > 0 && y < 1) ? (d_out * w1t[j] * 2.0f * y) : 0.0f;
        gb0[j] += d_au[j] + d_at[j];
    }
    for (int i = 0; i < nf; i++) {
        float *gu = &gw0[(size_t)fu[i] * H_DIM], *gt = &gw0[(size_t)ft[i] * H_DIM];
        for (int j = 0; j < H_DIM; j++) { gu[j] += d_au[j]; gt[j] += d_at[j]; }
    }
}

int main(int argc, char **argv)
{
    const char *inputs[16]; int n_in = 0;
    const char *tr_pairs = NULL, *ch_pairs = NULL, *save_path = NULL;
    int mode = 0; /* 0=pointwise, 1=gap, 2=gap+pointwise */
    int epochs = 40, batch = 16384, pairs_per_batch = 512;
    float lr_init = 0.004f, lr_min = 0.0002f, wd = 5e-5f, pair_w = 1.0f;
    uint64_t seed = 1;

    for (int i = 1; i < argc; i++) {
        if ((!strcmp(argv[i], "--data") || !strcmp(argv[i], "--extra")) && i + 1 < argc) inputs[n_in++] = argv[++i];
        else if (!strcmp(argv[i], "--train-pairs") && i + 1 < argc) tr_pairs = argv[++i];
        else if (!strcmp(argv[i], "--check-pairs") && i + 1 < argc) ch_pairs = argv[++i];
        else if (!strcmp(argv[i], "--mode") && i + 1 < argc) {
            i++;
            if (!strcmp(argv[i], "pointwise")) mode = 0;
            else if (!strcmp(argv[i], "gap")) mode = 1;
            else if (!strcmp(argv[i], "both")) mode = 2;
        }
        else if (!strcmp(argv[i], "--pair-w") && i + 1 < argc) pair_w = (float)atof(argv[++i]);
        else if (!strcmp(argv[i], "--pairs-batch") && i + 1 < argc) pairs_per_batch = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--epochs") && i + 1 < argc) epochs = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--seed") && i + 1 < argc) seed = (uint64_t)atoll(argv[++i]);
        else if (!strcmp(argv[i], "--save") && i + 1 < argc) save_path = argv[++i];
    }
    if (!n_in || !tr_pairs) return 1;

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
    g_ntrp = load_pairs(tr_pairs, &g_trp);
    if (ch_pairs) g_nchp = load_pairs(ch_pairs, &g_chp);

    uint64_t sv = g_rng; g_rng = 0x123456789ABCDEF0ULL;
    for (size_t i = g_npos - 1; i > 0; i--) {
        size_t j = (size_t)(xorshift64() % (i + 1));
        Pos t = g_pos[i]; g_pos[i] = g_pos[j]; g_pos[j] = t;
    }
    g_rng = sv;
    g_ntrain = (g_npos * 95) / 100;
    printf("§12 Trainer: H=%d mode=%d pair_w=%.2f ppb=%d tr_pairs=%zu ch_pairs=%zu seed=%llu\n",
           H_DIM, mode, pair_w, pairs_per_batch, g_ntrp, g_nchp, (unsigned long long)seed);
    fflush(stdout);

    size_t sz_w0 = 768 * H_DIM, sz_w1 = N_BUCKETS * 2 * H_DIM;
    float *w0 = calloc(sz_w0, 4), *m0 = calloc(sz_w0, 4), *v0 = calloc(sz_w0, 4);
    float *b0 = calloc(H_DIM, 4), *mb0 = calloc(H_DIM, 4), *vb0 = calloc(H_DIM, 4);
    float *w1 = calloc(sz_w1, 4), *m1 = calloc(sz_w1, 4), *v1 = calloc(sz_w1, 4);
    float *b1 = calloc(8, 4), *mb1 = calloc(8, 4), *vb1 = calloc(8, 4);

    float s0 = 1.0f / sqrtf(32.0f), s1 = 1.0f / sqrtf((float)(2 * H_DIM));
    for (size_t i = 0; i < sz_w0; i++) w0[i] = (randf() * 2.0f - 1.0f) * s0;
    for (size_t i = 0; i < sz_w1; i++) w1[i] = (randf() * 2.0f - 1.0f) * s1;

    int nt = omp_get_max_threads();
    float **tw0 = calloc(nt, sizeof(float*)), **tb0 = calloc(nt, sizeof(float*));
    float **tw1 = calloc(nt, sizeof(float*)), **tb1 = calloc(nt, sizeof(float*));
    for (int t = 0; t < nt; t++) {
        tw0[t] = calloc(sz_w0, 4); tb0[t] = calloc(H_DIM, 4);
        tw1[t] = calloc(sz_w1, 4); tb1[t] = calloc(8, 4);
    }

    size_t *ord = malloc(g_ntrain * sizeof(size_t));
    for (size_t i = 0; i < g_ntrain; i++) ord[i] = i;

    const float w0_clamp = 127.0f / 64.0f;
    int step = 0;
    size_t p_cursor = 0;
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
            size_t p0 = p_cursor;
            p_cursor = (p_cursor + (size_t)pairs_per_batch) % g_ntrp;

            #pragma omp parallel
            {
                int tid = omp_get_thread_num();
                float *gw0 = tw0[tid], *gb0 = tb0[tid], *gw1 = tw1[tid], *gb1 = tb1[tid];
                memset(gw0, 0, sz_w0 * 4); memset(gb0, 0, H_DIM * 4);
                memset(gw1, 0, sz_w1 * 4); memset(gb1, 0, 32);

                #pragma omp for schedule(static)
                for (size_t bi = bs; bi < be; bi++) {
                    const Pos *pos = &g_pos[ord[bi]];
                    float auc[H_DIM], atc[H_DIM], su2[H_DIM], st2[H_DIM];
                    float sig = fwd_sig(pos, w0, b0, w1, b1, auc, atc, su2, st2);
                    float d_sig = 2.0f * (sig - pos->target);
                    bwd_pos(pos, d_sig, sig, w1, auc, atc, su2, st2, gw0, gb0, gw1, gb1);
                }

                #pragma omp for schedule(static)
                for (int pi = 0; pi < pairs_per_batch; pi++) {
                    const Pair *pr = &g_trp[(p0 + (size_t)pi) % g_ntrp];
                    float aucA[H_DIM], atcA[H_DIM], suA[H_DIM], stA[H_DIM];
                    float aucB[H_DIM], atcB[H_DIM], suB[H_DIM], stB[H_DIM];
                    float sA = fwd_sig(&pr->a, w0, b0, w1, b1, aucA, atcA, suA, stA);
                    float sB = fwd_sig(&pr->b, w0, b0, w1, b1, aucB, atcB, suB, stB);
                    float dA = 0.0f, dB = 0.0f;
                    if (mode == 0 || mode == 2) {
                        float wpt = (mode == 0) ? pair_w : (0.5f * pair_w);
                        dA += wpt * 2.0f * (sA - pr->a.target);
                        dB += wpt * 2.0f * (sB - pr->b.target);
                    }
                    if (mode == 1 || mode == 2) {
                        float wgp = (mode == 1) ? (2.0f * pair_w) : pair_w;
                        float dg = (sA - sB) - (pr->a.target - pr->b.target);
                        dA += wgp * 2.0f * dg;
                        dB -= wgp * 2.0f * dg;
                    }
                    bwd_pos(&pr->a, dA, sA, w1, aucA, atcA, suA, stA, gw0, gb0, gw1, gb1);
                    bwd_pos(&pr->b, dB, sB, w1, aucB, atcB, suB, stB, gw0, gb0, gw1, gb1);
                }
            }

            step++;
            float b1m = 0.9f, b2m = 0.999f;
            float bc1 = 1.0f / (1.0f - powf(b1m, (float)step)), bc2 = 1.0f / (1.0f - powf(b2m, (float)step));
            #pragma omp parallel for schedule(static)
            for (size_t i = 0; i < sz_w0; i++) {
                float g = 0; for (int t = 0; t < nt; t++) g += tw0[t][i];
                if (g != 0 || m0[i] != 0) adam(&w0[i], &m0[i], &v0[i], g * inv, lr, b1m, b2m, bc1, bc2, wd, w0_clamp);
            }
            for (int j = 0; j < H_DIM; j++) {
                float g = 0; for (int t = 0; t < nt; t++) g += tb0[t][j];
                adam(&b0[j], &mb0[j], &vb0[j], g * inv, lr, b1m, b2m, bc1, bc2, 0.0f, 4.0f);
            }
            for (size_t i = 0; i < sz_w1; i++) {
                float g = 0; for (int t = 0; t < nt; t++) g += tw1[t][i];
                adam(&w1[i], &m1[i], &v1[i], g * inv, lr, b1m, b2m, bc1, bc2, wd, 4.0f);
            }
            for (int b = 0; b < 8; b++) {
                float g = 0; for (int t = 0; t < nt; t++) g += tb1[t][b];
                adam(&b1[b], &mb1[b], &vb1[b], g * inv, lr, b1m, b2m, bc1, bc2, 0.0f, 4.0f);
            }
        }

        if (ep == 1 || ep % 10 == 0 || ep == epochs) {
            double vm = 0.0;
            #pragma omp parallel for reduction(+:vm) schedule(static)
            for (size_t i = g_ntrain; i < g_npos; i++) {
                float a1[H_DIM], a2[H_DIM], s1x[H_DIM], s2x[H_DIM];
                float sg = fwd_sig(&g_pos[i], w0, b0, w1, b1, a1, a2, s1x, s2x);
                double d = sg - g_pos[i].target;
                vm += d * d;
            }
            double ch_gap = 0.0; int ch_ok = 0, ch_tot = 0;
            for (size_t i = 0; i < g_nchp; i++) {
                float a1[H_DIM], a2[H_DIM], s1x[H_DIM], s2x[H_DIM];
                float sA = fwd_sig(&g_chp[i].a, w0, b0, w1, b1, a1, a2, s1x, s2x);
                float sB = fwd_sig(&g_chp[i].b, w0, b0, w1, b1, a1, a2, s1x, s2x);
                double dg = (sA - sB) - (g_chp[i].a.target - g_chp[i].b.target);
                ch_gap += dg * dg;
                double td = g_chp[i].a.target - g_chp[i].b.target;
                if (fabs(td) > 1e-6) { ch_tot++; if ((sA - sB) * td > 0.0) ch_ok++; }
            }
            printf("Epoch %2d/%d | val=%.6f | check_gap_mse=%.6f | sibling_ord=%.2f%% | %.1fs\n",
                   ep, epochs, vm / (double)(g_npos - g_ntrain),
                   g_nchp ? ch_gap / (double)g_nchp : 0.0,
                   ch_tot ? 100.0 * ch_ok / ch_tot : 0.0, omp_get_wtime() - t0);
            fflush(stdout);
        }
    }
    if (save_path) {
        /* Save in exact HV35 arch=0 K=1 format so eval_v35_uci.py works out of the box! */
        FILE *f = fopen(save_path, "wb");
        int32_t hdr[11] = { 0x35335648, 0, H_DIM, 1, 0, 0, 0, 1, 1, 0, 0 };
        fwrite(hdr, 4, 11, f);
        fwrite(w0, 4, sz_w0, f); fwrite(b0, 4, H_DIM, f);
        fwrite(w1, 4, sz_w1, f); fwrite(b1, 4, 8, f);
        fclose(f);
        printf("Saved HV35 model to %s\n", save_path);
    }
    return 0;
}
