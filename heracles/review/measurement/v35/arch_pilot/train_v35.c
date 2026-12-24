/*
 * Heracles 3.5 Priority 2 Neural Architecture Trainer (OpenMP C99)
 * Exact BIG20 dataset & 1,036,576-position val split matching locked 3.4 (W112_s2).
 *
 * Supports 3 Mac-Plus-native zero-MULS architectures:
 *   1. --arch kb  (§20): Factorized King Buckets (K=2 or K=4, full OR --rf-delta rank+file!)
 *   2. --arch l2  (§21): Multiply-Free Deep NNUE (768->H)x2 -> SWAR-32 L2 (4 or 8 bipolar + direct skip) -> B=8
 *   3. --arch pk  (§22): Cached Deep Pawn-King Residual Subnetwork jointly trained with (768->H)x2!
 *
 * Compile:
 *   gcc -O3 -march=native -fopenmp -o train_v35 train_v35.c -lm
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <math.h>
#include <omp.h>

#define MAX_PIECES 32
#define MAX_H      128
#define MAX_L2     16
#define MAX_PKH    128
#define QA         128
#define QA_MAX     127
#define EVAL_SCALE 400.0f
#define N_BUCKETS  8

static const double K_SIG = 0.005756462732;
static const uint8_t PHASE_WT[7] = { 0, 0, 1, 1, 2, 4, 0 };
static const int16_t MAT_BASE[7] = { 0, 60, 215, 225, 330, 625, 0 };
static const uint8_t PHASE_TO_BKT[25] = {
    0, 1, 1, 1, 2, 2, 2, 3,
    3, 3, 4, 4, 4, 5, 5, 5,
    6, 6, 6, 6, 7, 7, 7, 7, 7
};

/* Compact per-position struct: stores 768-feature indices + king buckets + 192-feat PK indices */
typedef struct {
    uint16_t wf[MAX_PIECES];    /* base 0..767 White-POV (king-mirrored) */
    uint16_t bf[MAX_PIECES];    /* base 0..767 Black-POV (king-mirrored) */
    uint8_t  pk_w[18];          /* 0..191 White-POV Pawn+King features */
    uint8_t  pk_b[18];          /* 0..191 Black-POV Pawn+King features */
    uint8_t  nf;
    uint8_t  npk;               /* <= 18 (2 kings + <= 16 pawns) */
    uint8_t  w_kb;              /* 0..3 */
    uint8_t  b_kb;              /* 0..3 */
    uint8_t  stm;               /* 0=W, 1=B */
    uint8_t  bucket;            /* 0..7 */
    int16_t  mat_w;
    float    target;
} Pos;

static Pos   *g_pos = NULL;
static size_t g_npos = 0;
static size_t g_ntrain = 0;

static inline int king_bucket(int sq_m, int opp_wing, int n_kb, int kb_mode)
{
    if (n_kb <= 1) return 0;
    int f = sq_m & 7;
    int r = sq_m >> 3;
    if (kb_mode == 1) return opp_wing;                         /* K=2 same/opp wing */
    if (kb_mode == 2 && n_kb == 4) {                           /* K=4 (castled/active) x (same/opp) */
        int kc = (f <= 2 && r <= 1) ? 0 : 1;
        return (kc << 1) | opp_wing;
    }
    if (n_kb == 2) return (f <= 2 && r <= 1) ? 0 : 1;          /* K=2 castled vs center/active */
    if (n_kb == 4) {                                           /* K=4 2x2 king zone */
        int rb = (r <= 1) ? 0 : 1;
        int fb = (f <= 1) ? 0 : 1;
        return (rb << 1) | fb;
    }
    return 0;
}

static int parse_epd_line(const char *line, Pos *out, int n_kb, int kb_mode)
{
    uint8_t sqs[MAX_PIECES], pcs[MAX_PIECES];
    int nf = 0, rank = 7, file = 0, wk = -1, bk = -1, phase = 0;
    const char *p = line;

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
        target = (wdl < 0) ? (float)sig_nn : (float)(0.88 * sig_nn + 0.12 * (0.5 * (double)wdl));
    } else return 0;

    int w_flip = ((wk & 7) >= 4) ? 7 : 0;
    int b_flip = ((bk & 7) >= 4) ? 7 : 0;
    int opp_wing = (((wk & 4) != (bk & 4)) ? 1 : 0);
    int wkm = wk ^ w_flip;
    int bkm = (bk ^ 56) ^ b_flip;
    out->w_kb = (uint8_t)king_bucket(wkm, opp_wing, n_kb, kb_mode);
    out->b_kb = (uint8_t)king_bucket(bkm, opp_wing, n_kb, kb_mode);

    /* Pawn+King 192 features per perspective (own king on files 0..3 => 32 squares!):
     *   0..31  : own_king (r*4 + f, f in 0..3)
     *   32..95 : opp_king (0..63)
     *   96..143: own_pawns (sq - 8, 0..47)
     *   144..191: opp_pawns (sq - 8, 0..47)
     */
    int npk = 0;
    int mat_w = 0;
    for (int i = 0; i < nf; i++) {
        int c  = pcs[i] >> 3;
        int pt = (pcs[i] & 7) - 1;
        int s  = sqs[i];
        int ws = s ^ w_flip;
        int bs = (s ^ 56) ^ b_flip;
        out->wf[i] = (uint16_t)((c * 6 + pt) * 64 + ws);
        out->bf[i] = (uint16_t)(((c ^ 1) * 6 + pt) * 64 + bs);
        mat_w += (c == 0) ? MAT_BASE[pt + 1] : -MAT_BASE[pt + 1];

        if (pt == 5 && npk < 18) { /* King */
            if (c == 0) {
                out->pk_w[npk] = (uint8_t)(((ws >> 3) << 2) | (ws & 3));
                out->pk_b[npk] = (uint8_t)(32 + bs);
            } else {
                out->pk_w[npk] = (uint8_t)(32 + ws);
                out->pk_b[npk] = (uint8_t)(((bs >> 3) << 2) | (bs & 3));
            }
            npk++;
        } else if (pt == 0 && npk < 18) { /* Pawn */
            int wp = ws - 8, bp = bs - 8;
            if (wp >= 0 && wp < 48 && bp >= 0 && bp < 48) {
                if (c == 0) {
                    out->pk_w[npk] = (uint8_t)(96 + wp);
                    out->pk_b[npk] = (uint8_t)(144 + bp);
                } else {
                    out->pk_w[npk] = (uint8_t)(144 + wp);
                    out->pk_b[npk] = (uint8_t)(96 + bp);
                }
                npk++;
            }
        }
    }

    if (phase > 24) phase = 24;
    out->nf = (uint8_t)nf;
    out->npk = (uint8_t)npk;
    out->stm = (uint8_t)stm;
    out->bucket = PHASE_TO_BKT[phase];
    out->mat_w = (int16_t)mat_w;
    out->target = target;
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

static inline void adam_step(float *w, float *m, float *v, float g, float lr,
                             float b1, float b2, float bc1, float bc2, float wd, float clamp_lim)
{
    float mv = b1 * (*m) + (1.0f - b1) * g;
    float vv = b2 * (*v) + (1.0f - b2) * g * g;
    *m = mv; *v = vv;
    float nw = (*w) - lr * ((mv * bc1) / (sqrtf(vv * bc2) + 1e-8f) + wd * (*w));
    if (clamp_lim > 0.0f) {
        if (nw > clamp_lim) nw = clamp_lim;
        else if (nw < -clamp_lim) nw = -clamp_lim;
    }
    *w = nw;
}

/* Unified Parameter Container */
typedef struct {
    int arch;       /* 0=kb, 1=l2, 2=pk */
    int H;
    int n_kb;       /* 1, 2, 4 */
    int kb_mode;    /* 0, 1, 2 */
    int rf_delta;   /* 1 => rank+file factorized deltas instead of full 768 deltas */
    int L2;         /* 0 (standard), 4, or 8 (for arch==1) */
    int l2_bkt;     /* 1 (shared) or 2 (MG/EG) for L1->L2 */
    int l2_skip;    /* 1 => direct L1->out skip connection (B=8) */
    int pk_H;       /* hidden width of cached Pawn-King subnetwork (e.g., 64) */
    int pk_L2;      /* L2 width of Pawn-King subnetwork (0 or 8) */

    /* Main L0 */
    float *w0_sh;   /* [768 * H] */
    float *w0_kb;   /* if arch==0 && n_kb>1: full [n_kb*768*H] OR rf [n_kb*12*16*H] (rank 0..7 + file 8..15) */
    float *b0;      /* [H] */

    /* Standard readout / direct skip: [8 * 2 * H] */
    float *w1;
    float *b1;      /* [8] */

    /* Deep L2 layer (arch==1): L1->L2 [l2_bkt * 2*H * L2], b_l2 [l2_bkt * L2], L2->out bipolar [8 * 2 * L2] */
    float *w_l12;
    float *b_l2;
    float *w_l2o;   /* bipolar: [bkt][0..L2-1]=pos, [L2..2*L2-1]=neg */

    /* Cached Pawn-King Residual Subnetwork (arch==2):
     *   (192 -> pk_H) x 2 (SCReLU) -> [optional pk_L2 bipolar] -> B=8! */
    float *pk_w0;   /* [192 * pk_H] */
    float *pk_b0;   /* [pk_H] */
    float *pk_w1;   /* if pk_L2==0: [8 * 2*pk_H]; else [2*pk_H * pk_L2] */
    float *pk_b1;   /* if pk_L2>0: [pk_L2] */
    float *pk_w2;   /* if pk_L2>0: [8 * 2*pk_L2] (bipolar) */

    /* Adam moments (allocated matching weights) */
    float *m_sh, *v_sh, *m_kb, *v_kb, *m_b0, *v_b0;
    float *m_w1, *v_w1, *m_b1, *v_b1;
    float *m_l12, *v_l12, *m_bl2, *v_bl2, *m_l2o, *v_l2o;
    float *m_pkw0, *v_pkw0, *m_pkb0, *v_pkb0, *m_pkw1, *v_pkw1, *m_pkb1, *v_pkb1, *m_pkw2, *v_pkw2;
} Model;

static size_t kb_size(const Model *m) {
    if (m->arch != 0 || m->n_kb <= 1) return 0;
    return m->rf_delta ? ((size_t)m->n_kb * 12 * 16 * m->H) : ((size_t)m->n_kb * 768 * m->H);
}

static void model_init(Model *m)
{
    int H = m->H;
    size_t sz_sh = (size_t)768 * H;
    size_t sz_kb = kb_size(m);
    size_t sz_w1 = (size_t)N_BUCKETS * 2 * H;

    m->w0_sh = calloc(sz_sh, 4); m->m_sh = calloc(sz_sh, 4); m->v_sh = calloc(sz_sh, 4);
    m->b0 = calloc(H, 4);        m->m_b0 = calloc(H, 4);     m->v_b0 = calloc(H, 4);
    m->w1 = calloc(sz_w1, 4);    m->m_w1 = calloc(sz_w1, 4); m->v_w1 = calloc(sz_w1, 4);
    m->b1 = calloc(N_BUCKETS, 4);m->m_b1 = calloc(N_BUCKETS, 4); m->v_b1 = calloc(N_BUCKETS, 4);

    float s0 = 1.0f / sqrtf(32.0f);
    for (size_t i = 0; i < sz_sh; i++) m->w0_sh[i] = (randf() * 2.0f - 1.0f) * s0;
    float s1 = 1.0f / sqrtf((float)(2 * H));
    if (m->arch != 1 || m->l2_skip) {
        for (size_t i = 0; i < sz_w1; i++) m->w1[i] = (randf() * 2.0f - 1.0f) * s1 * (m->arch == 1 ? 0.5f : 1.0f);
    }

    if (sz_kb) {
        m->w0_kb = calloc(sz_kb, 4); m->m_kb = calloc(sz_kb, 4); m->v_kb = calloc(sz_kb, 4);
    }
    if (m->arch == 1) {
        size_t sz_l12 = (size_t)m->l2_bkt * 2 * H * m->L2;
        size_t sz_bl2 = (size_t)m->l2_bkt * m->L2;
        size_t sz_l2o = (size_t)N_BUCKETS * 2 * m->L2;
        m->w_l12 = calloc(sz_l12, 4); m->m_l12 = calloc(sz_l12, 4); m->v_l12 = calloc(sz_l12, 4);
        m->b_l2  = calloc(sz_bl2, 4); m->m_bl2 = calloc(sz_bl2, 4); m->v_bl2 = calloc(sz_bl2, 4);
        m->w_l2o = calloc(sz_l2o, 4); m->m_l2o = calloc(sz_l2o, 4); m->v_l2o = calloc(sz_l2o, 4);
        float s12 = 1.0f / sqrtf((float)(2 * H));
        float s2o = 1.0f / sqrtf((float)(2 * m->L2));
        for (size_t i = 0; i < sz_l12; i++) m->w_l12[i] = (randf() * 2.0f - 1.0f) * s12;
        for (size_t i = 0; i < sz_l2o; i++) m->w_l2o[i] = (randf() * 2.0f - 1.0f) * s2o;
    }
    if (m->arch == 2) {
        size_t sz_pw0 = (size_t)192 * m->pk_H;
        m->pk_w0 = calloc(sz_pw0, 4); m->m_pkw0 = calloc(sz_pw0, 4); m->v_pkw0 = calloc(sz_pw0, 4);
        m->pk_b0 = calloc(m->pk_H, 4); m->m_pkb0 = calloc(m->pk_H, 4); m->v_pkb0 = calloc(m->pk_H, 4);
        float sp0 = 1.0f / sqrtf(16.0f);
        for (size_t i = 0; i < sz_pw0; i++) m->pk_w0[i] = (randf() * 2.0f - 1.0f) * sp0;
        if (m->pk_L2 == 0) {
            size_t sz_pw1 = (size_t)N_BUCKETS * 2 * m->pk_H;
            m->pk_w1 = calloc(sz_pw1, 4); m->m_pkw1 = calloc(sz_pw1, 4); m->v_pkw1 = calloc(sz_pw1, 4);
            float sp1 = 0.5f / sqrtf((float)(2 * m->pk_H));
            for (size_t i = 0; i < sz_pw1; i++) m->pk_w1[i] = (randf() * 2.0f - 1.0f) * sp1;
        } else {
            size_t sz_pw1 = (size_t)2 * m->pk_H * m->pk_L2;
            size_t sz_pw2 = (size_t)N_BUCKETS * 2 * m->pk_L2;
            m->pk_w1 = calloc(sz_pw1, 4); m->m_pkw1 = calloc(sz_pw1, 4); m->v_pkw1 = calloc(sz_pw1, 4);
            m->pk_b1 = calloc(m->pk_L2, 4); m->m_pkb1 = calloc(m->pk_L2, 4); m->v_pkb1 = calloc(m->pk_L2, 4);
            m->pk_w2 = calloc(sz_pw2, 4); m->m_pkw2 = calloc(sz_pw2, 4); m->v_pkw2 = calloc(sz_pw2, 4);
            float sp1 = 1.0f / sqrtf((float)(2 * m->pk_H));
            float sp2 = 0.5f / sqrtf((float)(2 * m->pk_L2));
            for (size_t i = 0; i < sz_pw1; i++) m->pk_w1[i] = (randf() * 2.0f - 1.0f) * sp1;
            for (size_t i = 0; i < sz_pw2; i++) m->pk_w2[i] = (randf() * 2.0f - 1.0f) * sp2;
        }
    }
}

/* Forward pass for one position (float) */
static float forward_one(const Model *m, const Pos *pos)
{
    int H = m->H, nf = pos->nf, bkt = pos->bucket;
    const uint16_t *fu = (pos->stm == 0) ? pos->wf : pos->bf;
    const uint16_t *ft = (pos->stm == 0) ? pos->bf : pos->wf;
    int kb_u = (pos->stm == 0) ? pos->w_kb : pos->b_kb;
    int kb_t = (pos->stm == 0) ? pos->b_kb : pos->w_kb;

    float au[MAX_H], at[MAX_H];
    for (int j = 0; j < H; j++) { au[j] = m->b0[j]; at[j] = m->b0[j]; }

    for (int i = 0; i < nf; i++) {
        int u = fu[i], t = ft[i];
        const float *su = &m->w0_sh[(size_t)u * H];
        const float *st = &m->w0_sh[(size_t)t * H];
        if (m->arch == 0 && m->n_kb > 1) {
            if (!m->rf_delta) {
                const float *du = &m->w0_kb[((size_t)kb_u * 768 + u) * H];
                const float *dt = &m->w0_kb[((size_t)kb_t * 768 + t) * H];
                for (int j = 0; j < H; j++) { au[j] += su[j] + du[j]; at[j] += st[j] + dt[j]; }
            } else {
                int pu = u >> 6, ru = (u >> 3) & 7, flu = u & 7;
                int pt = t >> 6, rt = (t >> 3) & 7, flt = t & 7;
                const float *dru = &m->w0_kb[(((size_t)kb_u * 12 + pu) * 16 + ru) * H];
                const float *dfu = &m->w0_kb[(((size_t)kb_u * 12 + pu) * 16 + 8 + flu) * H];
                const float *drt = &m->w0_kb[(((size_t)kb_t * 12 + pt) * 16 + rt) * H];
                const float *dft = &m->w0_kb[(((size_t)kb_t * 12 + pt) * 16 + 8 + flt) * H];
                for (int j = 0; j < H; j++) {
                    au[j] += su[j] + dru[j] + dfu[j];
                    at[j] += st[j] + drt[j] + dft[j];
                }
            }
        } else {
            for (int j = 0; j < H; j++) { au[j] += su[j]; at[j] += st[j]; }
        }
    }

    float su2[MAX_H], st2[MAX_H];
    for (int j = 0; j < H; j++) {
        float x = au[j]; x = (x <= 0.0f) ? 0.0f : (x >= 1.0f ? 1.0f : x); su2[j] = x * x;
        float y = at[j]; y = (y <= 0.0f) ? 0.0f : (y >= 1.0f ? 1.0f : y); st2[j] = y * y;
    }

    float out = m->b1[bkt];
    if (m->arch != 1 || m->l2_skip) {
        const float *w1u = &m->w1[(size_t)bkt * 2 * H];
        const float *w1t = w1u + H;
        for (int j = 0; j < H; j++) out += w1u[j] * su2[j] + w1t[j] * st2[j];
    }

    if (m->arch == 1) {
        int L2 = m->L2;
        int lb = (m->l2_bkt == 2 && bkt >= 4) ? 1 : 0;
        const float *wl = &m->w_l12[(size_t)lb * 2 * H * L2];
        const float *bl = &m->b_l2[(size_t)lb * L2];
        float z[MAX_L2];
        for (int k = 0; k < L2; k++) z[k] = bl[k];
        for (int j = 0; j < H; j++) {
            float vu = su2[j];
            if (vu > 0.0f) {
                const float *r = &wl[(size_t)j * L2];
                for (int k = 0; k < L2; k++) z[k] += vu * r[k];
            }
            float vt = st2[j];
            if (vt > 0.0f) {
                const float *r = &wl[(size_t)(H + j) * L2];
                for (int k = 0; k < L2; k++) z[k] += vt * r[k];
            }
        }
        const float *wo_p = &m->w_l2o[(size_t)bkt * 2 * L2];
        const float *wo_n = wo_p + L2;
        for (int k = 0; k < L2; k++) {
            float zk = z[k];
            if (zk > 0.0f) {
                if (zk > 1.0f) zk = 1.0f;
                out += wo_p[k] * (zk * zk);
            } else if (zk < 0.0f) {
                float zn = -zk; if (zn > 1.0f) zn = 1.0f;
                out += wo_n[k] * (zn * zn);
            }
        }
    }

    if (m->arch == 2) {
        int pH = m->pk_H, npk = pos->npk;
        const uint8_t *pu = (pos->stm == 0) ? pos->pk_w : pos->pk_b;
        const uint8_t *pt = (pos->stm == 0) ? pos->pk_b : pos->pk_w;
        float pau[MAX_PKH], pat[MAX_PKH];
        for (int j = 0; j < pH; j++) { pau[j] = m->pk_b0[j]; pat[j] = m->pk_b0[j]; }
        for (int i = 0; i < npk; i++) {
            const float *wu = &m->pk_w0[(size_t)pu[i] * pH];
            const float *wt = &m->pk_w0[(size_t)pt[i] * pH];
            for (int j = 0; j < pH; j++) { pau[j] += wu[j]; pat[j] += wt[j]; }
        }
        float psu[MAX_PKH], pst[MAX_PKH];
        for (int j = 0; j < pH; j++) {
            float x = pau[j]; x = (x <= 0.0f) ? 0.0f : (x >= 1.0f ? 1.0f : x); psu[j] = x * x;
            float y = pat[j]; y = (y <= 0.0f) ? 0.0f : (y >= 1.0f ? 1.0f : y); pst[j] = y * y;
        }
        if (m->pk_L2 == 0) {
            const float *wu = &m->pk_w1[(size_t)bkt * 2 * pH];
            const float *wt = wu + pH;
            for (int j = 0; j < pH; j++) out += wu[j] * psu[j] + wt[j] * pst[j];
        } else {
            int pL = m->pk_L2;
            float pz[MAX_L2];
            for (int k = 0; k < pL; k++) pz[k] = m->pk_b1[k];
            for (int j = 0; j < pH; j++) {
                float vu = psu[j];
                if (vu > 0.0f) {
                    const float *r = &m->pk_w1[(size_t)j * pL];
                    for (int k = 0; k < pL; k++) pz[k] += vu * r[k];
                }
                float vt = pst[j];
                if (vt > 0.0f) {
                    const float *r = &m->pk_w1[(size_t)(pH + j) * pL];
                    for (int k = 0; k < pL; k++) pz[k] += vt * r[k];
                }
            }
            const float *w2p = &m->pk_w2[(size_t)bkt * 2 * pL];
            const float *w2n = w2p + pL;
            for (int k = 0; k < pL; k++) {
                float zk = pz[k];
                if (zk > 0.0f) { if (zk > 1.0f) zk = 1.0f; out += w2p[k] * (zk * zk); }
                else if (zk < 0.0f) { float zn = -zk; if (zn > 1.0f) zn = 1.0f; out += w2n[k] * (zn * zn); }
            }
        }
    }
    return out;
}

static double eval_val_mse(const Model *m, size_t start, size_t end)
{
    double sum = 0.0;
    #pragma omp parallel for reduction(+:sum) schedule(static)
    for (size_t i = start; i < end; i++) {
        const Pos *pos = &g_pos[i];
        float out = forward_one(m, pos);
        double cp_w = (double)out * EVAL_SCALE;
        if (pos->stm == 1) cp_w = -cp_w;
        cp_w += (double)pos->mat_w;
        double sig = 1.0 / (1.0 + exp(-K_SIG * cp_w));
        double d = sig - (double)pos->target;
        sum += d * d;
    }
    return sum / (double)(end - start);
}

/* Save binary model for host C evaluation & export!
 * Header: magic='HV35', arch, H, n_kb, kb_mode, rf_delta, L2, l2_bkt, l2_skip, pk_H, pk_L2 (11 int32) */
static void save_v35(const Model *m, const char *path)
{
    FILE *f = fopen(path, "wb");
    if (!f) { perror("save_v35"); return; }
    int32_t hdr[11] = {
        0x35335648, m->arch, m->H, m->n_kb, m->kb_mode, m->rf_delta,
        m->L2, m->l2_bkt, m->l2_skip, m->pk_H, m->pk_L2
    };
    fwrite(hdr, sizeof(int32_t), 11, f);
    fwrite(m->w0_sh, 4, (size_t)768 * m->H, f);
    size_t sz_kb = kb_size(m);
    if (sz_kb) fwrite(m->w0_kb, 4, sz_kb, f);
    fwrite(m->b0, 4, (size_t)m->H, f);
    fwrite(m->w1, 4, (size_t)N_BUCKETS * 2 * m->H, f);
    fwrite(m->b1, 4, N_BUCKETS, f);
    if (m->arch == 1) {
        fwrite(m->w_l12, 4, (size_t)m->l2_bkt * 2 * m->H * m->L2, f);
        fwrite(m->b_l2,  4, (size_t)m->l2_bkt * m->L2, f);
        fwrite(m->w_l2o, 4, (size_t)N_BUCKETS * 2 * m->L2, f);
    }
    if (m->arch == 2) {
        fwrite(m->pk_w0, 4, (size_t)192 * m->pk_H, f);
        fwrite(m->pk_b0, 4, (size_t)m->pk_H, f);
        if (m->pk_L2 == 0) {
            fwrite(m->pk_w1, 4, (size_t)N_BUCKETS * 2 * m->pk_H, f);
        } else {
            fwrite(m->pk_w1, 4, (size_t)2 * m->pk_H * m->pk_L2, f);
            fwrite(m->pk_b1, 4, (size_t)m->pk_L2, f);
            fwrite(m->pk_w2, 4, (size_t)N_BUCKETS * 2 * m->pk_L2, f);
        }
    }
    fclose(f);
    printf("Saved v35 model to %s\n", path);
}

static size_t load_epd(const char *path, int n_kb, int kb_mode, size_t *cap)
{
    FILE *f = fopen(path, "r");
    if (!f) { fprintf(stderr, "Cannot open %s\n", path); exit(1); }
    char buf[512];
    size_t added = 0;
    while (fgets(buf, sizeof(buf), f)) {
        if (g_npos >= *cap) {
            *cap = (*cap == 0) ? 2000000 : (*cap * 3 / 2);
            g_pos = realloc(g_pos, *cap * sizeof(Pos));
        }
        if (parse_epd_line(buf, &g_pos[g_npos], n_kb, kb_mode)) {
            g_npos++; added++;
        }
    }
    fclose(f);
    return added;
}

int main(int argc, char **argv)
{
    Model m;
    memset(&m, 0, sizeof(m));
    m.arch = 0; m.H = 80; m.n_kb = 1; m.kb_mode = 0; m.rf_delta = 0;
    m.L2 = 4; m.l2_bkt = 1; m.l2_skip = 1;
    m.pk_H = 64; m.pk_L2 = 8;

    const char *inputs[16]; int n_in = 0;
    const char *save_path = NULL;
    int epochs = 40, batch_size = 16384;
    float lr_init = 0.004f, lr_min = 0.0002f, wd = 5e-5f, delta_lr_mul = 1.0f;
    uint64_t seed = 1;

    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--data") && i + 1 < argc) inputs[n_in++] = argv[++i];
        else if (!strcmp(argv[i], "--extra") && i + 1 < argc) inputs[n_in++] = argv[++i];
        else if (!strcmp(argv[i], "--arch") && i + 1 < argc) {
            i++;
            if (!strcmp(argv[i], "kb")) m.arch = 0;
            else if (!strcmp(argv[i], "l2")) m.arch = 1;
            else if (!strcmp(argv[i], "pk")) m.arch = 2;
        }
        else if (!strcmp(argv[i], "--H") && i + 1 < argc) m.H = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--K") && i + 1 < argc) m.n_kb = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--kb-mode") && i + 1 < argc) m.kb_mode = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--rf-delta")) m.rf_delta = 1;
        else if (!strcmp(argv[i], "--L2") && i + 1 < argc) m.L2 = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--l2-bkt") && i + 1 < argc) m.l2_bkt = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--no-skip")) m.l2_skip = 0;
        else if (!strcmp(argv[i], "--pk-H") && i + 1 < argc) m.pk_H = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--pk-L2") && i + 1 < argc) m.pk_L2 = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--epochs") && i + 1 < argc) epochs = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--batch") && i + 1 < argc) batch_size = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--lr") && i + 1 < argc) lr_init = (float)atof(argv[++i]);
        else if (!strcmp(argv[i], "--wd") && i + 1 < argc) wd = (float)atof(argv[++i]);
        else if (!strcmp(argv[i], "--delta-lr") && i + 1 < argc) delta_lr_mul = (float)atof(argv[++i]);
        else if (!strcmp(argv[i], "--seed") && i + 1 < argc) seed = (uint64_t)atoll(argv[++i]);
        else if (!strcmp(argv[i], "--save") && i + 1 < argc) save_path = argv[++i];
    }
    if (n_in == 0) { fprintf(stderr, "No --data inputs\n"); return 1; }

    g_rng = 0x9E3779B97F4A7C15ULL ^ (seed * 0xBF58476D1CE4E5B9ULL);
    for (int i = 0; i < 16; i++) xorshift64();

    printf("Heracles 3.5 Trainer: arch=%d H=%d K=%d(mode=%d,rf=%d) L2=%d(bkt=%d,skip=%d) PK=(%d,%d) epochs=%d batch=%d lr=%.4f seed=%llu\n",
           m.arch, m.H, m.n_kb, m.kb_mode, m.rf_delta, m.L2, m.l2_bkt, m.l2_skip,
           m.pk_H, m.pk_L2, epochs, batch_size, lr_init, (unsigned long long)seed);
    fflush(stdout);

    size_t cap = 0;
    for (int i = 0; i < n_in; i++) {
        size_t a = load_epd(inputs[i], m.n_kb, m.kb_mode, &cap);
        printf("  Loaded %s: +%zu -> %zu total\n", inputs[i], a, g_npos);
        fflush(stdout);
    }

    /* Exact deterministic shuffle & 95/5 split matching train_nnue.c! */
    uint64_t saved_rng = g_rng;
    g_rng = 0x123456789ABCDEF0ULL;
    for (size_t i = g_npos - 1; i > 0; i--) {
        size_t j = (size_t)(xorshift64() % (i + 1));
        Pos tmp = g_pos[i]; g_pos[i] = g_pos[j]; g_pos[j] = tmp;
    }
    g_rng = saved_rng;
    g_ntrain = (g_npos * 95) / 100;
    printf("Split: train=%zu, val=%zu\n", g_ntrain, g_npos - g_ntrain);
    fflush(stdout);

    model_init(&m);
    int H = m.H;
    int n_threads = omp_get_max_threads();
    size_t sz_sh = (size_t)768 * H;
    size_t sz_kb = kb_size(&m);
    size_t sz_w1 = (size_t)N_BUCKETS * 2 * H;
    size_t sz_l12 = (m.arch == 1) ? (size_t)m.l2_bkt * 2 * H * m.L2 : 0;
    size_t sz_bl2 = (m.arch == 1) ? (size_t)m.l2_bkt * m.L2 : 0;
    size_t sz_l2o = (m.arch == 1) ? (size_t)N_BUCKETS * 2 * m.L2 : 0;
    size_t sz_pw0 = (m.arch == 2) ? (size_t)192 * m.pk_H : 0;
    size_t sz_pw1 = (m.arch == 2) ? (m.pk_L2 == 0 ? (size_t)N_BUCKETS * 2 * m.pk_H : (size_t)2 * m.pk_H * m.pk_L2) : 0;
    size_t sz_pw2 = (m.arch == 2 && m.pk_L2 > 0) ? (size_t)N_BUCKETS * 2 * m.pk_L2 : 0;

    float **tg_sh = calloc(n_threads, sizeof(float*));
    float **tg_kb = calloc(n_threads, sizeof(float*));
    float **tg_b0 = calloc(n_threads, sizeof(float*));
    float **tg_w1 = calloc(n_threads, sizeof(float*));
    float **tg_b1 = calloc(n_threads, sizeof(float*));
    float **tg_l12 = calloc(n_threads, sizeof(float*));
    float **tg_bl2 = calloc(n_threads, sizeof(float*));
    float **tg_l2o = calloc(n_threads, sizeof(float*));
    float **tg_pw0 = calloc(n_threads, sizeof(float*));
    float **tg_pb0 = calloc(n_threads, sizeof(float*));
    float **tg_pw1 = calloc(n_threads, sizeof(float*));
    float **tg_pb1 = calloc(n_threads, sizeof(float*));
    float **tg_pw2 = calloc(n_threads, sizeof(float*));

    for (int t = 0; t < n_threads; t++) {
        tg_sh[t] = calloc(sz_sh, 4);
        if (sz_kb) tg_kb[t] = calloc(sz_kb, 4);
        tg_b0[t] = calloc(H, 4);
        tg_w1[t] = calloc(sz_w1, 4);
        tg_b1[t] = calloc(N_BUCKETS, 4);
        if (sz_l12) { tg_l12[t] = calloc(sz_l12, 4); tg_bl2[t] = calloc(sz_bl2, 4); tg_l2o[t] = calloc(sz_l2o, 4); }
        if (sz_pw0) {
            tg_pw0[t] = calloc(sz_pw0, 4); tg_pb0[t] = calloc(m.pk_H, 4); tg_pw1[t] = calloc(sz_pw1, 4);
            if (sz_pw2) { tg_pb1[t] = calloc(m.pk_L2, 4); tg_pw2[t] = calloc(sz_pw2, 4); }
        }
    }

    size_t *order = malloc(g_ntrain * sizeof(size_t));
    for (size_t i = 0; i < g_ntrain; i++) order[i] = i;

    const float w0_clamp = 127.0f / 64.0f;
    const float k_scale = (float)(K_SIG * EVAL_SCALE);
    int step = 0;
    double t0 = omp_get_wtime();

    for (int ep = 1; ep <= epochs; ep++) {
        for (size_t i = g_ntrain - 1; i > 0; i--) {
            size_t j = (size_t)(xorshift64() % (i + 1));
            size_t tmp = order[i]; order[i] = order[j]; order[j] = tmp;
        }
        float prog = (float)(ep - 1) / (float)(epochs > 1 ? epochs - 1 : 1);
        float lr = lr_min + 0.5f * (lr_init - lr_min) * (1.0f + cosf(3.14159265f * prog));
        double ep_loss = 0.0;

        for (size_t bstart = 0; bstart < g_ntrain; bstart += (size_t)batch_size) {
            size_t bend = bstart + (size_t)batch_size;
            if (bend > g_ntrain) bend = g_ntrain;
            float inv_bs = 1.0f / (float)(bend - bstart);

            #pragma omp parallel reduction(+:ep_loss)
            {
                int tid = omp_get_thread_num();
                float *gsh = tg_sh[tid], *gkb = tg_kb[tid], *gb0 = tg_b0[tid], *gw1 = tg_w1[tid], *gb1 = tg_b1[tid];
                float *gl12 = tg_l12[tid], *gbl2 = tg_bl2[tid], *gl2o = tg_l2o[tid];
                float *gpw0 = tg_pw0[tid], *gpb0 = tg_pb0[tid], *gpw1 = tg_pw1[tid], *gpb1 = tg_pb1[tid], *gpw2 = tg_pw2[tid];

                memset(gsh, 0, sz_sh * 4);
                if (sz_kb) memset(gkb, 0, sz_kb * 4);
                memset(gb0, 0, (size_t)H * 4);
                memset(gw1, 0, sz_w1 * 4);
                memset(gb1, 0, N_BUCKETS * 4);
                if (sz_l12) { memset(gl12, 0, sz_l12 * 4); memset(gbl2, 0, sz_bl2 * 4); memset(gl2o, 0, sz_l2o * 4); }
                if (sz_pw0) {
                    memset(gpw0, 0, sz_pw0 * 4); memset(gpb0, 0, (size_t)m.pk_H * 4); memset(gpw1, 0, sz_pw1 * 4);
                    if (sz_pw2) { memset(gpb1, 0, (size_t)m.pk_L2 * 4); memset(gpw2, 0, sz_pw2 * 4); }
                }

                #pragma omp for schedule(static)
                for (size_t bi = bstart; bi < bend; bi++) {
                    const Pos *pos = &g_pos[order[bi]];
                    int nf = pos->nf, bkt = pos->bucket;
                    const uint16_t *fu = (pos->stm == 0) ? pos->wf : pos->bf;
                    const uint16_t *ft = (pos->stm == 0) ? pos->bf : pos->wf;
                    int kb_u = (pos->stm == 0) ? pos->w_kb : pos->b_kb;
                    int kb_t = (pos->stm == 0) ? pos->b_kb : pos->w_kb;

                    float au[MAX_H], at[MAX_H];
                    for (int j = 0; j < H; j++) { au[j] = m.b0[j]; at[j] = m.b0[j]; }
                    for (int i = 0; i < nf; i++) {
                        int u = fu[i], t = ft[i];
                        const float *su = &m.w0_sh[(size_t)u * H];
                        const float *st = &m.w0_sh[(size_t)t * H];
                        if (m.arch == 0 && m.n_kb > 1) {
                            if (!m.rf_delta) {
                                const float *du = &m.w0_kb[((size_t)kb_u * 768 + u) * H];
                                const float *dt = &m.w0_kb[((size_t)kb_t * 768 + t) * H];
                                for (int j = 0; j < H; j++) { au[j] += su[j] + du[j]; at[j] += st[j] + dt[j]; }
                            } else {
                                int pu = u >> 6, ru = (u >> 3) & 7, flu = u & 7;
                                int pt = t >> 6, rt = (t >> 3) & 7, flt = t & 7;
                                const float *dru = &m.w0_kb[(((size_t)kb_u * 12 + pu) * 16 + ru) * H];
                                const float *dfu = &m.w0_kb[(((size_t)kb_u * 12 + pu) * 16 + 8 + flu) * H];
                                const float *drt = &m.w0_kb[(((size_t)kb_t * 12 + pt) * 16 + rt) * H];
                                const float *dft = &m.w0_kb[(((size_t)kb_t * 12 + pt) * 16 + 8 + flt) * H];
                                for (int j = 0; j < H; j++) {
                                    au[j] += su[j] + dru[j] + dfu[j];
                                    at[j] += st[j] + drt[j] + dft[j];
                                }
                            }
                        } else {
                            for (int j = 0; j < H; j++) { au[j] += su[j]; at[j] += st[j]; }
                        }
                    }

                    float auc[MAX_H], atc[MAX_H], su2[MAX_H], st2[MAX_H];
                    for (int j = 0; j < H; j++) {
                        float x = au[j]; x = (x <= 0.0f) ? 0.0f : (x >= 1.0f ? 1.0f : x); auc[j] = x; su2[j] = x * x;
                        float y = at[j]; y = (y <= 0.0f) ? 0.0f : (y >= 1.0f ? 1.0f : y); atc[j] = y; st2[j] = y * y;
                    }

                    float out = m.b1[bkt];
                    if (m.arch != 1 || m.l2_skip) {
                        const float *w1u = &m.w1[(size_t)bkt * 2 * H];
                        const float *w1t = w1u + H;
                        for (int j = 0; j < H; j++) out += w1u[j] * su2[j] + w1t[j] * st2[j];
                    }

                    float z[MAX_L2];
                    int lb = (m.l2_bkt == 2 && bkt >= 4) ? 1 : 0;
                    if (m.arch == 1) {
                        int L2 = m.L2;
                        const float *wl = &m.w_l12[(size_t)lb * 2 * H * L2];
                        const float *bl = &m.b_l2[(size_t)lb * L2];
                        for (int k = 0; k < L2; k++) z[k] = bl[k];
                        for (int j = 0; j < H; j++) {
                            float vu = su2[j];
                            if (vu > 0.0f) {
                                const float *r = &wl[(size_t)j * L2];
                                for (int k = 0; k < L2; k++) z[k] += vu * r[k];
                            }
                            float vt = st2[j];
                            if (vt > 0.0f) {
                                const float *r = &wl[(size_t)(H + j) * L2];
                                for (int k = 0; k < L2; k++) z[k] += vt * r[k];
                            }
                        }
                        const float *wo_p = &m.w_l2o[(size_t)bkt * 2 * L2];
                        const float *wo_n = wo_p + L2;
                        for (int k = 0; k < L2; k++) {
                            float zk = z[k];
                            if (zk > 0.0f) { if (zk > 1.0f) zk = 1.0f; out += wo_p[k] * (zk * zk); }
                            else if (zk < 0.0f) { float zn = -zk; if (zn > 1.0f) zn = 1.0f; out += wo_n[k] * (zn * zn); }
                        }
                    }

                    float pauc[MAX_PKH], patc[MAX_PKH], psu[MAX_PKH], pst[MAX_PKH], pz[MAX_L2];
                    const uint8_t *pk_u = (pos->stm == 0) ? pos->pk_w : pos->pk_b;
                    const uint8_t *pk_t = (pos->stm == 0) ? pos->pk_b : pos->pk_w;
                    if (m.arch == 2) {
                        int pH = m.pk_H, npk = pos->npk;
                        float pau[MAX_PKH], pat[MAX_PKH];
                        for (int j = 0; j < pH; j++) { pau[j] = m.pk_b0[j]; pat[j] = m.pk_b0[j]; }
                        for (int i = 0; i < npk; i++) {
                            const float *wu = &m.pk_w0[(size_t)pk_u[i] * pH];
                            const float *wt = &m.pk_w0[(size_t)pk_t[i] * pH];
                            for (int j = 0; j < pH; j++) { pau[j] += wu[j]; pat[j] += wt[j]; }
                        }
                        for (int j = 0; j < pH; j++) {
                            float x = pau[j]; x = (x <= 0.0f) ? 0.0f : (x >= 1.0f ? 1.0f : x); pauc[j] = x; psu[j] = x * x;
                            float y = pat[j]; y = (y <= 0.0f) ? 0.0f : (y >= 1.0f ? 1.0f : y); patc[j] = y; pst[j] = y * y;
                        }
                        if (m.pk_L2 == 0) {
                            const float *wu = &m.pk_w1[(size_t)bkt * 2 * pH];
                            const float *wt = wu + pH;
                            for (int j = 0; j < pH; j++) out += wu[j] * psu[j] + wt[j] * pst[j];
                        } else {
                            int pL = m.pk_L2;
                            for (int k = 0; k < pL; k++) pz[k] = m.pk_b1[k];
                            for (int j = 0; j < pH; j++) {
                                float vu = psu[j];
                                if (vu > 0.0f) {
                                    const float *r = &m.pk_w1[(size_t)j * pL];
                                    for (int k = 0; k < pL; k++) pz[k] += vu * r[k];
                                }
                                float vt = pst[j];
                                if (vt > 0.0f) {
                                    const float *r = &m.pk_w1[(size_t)(pH + j) * pL];
                                    for (int k = 0; k < pL; k++) pz[k] += vt * r[k];
                                }
                            }
                            const float *w2p = &m.pk_w2[(size_t)bkt * 2 * pL];
                            const float *w2n = w2p + pL;
                            for (int k = 0; k < pL; k++) {
                                float zk = pz[k];
                                if (zk > 0.0f) { if (zk > 1.0f) zk = 1.0f; out += w2p[k] * (zk * zk); }
                                else if (zk < 0.0f) { float zn = -zk; if (zn > 1.0f) zn = 1.0f; out += w2n[k] * (zn * zn); }
                            }
                        }
                    }

                    /* Loss & backward */
                    float out_w = (pos->stm == 0) ? out : -out;
                    out_w += (float)pos->mat_w * (1.0f / EVAL_SCALE);
                    float sig = 1.0f / (1.0f + expf(-k_scale * out_w));
                    float diff = sig - pos->target;
                    ep_loss += (double)(diff * diff);

                    float d_out = 2.0f * diff * sig * (1.0f - sig) * k_scale;
                    if (pos->stm == 1) d_out = -d_out;
                    gb1[bkt] += d_out;

                    float d_su2[MAX_H], d_st2[MAX_H];
                    if (m.arch != 1 || m.l2_skip) {
                        const float *w1u = &m.w1[(size_t)bkt * 2 * H];
                        const float *w1t = w1u + H;
                        float *gw1u = &gw1[(size_t)bkt * 2 * H];
                        float *gw1t = gw1u + H;
                        for (int j = 0; j < H; j++) {
                            gw1u[j] += d_out * su2[j];
                            gw1t[j] += d_out * st2[j];
                            d_su2[j] = d_out * w1u[j];
                            d_st2[j] = d_out * w1t[j];
                        }
                    } else {
                        for (int j = 0; j < H; j++) { d_su2[j] = 0.0f; d_st2[j] = 0.0f; }
                    }

                    if (m.arch == 1) {
                        int L2 = m.L2;
                        const float *wo_p = &m.w_l2o[(size_t)bkt * 2 * L2];
                        const float *wo_n = wo_p + L2;
                        float *gwo_p = &gl2o[(size_t)bkt * 2 * L2];
                        float *gwo_n = gwo_p + L2;
                        float dz[MAX_L2];
                        float *gbl = &gbl2[(size_t)lb * L2];
                        for (int k = 0; k < L2; k++) {
                            float zk = z[k];
                            if (zk > 0.0f) {
                                float zc = (zk > 1.0f) ? 1.0f : zk;
                                gwo_p[k] += d_out * (zc * zc);
                                dz[k] = (zk < 1.0f) ? (d_out * wo_p[k] * 2.0f * zc) : 0.0f;
                            } else if (zk < 0.0f) {
                                float zn = -zk; if (zn > 1.0f) zn = 1.0f;
                                gwo_n[k] += d_out * (zn * zn);
                                dz[k] = (zk > -1.0f) ? (-d_out * wo_n[k] * 2.0f * zn) : 0.0f;
                            } else {
                                dz[k] = 0.0f;
                            }
                            gbl[k] += dz[k];
                        }
                        const float *wl = &m.w_l12[(size_t)lb * 2 * H * L2];
                        float *gwl = &gl12[(size_t)lb * 2 * H * L2];
                        for (int j = 0; j < H; j++) {
                            float vu = su2[j];
                            const float *ru = &wl[(size_t)j * L2];
                            float *gru = &gwl[(size_t)j * L2];
                            float acc = 0.0f;
                            if (vu > 0.0f) {
                                for (int k = 0; k < L2; k++) { gru[k] += dz[k] * vu; acc += dz[k] * ru[k]; }
                            } else {
                                for (int k = 0; k < L2; k++) acc += dz[k] * ru[k];
                            }
                            d_su2[j] += acc;

                            float vt = st2[j];
                            const float *rt = &wl[(size_t)(H + j) * L2];
                            float *grt = &gwl[(size_t)(H + j) * L2];
                            acc = 0.0f;
                            if (vt > 0.0f) {
                                for (int k = 0; k < L2; k++) { grt[k] += dz[k] * vt; acc += dz[k] * rt[k]; }
                            } else {
                                for (int k = 0; k < L2; k++) acc += dz[k] * rt[k];
                            }
                            d_st2[j] += acc;
                        }
                    }

                    /* Main L0 backward */
                    float d_au[MAX_H], d_at[MAX_H];
                    for (int j = 0; j < H; j++) {
                        float x = auc[j], y = atc[j];
                        d_au[j] = (x > 0.0f && x < 1.0f) ? (d_su2[j] * 2.0f * x) : 0.0f;
                        d_at[j] = (y > 0.0f && y < 1.0f) ? (d_st2[j] * 2.0f * y) : 0.0f;
                        gb0[j] += d_au[j] + d_at[j];
                    }
                    for (int i = 0; i < nf; i++) {
                        int u = fu[i], t = ft[i];
                        float *gsu = &gsh[(size_t)u * H];
                        float *gst = &gsh[(size_t)t * H];
                        for (int j = 0; j < H; j++) { gsu[j] += d_au[j]; gst[j] += d_at[j]; }
                        if (m.arch == 0 && m.n_kb > 1) {
                            if (!m.rf_delta) {
                                float *gdu = &gkb[((size_t)kb_u * 768 + u) * H];
                                float *gdt = &gkb[((size_t)kb_t * 768 + t) * H];
                                for (int j = 0; j < H; j++) { gdu[j] += d_au[j]; gdt[j] += d_at[j]; }
                            } else {
                                int pu = u >> 6, ru = (u >> 3) & 7, flu = u & 7;
                                int pt = t >> 6, rt = (t >> 3) & 7, flt = t & 7;
                                float *gdru = &gkb[(((size_t)kb_u * 12 + pu) * 16 + ru) * H];
                                float *gdfu = &gkb[(((size_t)kb_u * 12 + pu) * 16 + 8 + flu) * H];
                                float *gdrt = &gkb[(((size_t)kb_t * 12 + pt) * 16 + rt) * H];
                                float *gdft = &gkb[(((size_t)kb_t * 12 + pt) * 16 + 8 + flt) * H];
                                for (int j = 0; j < H; j++) {
                                    gdru[j] += d_au[j]; gdfu[j] += d_au[j];
                                    gdrt[j] += d_at[j]; gdft[j] += d_at[j];
                                }
                            }
                        }
                    }

                    /* Pawn-King residual backward */
                    if (m.arch == 2) {
                        int pH = m.pk_H, npk = pos->npk;
                        float d_psu[MAX_PKH], d_pst[MAX_PKH];
                        if (m.pk_L2 == 0) {
                            const float *wu = &m.pk_w1[(size_t)bkt * 2 * pH];
                            const float *wt = wu + pH;
                            float *gwu = &gpw1[(size_t)bkt * 2 * pH];
                            float *gwt = gwu + pH;
                            for (int j = 0; j < pH; j++) {
                                gwu[j] += d_out * psu[j];
                                gwt[j] += d_out * pst[j];
                                d_psu[j] = d_out * wu[j];
                                d_pst[j] = d_out * wt[j];
                            }
                        } else {
                            int pL = m.pk_L2;
                            const float *w2p = &m.pk_w2[(size_t)bkt * 2 * pL];
                            const float *w2n = w2p + pL;
                            float *gw2p = &gpw2[(size_t)bkt * 2 * pL];
                            float *gw2n = gw2p + pL;
                            float dpz[MAX_L2];
                            for (int k = 0; k < pL; k++) {
                                float zk = pz[k];
                                if (zk > 0.0f) {
                                    float zc = (zk > 1.0f) ? 1.0f : zk;
                                    gw2p[k] += d_out * (zc * zc);
                                    dpz[k] = (zk < 1.0f) ? (d_out * w2p[k] * 2.0f * zc) : 0.0f;
                                } else if (zk < 0.0f) {
                                    float zn = -zk; if (zn > 1.0f) zn = 1.0f;
                                    gw2n[k] += d_out * (zn * zn);
                                    dpz[k] = (zk > -1.0f) ? (-d_out * w2n[k] * 2.0f * zn) : 0.0f;
                                } else dpz[k] = 0.0f;
                                gpb1[k] += dpz[k];
                            }
                            for (int j = 0; j < pH; j++) {
                                float vu = psu[j], acc = 0.0f;
                                const float *ru = &m.pk_w1[(size_t)j * pL];
                                float *gru = &gpw1[(size_t)j * pL];
                                for (int k = 0; k < pL; k++) { if (vu > 0.0f) gru[k] += dpz[k] * vu; acc += dpz[k] * ru[k]; }
                                d_psu[j] = acc;

                                float vt = pst[j]; acc = 0.0f;
                                const float *rt = &m.pk_w1[(size_t)(pH + j) * pL];
                                float *grt = &gpw1[(size_t)(pH + j) * pL];
                                for (int k = 0; k < pL; k++) { if (vt > 0.0f) grt[k] += dpz[k] * vt; acc += dpz[k] * rt[k]; }
                                d_pst[j] = acc;
                            }
                        }
                        float dpau[MAX_PKH], dpat[MAX_PKH];
                        for (int j = 0; j < pH; j++) {
                            float x = pauc[j], y = patc[j];
                            dpau[j] = (x > 0.0f && x < 1.0f) ? (d_psu[j] * 2.0f * x) : 0.0f;
                            dpat[j] = (y > 0.0f && y < 1.0f) ? (d_pst[j] * 2.0f * y) : 0.0f;
                            gpb0[j] += dpau[j] + dpat[j];
                        }
                        for (int i = 0; i < npk; i++) {
                            float *gwu = &gpw0[(size_t)pk_u[i] * pH];
                            float *gwt = &gpw0[(size_t)pk_t[i] * pH];
                            for (int j = 0; j < pH; j++) { gwu[j] += dpau[j]; gwt[j] += dpat[j]; }
                        }
                    }
                }
            }

            step++;
            float b1 = 0.9f, b2 = 0.999f;
            float bc1 = 1.0f / (1.0f - powf(b1, (float)step));
            float bc2 = 1.0f / (1.0f - powf(b2, (float)step));

            #pragma omp parallel for schedule(static)
            for (size_t i = 0; i < sz_sh; i++) {
                float g = 0.0f;
                for (int t = 0; t < n_threads; t++) g += tg_sh[t][i];
                if (g != 0.0f || m.m_sh[i] != 0.0f)
                    adam_step(&m.w0_sh[i], &m.m_sh[i], &m.v_sh[i], g * inv_bs, lr, b1, b2, bc1, bc2, wd, w0_clamp);
            }
            if (sz_kb) {
                float lr_d = lr * delta_lr_mul;
                float wd_d = wd * 3.0f;
                #pragma omp parallel for schedule(static)
                for (size_t i = 0; i < sz_kb; i++) {
                    float g = 0.0f;
                    for (int t = 0; t < n_threads; t++) g += tg_kb[t][i];
                    if (g != 0.0f || m.m_kb[i] != 0.0f)
                        adam_step(&m.w0_kb[i], &m.m_kb[i], &m.v_kb[i], g * inv_bs, lr_d, b1, b2, bc1, bc2, wd_d, w0_clamp);
                }
            }
            for (int j = 0; j < H; j++) {
                float g = 0.0f; for (int t = 0; t < n_threads; t++) g += tg_b0[t][j];
                adam_step(&m.b0[j], &m.m_b0[j], &m.v_b0[j], g * inv_bs, lr, b1, b2, bc1, bc2, 0.0f, 4.0f);
            }
            if (m.arch != 1 || m.l2_skip) {
                for (size_t i = 0; i < sz_w1; i++) {
                    float g = 0.0f; for (int t = 0; t < n_threads; t++) g += tg_w1[t][i];
                    adam_step(&m.w1[i], &m.m_w1[i], &m.v_w1[i], g * inv_bs, lr, b1, b2, bc1, bc2, wd, 4.0f);
                }
            }
            for (int b = 0; b < N_BUCKETS; b++) {
                float g = 0.0f; for (int t = 0; t < n_threads; t++) g += tg_b1[t][b];
                adam_step(&m.b1[b], &m.m_b1[b], &m.v_b1[b], g * inv_bs, lr, b1, b2, bc1, bc2, 0.0f, 4.0f);
            }
            if (sz_l12) {
                for (size_t i = 0; i < sz_l12; i++) {
                    float g = 0.0f; for (int t = 0; t < n_threads; t++) g += tg_l12[t][i];
                    adam_step(&m.w_l12[i], &m.m_l12[i], &m.v_l12[i], g * inv_bs, lr, b1, b2, bc1, bc2, wd, 4.0f);
                }
                for (size_t i = 0; i < sz_bl2; i++) {
                    float g = 0.0f; for (int t = 0; t < n_threads; t++) g += tg_bl2[t][i];
                    adam_step(&m.b_l2[i], &m.m_bl2[i], &m.v_bl2[i], g * inv_bs, lr, b1, b2, bc1, bc2, 0.0f, 4.0f);
                }
                for (size_t i = 0; i < sz_l2o; i++) {
                    float g = 0.0f; for (int t = 0; t < n_threads; t++) g += tg_l2o[t][i];
                    adam_step(&m.w_l2o[i], &m.m_l2o[i], &m.v_l2o[i], g * inv_bs, lr, b1, b2, bc1, bc2, wd, 4.0f);
                }
            }
            if (sz_pw0) {
                for (size_t i = 0; i < sz_pw0; i++) {
                    float g = 0.0f; for (int t = 0; t < n_threads; t++) g += tg_pw0[t][i];
                    if (g != 0.0f || m.m_pkw0[i] != 0.0f)
                        adam_step(&m.pk_w0[i], &m.m_pkw0[i], &m.v_pkw0[i], g * inv_bs, lr, b1, b2, bc1, bc2, wd, w0_clamp);
                }
                for (int j = 0; j < m.pk_H; j++) {
                    float g = 0.0f; for (int t = 0; t < n_threads; t++) g += tg_pb0[t][j];
                    adam_step(&m.pk_b0[j], &m.m_pkb0[j], &m.v_pkb0[j], g * inv_bs, lr, b1, b2, bc1, bc2, 0.0f, 4.0f);
                }
                for (size_t i = 0; i < sz_pw1; i++) {
                    float g = 0.0f; for (int t = 0; t < n_threads; t++) g += tg_pw1[t][i];
                    adam_step(&m.pk_w1[i], &m.m_pkw1[i], &m.v_pkw1[i], g * inv_bs, lr, b1, b2, bc1, bc2, wd, 4.0f);
                }
                if (sz_pw2) {
                    for (int k = 0; k < m.pk_L2; k++) {
                        float g = 0.0f; for (int t = 0; t < n_threads; t++) g += tg_pb1[t][k];
                        adam_step(&m.pk_b1[k], &m.m_pkb1[k], &m.v_pkb1[k], g * inv_bs, lr, b1, b2, bc1, bc2, 0.0f, 4.0f);
                    }
                    for (size_t i = 0; i < sz_pw2; i++) {
                        float g = 0.0f; for (int t = 0; t < n_threads; t++) g += tg_pw2[t][i];
                        adam_step(&m.pk_w2[i], &m.m_pkw2[i], &m.v_pkw2[i], g * inv_bs, lr, b1, b2, bc1, bc2, wd, 4.0f);
                    }
                }
            }
        }

        if (ep == 1 || ep % 5 == 0 || ep == epochs) {
            double vm = eval_val_mse(&m, g_ntrain, g_npos);
            printf("Epoch %2d/%d | lr=%.5f | train=%.6f | val=%.6f | %.1fs\n",
                   ep, epochs, lr, ep_loss / (double)g_ntrain, vm, omp_get_wtime() - t0);
            fflush(stdout);
        }
    }

    double final_val = eval_val_mse(&m, g_ntrain, g_npos);
    printf("\n=== FINAL Float val MSE: %.6f (locked 3.4 H112 ref = 0.003443-0.003470) ===\n", final_val);
    if (save_path) save_v35(&m, save_path);
    return 0;
}
