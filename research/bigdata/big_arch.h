/* Universal exact C/C++ evaluator for research/bigdata/ architectures (.bignet format).
 * Supports ALL feat_modes (PLAIN, KB4P, KB8, KB16, +THREAT_V1, +THREAT_V2, PK_ONLY)
 * and ALL head_types:
 *   0 = linear      (8-bkt 3-basis LUT)
 *   1 = l2          (linear skip + shared L2 -> 8-bkt out)
 *   2 = l2l3        (linear skip + shared L2 -> 8-bkt L3 -> out)
 *   3 = pw_l2l3     (linear skip + pairwise L1 -> shared L2 -> 8-bkt L3 -> out)
 *   4 = bkt_pw_l2l3 (linear skip + pairwise L1 -> 8-bkt L2 -> 8-bkt L3 -> out)
 *   5 = dual_pw_l2l3 (incremental pos H_pos + fresh tac H_tac -> pairwise+tac -> 8-bkt L2 -> 8-bkt L3)
 *
 * Includes exact per-bucket (cal_gain, cal_tempo) calibration fields matching H3.6.
 */
#ifndef BIG_ARCH_H
#define BIG_ARCH_H

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

static constexpr uint32_t BIG_MAGIC = 0x42494731u; /* "BIG1" */
static constexpr int BIG_NB = 8;
static constexpr float BIG_SCALE = 400.0f;

static inline float big_q3(float x) {
    if (x <= 0.0f) return 0.0f;
    if (x >= 1.0f) return 1.0f;
    return rintf(x * 7.0f) * (1.0f / 7.0f);
}

struct BigNetC {
    int32_t feat_mode = 0;
    int32_t head_type = 0;
    int32_t H = 0;        /* For dual_stream: H_pos */
    int32_t H_tac = 0;    /* For dual_stream: H_tac (0 otherwise) */
    int32_t l2_dim = 0;
    int32_t l3_dim = 0;
    int32_t feat_dim = 0; /* Total feature dim (or pos_dim for dual) */
    int32_t tac_dim = 0;  /* Threat feature dim for dual (0 otherwise) */
    int32_t qat_l1 = 0;

    std::vector<float> w0;      /* [feat_dim * H] */
    std::vector<float> b0;      /* [H] */
    std::vector<float> w0_tac;  /* [tac_dim * H_tac] (dual only) */
    std::vector<float> b0_tac;  /* [H_tac] (dual only) */

    /* Linear / skip readout on H_tot = H + H_tac */
    std::vector<float> w1;      /* [8 * 2 * H_tot] */
    std::vector<float> u1;      /* [8 * 2 * H_tot] */
    std::vector<float> h1;      /* [8 * 2 * H_tot] */
    float b1[BIG_NB] = {0};

    /* L2: shared [l2_in * l2_dim] or 8-bucket [8 * l2_in * l2_dim] */
    std::vector<float> w2;
    std::vector<float> b2;      /* [l2_dim] or [8 * l2_dim] */
    std::vector<float> w2_out;  /* [8 * 2 * l2_dim] (head 1 only) */

    /* L3: 8-bucket [8 * (2*l2_dim) * l3_dim] */
    std::vector<float> w3;
    std::vector<float> b3;      /* [8 * l3_dim] */
    std::vector<float> w3_out;  /* [8 * 2 * l3_dim] */

    float cal_gain[BIG_NB]  = {1,1,1,1,1,1,1,1};
    float cal_tempo[BIG_NB] = {0,0,0,0,0,0,0,0};

    int l2_in_dim() const {
        if (head_type == 1 || head_type == 2 || head_type == 6) return 2 * H;
        if (head_type == 3 || head_type == 4) return H;
        if (head_type == 5) return 2 * (H + H_tac);
        return 0;
    }

    bool load(const char *path) {
        FILE *f = fopen(path, "rb");
        if (!f) return false;
        int32_t hdr[12];
        if (fread(hdr, 4, 12, f) != 12 || (uint32_t)hdr[0] != BIG_MAGIC) {
            fclose(f);
            return false;
        }
        feat_mode = hdr[1];
        head_type = hdr[2];
        H         = hdr[3];
        H_tac     = hdr[4];
        l2_dim    = hdr[5];
        l3_dim    = hdr[6];
        feat_dim  = hdr[7];
        tac_dim   = hdr[8];
        qat_l1    = hdr[9];

        auto rd = [&](std::vector<float> &v, size_t n) -> bool {
            v.resize(n);
            return n == 0 || fread(v.data(), 4, n, f) == n;
        };

        int H_tot = H + H_tac;
        int l2_in = l2_in_dim();
        int l2_copies = (head_type >= 4) ? BIG_NB : 1;

        bool ok = true;
        ok &= rd(w0, (size_t)feat_dim * H);
        ok &= rd(b0, (size_t)H);
        if (head_type == 5) {
            ok &= rd(w0_tac, (size_t)tac_dim * H_tac);
            ok &= rd(b0_tac, (size_t)H_tac);
        }
        ok &= rd(w1, (size_t)BIG_NB * 2 * H_tot);
        ok &= rd(u1, (size_t)BIG_NB * 2 * H_tot);
        ok &= rd(h1, (size_t)BIG_NB * 2 * H_tot);
        ok &= (fread(b1, 4, BIG_NB, f) == BIG_NB);

        if (head_type >= 1) {
            ok &= rd(w2, (size_t)l2_copies * l2_in * l2_dim);
            ok &= rd(b2, (size_t)l2_copies * l2_dim);
            if (head_type == 1) {
                ok &= rd(w2_out, (size_t)BIG_NB * 2 * l2_dim);
            } else {
                ok &= rd(w3, (size_t)BIG_NB * 2 * l2_dim * l3_dim);
                ok &= rd(b3, (size_t)BIG_NB * l3_dim);
                ok &= rd(w3_out, (size_t)BIG_NB * 2 * l3_dim);
            }
        }
        ok &= (fread(cal_gain, 4, BIG_NB, f) == BIG_NB);
        ok &= (fread(cal_tempo, 4, BIG_NB, f) == BIG_NB);
        fclose(f);
        return ok;
    }

    float forward_from_indices(
        const int32_t *us_idx, int nu,
        const int32_t *th_idx, int nt,
        int bkt, float mat_stm
    ) const {
        float au[512], at[512];
        int H_tot = H + H_tac;
        memcpy(au, b0.data(), (size_t)H * sizeof(float));
        memcpy(at, b0.data(), (size_t)H * sizeof(float));
        if (head_type == 5) {
            memcpy(au + H, b0_tac.data(), (size_t)H_tac * sizeof(float));
            memcpy(at + H, b0_tac.data(), (size_t)H_tac * sizeof(float));
        }

        auto accum = [&](const int32_t *idx, int n, float *dst) {
            for (int i = 0; i < n; ++i) {
                int id = idx[i];
                if (id < feat_dim) {
                    const float *row = w0.data() + (size_t)id * H;
                    for (int j = 0; j < H; ++j) dst[j] += row[j];
                } else if (head_type == 5 && id < feat_dim + tac_dim) {
                    const float *row = w0_tac.data() + (size_t)(id - feat_dim) * H_tac;
                    for (int j = 0; j < H_tac; ++j) dst[H + j] += row[j];
                }
            }
            for (int j = 0; j < H_tot; ++j) {
                if (dst[j] < 0.0f) dst[j] = 0.0f;
                else if (dst[j] > 1.0f) dst[j] = 1.0f;
            }
        };
        accum(us_idx, nu, au);
        accum(th_idx, nt, at);

        /* Linear / skip readout */
        size_t boff = (size_t)bkt * 2 * H_tot;
        const float *wu = w1.data() + boff, *wt = wu + H_tot;
        const float *uu = u1.data() + boff, *ut = uu + H_tot;
        const float *hu = h1.data() + boff, *ht = hu + H_tot;
        float o = b1[bkt];
        for (int j = 0; j < H_tot; ++j) {
            float x = au[j], y = at[j];
            float hx = x > 0.5f ? x - 0.5f : 0.0f;
            float hy = y > 0.5f ? y - 0.5f : 0.0f;
            o += wu[j] * x * x + wt[j] * y * y
               + uu[j] * x + ut[j] * y
               + hu[j] * hx * hx + ht[j] * hy * hy;
        }

        if (head_type >= 1) {
            float x1[1024];
            int l2_in = l2_in_dim();
            if (head_type == 1 || head_type == 2 || head_type == 5 || head_type == 6) {
                for (int j = 0; j < H_tot; ++j) {
                    x1[j]         = qat_l1 ? big_q3(au[j]) : au[j];
                    x1[H_tot + j] = qat_l1 ? big_q3(at[j]) : at[j];
                }
            } else {
                int half = H / 2;
                for (int j = 0; j < half; ++j) {
                    float pu = au[j] * au[half + j];
                    float pt = at[j] * at[half + j];
                    x1[j]        = qat_l1 ? big_q3(pu) : pu;
                    x1[half + j] = qat_l1 ? big_q3(pt) : pt;
                }
            }

            float h2[64];
            const float *w2p = w2.data() + ((head_type >= 4) ? (size_t)bkt * l2_in * l2_dim : 0);
            const float *b2p = b2.data() + ((head_type >= 4) ? (size_t)bkt * l2_dim : 0);
            memcpy(h2, b2p, (size_t)l2_dim * sizeof(float));
            for (int i = 0; i < l2_in; ++i) {
                float xi = x1[i];
                if (xi == 0.0f) continue;
                const float *row = w2p + (size_t)i * l2_dim;
                for (int k = 0; k < l2_dim; ++k) h2[k] += xi * row[k];
            }
            float z2[128];
            for (int k = 0; k < l2_dim; ++k) {
                float v = h2[k] < 0.0f ? 0.0f : (h2[k] > 1.0f ? 1.0f : h2[k]);
                z2[k] = v;
                z2[l2_dim + k] = v * v;
            }

            if (head_type == 1) {
                const float *wo = w2_out.data() + (size_t)bkt * 2 * l2_dim;
                for (int k = 0; k < 2 * l2_dim; ++k) o += wo[k] * z2[k];
            } else {
                float h3[64];
                const float *w3p = w3.data() + (size_t)bkt * 2 * l2_dim * l3_dim;
                const float *b3p = b3.data() + (size_t)bkt * l3_dim;
                memcpy(h3, b3p, (size_t)l3_dim * sizeof(float));
                for (int i = 0; i < 2 * l2_dim; ++i) {
                    float zi = z2[i];
                    if (zi == 0.0f) continue;
                    const float *row = w3p + (size_t)i * l3_dim;
                    for (int k = 0; k < l3_dim; ++k) h3[k] += zi * row[k];
                }
                const float *wo = w3_out.data() + (size_t)bkt * 2 * l3_dim;
                for (int k = 0; k < l3_dim; ++k) {
                    float v = h3[k] < 0.0f ? 0.0f : (h3[k] > 1.0f ? 1.0f : h3[k]);
                    o += wo[k] * v + wo[l3_dim + k] * v * v;
                }
            }
        }

        return mat_stm + (o * BIG_SCALE) * cal_gain[bkt] + cal_tempo[bkt];
    }
};

#endif
