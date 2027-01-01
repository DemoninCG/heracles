/* Fast unified C++20 evaluator for Family Pricing V2 (zero see_ge / zero make_move!).
 * Shares ONE policy_attack_maps_cnt() call across:
 *   1. O(1) quiet-move safety + check + king-legality classification (replaces 21x see_ge + 21x make_move!)
 *   2. Factorized Move-Delta table (delta16 / delta64 .pol68k)
 *   3. Family Judge (supports BOTH referee's judge-*.bin AND our V2 .fj2 judges with 128 O(1) threats + KB8!)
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

static constexpr uint32_t POL_MAGIC = 0x504F4C31u; /* "POL1" */
static constexpr uint32_t FJ2_MAGIC = 0x324A4646u; /* "FFJ2" */
static constexpr uint32_t FJ3_MAGIC = 0x334A4646u; /* "FFJ3" */

static inline float pol_q3(float x) {
    if (x <= 0.0f) return 0.0f;
    if (x >= 1.0f) return 1.0f;
    return rintf(x * 7.0f) * (1.0f / 7.0f);
}

struct PolTable {
    int32_t K = 16, R = 16, qat = 1;
    std::vector<float> w_ctx, b_ctx;
    std::vector<float> u_from, b_from, v_to, b_to;
    std::vector<float> f_from, f_to, kb8_to;
    std::vector<float> w_fl_ctx, b_fl_bkt, fl_h1, fl_b1, fl_h2;

    bool load(const char *path) {
        FILE *f = fopen(path, "rb");
        if (!f) return false;
        int32_t hdr[8];
        if (fread(hdr, 4, 8, f) != 8 || (uint32_t)hdr[0] != POL_MAGIC) { fclose(f); return false; }
        K = hdr[1]; R = hdr[2]; qat = hdr[3];
        auto rd = [&](std::vector<float> &v, size_t n) -> bool { v.resize(n); return fread(v.data(), 4, n, f) == n; };
        bool ok = true;
        ok &= rd(w_ctx, (size_t)224 * K); ok &= rd(b_ctx, (size_t)8 * K);
        ok &= rd(u_from, (size_t)384 * K); ok &= rd(b_from, 384);
        ok &= rd(v_to, (size_t)384 * K);   ok &= rd(b_to, 384);
        ok &= rd(f_from, (size_t)384 * R); ok &= rd(f_to, (size_t)384 * R);
        ok &= rd(kb8_to, (size_t)8 * 384);
        ok &= rd(w_fl_ctx, (size_t)6 * 13 * K); ok &= rd(b_fl_bkt, (size_t)8 * 6 * 13);
        ok &= rd(fl_h1, (size_t)6 * 13 * 16);   ok &= rd(fl_b1, (size_t)6 * 16);
        ok &= rd(fl_h2, (size_t)6 * 16);
        fclose(f);
        return ok;
    }

    void score_with_flags(
        const float au[112], const float at[112],
        int stm, int wk, int bk, int bkt,
        const uint8_t mv_pt[], const uint8_t mv_fr[], const uint8_t mv_to[],
        const uint16_t mv_fl[], int n_moves, int out_cp[]
    ) const {
        float acc[224];
        for (int i = 0; i < 112; ++i) {
            acc[i]       = qat ? pol_q3(au[i]) : au[i];
            acc[112 + i] = qat ? pol_q3(at[i]) : at[i];
        }
        float ctx[64];
        const float *bc = b_ctx.data() + (size_t)bkt * K;
        for (int k = 0; k < K; ++k) ctx[k] = bc[k];
        for (int i = 0; i < 224; ++i) {
            float xi = acc[i];
            if (xi == 0.0f) continue;
            const float *row = w_ctx.data() + (size_t)i * K;
            for (int k = 0; k < K; ++k) ctx[k] += xi * row[k];
        }
        for (int k = 0; k < K; ++k) {
            float v = ctx[k] < 0.0f ? 0.0f : (ctx[k] > 1.0f ? 1.0f : ctx[k]);
            ctx[k] = qat ? pol_q3(v) : v;
        }
        int ksq = (stm == 0) ? wk : bk;
        int flip = (stm == 1 ? 56 : 0) ^ ((ksq & 7) >= 4 ? 7 : 0);
        int kb8 = env_kb8(ksq ^ flip);

        float ctx_fl[6][13];
        for (int pt = 0; pt < 6; ++pt) {
            for (int f = 0; f < 13; ++f) {
                float s = b_fl_bkt[((size_t)bkt * 6 + pt) * 13 + f];
                const float *wf = w_fl_ctx.data() + ((size_t)pt * 13 + f) * K;
                for (int k = 0; k < K; ++k) s += ctx[k] * wf[k];
                ctx_fl[pt][f] = s;
            }
        }
        for (int m = 0; m < n_moves; ++m) {
            int pt = mv_pt[m], fr = mv_fr[m], to = mv_to[m];
            int pfr = pt * 64 + (fr ^ flip);
            int pto = pt * 64 + (to ^ flip);
            const float *uf = u_from.data() + (size_t)pfr * K;
            const float *vt = v_to.data() + (size_t)pto * K;
            float sc = b_from[pfr] + b_to[pto] + kb8_to[(size_t)kb8 * 384 + pto];
            for (int k = 0; k < K; ++k) sc += ctx[k] * (uf[k] + vt[k]);
            const float *ff = f_from.data() + (size_t)pfr * R;
            const float *ft = f_to.data() + (size_t)pto * R;
            for (int r = 0; r < R; ++r) sc += ff[r] * ft[r];
            uint16_t fl = mv_fl[m];
            float h1[16];
            memcpy(h1, fl_b1.data() + (size_t)pt * 16, 16 * sizeof(float));
            for (int bit = 0; bit < 13; ++bit) {
                if (fl & (1u << bit)) {
                    sc += ctx_fl[pt][bit];
                    const float *w1 = fl_h1.data() + ((size_t)pt * 13 + bit) * 16;
                    for (int h = 0; h < 16; ++h) h1[h] += w1[h];
                }
            }
            const float *w2 = fl_h2.data() + (size_t)pt * 16;
            for (int h = 0; h < 16; ++h) {
                float v = h1[h] < 0.0f ? 0.0f : (h1[h] > 1.0f ? 1.0f : h1[h]);
                sc += v * w2[h];
            }
            out_cp[m] = ((int)lrintf(sc * 1000.0f)) / 10; /* exact match to pol68k_score_quiets / 10 */
        }
    }
};

struct FamilyJudgeC {
    bool is_v2 = false;
    bool is_v3 = false;
    int32_t use_h36 = 1, kb8_h = 0, use_flags = 1, use_threats = 0, one = 32, two = 16, tsq_h = 0, size = 0;
    float gain = 100.0f, offset = 0.0f, scale = 1.0f;
    float m4_g[8] = {1,1,1,1,1,1,1,1};
    BigNetC m4;
    std::vector<float> w, b, kb_delta, kb_b, tsq_w, tsq_b;
    std::vector<float> w1, b1, w2, b2, w3, b3, ws, bs;

    bool load(const char *path) {
        FILE *f = fopen(path, "rb");
        if (!f) return false;
        uint32_t magic = 0;
        if (fread(&magic, 4, 1, f) != 1) { fclose(f); return false; }
        fseek(f, 0, SEEK_SET);
        auto rd = [&](std::vector<float> &v, size_t n) -> bool { v.resize(n); return fread(v.data(), 4, n, f) == n; };
        bool ok = true;
        is_v2 = false; is_v3 = false;
        if (magic == FJ3_MAGIC) {
            is_v3 = true;
            int32_t hdr[8]; float fhdr[4];
            if (fread(hdr, 4, 8, f) != 8 || fread(fhdr, 4, 4, f) != 4) { fclose(f); return false; }
            size = hdr[1]; one = hdr[2]; two = hdr[3];
            gain = fhdr[0]; offset = fhdr[1];
            use_h36 = 0; kb8_h = 0; tsq_h = 0; use_threats = 1; use_flags = 1;
            ok &= (fread(m4_g, 4, 8, f) == 8);
            /* Locate M4_tcal.bignet in same directory as .fj3 */
            std::string s(path);
            size_t sl = s.find_last_of("/\\");
            std::string m4p = (sl == std::string::npos ? "" : s.substr(0, sl + 1)) + "M4_tcal.bignet";
            if (!m4.load(m4p.c_str())) { fclose(f); return false; }
        } else if (magic == FJ2_MAGIC) {
            is_v2 = true;
            int32_t hdr[8]; float fhdr[4];
            if (fread(hdr, 4, 8, f) != 8 || fread(fhdr, 4, 4, f) != 4) { fclose(f); return false; }
            use_h36 = hdr[1]; kb8_h = hdr[2]; use_flags = hdr[3]; use_threats = hdr[4];
            one = hdr[5]; two = hdr[6]; tsq_h = hdr[7];
            gain = fhdr[0]; offset = fhdr[1]; scale = fhdr[2];
            int t3_dim = (tsq_h == -96) ? 96 : (tsq_h > 0 ? tsq_h : 0);
            size = (use_h36 ? 224 : 0) + 2 * kb8_h + t3_dim + (use_flags ? 78 : 0) + (use_threats ? 128 : 0);
            if (use_h36) { ok &= rd(w, (size_t)769 * 112); ok &= rd(b, 112); }
            if (kb8_h > 0) {
                std::vector<float> base, delta;
                ok &= rd(base, (size_t)769 * kb8_h);
                ok &= rd(delta, (size_t)8 * 769 * kb8_h);
                ok &= rd(kb_b, kb8_h);
                kb_delta.resize((size_t)8 * 769 * kb8_h);
                for (int k = 0; k < 8; ++k) {
                    for (int i = 0; i < 769 * kb8_h; ++i)
                        kb_delta[(size_t)k * 769 * kb8_h + i] = base[i] + delta[(size_t)k * 769 * kb8_h + i];
                }
            }
            if (tsq_h > 0) {
                ok &= rd(tsq_w, (size_t)3073 * tsq_h);
                ok &= rd(tsq_b, tsq_h);
            } else if (tsq_h == -96) {
                std::string s(path);
                size_t sl = s.find_last_of("/\\");
                std::string m4p = (sl == std::string::npos ? "" : s.substr(0, sl + 1)) + "M4_tcal.bignet";
                if (!m4.load(m4p.c_str())) { fclose(f); return false; }
            }
        } else {
            is_v2 = false;
            int32_t hdr[3]; float fhdr[3];
            if (fread(hdr, 4, 3, f) != 3 || fread(fhdr, 4, 3, f) != 3) { fclose(f); return false; }
            use_h36 = 1; kb8_h = 0; use_flags = hdr[0]; use_threats = 0;
            one = hdr[1]; two = hdr[2]; tsq_h = 0;
            gain = fhdr[0]; offset = fhdr[1]; scale = fhdr[2];
            size = 224 + 78 * use_flags;
            ok &= rd(w, (size_t)769 * 112); ok &= rd(b, 112);
        }
        ok &= rd(w1, (size_t)one * size); ok &= rd(b1, one);
        ok &= rd(w2, (size_t)two * one);  ok &= rd(b2, two);
        ok &= rd(w3, (size_t)8 * two);    ok &= rd(b3, 8);
        ok &= rd(ws, (size_t)8 * size);   ok &= rd(bs, 8);
        fclose(f);
        return ok;
    }

    double eval(
        const uint8_t sq[], const uint8_t pc[], int nf,
        int stm, int wk, int bk, int bkt,
        const uint8_t att[2][64], const uint8_t cnt[2][64],
        const uint8_t mv_pt[], const uint16_t mv_fl[], const uint8_t mv_use[], int n_moves
    ) const {
        static const int WORTH[6] = {100, 320, 330, 500, 900, 0};
        static const float VAL[6] = {1.0f, 3.2f, 3.3f, 5.0f, 9.0f, 0.0f};
        float x[640];
        int off = 0, material = 0;
        int own = stm ? bk : wk, foe = stm ? wk : bk;
        int fu = (stm ? 56 : 0) ^ ((own & 7) >= 4 ? 7 : 0);
        int ft = (stm ? 0 : 56) ^ ((foe & 7) >= 4 ? 7 : 0);
        int kbu = env_kb8(own ^ fu), kbt = env_kb8(foe ^ ft);

        for (int i = 0; i < nf; ++i) {
            int type = pc[i] % 6, side = (pc[i] / 6) ^ stm;
            material += side ? -WORTH[type] : WORTH[type];
        }
        if (is_v3) {
            /* Exact [M4(60), threats(128), flags(78)] matching train_judge_m4_export.py! */
            const int H = m4.H, Ht = m4.H_tac, Htot = H + Ht, l2 = m4.l2_dim, l3 = m4.l3_dim;
            int32_t us[160], th[160];
            int nu = big_extract_view(m4.feat_mode, stm, sq, pc, nf, wk, bk, att, us, 160);
            int nt = big_extract_view(m4.feat_mode, stm ^ 1, sq, pc, nf, wk, bk, att, th, 160);
            float au[256], at[256];
            memcpy(au, m4.b0.data(), (size_t)H * sizeof(float));
            memcpy(at, m4.b0.data(), (size_t)H * sizeof(float));
            memcpy(au + H, m4.b0_tac.data(), (size_t)Ht * sizeof(float));
            memcpy(at + H, m4.b0_tac.data(), (size_t)Ht * sizeof(float));
            for (int i = 0; i < nu; ++i) {
                int f = us[i];
                if (f < m4.feat_dim) { const float *r = m4.w0.data() + (size_t)f * H; for (int j = 0; j < H; ++j) au[j] += r[j]; }
                else { const float *r = m4.w0_tac.data() + (size_t)(f - m4.feat_dim) * Ht; for (int j = 0; j < Ht; ++j) au[H + j] += r[j]; }
            }
            for (int i = 0; i < nt; ++i) {
                int f = th[i];
                if (f < m4.feat_dim) { const float *r = m4.w0.data() + (size_t)f * H; for (int j = 0; j < H; ++j) at[j] += r[j]; }
                else { const float *r = m4.w0_tac.data() + (size_t)(f - m4.feat_dim) * Ht; for (int j = 0; j < Ht; ++j) at[H + j] += r[j]; }
            }
            for (int j = 0; j < Htot; ++j) {
                au[j] = m4.qat_l1 ? big_q3(au[j]) : (au[j] < 0 ? 0 : (au[j] > 1 ? 1 : au[j]));
                at[j] = m4.qat_l1 ? big_q3(at[j]) : (at[j] < 0 ? 0 : (at[j] > 1 ? 1 : at[j]));
            }
            const size_t ob = (size_t)bkt * 2 * Htot;
            float lin = m4.b1[bkt];
            for (int j = 0; j < Htot; ++j) {
                float xu = au[j], xt = at[j];
                float hu = xu > 0.5f ? xu - 0.5f : 0.0f, ht = xt > 0.5f ? xt - 0.5f : 0.0f;
                lin += xu * xu * m4.w1[ob + j] + xu * m4.u1[ob + j] + hu * hu * m4.h1[ob + j];
                lin += xt * xt * m4.w1[ob + Htot + j] + xt * m4.u1[ob + Htot + j] + ht * ht * m4.h1[ob + Htot + j];
            }
            int l2_in = 2 * Htot;
            float mh2[64];
            const float *w2b = m4.w2.data() + (size_t)bkt * l2_in * l2;
            const float *b2b = m4.b2.data() + (size_t)bkt * l2;
            for (int k = 0; k < l2; ++k) mh2[k] = b2b[k];
            for (int j = 0; j < Htot; ++j) {
                float xv = au[j]; if (xv == 0.0f) continue;
                const float *r = w2b + (size_t)j * l2;
                for (int k = 0; k < l2; ++k) mh2[k] += xv * r[k];
            }
            for (int j = 0; j < Htot; ++j) {
                float xv = at[j]; if (xv == 0.0f) continue;
                const float *r = w2b + (size_t)(Htot + j) * l2;
                for (int k = 0; k < l2; ++k) mh2[k] += xv * r[k];
            }
            for (int k = 0; k < l2; ++k) mh2[k] = mh2[k] < 0 ? 0 : (mh2[k] > 1 ? 1 : mh2[k]);
            float mh3[64];
            const float *w3b = m4.w3.data() + (size_t)bkt * (2 * l2) * l3;
            const float *b3b = m4.b3.data() + (size_t)bkt * l3;
            for (int k = 0; k < l3; ++k) mh3[k] = b3b[k];
            for (int j = 0; j < l2; ++j) {
                float x1 = mh2[j], x2 = x1 * x1;
                const float *r1 = w3b + (size_t)j * l3, *r2 = w3b + (size_t)(l2 + j) * l3;
                for (int k = 0; k < l3; ++k) mh3[k] += x1 * r1[k] + x2 * r2[k];
            }
            for (int k = 0; k < l3; ++k) mh3[k] = mh3[k] < 0 ? 0 : (mh3[k] > 1 ? 1 : mh3[k]);
            const float *w3o = m4.w3_out.data() + (size_t)bkt * 2 * l3;
            float nl = 0.0f;
            for (int k = 0; k < l3; ++k) nl += mh3[k] * w3o[k] + mh3[k] * mh3[k] * w3o[l3 + k];
            float cal_cp = m4.cal_gain[bkt] * ((lin + nl) * BIG_SCALE) + m4.cal_tempo[bkt];
            x[0] = cal_cp * 0.01f;
            x[1] = lin * 4.0f;
            for (int k = 0; k < 32; ++k) x[2 + k] = (k < l2) ? mh2[k] : 0.0f;
            for (int k = 0; k < 24; ++k) x[34 + k] = (k < l3) ? mh3[k] : 0.0f;
            x[58] = bkt / 7.0f;
            x[59] = material * 0.01f;
            off = 60;
        }
        if (use_h36) {
            memcpy(x + off, b.data(), 112 * sizeof(float));
            memcpy(x + off + 112, b.data(), 112 * sizeof(float));
            for (int i = 0; i < nf; ++i) {
                int type = pc[i] % 6, side = (pc[i] / 6) ^ stm;
                const float *u = w.data() + (size_t)112 * ((side * 6 + type) * 64 + (sq[i] ^ fu));
                const float *t = w.data() + (size_t)112 * (((side ^ 1) * 6 + type) * 64 + (sq[i] ^ ft));
                for (int k = 0; k < 112; ++k) { x[off + k] += u[k]; x[off + 112 + k] += t[k]; }
            }
            for (int k = 0; k < 224; ++k) x[off + k] = x[off + k] < 0.0f ? 0.0f : (x[off + k] > 1.0f ? 1.0f : x[off + k]);
            off += 224;
        }
        if (kb8_h > 0) {
            memcpy(x + off, kb_b.data(), (size_t)kb8_h * sizeof(float));
            memcpy(x + off + kb8_h, kb_b.data(), (size_t)kb8_h * sizeof(float));
            const float *bu = kb_delta.data() + (size_t)kbu * 769 * kb8_h;
            const float *bt = kb_delta.data() + (size_t)kbt * 769 * kb8_h;
            for (int i = 0; i < nf; ++i) {
                int type = pc[i] % 6, side = (pc[i] / 6) ^ stm;
                const float *u = bu + (size_t)kb8_h * ((side * 6 + type) * 64 + (sq[i] ^ fu));
                const float *t = bt + (size_t)kb8_h * (((side ^ 1) * 6 + type) * 64 + (sq[i] ^ ft));
                for (int k = 0; k < kb8_h; ++k) { x[off + k] += u[k]; x[off + kb8_h + k] += t[k]; }
            }
            for (int k = 0; k < 2 * kb8_h; ++k) x[off + k] = x[off + k] < 0.0f ? 0.0f : (x[off + k] > 1.0f ? 1.0f : x[off + k]);
            off += 2 * kb8_h;
        }
        if (tsq_h == -96) {
            const int Ht = m4.H_tac;
            int32_t us[160], th[160];
            int nu = big_extract_view(m4.feat_mode, stm, sq, pc, nf, wk, bk, att, us, 160);
            int nt = big_extract_view(m4.feat_mode, stm ^ 1, sq, pc, nf, wk, bk, att, th, 160);
            float *tu = x + off, *tt = tu + 48;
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
            for (int j = 0; j < 96; ++j) tu[j] = big_q3(tu[j]);
            off += 96;
        } else if (tsq_h > 0) {
            memcpy(x + off, tsq_b.data(), (size_t)tsq_h * sizeof(float));
            for (int i = 0; i < nf; ++i) {
                int c = pc[i] / 6, pt = pc[i] % 6, s64 = sq[i], rel = c ^ stm, opp = c ^ 1;
                uint8_t ea = att[opp][s64], cheap = (uint8_t)((1u << pt) - 1u);
                int st = 0;
                if (ea) {
                    if (cnt[c][s64] == 0) st = 3;
                    else if (ea & cheap)  st = 2;
                    else                  st = 1;
                }
                int idx = ((rel * 6 + pt) * 64 + (s64 ^ fu)) * 4 + st;
                const float *row = tsq_w.data() + (size_t)idx * tsq_h;
                for (int k = 0; k < tsq_h; ++k) x[off + k] += row[k];
            }
            for (int k = 0; k < tsq_h; ++k) x[off + k] = x[off + k] < 0.0f ? 0.0f : (x[off + k] > 1.0f ? 1.0f : x[off + k]);
            off += tsq_h;
        }
        if (use_flags && !is_v3) {
            memset(x + off, 0, 78 * sizeof(float));
            int used = 0;
            for (int i = 0; i < n_moves && used < 48; ++i) {
                if (!mv_use[i]) continue;
                ++used;
                uint16_t fl = mv_fl[i];
                int pt = mv_pt[i];
                for (int j = 0; j < 13; ++j) if (fl & (1u << j)) x[off + 13 * pt + j] += 0.25f;
            }
            off += 78;
        }
        if (use_threats) {
            float *o = x + off;
            memset(o, 0, 128 * sizeof(float));
            int en = stm ^ 1;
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
            off += 128;
        }
        if (is_v3) {
            memset(x + off, 0, 78 * sizeof(float));
            int used = 0;
            for (int i = 0; i < n_moves && used < 48; ++i) {
                if (!mv_use[i]) continue;
                ++used;
                uint16_t fl = mv_fl[i];
                int pt = mv_pt[i];
                for (int j = 0; j < 13; ++j) if (fl & (1u << j)) x[off + 13 * pt + j] += 0.25f;
            }
            off += 78;
        }

        float h1[128], h2[64];
        for (int i = 0; i < one; ++i) {
            float v = b1[i];
            const float *row = w1.data() + (size_t)i * size;
            for (int k = 0; k < size; ++k) v += row[k] * x[k];
            h1[i] = v > 0.0f ? v : 0.0f;
        }
        for (int i = 0; i < two; ++i) {
            float v = b2[i];
            const float *row = w2.data() + (size_t)i * one;
            for (int k = 0; k < one; ++k) v += row[k] * h1[k];
            h2[i] = v > 0.0f ? v : 0.0f;
        }
        float v = b3[bkt] + bs[bkt] + (is_v3 ? (m4_g[bkt] * x[0]) : (scale * (material / 100.0f)));
        const float *r3 = w3.data() + (size_t)bkt * two;
        const float *rs = ws.data() + (size_t)bkt * size;
        for (int k = 0; k < two; ++k) v += r3[k] * h2[k];
        for (int k = 0; k < size; ++k) v += rs[k] * x[k];
        return (double)offset + (double)gain * (double)v;
    }
};

static PolTable g_tbl;
static FamilyJudgeC g_jdg;

extern "C" {

int famv2_load_table(const char *path) { return g_tbl.load(path) ? 1 : 0; }
int famv2_load_judge(const char *path) { return g_jdg.load(path) ? 1 : 0; }

typedef int (*see_fn_t)(const void *board_ctx, int move_idx);

/* Unified zero-make_move / 9.2x-reduced lazy-SEE family pricing kernel!
 * fast_o1_mode:
 *   0 = exact referee mode (uses mv_special exact see/leg/chk)
 *   1 = pure O(1) zero-see_ge mode
 *   2 = HYBRID FAMH: ZERO make_move, ZERO in_check, O(1) pin-mask + O(1) direct/disc check,
 *       and calls see_cb(board_ctx, i) ONLY on the ~10.9% (~3.0/family) contested moves!
 */
double famv2_eval_family(
    const float au[112], const float at[112],
    const uint8_t sq[], const uint8_t pc[], int nf,
    int stm, int wk, int bk, int bkt,
    const uint8_t mv_pt[], const uint8_t mv_fr[], const uint8_t mv_to[],
    const uint8_t mv_special[],
    int n_moves, int fast_o1_mode, int use_judge,
    see_fn_t see_cb, const void *board_ctx,
    int out_delta[], int8_t out_order[], uint8_t out_plain[]
) {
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

    /* Fast O(1) pinned-piece ray table around own king (~8 short walks, ~200 clocks once per family!) */
    int8_t pin_dr[64] = {0}, pin_df[64] = {0};
    if (fast_o1_mode >= 2) {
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
                    if (oc == stm) {
                        if (own_sq < 0) own_sq = (r << 3) | f;
                        else break;
                    } else {
                        if (own_sq >= 0 && (opt == 4 || (diag ? opt == 2 : opt == 3))) {
                            pin_dr[own_sq] = (int8_t)dr8[d];
                            pin_df[own_sq] = (int8_t)df8[d];
                        }
                        break;
                    }
                }
                r += dr8[d]; f += df8[d];
            }
        }
    }

    uint16_t mv_fl[256];
    uint8_t mv_use[256];
    for (int i = 0; i < n_moves; ++i) {
        int pt = mv_pt[i], fr = mv_fr[i], to = mv_to[i];
        mv_fl[i] = policy_move_flags(stm, pt, fr, to, wk, bk, occ, att, cnt, own_pfiles, flip);
        bool special = (mv_special[i] & 1) != 0;
        if (fast_o1_mode >= 1) {
            if (pt == 5 && att[en][to]) {
                out_order[i] = -3; out_plain[i] = 0; mv_use[i] = 0;
                continue;
            }
            if (fast_o1_mode >= 2 && (pin_dr[fr] || pin_df[fr])) {
                int tdr = (to >> 3) - (fr >> 3), tdf = (to & 7) - (fr & 7);
                if (tdr * pin_df[fr] != tdf * pin_dr[fr]) {
                    out_order[i] = -3; out_plain[i] = 0; mv_use[i] = 0;
                    continue;
                }
            }
            uint8_t en_to = att[en][to];
            uint8_t cheap_mask = (uint8_t)((1u << pt) - 1u);
            int other_def = (int)cnt[stm][to] - (pt > 0 ? 1 : 0);
            /* Fast battery-behind-mover check when other_def==0 on a non-cheap-attacked square:
             * e.g., pawn h4->h5 in front of own Rook h1, or Bd6->c5 in front of own Qe7! */
            if (fast_o1_mode >= 2 && en_to && !(en_to & cheap_mask) && other_def <= 0 && pt != 1) {
                int mdr = (to >> 3) - (fr >> 3), mdf = (to & 7) - (fr & 7);
                if (mdr == 0 || mdf == 0 || std::abs(mdr) == std::abs(mdf)) {
                    int bdr = (mdr > 0 ? -1 : (mdr < 0 ? 1 : 0));
                    int bdf = (mdf > 0 ? -1 : (mdf < 0 ? 1 : 0));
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
            bool safe;
            if (!en_to) {
                safe = true;
            } else if ((en_to & cheap_mask) || other_def <= 0) {
                safe = false;
            } else if (fast_o1_mode >= 2 && see_cb) {
                /* ONLY ~11% (~3.1 moves/family!) reach this exact contested-square see_ge! */
                safe = see_cb(board_ctx, i) != 0;
            } else {
                safe = (pt == 0 && !(en_to & 1)) || (int)cnt[en][to] <= other_def;
            }
            bool chk = (mv_fl[i] & (1u << 12)) != 0;
            /* Fast O(1) discovered-check check if moving piece lies on a ray from enemy king */
            if (!chk && pt != 5) {
                int dr = (fr >> 3) - (eksq >> 3), df = (fr & 7) - (eksq & 7);
                if (dr == 0 || df == 0 || std::abs(dr) == std::abs(df)) {
                    int sdr = (dr > 0) - (dr < 0), sdf = (df > 0) - (df < 0);
                    /* Did move stay on the same ray? */
                    int tdr = (to >> 3) - (eksq >> 3), tdf = (to & 7) - (eksq & 7);
                    bool same_ray = (tdr * sdf == tdf * sdr) && ((tdr * sdr + tdf * sdf) > 0);
                    if (!same_ray) {
                        /* Walk from eksq through fr to see if clear up to fr and slider behind fr */
                        int r = (eksq >> 3) + sdr, f = (eksq & 7) + sdf;
                        bool clear_to_fr = true;
                        while (r != (fr >> 3) || f != (fr & 7)) {
                            if (occ[(r << 3) | f]) { clear_to_fr = false; break; }
                            r += sdr; f += sdf;
                        }
                        if (clear_to_fr) {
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
        } else {
            bool leg = (mv_special[i] & 2) != 0;
            bool safe = (mv_special[i] & 4) != 0;
            bool chk = (mv_special[i] & 8) != 0;
            if (!leg) { out_order[i] = -3; out_plain[i] = 0; mv_use[i] = 0; continue; }
            out_order[i] = chk ? (safe ? 1 : -1) : (safe ? 0 : -1);
            out_plain[i] = (!out_order[i] && !special) ? 1 : 0;
            mv_use[i] = !special ? 1 : 0;
        }
    }

    g_tbl.score_with_flags(au, at, stm, wk, bk, bkt, mv_pt, mv_fr, mv_to, mv_fl, n_moves, out_delta);

    if (!use_judge) return 0.0;
    return g_jdg.eval(sq, pc, nf, stm, wk, bk, bkt, att, cnt, mv_pt, mv_fl, mv_use, n_moves);
}

}
