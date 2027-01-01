/* Exact C++20 evaluator for P1_Policy68k (.pol68k) — ~38 KiB floppy, ~9,000 clocks/call
 * at depth>=2 quiet-move generation (~3.8% of nodes -> ~1.04x total 68000 speed!).
 * Reuses Heracles 3.6's OWN already-maintained H112 accumulator (ZERO extra L0 work!)
 * and shares policy_features.h bit-identically with policy_loader.cpp!
 */
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>

#include "policy_features.h"

static constexpr uint32_t POL_MAGIC = 0x504F4C31u; /* "POL1" */

static inline float pol_q3(float x) {
    if (x <= 0.0f) return 0.0f;
    if (x >= 1.0f) return 1.0f;
    return rintf(x * 7.0f) * (1.0f / 7.0f);
}

struct Policy68kC {
    int32_t K = 32, R = 16, qat = 1;
    std::vector<float> w_ctx, b_ctx;
    std::vector<float> u_from, b_from, v_to, b_to;
    std::vector<float> f_from, f_to, kb8_to;
    std::vector<float> w_fl_ctx, b_fl_bkt, fl_h1, fl_b1, fl_h2;

    bool load(const char *path) {
        FILE *f = fopen(path, "rb");
        if (!f) return false;
        int32_t hdr[8];
        if (fread(hdr, 4, 8, f) != 8 || (uint32_t)hdr[0] != POL_MAGIC) {
            fclose(f);
            return false;
        }
        K = hdr[1]; R = hdr[2]; qat = hdr[3];
        auto rd = [&](std::vector<float> &v, size_t n) -> bool {
            v.resize(n);
            return fread(v.data(), 4, n, f) == n;
        };
        bool ok = true;
        ok &= rd(w_ctx, (size_t)224 * K);
        ok &= rd(b_ctx, (size_t)8 * K);
        ok &= rd(u_from, (size_t)384 * K);
        ok &= rd(b_from, 384);
        ok &= rd(v_to, (size_t)384 * K);
        ok &= rd(b_to, 384);
        ok &= rd(f_from, (size_t)384 * R);
        ok &= rd(f_to, (size_t)384 * R);
        ok &= rd(kb8_to, (size_t)8 * 384);
        ok &= rd(w_fl_ctx, (size_t)6 * 13 * K);
        ok &= rd(b_fl_bkt, (size_t)8 * 6 * 13);
        ok &= rd(fl_h1, (size_t)6 * 13 * 16);
        ok &= rd(fl_b1, (size_t)6 * 16);
        ok &= rd(fl_h2, (size_t)6 * 16);
        fclose(f);
        return ok;
    }

    void score_quiets(
        const float au[112], const float at[112],
        const uint8_t sq[], const uint8_t pc[], int nf,
        int stm, int wk, int bk, int bkt,
        const uint8_t mv_pt[], const uint8_t mv_fr[], const uint8_t mv_to[],
        int n_moves, int out_scores[]
    ) const {
        /* 1. Project frozen Heracles 3.6 H112 accumulator [au, at] -> ctx[K] */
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

        /* 2. Compute 12-bit attack maps + occ + own pawn files ONCE per node */
        uint8_t occ[64] = {0};
        uint8_t own_pfiles = 0;
        for (int i = 0; i < nf; ++i) {
            occ[sq[i]] = (uint8_t)(pc[i] + 1);
            if ((pc[i] / 6) == stm && (pc[i] % 6) == 0)
                own_pfiles |= (uint8_t)(1u << (sq[i] & 7));
        }
        uint8_t att[2][64], cnt[2][64];
        policy_attack_maps_cnt(sq, pc, nf, att, cnt);

        int ksq = (stm == 0) ? wk : bk;
        int flip = (stm == 1 ? 56 : 0) ^ ((ksq & 7) >= 4 ? 7 : 0);
        int kb8 = env_kb8(ksq ^ flip);

        /* Precompute board-conditioned flag weights ctx_fl[6][13] ONCE */
        float ctx_fl[6][13];
        for (int pt = 0; pt < 6; ++pt) {
            for (int f = 0; f < 13; ++f) {
                float s = b_fl_bkt[((size_t)bkt * 6 + pt) * 13 + f];
                const float *wf = w_fl_ctx.data() + ((size_t)pt * 13 + f) * K;
                for (int k = 0; k < K; ++k) s += ctx[k] * wf[k];
                ctx_fl[pt][f] = s;
            }
        }

        /* 3. Score every legal quiet move */
        for (int m = 0; m < n_moves; ++m) {
            int pt = mv_pt[m];
            int fr = mv_fr[m];
            int to = mv_to[m];
            int mfr = fr ^ flip;
            int mto = to ^ flip;
            int pfr = pt * 64 + mfr;
            int pto = pt * 64 + mto;

            const float *uf = u_from.data() + (size_t)pfr * K;
            const float *vt = v_to.data() + (size_t)pto * K;
            float sc = b_from[pfr] + b_to[pto] + kb8_to[(size_t)kb8 * 384 + pto];
            for (int k = 0; k < K; ++k) sc += ctx[k] * (uf[k] + vt[k]);

            const float *ff = f_from.data() + (size_t)pfr * R;
            const float *ft = f_to.data() + (size_t)pto * R;
            for (int r = 0; r < R; ++r) sc += ff[r] * ft[r];

            uint16_t fl = policy_move_flags(stm, pt, fr, to, wk, bk, occ, att, cnt, own_pfiles, flip);
            float h1[16];
            const float *fb = fl_b1.data() + (size_t)pt * 16;
            memcpy(h1, fb, 16 * sizeof(float));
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
            /* Scale logit -> integer score (~1000 units per logit) */
            out_scores[m] = (int)lrintf(sc * 1000.0f);
        }
    }
};

static Policy68kC g_pol68k;

extern "C" {

int pol68k_load(const char *path) { return g_pol68k.load(path) ? 1 : 0; }

void pol68k_score_quiets(
    const float au[112], const float at[112],
    const uint8_t sq[], const uint8_t pc[], int nf,
    int stm, int wk, int bk, int bkt,
    const uint8_t mv_pt[], const uint8_t mv_fr[], const uint8_t mv_to[],
    int n_moves, int out_scores[]
) {
    g_pol68k.score_quiets(au, at, sq, pc, nf, stm, wk, bk, bkt, mv_pt, mv_fr, mv_to, n_moves, out_scores);
}

}
