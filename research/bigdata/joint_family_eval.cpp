/* Complete End-to-End C++20 Evaluator for the Unified Mac Plus Architecture:
 *   - Base Evaluator: F7 (KB8 H=96, 3-bit 8x8 4xint8 SWAR 2D-PairLUT, 2.30x faster inc update!)
 *   - Family Pricer:  Joint_K16_F7 / Joint_K16_F7_T3 (.jfam, ~35 KiB quantized floppy!)
 *     Shares F7's already-maintained KB8 H=96 accumulator, F7's parent scalar, ONE shared
 *     policy_attack_maps_cnt() call, and ONE L1-sparse ctx[16] projection between BOTH
 *     the Move-Delta Table and the Family Level Judge!
 *   - Zero make_move, zero in_check, O(1) pin-mask + battery-check + ~3.1 lazy see_ge/family!
 */
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#include "policy_features.h"
#include "big_arch.h"
#include "big_features.h"

static constexpr uint32_t PLUT_MAGIC = 0x504C5531u; /* "PLU1" */
static constexpr uint32_t JFAM_MAGIC = 0x4D41464Au; /* "JFAM" */

static inline float jf_q3(float x) {
    if (x <= 0.0f) return 0.0f;
    if (x >= 1.0f) return 1.0f;
    return rintf(x * 7.0f) * (1.0f / 7.0f);
}

struct F7BaseC {
    int32_t feat_mode = 0, H = 96, feat_dim = 6912, levels = 8, l2_size = 64, l_shift = 3;
    float q_scale = 7.0f;
    std::vector<float> w0_folded, b0, lut;
    float b1_scaled[8] = {0};

    bool load(const char *path) {
        FILE *f = fopen(path, "rb");
        if (!f) return false;
        int32_t hdr[8];
        if (fread(hdr, 4, 8, f) != 8 || (uint32_t)hdr[0] != PLUT_MAGIC) { fclose(f); return false; }
        feat_mode = hdr[1]; H = hdr[2]; feat_dim = hdr[3];
        levels = hdr[4] > 0 ? hdr[4] : 16; l2_size = levels * levels;
        l_shift = (levels == 8) ? 3 : 4; q_scale = (float)(levels - 1);
        std::vector<float> w0_raw((size_t)feat_dim * H);
        b0.resize((size_t)H);
        lut.resize((size_t)8 * 2 * (H / 2) * l2_size);
        float b1[8], cg[8], ct[8];
        bool ok = true;
        ok &= fread(w0_raw.data(), 4, w0_raw.size(), f) == w0_raw.size();
        ok &= fread(b0.data(), 4, b0.size(), f) == b0.size();
        ok &= fread(lut.data(), 4, lut.size(), f) == lut.size();
        ok &= fread(b1, 4, 8, f) == 8 && fread(cg, 4, 8, f) == 8 && fread(ct, 4, 8, f) == 8;
        fclose(f);
        if (!ok) return false;
        w0_folded.resize((size_t)8 * 768 * H);
        for (int kb = 0; kb < 8; ++kb) {
            const float *kd = w0_raw.data() + (size_t)(768 + kb * 768) * H;
            float *dst = w0_folded.data() + (size_t)kb * 768 * H;
            for (int i = 0; i < 768 * H; ++i) dst[i] = w0_raw[i] + kd[i];
        }
        for (int b = 0; b < 8; ++b) {
            float sc = 400.0f * cg[b];
            b1_scaled[b] = b1[b] * sc + ct[b];
            float *lb = lut.data() + (size_t)b * 2 * (H / 2) * l2_size;
            for (int i = 0; i < 2 * (H / 2) * l2_size; ++i) lb[i] *= sc;
        }
        return true;
    }

    /* Computes F7's KB8 H=96 accumulator [au, at] AND its 2D-PairLUT scalar score!
     * If use_her_mat is true, uses caller-provided mat_white (b->mat, exact parity with pairlut_eval.cpp).
     * Otherwise computes W[6]={100,320,330,500,900,0} (exact parity with score_f7.dll used in .jfam training). */
    float eval_and_acc(const uint8_t sq[], const uint8_t pc[], int nf, int stm, int wk, int bk, int bkt,
                       int mat_white, bool use_her_mat, float au[96], float at[96]) const {
        int own = stm ? bk : wk, foe = stm ? wk : bk;
        int fu = (stm ? 56 : 0) ^ ((own & 7) >= 4 ? 7 : 0);
        int ft = (stm ? 0 : 56) ^ ((foe & 7) >= 4 ? 7 : 0);
        int kbu = env_kb8(own ^ fu), kbt = env_kb8(foe ^ ft);
        memcpy(au, b0.data(), 96 * sizeof(float));
        memcpy(at, b0.data(), 96 * sizeof(float));
        const float *wu = w0_folded.data() + (size_t)kbu * 768 * 96;
        const float *wt = w0_folded.data() + (size_t)kbt * 768 * 96;
        static const int W[6] = {100, 320, 330, 500, 900, 0};
        int mat_w = 0;
        for (int i = 0; i < nf; ++i) {
            int c = pc[i] / 6, pt = pc[i] % 6;
            if (!use_her_mat) mat_w += (c == 0 ? W[pt] : -W[pt]);
            int ru = c ^ stm, rt = ru ^ 1;
            const float *ru_w = wu + (size_t)((ru * 6 + pt) * 64 + (sq[i] ^ fu)) * 96;
            const float *rt_w = wt + (size_t)((rt * 6 + pt) * 64 + (sq[i] ^ ft)) * 96;
            for (int j = 0; j < 96; ++j) { au[j] += ru_w[j]; at[j] += rt_w[j]; }
        }
        int mw = use_her_mat ? mat_white : mat_w;
        const float *lu = lut.data() + (size_t)bkt * 96 * l2_size;
        const float *lt = lu + (size_t)48 * l2_size;
        float sum = b1_scaled[bkt] + (float)(stm ? -mw : mw);
        auto qf = [](float x) -> int {
            if (x <= 0.0f) return 0;
            if (x >= 1.0f) return 7;
            return (int)(x * 7.0f + 0.5f);
        };
        for (int p = 0; p < 48; ++p) {
            int qu = (qf(au[2 * p]) << 3) | qf(au[2 * p + 1]);
            int qt = (qf(at[2 * p]) << 3) | qf(at[2 * p + 1]);
            sum += lu[(size_t)p * l2_size + qu] + lt[(size_t)p * l2_size + qt];
        }
        for (int j = 0; j < 96; ++j) {
            au[j] = jf_q3(au[j]);
            at[j] = jf_q3(at[j]);
        }
        return sum;
    }
};

struct JointFamC {
    int32_t K = 16, R = 16, use_t3 = 0, j1 = 24, j2 = 16, use_h36 = 0, in_ctx = 0, j_in = 0;
    float gain = 100.0f, offset = 0.0f;
    std::vector<float> w_ctx, b_ctx, b_ctx_bkt;
    std::vector<float> u_from, b_from, v_to, b_to, f_from, f_to, kb8_to;
    std::vector<float> w_fl_ctx, b_fl_bkt, fl_h1, fl_b1, fl_h2;
    float j_f7g[8] = {1,1,1,1,1,1,1,1};
    std::vector<float> jw1, jb1, jw2, jb2, jw3, jb3, jws, jbs;
    BigNetC m4_t3;

    bool load(const char *path) {
        FILE *f = fopen(path, "rb");
        if (!f) return false;
        int32_t hdr[8]; float fhdr[4];
        if (fread(hdr, 4, 8, f) != 8 || (uint32_t)hdr[0] != JFAM_MAGIC || fread(fhdr, 4, 4, f) != 4) {
            fclose(f); return false;
        }
        K = hdr[1]; R = hdr[2]; use_t3 = hdr[3]; j1 = hdr[4]; j2 = hdr[5]; use_h36 = hdr[6];
        gain = fhdr[0]; offset = fhdr[1];
        in_ctx = (use_h36 ? 224 : 192) + (use_t3 ? 96 : 0) + 128;
        j_in = K + 1 + 128 + 78;
        auto rd = [&](std::vector<float> &v, size_t n) -> bool { v.resize(n); return fread(v.data(), 4, n, f) == n; };
        bool ok = true;
        ok &= rd(w_ctx, (size_t)K * in_ctx) && rd(b_ctx, K) && rd(b_ctx_bkt, (size_t)8 * K);
        ok &= rd(u_from, (size_t)384 * K) && rd(b_from, 384) && rd(v_to, (size_t)384 * K) && rd(b_to, 384);
        ok &= rd(f_from, (size_t)384 * R) && rd(f_to, (size_t)384 * R) && rd(kb8_to, (size_t)8 * 384);
        ok &= rd(w_fl_ctx, (size_t)6 * 13 * K) && rd(b_fl_bkt, (size_t)8 * 6 * 13);
        ok &= rd(fl_h1, (size_t)6 * 13 * 16) && rd(fl_b1, (size_t)6 * 16) && rd(fl_h2, (size_t)6 * 16);
        ok &= (fread(j_f7g, 4, 8, f) == 8);
        ok &= rd(jw1, (size_t)j1 * j_in) && rd(jb1, j1);
        ok &= rd(jw2, (size_t)j2 * j1) && rd(jb2, j2);
        ok &= rd(jw3, (size_t)8 * j2) && rd(jb3, 8);
        ok &= rd(jws, (size_t)8 * j_in) && rd(jbs, 8);
        fclose(f);
        if (ok && use_t3) {
            std::string s(path);
            size_t sl = s.find_last_of("/\\");
            std::string m4p = (sl == std::string::npos ? "" : s.substr(0, sl + 1)) + "M4_tcal.bignet";
            if (!m4_t3.load(m4p.c_str())) return false;
        }
        return ok;
    }
};

static F7BaseC g_f7;
static JointFamC g_jf;

static void compute_128_threats(
    const uint8_t sq[], const uint8_t pc[], int nf, int stm, int wk, int bk,
    const uint8_t att[2][64], const uint8_t cnt[2][64], float o[128]
) {
    static const float VAL[6] = {1.0f, 3.2f, 3.3f, 5.0f, 9.0f, 0.0f};
    memset(o, 0, 128 * sizeof(float));
    int en = stm ^ 1;
    int own = stm ? bk : wk, foe = stm ? wk : bk;
    float topv[2][2][3] = {{{0}}}, sumv[2][2] = {{0}};
    auto push_v = [&](int s, int k, float v) {
        sumv[s][k] += v;
        if (v > topv[s][k][0]) { topv[s][k][2] = topv[s][k][1]; topv[s][k][1] = topv[s][k][0]; topv[s][k][0] = v; }
        else if (v > topv[s][k][1]) { topv[s][k][2] = topv[s][k][1]; topv[s][k][1] = v; }
        else if (v > topv[s][k][2]) { topv[s][k][2] = v; }
    };
    uint8_t pfile[2] = {0, 0};
    for (int i = 0; i < nf; ++i) {
        int c = pc[i] / 6, pt = pc[i] % 6, s64 = sq[i], rel = c ^ stm;
        if (pt == 0) pfile[rel] |= (uint8_t)(1u << (s64 & 7));
        o[84 + rel * 6 + pt] += 0.25f;
        int opp = c ^ 1;
        uint8_t cheap = (uint8_t)((1u << pt) - 1u);
        uint8_t ea = att[opp][s64], ec = cnt[opp][s64], fc = cnt[c][s64];
        int base = (rel * 6 + pt) * 4;
        bool is_cheap = (ea & cheap) != 0, is_hang = (ea != 0 && fc == 0), is_out = (ec > fc && ec > 0);
        if (is_cheap) o[base + 0] += 0.5f;
        if (is_hang)  o[base + 1] += 0.5f;
        if (is_out)   o[base + 2] += 0.5f;
        if (fc > 0)   o[base + 3] += 0.25f;
        if (pt < 5) {
            if (is_cheap || is_hang) push_v(rel, 0, VAL[pt]);
            else if (is_out)         push_v(rel, 1, VAL[pt]);
            if (is_cheap) {
                int ca = 0; while (ca < 5 && !(ea & (1u << ca))) ++ca;
                float loss = VAL[pt] - VAL[ca];
                if (loss > o[108 + rel * 4 + 0]) { o[108 + rel * 4 + 1] = o[108 + rel * 4 + 0]; o[108 + rel * 4 + 0] = loss * 0.2f; }
                else if (loss > o[108 + rel * 4 + 1]) { o[108 + rel * 4 + 1] = loss * 0.2f; }
            }
            if (is_hang) {
                if (VAL[pt] * 0.2f > o[108 + rel * 4 + 2]) { o[108 + rel * 4 + 3] = o[108 + rel * 4 + 2]; o[108 + rel * 4 + 2] = VAL[pt] * 0.2f; }
                else if (VAL[pt] * 0.2f > o[108 + rel * 4 + 3]) { o[108 + rel * 4 + 3] = VAL[pt] * 0.2f; }
            }
        }
    }
    for (int s = 0; s < 2; ++s) {
        o[48 + s * 6 + 0] = topv[s][0][0] * 0.2f; o[48 + s * 6 + 1] = topv[s][0][1] * 0.2f; o[48 + s * 6 + 2] = sumv[s][0] * 0.1f;
        o[48 + s * 6 + 3] = topv[s][1][0] * 0.2f; o[48 + s * 6 + 4] = topv[s][1][1] * 0.2f; o[48 + s * 6 + 5] = sumv[s][1] * 0.1f;
    }
    int okr = own >> 3, okf = own & 7, ekr = foe >> 3, ekf = foe & 7;
    for (int s = 0; s < 64; ++s) {
        int r = s >> 3, f = s & 7;
        uint8_t au = att[stm][s], ae = att[en][s];
        for (int pt = 0; pt < 6; ++pt) {
            if (au & (1u << pt)) o[72 + pt] += 0.05f;
            if (ae & (1u << pt)) o[78 + pt] += 0.05f;
        }
        if (std::abs(r - okr) <= 1 && std::abs(f - okf) <= 1) {
            for (int pt = 0; pt < 6; ++pt) if (ae & (1u << pt)) o[60 + pt] += 0.25f;
            o[116] += (float)cnt[en][s] * 0.1f; o[117] += (float)cnt[stm][s] * 0.1f;
        }
        if (std::abs(r - ekr) <= 1 && std::abs(f - ekf) <= 1) {
            for (int pt = 0; pt < 6; ++pt) if (au & (1u << pt)) o[66 + pt] += 0.25f;
            o[118] += (float)cnt[stm][s] * 0.1f; o[119] += (float)cnt[en][s] * 0.1f;
        }
        if (r >= 2 && r <= 5 && f >= 2 && f <= 5) {
            if (au) o[96] += 0.08f; if (ae) o[97] += 0.08f;
            if (cnt[stm][s] > cnt[en][s]) o[98] += 0.08f;
            if (cnt[en][s] > cnt[stm][s]) o[99] += 0.08f;
        }
    }
    for (int i = 0; i < nf; ++i) {
        if (pc[i] % 6 != 0) continue;
        int c = pc[i] / 6, rel = c ^ stm, s64 = sq[i], f = s64 & 7;
        int rr = (c == 0) ? (s64 >> 3) : (7 - (s64 >> 3));
        bool passed = true;
        for (int j = 0; j < nf; ++j) {
            if (pc[j] % 6 != 0 || (pc[j] / 6) == c) continue;
            if (std::abs((sq[j] & 7) - f) > 1) continue;
            int jr = (c == 0) ? (sq[j] >> 3) : (7 - (sq[j] >> 3));
            if (jr > rr) { passed = false; break; }
        }
        if (passed) {
            o[100 + rel * 2] += 0.5f;
            if (rr / 7.0f > o[100 + rel * 2 + 1]) o[100 + rel * 2 + 1] = rr / 7.0f;
        }
    }
    for (int df = -1; df <= 1; ++df) {
        int f1 = okf + df, f2 = ekf + df;
        if (f1 >= 0 && f1 <= 7) { if (!(pfile[0] & (1u << f1))) o[104] += 0.33f; if (!(pfile[1] & (1u << f1))) o[105] += 0.33f; }
        if (f2 >= 0 && f2 <= 7) { if (!(pfile[1] & (1u << f2))) o[106] += 0.33f; if (!(pfile[0] & (1u << f2))) o[107] += 0.33f; }
    }
    o[120] = (float)std::abs(okr - ekr) / 7.0f; o[121] = (float)std::abs(okf - ekf) / 7.0f; o[122] = (float)nf / 32.0f;
}

typedef int (*see_fn_t)(const void *board_ctx, int move_idx);

extern "C" {

int jf_load_f7(const char *path) { return g_f7.load(path) ? 1 : 0; }
int jf_load_fam(const char *path) { return g_jf.load(path) ? 1 : 0; }
int jf_uses_h36(void) { return g_jf.use_h36; }

int jf_eval_f7_base(const uint8_t sq[], const uint8_t pc[], int nf, int stm, int wk, int bk, int bkt, int mat_white) {
    float au[96], at[96];
    float v = g_f7.eval_and_acc(sq, pc, nf, stm, wk, bk, bkt, mat_white, true, au, at);
    int r = (int)lrintf(v);
    return r < -20000 ? -20000 : (r > 20000 ? 20000 : r);
}

static double jf_price_family_core(
    const float *h36_au, const float *h36_at, float h36_sc_cp,
    const uint8_t sq[], const uint8_t pc[], int nf,
    int stm, int wk, int bk, int bkt,
    const uint8_t mv_pt[], const uint8_t mv_fr[], const uint8_t mv_to[],
    const uint8_t mv_special[], int n_moves,
    see_fn_t see_cb, const void *board_ctx,
    int out_delta[], int8_t out_order[], uint8_t out_plain[]
) {
    /* 1. Accumulator + parent scalar (either H3.6's already-maintained H=112 or F7's KB8 H=96!) */
    float f7_au[96], f7_at[96];
    float parent_sc = 0.0f;
    if (g_jf.use_h36) {
        parent_sc = h36_sc_cp * 0.01f;
    } else {
        parent_sc = (float)((int)lrintf(g_f7.eval_and_acc(sq, pc, nf, stm, wk, bk, bkt, 0, false, f7_au, f7_at))) * 0.01f;
    }

    /* 2. Shared att+cnt map + 8-ray pin-mask */
    uint8_t occ[64] = {0}, own_pfiles = 0;
    for (int i = 0; i < nf; ++i) {
        occ[sq[i]] = (uint8_t)(pc[i] + 1);
        if ((pc[i] / 6) == stm && (pc[i] % 6) == 0) own_pfiles |= (uint8_t)(1u << (sq[i] & 7));
    }
    uint8_t att[2][64], cnt[2][64];
    policy_attack_maps_cnt(sq, pc, nf, att, cnt);

    int en = stm ^ 1;
    int ksq = stm ? bk : wk, eksq = stm ? wk : bk;
    int flip = (stm ? 56 : 0) ^ ((ksq & 7) >= 4 ? 7 : 0);
    int kb8 = env_kb8(ksq ^ flip);

    int8_t pin_dr[64] = {0}, pin_df[64] = {0};
    {
        static const int dr8[8] = {-1,-1,-1, 0, 0, 1, 1, 1};
        static const int df8[8] = {-1, 0, 1,-1, 1,-1, 0, 1};
        int kr = ksq >> 3, kf = ksq & 7;
        for (int d = 0; d < 8; ++d) {
            bool diag = (dr8[d] != 0 && df8[d] != 0);
            int r = kr + dr8[d], f = kf + df8[d], own_sq = -1;
            while ((unsigned)r < 8u && (unsigned)f < 8u) {
                uint8_t o = occ[(r << 3) | f];
                if (o) {
                    int oc = (o - 1) / 6, opt = (o - 1) % 6;
                    if (oc == stm) { if (own_sq < 0) own_sq = (r << 3) | f; else break; }
                    else { if (own_sq >= 0 && (opt == 4 || (diag ? opt == 2 : opt == 3))) { pin_dr[own_sq] = (int8_t)dr8[d]; pin_df[own_sq] = (int8_t)df8[d]; } break; }
                }
                r += dr8[d]; f += df8[d];
            }
        }
    }

    /* 3. FAMH move classification (ZERO make_move, ZERO in_check, ~3.1 lazy see_ge!) */
    uint16_t mv_fl[256];
    uint8_t mv_use[256];
    for (int i = 0; i < n_moves; ++i) {
        int pt = mv_pt[i], fr = mv_fr[i], to = mv_to[i];
        mv_fl[i] = policy_move_flags(stm, pt, fr, to, wk, bk, occ, att, cnt, own_pfiles, flip);
        bool special = (mv_special[i] & 1) != 0;
        if (pt == 5 && att[en][to]) { out_order[i] = -3; out_plain[i] = 0; mv_use[i] = 0; continue; }
        if (pin_dr[fr] || pin_df[fr]) {
            int tdr = (to >> 3) - (fr >> 3), tdf = (to & 7) - (fr & 7);
            if (tdr * pin_df[fr] != tdf * pin_dr[fr]) { out_order[i] = -3; out_plain[i] = 0; mv_use[i] = 0; continue; }
        }
        uint8_t en_to = att[en][to], cheap_mask = (uint8_t)((1u << pt) - 1u);
        int other_def = (int)cnt[stm][to] - (pt > 0 ? 1 : 0);
        if (en_to && !(en_to & cheap_mask) && other_def <= 0 && pt != 1) {
            int mdr = (to >> 3) - (fr >> 3), mdf = (to & 7) - (fr & 7);
            if (mdr == 0 || mdf == 0 || std::abs(mdr) == std::abs(mdf)) {
                int bdr = (mdr > 0 ? -1 : (mdr < 0 ? 1 : 0)), bdf = (mdf > 0 ? -1 : (mdf < 0 ? 1 : 0));
                bool diag = (bdr != 0 && bdf != 0);
                int r = (fr >> 3) + bdr, f = (fr & 7) + bdf;
                while ((unsigned)r < 8u && (unsigned)f < 8u) {
                    uint8_t o = occ[(r << 3) | f];
                    if (o) {
                        int oc = (o - 1) / 6, opt = (o - 1) % 6;
                        if (oc == stm && (opt == 4 || (diag ? opt == 2 : opt == 3))) other_def = 1;
                        break;
                    }
                    r += bdr; f += bdf;
                }
            }
        }
        bool safe = !en_to ? true : (((en_to & cheap_mask) || other_def <= 0) ? false : (see_cb(board_ctx, i) != 0));
        bool chk = (mv_fl[i] & (1u << 12)) != 0;
        if (!chk && pt != 5) {
            int dr = (fr >> 3) - (eksq >> 3), df = (fr & 7) - (eksq & 7);
            if (dr == 0 || df == 0 || std::abs(dr) == std::abs(df)) {
                int sdr = (dr > 0) - (dr < 0), sdf = (df > 0) - (df < 0);
                int tdr = (to >> 3) - (eksq >> 3), tdf = (to & 7) - (eksq & 7);
                if (!((tdr * sdf == tdf * sdr) && ((tdr * sdr + tdf * sdf) > 0))) {
                    int r = (eksq >> 3) + sdr, f = (eksq & 7) + sdf;
                    bool clear = true;
                    while (r != (fr >> 3) || f != (fr & 7)) { if (occ[(r << 3) | f]) { clear = false; break; } r += sdr; f += sdf; }
                    if (clear) {
                        r += sdr; f += sdf;
                        bool diag = (sdr != 0 && sdf != 0);
                        while ((unsigned)r < 8u && (unsigned)f < 8u) {
                            uint8_t o = occ[(r << 3) | f];
                            if (o) {
                                int oc = (o - 1) / 6, opt = (o - 1) % 6;
                                if (oc == stm && (opt == 4 || (diag ? opt == 2 : opt == 3))) chk = true;
                                break;
                            }
                            r += sdr; f += sdf;
                        }
                    }
                }
            }
        }
        out_order[i] = chk ? (safe ? 1 : -1) : (safe ? 0 : -1);
        out_plain[i] = (!out_order[i] && !special) ? 1 : 0;
        mv_use[i] = !special ? 1 : 0;
    }

    /* 4. 128 O(1) board threats + optional M4 T3 (16.3% active) -> ONE SHARED ctx[K]! */
    float thr[128];
    compute_128_threats(sq, pc, nf, stm, wk, bk, att, cnt, thr);

    float ctx_in[512];
    int coff = 0;
    if (g_jf.use_h36) {
        for (int j = 0; j < 112; ++j) {
            ctx_in[j]       = jf_q3(h36_au[j]);
            ctx_in[112 + j] = jf_q3(h36_at[j]);
        }
        coff = 224;
    } else {
        memcpy(ctx_in, f7_au, 96 * sizeof(float));
        memcpy(ctx_in + 96, f7_at, 96 * sizeof(float));
        coff = 192;
    }
    if (g_jf.use_t3) {
        const auto &m4 = g_jf.m4_t3;
        const int Ht = m4.H_tac;
        int32_t us[160], th[160];
        int nu = big_extract_view(m4.feat_mode, stm, sq, pc, nf, wk, bk, att, us, 160);
        int nt = big_extract_view(m4.feat_mode, stm ^ 1, sq, pc, nf, wk, bk, att, th, 160);
        float *tu = ctx_in + coff, *tt = tu + 48;
        memcpy(tu, m4.b0_tac.data(), 48 * sizeof(float));
        memcpy(tt, m4.b0_tac.data(), 48 * sizeof(float));
        for (int i = 0; i < nu; ++i) if (us[i] >= m4.feat_dim) {
            const float *r = m4.w0_tac.data() + (size_t)(us[i] - m4.feat_dim) * Ht;
            for (int j = 0; j < Ht; ++j) tu[j] += r[j];
        }
        for (int i = 0; i < nt; ++i) if (th[i] >= m4.feat_dim) {
            const float *r = m4.w0_tac.data() + (size_t)(th[i] - m4.feat_dim) * Ht;
            for (int j = 0; j < Ht; ++j) tt[j] += r[j];
        }
        for (int j = 0; j < 96; ++j) tu[j] = jf_q3(tu[j]);
        coff += 96;
    }
    memcpy(ctx_in + coff, thr, 128 * sizeof(float));
    coff += 128;

    const int K = g_jf.K, R = g_jf.R;
    float ctx[32];
    const float *bbkt = g_jf.b_ctx_bkt.data() + (size_t)bkt * K;
    for (int k = 0; k < K; ++k) {
        float s = g_jf.b_ctx[k] + bbkt[k];
        const float *row = g_jf.w_ctx.data() + (size_t)k * coff;
        for (int j = 0; j < coff; ++j) s += row[j] * ctx_in[j];
        ctx[k] = jf_q3(s);
    }

    /* 5. Score all quiet move deltas using shared ctx[K] */
    float ctx_fl[6][13];
    for (int pt = 0; pt < 6; ++pt) {
        for (int f = 0; f < 13; ++f) {
            float s = g_jf.b_fl_bkt[((size_t)bkt * 6 + pt) * 13 + f];
            const float *wf = g_jf.w_fl_ctx.data() + ((size_t)pt * 13 + f) * K;
            for (int k = 0; k < K; ++k) s += ctx[k] * wf[k];
            ctx_fl[pt][f] = s;
        }
    }
    for (int m = 0; m < n_moves; ++m) {
        int pt = mv_pt[m], pfr = pt * 64 + (mv_fr[m] ^ flip), pto = pt * 64 + (mv_to[m] ^ flip);
        const float *uf = g_jf.u_from.data() + (size_t)pfr * K;
        const float *vt = g_jf.v_to.data() + (size_t)pto * K;
        float sc = g_jf.b_from[pfr] + g_jf.b_to[pto] + g_jf.kb8_to[(size_t)kb8 * 384 + pto];
        for (int k = 0; k < K; ++k) sc += ctx[k] * (uf[k] + vt[k]);
        const float *ff = g_jf.f_from.data() + (size_t)pfr * R;
        const float *ft = g_jf.f_to.data() + (size_t)pto * R;
        for (int r = 0; r < R; ++r) sc += ff[r] * ft[r];
        uint16_t fl = mv_fl[m];
        float h1[16];
        memcpy(h1, g_jf.fl_b1.data() + (size_t)pt * 16, 16 * sizeof(float));
        for (int bit = 0; bit < 13; ++bit) if (fl & (1u << bit)) {
            sc += ctx_fl[pt][bit];
            const float *w1 = g_jf.fl_h1.data() + ((size_t)pt * 13 + bit) * 16;
            for (int h = 0; h < 16; ++h) h1[h] += w1[h];
        }
        const float *w2 = g_jf.fl_h2.data() + (size_t)pt * 16;
        for (int h = 0; h < 16; ++h) {
            float v = h1[h] < 0.0f ? 0.0f : (h1[h] > 1.0f ? 1.0f : h1[h]);
            sc += v * w2[h];
        }
        out_delta[m] = ((int)lrintf(sc * 1000.0f)) / 10;
    }

    /* 6. Tiny Family Judge Head reusing shared ctx[K] + parent scalar + 128 thr + 78 fl! */
    float jx[256];
    memcpy(jx, ctx, (size_t)K * sizeof(float));
    jx[K] = parent_sc;
    memcpy(jx + K + 1, thr, 128 * sizeof(float));
    float *fl78 = jx + K + 129;
    memset(fl78, 0, 78 * sizeof(float));
    int used = 0;
    for (int i = 0; i < n_moves && used < 48; ++i) {
        if (!mv_use[i]) continue;
        ++used;
        uint16_t fl = mv_fl[i]; int pt = mv_pt[i];
        for (int j = 0; j < 13; ++j) if (fl & (1u << j)) fl78[13 * pt + j] += 0.25f;
    }
    const int jin = g_jf.j_in, j1 = g_jf.j1, j2 = g_jf.j2;
    float h1[64], h2[32];
    for (int i = 0; i < j1; ++i) {
        float v = g_jf.jb1[i];
        const float *r = g_jf.jw1.data() + (size_t)i * jin;
        for (int k = 0; k < jin; ++k) v += r[k] * jx[k];
        h1[i] = v > 0.0f ? v : 0.0f;
    }
    for (int i = 0; i < j2; ++i) {
        float v = g_jf.jb2[i];
        const float *r = g_jf.jw2.data() + (size_t)i * j1;
        for (int k = 0; k < j1; ++k) v += r[k] * h1[k];
        h2[i] = v > 0.0f ? v : 0.0f;
    }
    float v = g_jf.jb3[bkt] + g_jf.jbs[bkt] + g_jf.j_f7g[bkt] * parent_sc;
    const float *r3 = g_jf.jw3.data() + (size_t)bkt * j2;
    const float *rs = g_jf.jws.data() + (size_t)bkt * jin;
    for (int k = 0; k < j2; ++k) v += r3[k] * h2[k];
    for (int k = 0; k < jin; ++k) v += rs[k] * jx[k];
    return (double)g_jf.offset + (double)g_jf.gain * (double)v;
}

double jf_price_family(
    const uint8_t sq[], const uint8_t pc[], int nf,
    int stm, int wk, int bk, int bkt,
    const uint8_t mv_pt[], const uint8_t mv_fr[], const uint8_t mv_to[],
    const uint8_t mv_special[], int n_moves,
    see_fn_t see_cb, const void *board_ctx,
    int out_delta[], int8_t out_order[], uint8_t out_plain[]
) {
    return jf_price_family_core(nullptr, nullptr, 0.0f, sq, pc, nf, stm, wk, bk, bkt,
                                mv_pt, mv_fr, mv_to, mv_special, n_moves, see_cb, board_ctx,
                                out_delta, out_order, out_plain);
}

double jf_price_family_h36(
    const float h36_au[112], const float h36_at[112], float h36_sc_cp,
    const uint8_t sq[], const uint8_t pc[], int nf,
    int stm, int wk, int bk, int bkt,
    const uint8_t mv_pt[], const uint8_t mv_fr[], const uint8_t mv_to[],
    const uint8_t mv_special[], int n_moves,
    see_fn_t see_cb, const void *board_ctx,
    int out_delta[], int8_t out_order[], uint8_t out_plain[]
) {
    return jf_price_family_core(h36_au, h36_at, h36_sc_cp, sq, pc, nf, stm, wk, bk, bkt,
                                mv_pt, mv_fr, mv_to, mv_special, n_moves, see_cb, board_ctx,
                                out_delta, out_order, out_plain);
}

}
