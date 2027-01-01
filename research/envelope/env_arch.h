/* Shared exact architecture, feature extraction, and forward pass for research/envelope/.
 * Used identically by train_env.c (training/validation) and play_env.c (live UCI play). */
#ifndef ENV_ARCH_H
#define ENV_ARCH_H

#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define ENV_MAGIC     0x454E5631u
#define ENV_NB        8
#define ENV_MAX_H     256
#define ENV_L2        16
#define ENV_L3        16
#define ENV_N_PLAIN   768
#define ENV_N_KB4P    512   /* 4 king buckets * 2 pawn colors * 64 sq */
#define ENV_N_KB8     6144  /* 8 king buckets * 768 */
#define ENV_N_THREATS 864   /* 768 piece-threat + 64 (x,y) exposure + 32 king-ring */
#define ENV_SCALE     400.0f

enum {
    FEAT_PLAIN    = 0,  /* 768 mirrored PSQT */
    FEAT_KB4_PAWN = 1,  /* 768 + 4-king-bucket pawn deltas */
    FEAT_KB8      = 2,  /* 8-king-bucket full factorized L0 */
    FEAT_THREAT_BIT = 4 /* OR-ed in to add 864 O(1) visibility/threat features */
};

enum {
    HEAD_LINEAR = 0,    /* 8-bucket 3-basis LUT curve (exact 3.6 readout) */
    HEAD_L2_16  = 1,    /* 3-bit quantized sparse L1 -> 16 L2 (D0-D7 SWAR-32) + skip */
    HEAD_L2_L3  = 2     /* 3-bit sparse L1 -> 16 L2 -> 16 L3 (8 phase stacks) + skip */
};

/* Map mirrored own-king square (files 0..3, ranks 0..7) -> 4 or 8 king buckets */
static inline int env_kb4(int mksq) {
    int f = mksq & 7, r = mksq >> 3;
    return (f >= 2 ? 1 : 0) | (r >= 2 ? 2 : 0);
}

static inline int env_kb8(int mksq) {
    int f = mksq & 7, r = mksq >> 3;
    if (r == 0) return f <= 1 ? 0 : (f == 2 ? 1 : 2);
    if (r == 1) return f <= 1 ? 3 : 4;
    if (r <= 3) return f <= 1 ? 5 : 6;
    return 7;
}

static const int ENV_PVAL[6] = { 95, 380, 400, 500, 1020, 0 };

static inline int env_gain_bin(int g) {
    if (g <= 0) return 0;
    if (g < 95) return 1;
    if (g < 220) return 2;
    if (g < 350) return 3;
    if (g < 480) return 4;
    if (g < 680) return 5;
    if (g < 950) return 6;
    return 7;
}

/* Compute exact 6-bit piece-type attack maps for both colors (exact match to visibility/ line codes). */
static void env_attack_maps(const uint8_t sq[], const uint8_t pc[], int nf, uint8_t att[2][64]) {
    uint8_t occ[64];
    memset(occ, 0, 64);
    memset(att, 0, 128);
    for (int i = 0; i < nf; ++i) occ[sq[i]] = pc[i] + 1;

    static const int ndr[8] = {-2,-2,-1,-1, 1, 1, 2, 2};
    static const int ndf[8] = {-1, 1,-2, 2,-2, 2,-1, 1};
    static const int kdr[8] = {-1,-1,-1, 0, 0, 1, 1, 1};
    static const int kdf[8] = {-1, 0, 1,-1, 1,-1, 0, 1};
    static const int bdr[4] = {-1,-1, 1, 1}, bdf[4] = {-1, 1,-1, 1};
    static const int rdr[4] = {-1, 1, 0, 0}, rdf[4] = { 0, 0,-1, 1};

    for (int i = 0; i < nf; ++i) {
        int s = sq[i], c = pc[i] / 6, pt = pc[i] % 6;
        int r = s >> 3, f = s & 7;
        uint8_t bit = (uint8_t)(1u << pt);
        if (pt == 0) {
            int nr = r + (c == 0 ? 1 : -1);
            if ((unsigned)nr < 8u) {
                if (f > 0) att[c][(nr << 3) | (f - 1)] |= bit;
                if (f < 7) att[c][(nr << 3) | (f + 1)] |= bit;
            }
        } else if (pt == 1) {
            for (int d = 0; d < 8; ++d) {
                int nr = r + ndr[d], nf2 = f + ndf[d];
                if ((unsigned)nr < 8u && (unsigned)nf2 < 8u) att[c][(nr << 3) | nf2] |= bit;
            }
        } else if (pt == 5) {
            for (int d = 0; d < 8; ++d) {
                int nr = r + kdr[d], nf2 = f + kdf[d];
                if ((unsigned)nr < 8u && (unsigned)nf2 < 8u) att[c][(nr << 3) | nf2] |= bit;
            }
        } else {
            if (pt == 2 || pt == 4) {
                for (int d = 0; d < 4; ++d) {
                    int nr = r + bdr[d], nf2 = f + bdf[d];
                    while ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                        int ns = (nr << 3) | nf2;
                        att[c][ns] |= bit;
                        if (occ[ns]) break;
                        nr += bdr[d]; nf2 += bdf[d];
                    }
                }
            }
            if (pt == 3 || pt == 4) {
                for (int d = 0; d < 4; ++d) {
                    int nr = r + rdr[d], nf2 = f + rdf[d];
                    while ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                        int ns = (nr << 3) | nf2;
                        att[c][ns] |= bit;
                        if (occ[ns]) break;
                        nr += rdr[d]; nf2 += rdf[d];
                    }
                }
            }
        }
    }
}

/* Extract active sparse indices for one perspective (side = 0 White, 1 Black).
 * Layout of flat feature space (folded):
 *   base_feat == FEAT_PLAIN:    [0..767]
 *   base_feat == FEAT_KB4_PAWN: [0..767] shared + [768..1279] kb4 pawn deltas
 *   base_feat == FEAT_KB8:      [0..767] shared + [768..6911] kb8 full deltas (folded to 6144 at export)
 *   if FEAT_THREAT_BIT:         appends [threat_base .. threat_base + 863]
 */
static inline int env_base_dim(int feat_mode) {
    int b = feat_mode & 3;
    if (b == FEAT_PLAIN) return ENV_N_PLAIN;
    if (b == FEAT_KB4_PAWN) return ENV_N_PLAIN + ENV_N_KB4P;
    return ENV_N_PLAIN + ENV_N_KB8;
}

static inline int env_total_dim(int feat_mode) {
    return env_base_dim(feat_mode) + ((feat_mode & FEAT_THREAT_BIT) ? ENV_N_THREATS : 0);
}

static int env_extract_view(
    int feat_mode, int side,
    const uint8_t sq[], const uint8_t pc[], int nf, int wk, int bk,
    const uint8_t att[2][64],
    uint16_t out_idx[96]
) {
    int ksq = side == 0 ? wk : bk;
    int flip = (side == 1 ? 56 : 0) ^ ((ksq & 7) >= 4 ? 7 : 0);
    int mksq = ksq ^ flip;
    int base = feat_mode & 3;
    int kb4 = env_kb4(mksq);
    int kb8 = env_kb8(mksq);
    int n = 0;

    for (int i = 0; i < nf; ++i) {
        int c = pc[i] / 6, pt = pc[i] % 6;
        int rel_c = c ^ side;
        int msq = sq[i] ^ flip;
        int f0 = (rel_c * 6 + pt) * 64 + msq;
        out_idx[n++] = (uint16_t)f0;
        if (base == FEAT_KB4_PAWN && pt == 0) {
            out_idx[n++] = (uint16_t)(ENV_N_PLAIN + (kb4 * 2 + rel_c) * 64 + msq);
        } else if (base == FEAT_KB8) {
            out_idx[n++] = (uint16_t)(ENV_N_PLAIN + kb8 * ENV_N_PLAIN + f0);
        }
    }

    if (feat_mode & FEAT_THREAT_BIT) {
        int tbase = env_base_dim(feat_mode);
        int max_us = 0, max_them = 0;
        for (int i = 0; i < nf; ++i) {
            int c = pc[i] / 6, pt = pc[i] % 6;
            if (pt == 5) continue;
            int s = sq[i];
            uint8_t en = att[c ^ 1][s];
            uint8_t fr = att[c][s];
            if (!en) continue;
            int cheap = __builtin_ctz((unsigned)en);
            int gain = 0;
            if (!fr) gain = ENV_PVAL[pt];
            else if (cheap < pt) gain = ENV_PVAL[pt] - ENV_PVAL[cheap];
            if (c != side) { if (gain > max_us) max_us = gain; }
            else           { if (gain > max_them) max_them = gain; }

            int rel_pc = (c ^ side) * 6 + pt;
            int msq = s ^ flip;
            int zone = (msq >> 3) >> 1; /* 0..3 */
            int st = ((en & 1) ? 1 : 0)
                   | ((cheap < pt) ? 2 : 0)
                   | ((fr == 0) ? 4 : 0)
                   | (((fr & 1) || __builtin_popcount((unsigned)fr) >= 2) ? 8 : 0);
            if (n < 93) out_idx[n++] = (uint16_t)(tbase + rel_pc * 64 + zone * 16 + st);
        }
        /* Joint (x, y) exposure feature */
        out_idx[n++] = (uint16_t)(tbase + 768 + env_gain_bin(max_us) * 8 + env_gain_bin(max_them));

        /* King-ring attack pressure (both kings) */
        static const int kdr[8] = {-1,-1,-1, 0, 0, 1, 1, 1};
        static const int kdf[8] = {-1, 0, 1,-1, 1,-1, 0, 1};
        int kings[2] = { side == 0 ? wk : bk, side == 0 ? bk : wk };
        int enemies[2] = { side ^ 1, side };
        for (int w = 0; w < 2; ++w) {
            int kr = kings[w] >> 3, kf = kings[w] & 7;
            int cnt = 0, qatt = 0;
            for (int d = 0; d < 8; ++d) {
                int nr = kr + kdr[d], nf2 = kf + kdf[d];
                if ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                    uint8_t m = att[enemies[w]][(nr << 3) | nf2];
                    if (m) {
                        cnt += __builtin_popcount((unsigned)m);
                        if (m & (1u << 4)) qatt = 1;
                    }
                }
            }
            if (cnt > 7) cnt = 7;
            out_idx[n++] = (uint16_t)(tbase + 832 + w * 16 + qatt * 8 + cnt);
        }
    }
    return n;
}

/* Quantize L1 activation to 3 bits (0, 1/7..7/7) matching D0-D7 SWAR-32 LUT levels */
static inline float env_q3(float x) {
    if (x <= 0.0f) return 0.0f;
    if (x >= 1.0f) return 1.0f;
    return rintf(x * 7.0f) * (1.0f / 7.0f);
}

/* Dynamic model container (supports arbitrary feat_mode, H, head_type) */
typedef struct {
    int feat_mode;
    int head_type;
    int H;
    int in_dim;
    int qat_l1;       /* 1 = 3-bit quantize L1->L2 inputs */
    int qat_w0;       /* 1 = quantize W0 to Heracles 1/128 codebook */
    float *w0;        /* [in_dim * H] */
    float b0[ENV_MAX_H];
    /* Linear / skip readout: 8 buckets x 2 views x H x 3 basis (w1*q^2 + u1*q + h1*max(0,q-.5)^2) */
    float w1[ENV_NB][2][ENV_MAX_H];
    float u1[ENV_NB][2][ENV_MAX_H];
    float h1[ENV_NB][2][ENV_MAX_H];
    float b1[ENV_NB];
    /* Optional sparse L2(16): shared across phases (57 KiB 68k LUT!) */
    float w2[2][ENV_MAX_H][ENV_L2];
    float b2[ENV_L2];
    /* L2 -> out (HEAD_L2_16): 8 buckets x (16 CReLU + 16 SCReLU) */
    float w2_out[ENV_NB][2 * ENV_L2];
    /* Optional L3(16) (HEAD_L2_L3): 8 buckets x (32 -> 16 -> 1) */
    float w3[ENV_NB][2 * ENV_L2][ENV_L3];
    float b3[ENV_NB][ENV_L3];
    float w3_out[ENV_NB][2 * ENV_L3];
    /* Optional post-training per-bucket calibration: out_cp = cal_gain[bkt]*raw + (stm?-1:1)*cal_tempo[bkt] */
    float cal_gain[ENV_NB];
    float cal_tempo[ENV_NB];
} EnvNet;

static inline float env_cbq(float x) {
    float t = x * 128.0f, a = fabsf(t);
    float r = a < 98.0f ? rintf(a) : 4.0f * rintf(a * 0.25f);
    if (a < 98.0f && r > 96.0f) r = 96.0f;
    if (a >= 98.0f && r > 220.0f) r = t > 237.0f ? 254.0f : 220.0f;
    return copysignf(r, t) * (1.0f / 128.0f);
}

static void env_net_alloc(EnvNet *n, int feat_mode, int head_type, int H) {
    memset(n, 0, sizeof(*n));
    n->feat_mode = feat_mode;
    n->head_type = head_type;
    n->H = H;
    n->in_dim = env_total_dim(feat_mode);
    n->w0 = (float *)calloc((size_t)n->in_dim * (size_t)H, sizeof(float));
    for (int b = 0; b < ENV_NB; ++b) { n->cal_gain[b] = 1.0f; n->cal_tempo[b] = 0.0f; }
}

static void env_net_free(EnvNet *n) {
    free(n->w0);
    n->w0 = NULL;
}

static int env_net_save(const EnvNet *n, const char *path) {
    FILE *f = fopen(path, "wb");
    if (!f) return 0;
    int32_t hdr[8] = { (int32_t)ENV_MAGIC, n->feat_mode, n->head_type, n->H,
                       n->in_dim, n->qat_l1, n->qat_w0, 0 };
    fwrite(hdr, 4, 8, f);
    fwrite(n->w0, 4, (size_t)n->in_dim * (size_t)n->H, f);
    fwrite(n->b0, 4, ENV_MAX_H, f);
    fwrite(n->w1, 4, sizeof(n->w1) / 4, f);
    fwrite(n->u1, 4, sizeof(n->u1) / 4, f);
    fwrite(n->h1, 4, sizeof(n->h1) / 4, f);
    fwrite(n->b1, 4, ENV_NB, f);
    fwrite(n->w2, 4, sizeof(n->w2) / 4, f);
    fwrite(n->b2, 4, ENV_L2, f);
    fwrite(n->w2_out, 4, sizeof(n->w2_out) / 4, f);
    fwrite(n->w3, 4, sizeof(n->w3) / 4, f);
    fwrite(n->b3, 4, sizeof(n->b3) / 4, f);
    fwrite(n->w3_out, 4, sizeof(n->w3_out) / 4, f);
    fwrite(n->cal_gain, 4, ENV_NB, f);
    fwrite(n->cal_tempo, 4, ENV_NB, f);
    fclose(f);
    return 1;
}

static int env_net_load(EnvNet *n, const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    int32_t hdr[8];
    if (fread(hdr, 4, 8, f) != 8 || (uint32_t)hdr[0] != ENV_MAGIC) { fclose(f); return 0; }
    env_net_alloc(n, hdr[1], hdr[2], hdr[3]);
    if (n->in_dim != hdr[4]) { fclose(f); env_net_free(n); return 0; }
    n->qat_l1 = hdr[5];
    n->qat_w0 = hdr[6];
    size_t ok = 1;
    ok &= fread(n->w0, 4, (size_t)n->in_dim * (size_t)n->H, f) == (size_t)n->in_dim * (size_t)n->H;
    ok &= fread(n->b0, 4, ENV_MAX_H, f) == ENV_MAX_H;
    ok &= fread(n->w1, 4, sizeof(n->w1) / 4, f) == sizeof(n->w1) / 4;
    ok &= fread(n->u1, 4, sizeof(n->u1) / 4, f) == sizeof(n->u1) / 4;
    ok &= fread(n->h1, 4, sizeof(n->h1) / 4, f) == sizeof(n->h1) / 4;
    ok &= fread(n->b1, 4, ENV_NB, f) == ENV_NB;
    ok &= fread(n->w2, 4, sizeof(n->w2) / 4, f) == sizeof(n->w2) / 4;
    ok &= fread(n->b2, 4, ENV_L2, f) == ENV_L2;
    ok &= fread(n->w2_out, 4, sizeof(n->w2_out) / 4, f) == sizeof(n->w2_out) / 4;
    ok &= fread(n->w3, 4, sizeof(n->w3) / 4, f) == sizeof(n->w3) / 4;
    ok &= fread(n->b3, 4, sizeof(n->b3) / 4, f) == sizeof(n->b3) / 4;
    ok &= fread(n->w3_out, 4, sizeof(n->w3_out) / 4, f) == sizeof(n->w3_out) / 4;
    ok &= fread(n->cal_gain, 4, ENV_NB, f) == ENV_NB;
    ok &= fread(n->cal_tempo, 4, ENV_NB, f) == ENV_NB;
    fclose(f);
    return (int)ok;
}

/* Forward pass returning side-to-move centipawn score (including mat_stm and calibration). */
static float env_forward_stm(
    const EnvNet *n,
    const uint8_t sq[], const uint8_t pc[], int nf,
    int stm, int wk, int bk, int bkt, int mat_white,
    int *out_active_l1
) {
    uint8_t att[2][64];
    if (n->feat_mode & FEAT_THREAT_BIT) env_attack_maps(sq, pc, nf, att);
    uint16_t fv[2][96];
    int nfv[2];
    nfv[0] = env_extract_view(n->feat_mode, 0, sq, pc, nf, wk, bk, att, fv[0]);
    nfv[1] = env_extract_view(n->feat_mode, 1, sq, pc, nf, wk, bk, att, fv[1]);

    int H = n->H;
    float a[2][ENV_MAX_H];
    int active = 0;
    for (int v = 0; v < 2; ++v) {
        memcpy(a[v], n->b0, (size_t)H * sizeof(float));
        for (int i = 0; i < nfv[v]; ++i) {
            const float *row = n->w0 + (size_t)fv[v][i] * (size_t)H;
            for (int j = 0; j < H; ++j) a[v][j] += row[j];
        }
        for (int j = 0; j < H; ++j) {
            float x = a[v][j];
            if (x < 0.0f) x = 0.0f;
            else if (x > 1.0f) x = 1.0f;
            a[v][j] = x;
            if (x > 0.0f) ++active;
        }
    }
    if (out_active_l1) *out_active_l1 = active;

    int us = stm, th = stm ^ 1;
    float o = n->b1[bkt];
    const float *wu = n->w1[bkt][0], *wt = n->w1[bkt][1];
    const float *uu = n->u1[bkt][0], *ut = n->u1[bkt][1];
    const float *hu = n->h1[bkt][0], *ht = n->h1[bkt][1];
    for (int j = 0; j < H; ++j) {
        float x = a[us][j], y = a[th][j];
        float hx = x > 0.5f ? x - 0.5f : 0.0f;
        float hy = y > 0.5f ? y - 0.5f : 0.0f;
        o += wu[j] * x * x + wt[j] * y * y
           + uu[j] * x + ut[j] * y
           + hu[j] * hx * hx + ht[j] * hy * hy;
    }

    if (n->head_type >= HEAD_L2_16) {
        float h2[ENV_L2];
        memcpy(h2, n->b2, sizeof(h2));
        for (int j = 0; j < H; ++j) {
            float x = n->qat_l1 ? env_q3(a[us][j]) : a[us][j];
            if (x > 0.0f) {
                const float *w = n->w2[0][j];
                for (int k = 0; k < ENV_L2; ++k) h2[k] += x * w[k];
            }
            float y = n->qat_l1 ? env_q3(a[th][j]) : a[th][j];
            if (y > 0.0f) {
                const float *w = n->w2[1][j];
                for (int k = 0; k < ENV_L2; ++k) h2[k] += y * w[k];
            }
        }
        float z2[2 * ENV_L2];
        for (int k = 0; k < ENV_L2; ++k) {
            float x = h2[k] < 0.0f ? 0.0f : (h2[k] > 1.0f ? 1.0f : h2[k]);
            z2[k] = x;
            z2[ENV_L2 + k] = x * x;
        }
        if (n->head_type == HEAD_L2_16) {
            const float *wo = n->w2_out[bkt];
            for (int k = 0; k < 2 * ENV_L2; ++k) o += wo[k] * z2[k];
        } else {
            float h3[ENV_L3];
            memcpy(h3, n->b3[bkt], sizeof(h3));
            for (int i = 0; i < 2 * ENV_L2; ++i) {
                float zi = z2[i];
                if (zi == 0.0f) continue;
                const float *w = n->w3[bkt][i];
                for (int k = 0; k < ENV_L3; ++k) h3[k] += zi * w[k];
            }
            const float *wo = n->w3_out[bkt];
            for (int k = 0; k < ENV_L3; ++k) {
                float x = h3[k] < 0.0f ? 0.0f : (h3[k] > 1.0f ? 1.0f : h3[k]);
                o += wo[k] * x + wo[ENV_L3 + k] * x * x;
            }
        }
    }

    int mat_stm = stm ? -mat_white : mat_white;
    return (float)mat_stm + (o * ENV_SCALE) * n->cal_gain[bkt] + n->cal_tempo[bkt];
}

#endif
