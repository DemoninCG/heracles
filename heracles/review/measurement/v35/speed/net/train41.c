/* train41: train40 plus --old M E, the weight of Stockfish in the older 5.57 million rows (default 0.5 0.5: their stored labels).
 * Built with --nold 3 the cache marks the rows of the first three files (w = 2); base_E also holds 12% of the game result, which stays.
 * train39: train38 plus ways to use the same labels differently
 *   --mix M E     weight of Stockfish where both teachers' scores are known: middlegame (buckets 3-7), endgame (0-2); 0.5 0.5 is the stored average
 *   --pow X       loss |error|^X instead of 2
 *   --dis D       weight 1 / (1 + (gap / D)^2), gap = difference of the teachers in win probability; 0 = off
 *   --soft C      compare in win probability at C times the slope (target and output)
 *   --sparse L T  add L for every active first-layer output (of 224); its slope acts on outputs between 0 and T, so weak ones fall silent
 *   --bases T     do not train, only read the text files into the cache
 * Rows may carry two more fields, Patricia's and Stockfish's mapped score.
 * H112 trainer for the 3.6 experiments. Same data, split, loss and Adam as v35/arch_pilot/train_v35.c; adds
 *   --init FILE   start from a W112 .bin (5-int header)       --lr / --lrmin   cosine from lr to lrmin
 *   --avg N       average the weights over the last N epochs (every step)
 *   --pk N --pkhead full|one   pawn-king residual, N neurons per side: 8 phase heads for both sides, or one antisymmetric output
 *   --basis 1|2|3  each output table entry is w q^2, + u q, + h max(0, q - 1/2)^2 (free on the Mac: it reads a table)
 *   --qat         forward pass and validation use first-layer weights rounded to the engine's 256-level codebook and biases rounded to 1/128
 *   --cache FILE  parsed and shuffled positions (written when absent) */
#include <math.h>
#include <omp.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define NB 8
#define MAXH 128
#define MAXP 64
#define SCALE 400.0f
static const double KS = 0.005756462732;
static const uint8_t PW[7] = { 0, 0, 1, 1, 2, 4, 0 };
static const int16_t MAT[7] = { 0, 60, 215, 225, 330, 625, 0 };
static const uint8_t BKT[25] = { 0, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5, 5, 6, 6, 6, 6, 7, 7, 7, 7, 7 };
typedef struct { uint16_t f[32]; uint8_t nf, stm, bkt, flip; int16_t mat; uint16_t ta, tb; float t, w; } Pos;   /* ta, tb: the two teachers in win probability * 65534, 65535 = unknown */
static float SOFT = 1, POW = 2, SPL = 0, SPT = .1f; static double ACT;
/* f: White's view */
static Pos *P; static size_t N, NT;
static uint16_t TB[4][768];                                    /* White's feature -> Black's, by flip = w | b << 1 */
static uint8_t PK[768], PKok[768];

static int parse(const char *l, Pos *o)
{
    int nf = 0, r = 7, f = 0, wk = -1, bk = -1, ph = 0, mat = 0; uint8_t sq[32], pc[32]; const char *p = l;
    for (; *p && *p != ' '; p++) {
        if (*p == '/') { r--; f = 0; continue; }
        if (*p >= '1' && *p <= '8') { f += *p - '0'; continue; }
        const char *S = "PNBRQKpnbrqk", *q = strchr(S, *p); if (!q || r < 0 || f > 7 || nf >= 32) return 0;
        int c = q - S; sq[nf] = r << 3 | f; pc[nf] = c; if (c == 5) wk = sq[nf]; if (c == 11) bk = sq[nf];
        ph += PW[c % 6 + 1]; mat += c < 6 ? MAT[c + 1] : -MAT[c - 5]; nf++; f++;
    }
    if (wk < 0 || bk < 0) return 0;
    if (*p == ' ') p++;
    const char *bar = strchr(p, '|'); int cp, w; if (!bar || sscanf(bar + 1, "%d | %d", &cp, &w) != 2) return 0;
    int pa = 0, sf = 0, nn = sscanf(bar + 1, "%*d | %*d | %d | %d", &pa, &sf); o->w = 1; o->ta = o->tb = 65535; if (nn == 2) { o->ta = (uint16_t)rint(65534 / (1.0 + exp(-KS * pa))); o->tb = (uint16_t)rint(65534 / (1.0 + exp(-KS * sf))); }
    double s = 1.0 / (1.0 + exp(-KS * (double)cp)); o->t = w < 0 ? (float)s : (float)(0.88 * s + 0.12 * (0.5 * (double)w));
    int wf = (wk & 7) >= 4 ? 7 : 0, bf = (bk & 7) >= 4 ? 7 : 0;
    for (int i = 0; i < nf; i++) o->f[i] = pc[i] * 64 + (sq[i] ^ wf);
    o->nf = nf; o->stm = *p == 'b'; o->bkt = BKT[ph > 24 ? 24 : ph]; o->flip = (wf != 0) | (bf != 0) << 1; o->mat = mat; return 1;
}
static uint64_t g;
static inline uint64_t xs(void) { uint64_t x = g; x ^= x >> 12; x ^= x << 25; x ^= x >> 27; g = x; return x * 0x2545F4914F6CDD1DULL; }
static float rf(void) { return (float)((xs() >> 40) * (1.0 / 16777216.0)); }

typedef struct { float w0[768][MAXH], b0[MAXH], w1[NB][2][MAXH], b1[NB], p0[192][MAXP], pb[MAXP], p1[NB][2][MAXP], one[MAXP], u1[NB][2][MAXH], h1[NB][2][MAXH]; } Net;
static Net W, M, V, A, F, FA; static int QAT = 0;
static inline float cbq(float x) { float t = x * 128, a = fabsf(t), r = a < 98 ? rintf(a) : 4 * rintf(a * .25f); r = a < 98 && r > 96 ? 96 : r; r = a >= 98 && r > 220 ? (t > 237 ? 254 : 220) : r; return copysignf(r, t) / 128; }
static void fwd(Net *d, const Net *n) { *d = *n; for (int i = 0; i < 768; i++) for (int j = 0; j < MAXH; j++) d->w0[i][j] = cbq(n->w0[i][j]); for (int j = 0; j < MAXH; j++) d->b0[j] = rintf(n->b0[j] * 128) / 128; }
 static int H = 112, K = 0, HEAD = 0, BS = 1;    /* HEAD 0 = full, 1 = one */
#define NF (sizeof(Net) / 4)

static inline float out_one(const Net *n, const Pos *q, float a[2][MAXH], float s[2][MAXH], float pa[2][MAXP], float ps[2][MAXP], uint16_t fv[2][32], uint8_t kv[2][20], int *nk)
{
    const uint16_t *tb = TB[q->flip]; int us = q->stm, nf = q->nf;
    for (int i = 0; i < nf; i++) { fv[0][i] = q->f[i]; fv[1][i] = tb[q->f[i]]; }
    for (int v = 0; v < 2; v++) {
        memcpy(a[v], n->b0, H * 4);
        for (int i = 0; i < nf; i++) { const float *w = n->w0[fv[v][i]]; for (int j = 0; j < H; j++) a[v][j] += w[j]; }
        for (int j = 0; j < H; j++) { float x = a[v][j]; x = x < 0 ? 0 : x > 1 ? 1 : x; a[v][j] = x; s[v][j] = x * x; }
    }
    float o = n->b1[q->bkt]; const float *wu = n->w1[q->bkt][0], *wt = n->w1[q->bkt][1];
    for (int j = 0; j < H; j++) o += wu[j] * s[us][j] + wt[j] * s[!us][j];
    if (BS > 1) { wu = n->u1[q->bkt][0]; wt = n->u1[q->bkt][1]; for (int j = 0; j < H; j++) o += wu[j] * a[us][j] + wt[j] * a[!us][j]; }
    if (BS > 2) { wu = n->h1[q->bkt][0]; wt = n->h1[q->bkt][1]; for (int j = 0; j < H; j++) { float x = a[us][j] - .5f, y = a[!us][j] - .5f; x = x < 0 ? 0 : x; y = y < 0 ? 0 : y; o += wu[j] * x * x + wt[j] * y * y; } }
    if (K) {
        int k = 0; for (int i = 0; i < nf; i++) if (PKok[q->f[i]]) { kv[0][k] = PK[fv[0][i]]; kv[1][k++] = PK[fv[1][i]]; }
        *nk = k;
        for (int v = 0; v < 2; v++) {
            memcpy(pa[v], n->pb, K * 4);
            for (int i = 0; i < k; i++) { const float *w = n->p0[kv[v][i]]; for (int j = 0; j < K; j++) pa[v][j] += w[j]; }
            for (int j = 0; j < K; j++) { float x = pa[v][j]; x = x < 0 ? 0 : x > 1 ? 1 : x; pa[v][j] = x; ps[v][j] = x * x; }
        }
        if (HEAD) for (int j = 0; j < K; j++) o += n->one[j] * (ps[us][j] - ps[!us][j]);
        else for (int j = 0; j < K; j++) o += n->p1[q->bkt][0][j] * ps[us][j] + n->p1[q->bkt][1][j] * ps[!us][j];
    }
    return o;
}
static float *T0; static double VOLD;   /* the stored average of the validation rows, and the old loss on it */
static double val(const Net *n)
{
    if (QAT) { fwd(&FA, n); n = &FA; }
    double s = 0, sw = 0, s0 = 0; long na = 0;
#pragma omp parallel for reduction(+ : s, sw, s0, na) schedule(static)
    for (size_t i = NT; i < N; i++) {
        float a[2][MAXH], z[2][MAXH], pa[2][MAXP], ps[2][MAXP]; uint16_t fv[2][32]; uint8_t kv[2][20]; int nk;
        double o = out_one(n, &P[i], a, z, pa, ps, fv, kv, &nk) * SCALE; if (P[i].stm) o = -o;
        for (int v = 0; v < 2; v++) for (int j = 0; j < H; j++) na += a[v][j] > 0;
        double d = 1.0 / (1.0 + exp(-KS * SOFT * (o + P[i].mat))) - P[i].t; s += P[i].w * pow(fabs(d), POW); sw += P[i].w; double e = 1.0 / (1.0 + exp(-KS * (o + P[i].mat))) - T0[i - NT]; s0 += e * e;
    }
    VOLD = s0 / (N - NT); ACT = (double)na / (N - NT); return s / sw;
}
static void save(const Net *n, const char *path)
{
    FILE *f = fopen(path, "wb"); int32_t h[4] = { 0x36335648, H, K, HEAD | BS << 8 }; fwrite(h, 4, 4, f);
    for (int i = 0; i < 768; i++) fwrite(n->w0[i], 4, H, f);
    fwrite(n->b0, 4, H, f); for (int b = 0; b < NB; b++) for (int v = 0; v < 2; v++) fwrite(n->w1[b][v], 4, H, f);
    fwrite(n->b1, 4, NB, f);
    if (K) { for (int i = 0; i < 192; i++) fwrite(n->p0[i], 4, K, f); fwrite(n->pb, 4, K, f); if (HEAD) fwrite(n->one, 4, K, f); else for (int b = 0; b < NB; b++) for (int v = 0; v < 2; v++) fwrite(n->p1[b][v], 4, K, f); }
    if (BS > 1) for (int b = 0; b < NB; b++) for (int v = 0; v < 2; v++) fwrite(n->u1[b][v], 4, H, f);
    if (BS > 2) for (int b = 0; b < NB; b++) for (int v = 0; v < 2; v++) fwrite(n->h1[b][v], 4, H, f);
    fclose(f);
}
int main(int ac, char **av)
{
    const char *in[16], *init = 0, *out = 0, *cache = 0; int ni = 0, ep = 40, bs = 16384, avg = 0, only = 0; float mm = .5f, me = .5f, dis = 0, om = .5f, oe = .5f; int nold = 0; float lr0 = .004f, lr1 = .0002f, wd = 5e-5f; uint64_t seed = 1;
    for (int i = 1; i < ac; i++) {
#define O(s) !strcmp(av[i], s)
        if (O("--data")) in[ni++] = av[++i]; else if (O("--init")) init = av[++i]; else if (O("--save")) out = av[++i]; else if (O("--cache")) cache = av[++i];
        else if (O("--epochs")) ep = atoi(av[++i]); else if (O("--batch")) bs = atoi(av[++i]); else if (O("--avg")) avg = atoi(av[++i]); else if (O("--H")) H = atoi(av[++i]);
        else if (O("--lr")) lr0 = atof(av[++i]); else if (O("--lrmin")) lr1 = atof(av[++i]); else if (O("--seed")) seed = atoll(av[++i]); else if (O("--pk")) K = atoi(av[++i]);
        else if (O("--qat")) QAT = 1; else if (O("--mix")) { mm = atof(av[++i]); me = atof(av[++i]); } else if (O("--old")) { om = atof(av[++i]); oe = atof(av[++i]); } else if (O("--nold")) nold = atoi(av[++i]); else if (O("--pow")) POW = atof(av[++i]); else if (O("--dis")) dis = atof(av[++i]); else if (O("--soft")) SOFT = atof(av[++i]); else if (O("--sparse")) { SPL = atof(av[++i]); SPT = atof(av[++i]); } else if (O("--bases")) only = 1; else if (O("--basis")) BS = atoi(av[++i]); else if (O("--pkhead")) HEAD = !strcmp(av[++i], "one"); else { fprintf(stderr, "? %s\n", av[i]); return 1; }
    }
    for (int fl = 0; fl < 4; fl++) for (int x = 0; x < 768; x++) { int c = x / 384, pt = x / 64 % 6, s = x & 63; if (fl & 1) s ^= 7; TB[fl][x] = ((c ^ 1) * 6 + pt) * 64 + ((s ^ 56) ^ (fl & 2 ? 7 : 0)); }
    for (int x = 0; x < 768; x++) { int c = x / 384, pt = x / 64 % 6, s = x & 63; PKok[x] = pt == 0 || pt == 5; PK[x] = pt == 5 ? (c ? 32 + s : (s >> 3) << 2 | (s & 3)) : pt == 0 && s >= 8 && s < 56 ? (c ? 144 : 96) + s - 8 : 0; }
    FILE *f = cache ? fopen(cache, "rb") : 0;
    if (f) { fseek(f, 0, SEEK_END); N = ftell(f) / sizeof(Pos); rewind(f); P = aligned_alloc(64, (N * sizeof(Pos) + 63) & ~63ul); if (fread(P, sizeof(Pos), N, f) != N) return 1; fclose(f); }
    else {
        size_t cap = 22000000; P = malloc(cap * sizeof(Pos)); char b[512];
        for (int i = 0; i < ni; i++) { FILE *e = fopen(in[i], "r"); if (!e) { perror(in[i]); return 1; } while (N < cap && fgets(b, sizeof b, e)) N += parse(b, &P[N]); fclose(e); if (i < nold) for (size_t j = 0; j < N; j++) P[j].w = 2; printf("%s -> %zu\n", in[i], N); fflush(stdout); }
        g = 0x123456789ABCDEF0ULL; for (size_t i = N - 1; i > 0; i--) { size_t j = xs() % (i + 1); Pos t = P[i]; P[i] = P[j]; P[j] = t; }
        if (cache) { f = fopen(cache, "wb"); fwrite(P, sizeof(Pos), N, f); fclose(f); }
    }
    if (only) { printf("%zu positions cached\n", N); return 0; }
    NT = N * 95 / 100; int T = omp_get_max_threads(); T0 = malloc((N - NT) * 4); for (size_t i = NT; i < N; i++) T0[i - NT] = P[i].t;
#pragma omp parallel for schedule(static)
    for (size_t i = 0; i < N; i++) {
        Pos *q = &P[i]; int old = q->w == 2; q->w = 1; if (old && q->ta != 65535) { float x = q->ta / 65534.f, y = q->tb / 65534.f, w = q->bkt >= 3 ? om : oe, k = fabsf(q->t - (x + y) / 2) > .002f ? .88f : 1; if (w != .5f) q->t += (w - .5f) * k * (y - x); } else if (q->ta != 65535) { float x = q->ta / 65534.f, y = q->tb / 65534.f, w = q->bkt >= 3 ? mm : me; if (w != .5f) q->t = (1 - w) * x + w * y; if (dis > 0) q->w = 1 / (1 + (x - y) * (x - y) / (dis * dis)); }
        if (SOFT != 1) { double z = q->t < 1e-7 ? 1e-7 : q->t > 1 - 1e-7 ? 1 - 1e-7 : q->t; z = log(z / (1 - z)) * SOFT; q->t = (float)(1 / (1 + exp(-z))); }
    }
    g = 0x9E3779B97F4A7C15ULL ^ (seed * 0xBF58476D1CE4E5B9ULL); for (int i = 0; i < 16; i++) xs();
    for (int i = 0; i < 768; i++) for (int j = 0; j < H; j++) W.w0[i][j] = (rf() * 2 - 1) / sqrtf(32);
    for (int b = 0; b < NB; b++) for (int v = 0; v < 2; v++) for (int j = 0; j < H; j++) W.w1[b][v][j] = (rf() * 2 - 1) / sqrtf(2 * H);
    if (K) { for (int i = 0; i < 192; i++) for (int j = 0; j < K; j++) W.p0[i][j] = (rf() * 2 - 1) / 4; for (int j = 0; j < K; j++) { W.one[j] = (rf() * 2 - 1) * .5f / sqrtf(2 * K); for (int b = 0; b < NB; b++) for (int v = 0; v < 2; v++) W.p1[b][v][j] = (rf() * 2 - 1) * .5f / sqrtf(2 * K); } }
    if (init) {
        f = fopen(init, "rb"); int32_t h[5]; int q = fread(h, 4, 4, f); int mine = h[0] == 0x36335648, k = mine ? h[2] : 0, hd = mine ? h[3] & 255 : 0, hb = mine ? h[3] >> 8 : 1; if (!mine) q = fread(h + 4, 4, 1, f);
        for (int i = 0; i < 768; i++) q = fread(W.w0[i], 4, H, f);
        q = fread(W.b0, 4, H, f); for (int b = 0; b < NB; b++) for (int v = 0; v < 2; v++) q = fread(W.w1[b][v], 4, H, f);
        q = fread(W.b1, 4, NB, f);
        if (k && k == K && hd == HEAD) { for (int i = 0; i < 192; i++) q = fread(W.p0[i], 4, K, f); q = fread(W.pb, 4, K, f); if (HEAD) q = fread(W.one, 4, K, f); else for (int b = 0; b < NB; b++) for (int v = 0; v < 2; v++) q = fread(W.p1[b][v], 4, K, f); }
        if (hb > 1) for (int b = 0; b < NB; b++) for (int v = 0; v < 2; v++) q = fread(W.u1[b][v], 4, H, f);
        if (hb > 2) for (int b = 0; b < NB; b++) for (int v = 0; v < 2; v++) q = fread(W.h1[b][v], 4, H, f);
        fclose(f);
    }
    printf("Stockfish weight in older rows %g %g; %g middlegame %g endgame, power %g, disagreement %g, slope %g, active output %g below %g\n", om, oe, mm, me, POW, dis, SOFT, SPL, SPT); printf("H %d, basis %d%s, pawn-king %d %s, %zu training and %zu validation positions, %d epochs, lr %g to %g, average over last %d, seed %llu, %d threads\n", H, BS, QAT ? ", rounded forward pass" : "", K, K ? HEAD ? "one output" : "full heads" : "", NT, N - NT, ep, lr0, lr1, avg, (unsigned long long)seed, T);
    if (init) { double v = val(&W); printf("start: val %.6f, old loss %.6f, active %.2f\n", v, VOLD, ACT); }
    fflush(stdout); if (!ep) return 0;
    if (QAT) fwd(&F, &W);
    Net **G = malloc(T * sizeof *G); for (int t = 0; t < T; t++) { G[t] = aligned_alloc(64, (sizeof(Net) + 63) & ~63ul); memset(G[t], 0, sizeof(Net)); }
    uint32_t *ord = malloc(NT * 4); for (size_t i = 0; i < NT; i++) ord[i] = i;
    const float ks = KS * SCALE * SOFT; long step = 0, na = 0, steps = (NT + bs - 1) / bs; double t0 = omp_get_wtime();
    for (int e = 1; e <= ep; e++) {
        for (size_t i = NT - 1; i > 0; i--) { size_t j = xs() % (i + 1); uint32_t t = ord[i]; ord[i] = ord[j]; ord[j] = t; }
        double L = 0; float lr = 0;
        for (long s = 0; s < steps; s++) {
            size_t a0 = s * bs, a1 = a0 + bs < NT ? a0 + bs : NT; float ib = 1.f / (a1 - a0), pr = (float)((e - 1) * steps + s) / (float)(ep * steps);
            lr = lr1 + .5f * (lr0 - lr1) * (1 + cosf(3.14159265f * pr)); step++;
            float c1 = 1 / (1 - powf(.9f, step)), c2 = 1 / (1 - powf(.999f, step)); int av_on = avg && e > ep - avg; if (av_on) na++; float am = av_on ? 1.f / na : 0;
#pragma omp parallel reduction(+ : L)
            {
                Net *d = G[omp_get_thread_num()];
#pragma omp for schedule(static)
                for (size_t bi = a0; bi < a1; bi++) {
                    if (bi + 12 < a1) { const char *x = (const char *)&P[ord[bi + 12]]; __builtin_prefetch(x); __builtin_prefetch(x + 64); }
                    const Pos *q = &P[ord[bi]]; float a[2][MAXH] __attribute__((aligned(32))), z[2][MAXH] __attribute__((aligned(32))), pa[2][MAXP], ps[2][MAXP]; uint16_t fv[2][32]; uint8_t kv[2][20]; int nk = 0, us = q->stm, b = q->bkt;
                    float o = out_one(QAT ? &F : &W, q, a, z, pa, ps, fv, kv, &nk), ow = (us ? -o : o) + q->mat / SCALE, sg = 1 / (1 + expf(-ks * ow)), df = sg - q->t, ad = fabsf(df) + (POW < 2 ? 1e-5f : 0), pw = POW == 2 ? 1 : POW == 2.5f ? sqrtf(ad) : powf(ad, POW - 2); L += q->w * df * df * pw;
                    float D = POW * q->w * pw * df * sg * (1 - sg) * ks; if (us) D = -D;
                    d->b1[b] += D;
                    for (int v = 0; v < 2; v++) {
                        int w = v ^ us; float *gw = d->w1[b][w], da[MAXH] __attribute__((aligned(32))); const float *ww = W.w1[b][w];
                        for (int j = 0; j < H; j++) { float x = a[v][j]; gw[j] += D * z[v][j]; da[j] = x > 0 && x < 1 ? 2 * D * ww[j] * x : 0; }
                        if (SPL > 0) for (int j = 0; j < H; j++) { float x = a[v][j]; da[j] += x > 0 && x < SPT ? SPL / SPT : 0; }
                        if (BS > 1) { float *gu = d->u1[b][w]; const float *uu = W.u1[b][w]; for (int j = 0; j < H; j++) { float x = a[v][j]; gu[j] += D * x; da[j] += x > 0 && x < 1 ? D * uu[j] : 0; } }
                        if (BS > 2) { float *gh = d->h1[b][w]; const float *hh = W.h1[b][w]; for (int j = 0; j < H; j++) { float x = a[v][j], y = x - .5f; y = y < 0 ? 0 : y; gh[j] += D * y * y; da[j] += x < 1 ? 2 * D * hh[j] * y : 0; } }
                        for (int j = 0; j < H; j++) d->b0[j] += da[j];
                        for (int i = 0; i < q->nf; i++) { float *r = d->w0[fv[v][i]]; for (int j = 0; j < H; j++) r[j] += da[j]; }
                        if (K) {
                            float *g1 = HEAD ? d->one : d->p1[b][w], sn = HEAD && w ? -1 : 1, dp[MAXP]; const float *w1 = HEAD ? W.one : W.p1[b][w];
                            for (int j = 0; j < K; j++) { float x = pa[v][j]; g1[j] += sn * D * ps[v][j]; dp[j] = x > 0 && x < 1 ? 2 * sn * D * w1[j] * x : 0; d->pb[j] += dp[j]; }
                            for (int i = 0; i < nk; i++) { float *r = d->p0[kv[v][i]]; for (int j = 0; j < K; j++) r[j] += dp[j]; }
                        }
                    }
                }
#pragma omp for schedule(static)
                for (size_t c = 0; c < (NF + 1023) / 1024; c++) {
                    size_t x0 = c * 1024, x1 = x0 + 1024 < NF ? x0 + 1024 : NF; float s_[1024] __attribute__((aligned(32))); memset(s_, 0, sizeof s_);
                    for (int t = 0; t < T; t++) { float *h = (float *)G[t] + x0; for (size_t i = 0; i < x1 - x0; i++) s_[i] += h[i]; memset(h, 0, (x1 - x0) * 4); }
                    float *w = (float *)&W + x0, *m = (float *)&M + x0, *v = (float *)&V + x0, *q = (float *)&A + x0; int first = x0 < sizeof W.w0 / 4;
                    float lim = first ? 127.f / 64 : 2.98f;   /* 2.98 x 10048 fits the 16-bit table weights */
                    for (size_t i = 0; i < x1 - x0; i++) {
                        float y = s_[i] * ib; m[i] = .9f * m[i] + .1f * y; v[i] = .999f * v[i] + .001f * y * y;
                        float n = w[i] - lr * (m[i] * c1 / (sqrtf(v[i] * c2) + 1e-8f) + wd * w[i]); w[i] = n > lim ? lim : n < -lim ? -lim : n;
                    }
                    if (QAT) { float *y = (float *)&F + x0; size_t bz = sizeof W.w0 / 4; if (x1 <= bz) for (size_t i = 0; i < x1 - x0; i++) y[i] = cbq(w[i]); else for (size_t i = 0; i < x1 - x0; i++) y[i] = x0 + i < bz ? cbq(w[i]) : x0 + i < bz + MAXH ? rintf(w[i] * 128) / 128 : w[i]; }
                    if (av_on) for (size_t i = 0; i < x1 - x0; i++) q[i] += (w[i] - q[i]) * am;
                }
            }
#ifdef GRADCHECK
            { float *w = (float *)&W, *m = (float *)&M; const char *nm[] = { "w0", "b0", "w1", "b1", "u1", "h1" }; float *g0[] = { (float *)W.w0, W.b0, (float *)W.w1, W.b1, (float *)W.u1, (float *)W.h1 }; size_t gn[] = { sizeof W.w0 / 4, MAXH, sizeof W.w1 / 4, NB, sizeof W.u1 / 4, sizeof W.h1 / 4 };
              for (int k = 0; k < 6; k++) { double sa = 0, sb = 0, se = 0; int c = 0; for (int tr = 0; tr < 4000 && c < 40; tr++) { size_t x = g0[k] - w + xs() % gn[k]; double an = m[x] * 10; if (fabs(an) < 1e-7) continue; c++; double f2[2]; float keep = w[x], ep_ = 2e-3f;
                  for (int z = 0; z < 2; z++) { w[x] = keep + (z ? -ep_ : ep_); double sm = 0; for (size_t bi = a0; bi < a1; bi++) { const Pos *q = &P[ord[bi]]; float a[2][MAXH], zz[2][MAXH], pa[2][MAXP], ps[2][MAXP]; uint16_t fv[2][32]; uint8_t kv[2][20]; int nk; double o = out_one(&W, q, a, zz, pa, ps, fv, kv, &nk); o = (q->stm ? -o : o) * SCALE + q->mat; double d = 1 / (1 + exp(-KS * o)) - q->t; sm += d * d; } f2[z] = sm / (a1 - a0); } w[x] = keep;
                  double nu = (f2[0] - f2[1]) / (2 * ep_); sa += fabs(an); sb += fabs(nu); se += fabs(an - nu); }
                printf("%s: %d weights, mean |gradient| %.3e, by differences %.3e, mean error %.2f%%\n", nm[k], c, sa / c, sb / c, 100 * se / sb); } return 0; }
#endif
        }
        if (e == 1 || e % 5 == 0 || e == ep) { printf("epoch %3d  lr %.6f  train %.6f  val %.6f", e, lr, L / NT, val(&W)); if (na) printf("  averaged %.6f", val(&A)); printf("  old loss %.6f  active %.2f", VOLD, ACT); printf("  %.0f s\n", omp_get_wtime() - t0); fflush(stdout); }
    }
    double v0 = val(&W), v1 = na ? val(&A) : 1; const Net *best = v1 < v0 ? &A : &W; printf("final %.6f%s\n", v1 < v0 ? v1 : v0, v1 < v0 ? " (averaged)" : ""); if (out) save(best, out);
    return 0;
}
