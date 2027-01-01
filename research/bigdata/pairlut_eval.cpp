/* Fast AVX2-friendly exact C++20 evaluator for 3-bit (8x8) & 4-bit (16x16) 2D-PairLUT (.plut).
 * Pre-folds KB8 weights at load() time (matching 68000 RAM layout) to cut L0 work in half,
 * supports arbitrary levels (8 or 16), and matches export_pairlut.py bit-for-bit. */
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>

#include "big_features.h"

static constexpr uint32_t PLUT_MAGIC = 0x504C5531u; /* "PLU1" */

struct PairLutC {
    int32_t feat_mode = 0;
    int32_t H = 0;
    int32_t feat_dim = 0;
    int32_t levels = 16;
    int32_t l2_size = 256;
    int32_t l_shift = 4;
    float q_scale = 15.0f;

    std::vector<float> w0_folded; /* For KB8: [8 * 768 * H]; else [feat_dim * H] */
    std::vector<float> b0;        /* [H] */
    std::vector<float> lut;       /* [8 * 2 * (H/2) * (levels*levels)], pre-scaled by 400*cal_gain */
    float b1_scaled[8] = {0};

    bool load(const char *path) {
        FILE *f = fopen(path, "rb");
        if (!f) return false;
        int32_t hdr[8];
        if (fread(hdr, 4, 8, f) != 8 || (uint32_t)hdr[0] != PLUT_MAGIC) {
            fclose(f);
            return false;
        }
        feat_mode = hdr[1];
        H         = hdr[2];
        feat_dim  = hdr[3];
        levels    = hdr[4] > 0 ? hdr[4] : 16;
        l2_size   = levels * levels;
        l_shift   = (levels == 8) ? 3 : 4;
        q_scale   = (float)(levels - 1);

        std::vector<float> w0_raw((size_t)feat_dim * H);
        b0.resize((size_t)H);
        lut.resize((size_t)8 * 2 * (H / 2) * l2_size);
        float b1[8], cal_gain[8], cal_tempo[8];

        bool ok = true;
        ok &= (fread(w0_raw.data(), 4, w0_raw.size(), f) == w0_raw.size());
        ok &= (fread(b0.data(), 4, b0.size(), f) == b0.size());
        ok &= (fread(lut.data(), 4, lut.size(), f) == lut.size());
        ok &= (fread(b1, 4, 8, f) == 8);
        ok &= (fread(cal_gain, 4, 8, f) == 8);
        ok &= (fread(cal_tempo, 4, 8, f) == 8);
        fclose(f);
        if (!ok) return false;

        /* Pre-fold KB8 = plain[f0] + kb8_delta[kb*768 + f0] (identical to 68000 RAM layout!) */
        if (feat_mode == 2 && feat_dim == 768 + 8 * 768) {
            w0_folded.resize((size_t)8 * 768 * H);
            for (int kb = 0; kb < 8; ++kb) {
                for (int f0 = 0; f0 < 768; ++f0) {
                    const float *p_row = w0_raw.data() + (size_t)f0 * H;
                    const float *k_row = w0_raw.data() + (size_t)(768 + kb * 768 + f0) * H;
                    float *dst = w0_folded.data() + (size_t)(kb * 768 + f0) * H;
                    for (int j = 0; j < H; ++j) dst[j] = p_row[j] + k_row[j];
                }
            }
        } else {
            w0_folded = std::move(w0_raw);
        }

        /* Pre-scale LUT and b1 by 400.0f * cal_gain[bkt] */
        int P = H / 2;
        for (int b = 0; b < 8; ++b) {
            float sc = 400.0f * cal_gain[b];
            b1_scaled[b] = b1[b] * sc + cal_tempo[b];
            float *bl = lut.data() + (size_t)b * 2 * P * l2_size;
            size_t n = (size_t)2 * P * l2_size;
            for (size_t i = 0; i < n; ++i) bl[i] *= sc;
        }
        return true;
    }

    template <int HF>
    inline int eval_fixed(const uint8_t sq[], const uint8_t pc[], int nf, int side, int wk, int bk, int bkt, int mat_white) const {
        alignas(32) float au[HF], at[HF];
        const float *b0p = b0.data();
        for (int j = 0; j < HF; ++j) { au[j] = b0p[j]; at[j] = b0p[j]; }

        int k_us = (side == 0) ? wk : bk;
        int k_th = (side == 0) ? bk : wk;
        int flip_u = (side == 1 ? 56 : 0) ^ ((k_us & 7) >= 4 ? 7 : 0);
        int flip_t = (side == 0 ? 56 : 0) ^ ((k_th & 7) >= 4 ? 7 : 0);
        const float *wu_base = w0_folded.data() + (size_t)(feat_mode == 2 ? env_kb8(k_us ^ flip_u) * 768 : 0) * HF;
        const float *wt_base = w0_folded.data() + (size_t)(feat_mode == 2 ? env_kb8(k_th ^ flip_t) * 768 : 0) * HF;

        for (int i = 0; i < nf; ++i) {
            int p = pc[i];
            int c = (p >= 6) ? 1 : 0;
            int pt = p - c * 6;
            int ru = c ^ side;
            int rt = ru ^ 1;
            int fu = (ru * 6 + pt) * 64 + (sq[i] ^ flip_u);
            int ft = (rt * 6 + pt) * 64 + (sq[i] ^ flip_t);
            const float *r_u = wu_base + (size_t)fu * HF;
            const float *r_t = wt_base + (size_t)ft * HF;
            for (int j = 0; j < HF; ++j) {
                au[j] += r_u[j];
                at[j] += r_t[j];
            }
        }

        constexpr int P = HF / 2;
        const float *lu = lut.data() + (size_t)bkt * 2 * P * l2_size;
        const float *lt = lu + (size_t)P * l2_size;
        const float qs = q_scale;
        const int maxq = levels - 1;
        const int sh = l_shift;
        const int l2 = l2_size;
        float val = b1_scaled[bkt] + (float)(side ? -mat_white : mat_white);

        auto qf = [qs, maxq](float x) -> int {
            if (x <= 0.0f) return 0;
            if (x >= 1.0f) return maxq;
            return (int)(x * qs + 0.5f);
        };
        for (int p = 0; p < P; ++p) {
            int qu = (qf(au[2 * p]) << sh) | qf(au[2 * p + 1]);
            int qt = (qf(at[2 * p]) << sh) | qf(at[2 * p + 1]);
            val += lu[(size_t)p * l2 + qu] + lt[(size_t)p * l2 + qt];
        }
        int v = (int)lrintf(val);
        return v < -20000 ? -20000 : (v > 20000 ? 20000 : v);
    }

    int eval_raw(const uint8_t sq[], const uint8_t pc[], int nf, int side, int wk, int bk, int bkt, int mat_white) const {
        if (feat_mode == 0 || feat_mode == 2) {
            if (H == 112) return eval_fixed<112>(sq, pc, nf, side, wk, bk, bkt, mat_white);
            if (H == 96)  return eval_fixed<96>(sq, pc, nf, side, wk, bk, bkt, mat_white);
            if (H == 80)  return eval_fixed<80>(sq, pc, nf, side, wk, bk, bkt, mat_white);
            if (H == 64)  return eval_fixed<64>(sq, pc, nf, side, wk, bk, bkt, mat_white);
        }
        /* Generic fallback */
        uint8_t att[2][64];
        int32_t us[64], th[64];
        int nu = big_extract_view(feat_mode, side, sq, pc, nf, wk, bk, att, us, 64);
        int nt = big_extract_view(feat_mode, side ^ 1, sq, pc, nf, wk, bk, att, th, 64);
        float au[256], at[256];
        memcpy(au, b0.data(), (size_t)H * sizeof(float));
        memcpy(at, b0.data(), (size_t)H * sizeof(float));
        for (int i = 0; i < nu; ++i) {
            const float *row = w0_folded.data() + (size_t)us[i] * H;
            for (int j = 0; j < H; ++j) au[j] += row[j];
        }
        for (int i = 0; i < nt; ++i) {
            const float *row = w0_folded.data() + (size_t)th[i] * H;
            for (int j = 0; j < H; ++j) at[j] += row[j];
        }
        int P = H / 2;
        const float *lu = lut.data() + (size_t)bkt * 2 * P * l2_size;
        const float *lt = lu + (size_t)P * l2_size;
        float val = b1_scaled[bkt] + (float)(side ? -mat_white : mat_white);
        for (int p = 0; p < P; ++p) {
            auto qf = [&](float x) -> int {
                if (x <= 0.0f) return 0;
                if (x >= 1.0f) return levels - 1;
                return (int)(x * q_scale + 0.5f);
            };
            int qu = (qf(au[2 * p]) << l_shift) | qf(au[2 * p + 1]);
            int qt = (qf(at[2 * p]) << l_shift) | qf(at[2 * p + 1]);
            val += lu[(size_t)p * l2_size + qu] + lt[(size_t)p * l2_size + qt];
        }
        int v = (int)lrintf(val);
        return v < -20000 ? -20000 : (v > 20000 ? 20000 : v);
    }
};

#ifdef PLUT_AS_BASE
static PairLutC g_base_plut;

extern "C" {

int base_plut_load(const char *path) { return g_base_plut.load(path) ? 1 : 0; }

int base_plut_eval_raw(const uint8_t sq[], const uint8_t pc[], int nf, int side, int wk, int bk, int bkt, int mat_white) {
    return g_base_plut.eval_raw(sq, pc, nf, side, wk, bk, bkt, mat_white);
}

}
#else
static PairLutC g_plut;

extern "C" {

int big_load(const char *path) { return g_plut.load(path) ? 1 : 0; }
int pk_load(const char *path) { (void)path; return 0; }

int big_eval_raw(const uint8_t sq[], const uint8_t pc[], int nf, int side, int wk, int bk, int bkt, int mat_white) {
    return g_plut.eval_raw(sq, pc, nf, side, wk, bk, bkt, mat_white);
}

int pk_eval_raw(const uint8_t sq[], const uint8_t pc[], int nf, int side, int wk, int bk, int bkt) {
    (void)sq; (void)pc; (void)nf; (void)side; (void)wk; (void)bk; (void)bkt;
    return 0;
}

}
#endif
