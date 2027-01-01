"""Round 2 — High-Leverage Architecture: Exact-Integer Factorized Quiet-Move Policy (POL1 / POL2 int8)
+ Exact 8 KiB Zero-MULS XOR-Table RAM1C+S on Heracles 3.6 (fits strictly inside 4 MiB Mac Plus RAM!).

Reuses Heracles 3.6's OWN H=112 7-bit accumulator (ZERO extra L0 work, ZERO evaluator regression!).
Supports:
  - H                  : exact unmodified Heracles 3.6 baseline (bit-exact parity verified)
  - H+RC+S             : exact 8 KiB XOR-table RAM1C + halved TT/EvalTT
  - POL:<d>[:m]        : pure Policy quiet ordering at depth >= d (optional min_quiets m, default 2)
  - POLB:<d>:<w>[:m]   : blended Policy * w + History quiet ordering at depth >= d
  - POLLMR:<d>:<w>[:m] : POLB + policy-rank LMR adjustment at depth >= d
  - Suffix +RC+S       : stacks with exact 8 KiB XOR-table RAM1C + halved TT/EvalTT
  - Suffix +RC64+S     : same, trimming ply-4 cont table 128K->64K (-128 KiB RAM) for extra heap margin
  - Supports BOTH legacy .pol68k (POL1) AND exact MC68000 int8 zero-ray/ray .pol2 (POL2) binaries!
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import chess
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"
REF = ROOT / "research/referee"
ENGINE = ROOT / "heracles/engine"
SIMPLE = ROOT / "research/simple"
ENV = ROOT / "research/envelope"
OUT = BIG / "build"
EXE = OUT / "pol_ram.exe"

sys.path.insert(0, str(BIG))
from match_big import cluster_ci, elo  # noqa: E402


POL2_EVAL_CPP = r"""
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

#include "policy_features.h"

static constexpr uint32_t POL1_MAGIC = 0x504F4C31u; /* "POL1" legacy float .pol68k */
static constexpr uint32_t POL2_MAGIC = 0x504F4C32u; /* "POL2" exact MC68000 int8 .pol2 */

static inline float pol_q3(float x) {
    if (x <= 0.0f) return 0.0f;
    if (x >= 1.0f) return 1.0f;
    return rintf(x * 7.0f) * (1.0f / 7.0f);
}

/* --- Legacy POL1 (.pol68k) --- */
struct Pol1Model {
    bool loaded = false;
    int32_t K = 16, R = 16, qat = 1;
    std::vector<float> w_ctx, b_ctx, u_from, b_from, v_to, b_to, f_from, f_to, kb8_to;
    std::vector<float> w_fl_ctx, b_fl_bkt, fl_h1, fl_b1, fl_h2;

    bool load(FILE *f, const int32_t hdr[8]) {
        K = hdr[1]; R = hdr[2]; qat = hdr[3];
        auto rd = [&](std::vector<float> &v, size_t n) -> bool {
            v.resize(n); return fread(v.data(), 4, n, f) == n;
        };
        bool ok = true;
        ok &= rd(w_ctx, (size_t)224 * K); ok &= rd(b_ctx, (size_t)8 * K);
        ok &= rd(u_from, (size_t)384 * K); ok &= rd(b_from, 384);
        ok &= rd(v_to, (size_t)384 * K); ok &= rd(b_to, 384);
        ok &= rd(f_from, (size_t)384 * R); ok &= rd(f_to, (size_t)384 * R);
        ok &= rd(kb8_to, (size_t)8 * 384);
        ok &= rd(w_fl_ctx, (size_t)6 * 13 * K); ok &= rd(b_fl_bkt, (size_t)8 * 6 * 13);
        ok &= rd(fl_h1, (size_t)6 * 13 * 16); ok &= rd(fl_b1, (size_t)6 * 16); ok &= rd(fl_h2, (size_t)6 * 16);
        loaded = ok;
        return ok;
    }

    void score(const uint8_t au_q3[112], const uint8_t at_q3[112],
               const uint8_t sq[], const uint8_t pc[], int nf,
               int stm, int wk, int bk, int bkt,
               const uint8_t mv_pt[], const uint8_t mv_fr[], const uint8_t mv_to[],
               int n_moves, bool no_att, int out_scores[]) const {
        float acc[224];
        const float inv7 = 1.0f / 7.0f;
        for (int i = 0; i < 112; ++i) {
            acc[i] = au_q3[i] * inv7;
            acc[112 + i] = at_q3[i] * inv7;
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
        uint8_t occ[64] = {0}, own_pfiles = 0;
        for (int i = 0; i < nf; ++i) {
            occ[sq[i]] = (uint8_t)(pc[i] + 1);
            if ((pc[i] / 6) == stm && (pc[i] % 6) == 0) own_pfiles |= (uint8_t)(1u << (sq[i] & 7));
        }
        uint8_t att[2][64], cnt[2][64];
        if (!no_att) policy_attack_maps_cnt(sq, pc, nf, att, cnt);
        else { memset(att, 0, sizeof att); memset(cnt, 0, sizeof cnt); }

        int ksq = (stm == 0) ? wk : bk;
        int flip = (stm == 1 ? 56 : 0) ^ ((ksq & 7) >= 4 ? 7 : 0);
        int kb8 = env_kb8(ksq ^ flip);

        float ctx_fl[6][13];
        for (int pt = 0; pt < 6; ++pt)
            for (int fl = 0; fl < 13; ++fl) {
                float s = b_fl_bkt[((size_t)bkt * 6 + pt) * 13 + fl];
                const float *wf = w_fl_ctx.data() + ((size_t)pt * 13 + fl) * K;
                for (int k = 0; k < K; ++k) s += ctx[k] * wf[k];
                ctx_fl[pt][fl] = s;
            }

        for (int m = 0; m < n_moves; ++m) {
            int pt = mv_pt[m], fr = mv_fr[m], to = mv_to[m];
            int mfr = fr ^ flip, mto = to ^ flip;
            int pfr = pt * 64 + mfr, pto = pt * 64 + mto;
            const float *uf = u_from.data() + (size_t)pfr * K;
            const float *vt = v_to.data() + (size_t)pto * K;
            float sc = b_from[pfr] + b_to[pto] + kb8_to[(size_t)kb8 * 384 + pto];
            for (int k = 0; k < K; ++k) sc += ctx[k] * (uf[k] + vt[k]);
            const float *ff = f_from.data() + (size_t)pfr * R;
            const float *ft = f_to.data() + (size_t)pto * R;
            for (int r = 0; r < R; ++r) sc += ff[r] * ft[r];
            uint16_t fl = no_att ? 0u : policy_move_flags(stm, pt, fr, to, wk, bk, occ, att, cnt, own_pfiles, flip);
            if (!no_att) {
                float h1[16];
                memcpy(h1, fl_b1.data() + (size_t)pt * 16, 16 * sizeof(float));
                for (int bit = 0; bit < 13; ++bit) if (fl & (1u << bit)) {
                    sc += ctx_fl[pt][bit];
                    const float *w1 = fl_h1.data() + ((size_t)pt * 13 + bit) * 16;
                    for (int h = 0; h < 16; ++h) h1[h] += w1[h];
                }
                const float *w2 = fl_h2.data() + (size_t)pt * 16;
                for (int h = 0; h < 16; ++h) {
                    float v = h1[h] < 0.0f ? 0.0f : (h1[h] > 1.0f ? 1.0f : h1[h]);
                    sc += v * w2[h];
                }
            }
            out_scores[m] = (int)lrintf(sc * 1000.0f);
        }
    }
};

/* --- Exact MC68000 int8 Zero-Ray / UltraLean POL2 (.pol2) ---
 * Zero float ops! Exact integer arithmetic matching MC68000 RAM tables:
 *   - w_ctx[224][K] int8, b_ctx[8][K] int16 (scale S_ctx=32 -> ctx_q3 in 0..7!)
 *   - geo[6][64][64] int8 (24 KiB: folded b_from + b_to + F_from.F_to!)
 *   - kb8_to[8][384] int8 (3 KiB)
 *   - u_from[384][K] int8, v_to[384][K] int8 (on 68k: 7 pre-scaled rows -> 0 MULS!)
 *   - flag_mode: 0 = 8-bit ZERO-RAY local flags (256-entry LUT per pt = 1.5 KiB, 0 ray scans!)
 *                1 = 13-bit full flags (FL_MLP[6][8192] int8 = 48 KiB + w_fl_ctx[6][13][K] int8)
 */
struct Pol2Model {
    bool loaded = false;
    int32_t K = 8, flag_mode = 0, S_ctx = 32, S_out = 16;
    std::vector<int8_t> w_ctx, geo, kb8_to, u_from, v_to;
    std::vector<int16_t> b_ctx;
    /* flag_mode == 0: 8 zero-ray local flags -> fl8_lut[8][6][256] int8 (12 KiB) OR [6][256] + ctx_fl8[6][8][K]! */
    std::vector<int8_t> fl8_lut;   /* [8 bkt][6 pt][256] int8 = 12 KiB! */
    std::vector<int8_t> fl8_ctx;   /* [6 pt][8 bit][K] int8 = 384 B! */
    /* flag_mode == 1: 13 full flags -> fl13_lut[6][8192] int8 (48 KiB) + fl13_ctx[6][13][K] int8 */
    std::vector<int8_t> fl13_lut;
    std::vector<int8_t> fl13_ctx;
    std::vector<int8_t> fl13_bkt;  /* [8][6][13] int8 */

    bool load(FILE *f, const int32_t hdr[8]) {
        K = hdr[1]; flag_mode = hdr[2]; S_ctx = hdr[3]; S_out = hdr[4];
        auto r8 = [&](std::vector<int8_t> &v, size_t n) -> bool { v.resize(n); return fread(v.data(), 1, n, f) == n; };
        auto r16 = [&](std::vector<int16_t> &v, size_t n) -> bool { v.resize(n); return fread(v.data(), 2, n, f) == n; };
        bool ok = true;
        ok &= r8(w_ctx, (size_t)224 * K);
        ok &= r16(b_ctx, (size_t)8 * K);
        ok &= r8(geo, (size_t)6 * 64 * 64);
        ok &= r8(kb8_to, (size_t)8 * 384);
        ok &= r8(u_from, (size_t)384 * K);
        ok &= r8(v_to, (size_t)384 * K);
        if (flag_mode == 0) {
            ok &= r8(fl8_lut, (size_t)8 * 6 * 256);
            ok &= r8(fl8_ctx, (size_t)6 * 8 * K);
        } else {
            ok &= r8(fl13_lut, (size_t)6 * 8192);
            ok &= r8(fl13_ctx, (size_t)6 * 13 * K);
            ok &= r8(fl13_bkt, (size_t)8 * 6 * 13);
        }
        loaded = ok;
        return ok;
    }

    /* Ultra-fast O(1) ZERO-RAY 8-bit local flags (only enemy pawn attacks + own pawn attacks + king rings + open file + push + pawn/knight check!):
     *   bit 0: from_sq attacked by enemy pawn (2 board reads!)
     *   bit 1: to_sq attacked by enemy pawn (2 board reads! BLUNDER GUARD!)
     *   bit 2: to_sq defended by own pawn (2 board reads!)
     *   bit 3: to_sq in enemy king 3x3 ring
     *   bit 4: to_sq in own king 3x3 ring
     *   bit 5: to_sq on open/semi-open file (no own pawn on to's file)
     *   bit 6: pawn push to rank 5 or 6 (STM-relative)
     *   bit 7: pawn or knight at to_sq attacks enemy piece/king, OR king castling/moving */
    static inline uint8_t zero_ray_flags(
        int stm, int pt, int fr, int to, int wk, int bk,
        const uint8_t occ[64], uint8_t own_pfiles, int flip
    ) {
        int en = stm ^ 1;
        int ep_pc = en * 6 + 1; /* occ stores pc+1: WP=1, BP=7 */
        int op_pc = stm * 6 + 1;
        int fr_r = fr >> 3, fr_f = fr & 7;
        int tr = to >> 3, tf = to & 7;
        int ep_dir = (stm == 0) ? 1 : -1; /* Enemy pawn attacking sq sits at r + ep_dir */
        int op_dir = -ep_dir;

        uint8_t fl = 0;
        int r_ef = fr_r + ep_dir;
        if ((unsigned)r_ef < 8u) {
            if ((fr_f > 0 && occ[(r_ef << 3) | (fr_f - 1)] == ep_pc) ||
                (fr_f < 7 && occ[(r_ef << 3) | (fr_f + 1)] == ep_pc)) fl |= 1u;
        }
        int r_et = tr + ep_dir;
        if ((unsigned)r_et < 8u) {
            if ((tf > 0 && occ[(r_et << 3) | (tf - 1)] == ep_pc) ||
                (tf < 7 && occ[(r_et << 3) | (tf + 1)] == ep_pc)) fl |= 2u;
        }
        int r_ot = tr + op_dir;
        if ((unsigned)r_ot < 8u) {
            if ((tf > 0 && occ[(r_ot << 3) | (tf - 1)] == op_pc) ||
                (tf < 7 && occ[(r_ot << 3) | (tf + 1)] == op_pc)) fl |= 4u;
        }
        int ksq = (stm == 0) ? wk : bk;
        int eksq = (stm == 0) ? bk : wk;
        int ekr = eksq >> 3, ekf = eksq & 7;
        int kr = ksq >> 3, kf = ksq & 7;
        if (std::abs(tr - ekr) <= 1 && std::abs(tf - ekf) <= 1) fl |= 8u;
        if (std::abs(tr - kr) <= 1 && std::abs(tf - kf) <= 1) fl |= 16u;
        if (!(own_pfiles & (1u << tf))) fl |= 32u;
        if (pt == 0 && ((to ^ flip) >> 3) >= 4) fl |= 64u;
        /* Bit 7: pawn attacks enemy non-pawn from `to`, OR knight attacks enemy higher-value/king from `to` (O(1), 0 rays!) */
        if (pt == 0 && (unsigned)r_et < 8u) {
            if (tf > 0) { uint8_t o = occ[(r_et << 3) | (tf - 1)]; if (o && ((o - 1) / 6) == en && ((o - 1) % 6) > 0) fl |= 128u; }
            if (tf < 7) { uint8_t o = occ[(r_et << 3) | (tf + 1)]; if (o && ((o - 1) / 6) == en && ((o - 1) % 6) > 0) fl |= 128u; }
        } else if (pt == 1) {
            static const int ndr[8] = {-2,-2,-1,-1, 1, 1, 2, 2};
            static const int ndf[8] = {-1, 1,-2, 2,-2, 2,-1, 1};
            for (int d = 0; d < 8; ++d) {
                int nr = tr + ndr[d], nf2 = tf + ndf[d];
                if ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                    uint8_t o = occ[(nr << 3) | nf2];
                    if (o && ((o - 1) / 6) == en && ((o - 1) % 6) >= 2) { fl |= 128u; break; }
                }
            }
        } else if (pt >= 2 && pt <= 4) {
            /* Zero-ray alignment with enemy king (cheap check/pressure proxy: same rank/file for R/Q, diag for B/Q!) */
            int dr = std::abs(tr - ekr), df = std::abs(tf - ekf);
            if (((pt == 2 || pt == 4) && dr == df) || ((pt == 3 || pt == 4) && (dr == 0 || df == 0))) fl |= 128u;
        }
        return fl;
    }

    void score(const uint8_t au_q3[112], const uint8_t at_q3[112],
               const uint8_t sq[], const uint8_t pc[], int nf,
               int stm, int wk, int bk, int bkt,
               const uint8_t mv_pt[], const uint8_t mv_fr[], const uint8_t mv_to[],
               int n_moves, int out_scores[]) const {
        /* 1. Exact integer ctx[K] from 3-bit quantized H3.6 accumulator (0..7) */
        int32_t acc_k[32];
        const int16_t *bc = b_ctx.data() + (size_t)bkt * K;
        for (int k = 0; k < K; ++k) acc_k[k] = (int32_t)bc[k];
        for (int i = 0; i < 112; ++i) {
            int q = au_q3[i];
            if (q) {
                const int8_t *row = w_ctx.data() + (size_t)i * K;
                for (int k = 0; k < K; ++k) acc_k[k] += q * (int32_t)row[k];
            }
        }
        for (int i = 0; i < 112; ++i) {
            int q = at_q3[i];
            if (q) {
                const int8_t *row = w_ctx.data() + (size_t)(112 + i) * K;
                for (int k = 0; k < K; ++k) acc_k[k] += q * (int32_t)row[k];
            }
        }
        /* Quantize ctx[k] in [0..7]: acc_k is in units of (7 * S_ctx) for 1.0! */
        int32_t full = 7 * S_ctx;
        int32_t ctx_q[32];
        for (int k = 0; k < K; ++k) {
            int32_t v = acc_k[k];
            if (v <= 0) ctx_q[k] = 0;
            else if (v >= full) ctx_q[k] = 7;
            else ctx_q[k] = (v * 7 + (full >> 1)) / full;
        }

        uint8_t occ[64] = {0}, own_pfiles = 0;
        for (int i = 0; i < nf; ++i) {
            occ[sq[i]] = (uint8_t)(pc[i] + 1);
            if ((pc[i] / 6) == stm && (pc[i] % 6) == 0) own_pfiles |= (uint8_t)(1u << (sq[i] & 7));
        }
        uint8_t att[2][64], cnt[2][64];
        if (flag_mode == 1) policy_attack_maps_cnt(sq, pc, nf, att, cnt);

        int ksq = (stm == 0) ? wk : bk;
        int flip = (stm == 1 ? 56 : 0) ^ ((ksq & 7) >= 4 ? 7 : 0);
        int kb8 = env_kb8(ksq ^ flip);

        /* Precompute board-conditioned flag weights (in 7*S_out units!) */
        int32_t cfl[6][13];
        int n_bits = (flag_mode == 0) ? 8 : 13;
        for (int pt = 0; pt < 6; ++pt) {
            for (int bit = 0; bit < n_bits; ++bit) {
                int32_t s = (flag_mode == 1) ? 7 * (int32_t)fl13_bkt[((size_t)bkt * 6 + pt) * 13 + bit] : 0;
                const int8_t *wf = (flag_mode == 0)
                    ? (fl8_ctx.data() + ((size_t)pt * 8 + bit) * K)
                    : (fl13_ctx.data() + ((size_t)pt * 13 + bit) * K);
                for (int k = 0; k < K; ++k) if (ctx_q[k]) s += ctx_q[k] * (int32_t)wf[k];
                cfl[pt][bit] = s;
            }
        }

        /* 2. Exact integer score per quiet move (units of 7 * S_out = 1.0 logit -> exact 1008/logit!)
         *    S_out=16: 7*16=112 -> sc * 9 = 1008/logit (on 68k: (sc<<3)+sc)
         *    S_out=32: 7*32=224 -> (sc * 9) >> 1 = 1008/logit (and w=2 -> exact sc * 9!) */
        const int32_t mul_num = (S_out == 16) ? 9 : ((S_out == 32) ? 9 : ((2000 + (7 * S_out) / 2) / (7 * S_out)));
        const int32_t mul_shr = (S_out == 16) ? 0 : 1;
        for (int m = 0; m < n_moves; ++m) {
            int pt = mv_pt[m], fr = mv_fr[m], to = mv_to[m];
            int mfr = fr ^ flip, mto = to ^ flip;
            int pfr = pt * 64 + mfr, pto = pt * 64 + mto;
            int32_t sc = 7 * ((int32_t)geo[((size_t)pt * 64 + mfr) * 64 + mto] +
                              (int32_t)kb8_to[(size_t)kb8 * 384 + pto]);
            const int8_t *uf = u_from.data() + (size_t)pfr * K;
            const int8_t *vt = v_to.data() + (size_t)pto * K;
            for (int k = 0; k < K; ++k) if (ctx_q[k]) sc += ctx_q[k] * ((int32_t)uf[k] + (int32_t)vt[k]);

            if (flag_mode == 0) {
                uint8_t fl = zero_ray_flags(stm, pt, fr, to, wk, bk, occ, own_pfiles, flip);
                sc += 7 * (int32_t)fl8_lut[((size_t)bkt * 6 + pt) * 256 + fl];
                for (int bit = 0; bit < 8; ++bit) if (fl & (1u << bit)) sc += cfl[pt][bit];
            } else {
                uint16_t fl = policy_move_flags(stm, pt, fr, to, wk, bk, occ, att, cnt, own_pfiles, flip);
                sc += 7 * (int32_t)fl13_lut[(size_t)pt * 8192 + fl];
                for (int bit = 0; bit < 13; ++bit) if (fl & (1u << bit)) sc += cfl[pt][bit];
            }
            out_scores[m] = (int)((sc * mul_num) >> mul_shr);
        }
    }
};

static Pol1Model g_pol1;
static Pol2Model g_pol2;
static int g_pol_ver = 0;

extern "C" {

int pol_any_load(const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    int32_t hdr[8];
    if (fread(hdr, 4, 8, f) != 8) { fclose(f); return 0; }
    bool ok = false;
    if ((uint32_t)hdr[0] == POL1_MAGIC) { ok = g_pol1.load(f, hdr); if (ok) g_pol_ver = 1; }
    else if ((uint32_t)hdr[0] == POL2_MAGIC) { ok = g_pol2.load(f, hdr); if (ok) g_pol_ver = 2; }
    fclose(f);
    return ok ? g_pol_ver : 0;
}

void pol_any_score(
    const uint8_t au_q3[112], const uint8_t at_q3[112],
    const uint8_t sq[], const uint8_t pc[], int nf,
    int stm, int wk, int bk, int bkt,
    const uint8_t mv_pt[], const uint8_t mv_fr[], const uint8_t mv_to[],
    int n_moves, int no_att, int out_scores[]
) {
    if (g_pol_ver == 1)
        g_pol1.score(au_q3, at_q3, sq, pc, nf, stm, wk, bk, bkt, mv_pt, mv_fr, mv_to, n_moves, no_att != 0, out_scores);
    else if (g_pol_ver == 2)
        g_pol2.score(au_q3, at_q3, sq, pc, nf, stm, wk, bk, bkt, mv_pt, mv_fr, mv_to, n_moves, out_scores);
}

}
"""


DRIVER_C = r"""
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "policy.h"
#include "nnue.h"
#include "nnue_data_v33.h"

extern int pol_any_load(const char *path);
extern void pol_any_score(
    const uint8_t au_q3[112], const uint8_t at_q3[112],
    const uint8_t sq[], const uint8_t pc[], int nf,
    int stm, int wk, int bk, int bkt,
    const uint8_t mv_pt[], const uint8_t mv_fr[], const uint8_t mv_to[],
    int n_moves, int no_att, int out_scores[]
);

static int g_pol_mode = 0;    /* 0=off, 1=POL, 2=POLB, 3=POLLMR */
static int g_pol_depth = 3;
static int g_pol_weight = 2;
static int g_pol_minq = 2;
static int g_pol_noatt = 0;
static uint32_t g_rc_mask0 = 131071u; /* 131071u = 128K; 32767u (+RC32) = 32K signed-16-bit indexed! */
static uint32_t g_rc_mask2 = 131071u; /* 131071u = 128K ply-4 cont; 65535u (+RC64) = 64K; 32767u (+RC32) = 32K */
int g_ram_mode = 0;
unsigned g_net_all = 0;
static unsigned g_pol_calls = 0, g_pol_moves = 0;

static int g_cur_pol_rank[MAX_PLY + 8];
static bool g_cur_has_pol[MAX_PLY + 8];

#include "tt.c"
#include "cr_eval.inc"
#include "pr_history.inc"

void clear_evaluation(void) { memset(g_eval_tt, 0, sizeof g_eval_tt); }
int cached_eval(const Board *b) {
    const EvalEntry *entry = &g_eval_tt[b->hash & EVAL_TT_MASK];
    return entry->key16 == (b->hash_hi | 1u) ? entry->score : NO_EVAL;
}
static void forget(void) { tt_clear(); clear_evaluation(); clear_history(); }

static void order_quiets_pol(Board *b, MoveList *list, int ply, int depth, bool check, bool only_pushes) {
    g_cur_has_pol[ply] = false;
    if (!g_pol_mode || check || only_pushes || depth < g_pol_depth || list->count < g_pol_minq) {
        order_quiets(b, list, ply);
        return;
    }
    ++g_pol_calls;
    g_pol_moves += (unsigned)list->count;
    g_cur_has_pol[ply] = true;

    NnueAcc tmp_acc;
    const NnueAcc *acc = b->acc;
    if (!acc) { nnue_refresh_slot(b, &tmp_acc); acc = &tmp_acc; }
    else if (acc->dirty_w || acc->dirty_b) (void)nnue_eval_board(b);

    static const uint8_t H36_PERM[112] = {
        1, 3, 5, 6, 9, 11, 12, 14, 16, 19, 21, 22, 25, 26, 18, 4,
        28, 13, 31, 32, 34, 37, 39, 35, 27, 40, 43, 44, 46, 47, 30, 49,
        51, 53, 50, 55, 56, 59, 60, 63, 64, 66, 69, 71, 72, 74, 77, 38,
        23, 79, 42, 81, 80, 83, 84, 86, 89, 90, 52, 78, 93, 88, 65, 8,
        62, 20, 76, 54, 94, 29, 36, 17, 96, 2, 99, 101, 10, 103, 104, 91,
        82, 41, 106, 15, 98, 97, 108, 57, 70, 107, 100, 7, 102, 73, 24, 109,
        33, 85, 111, 67, 105, 87, 58, 45, 95, 75, 48, 110, 61, 92, 68, 0
    };
    uint8_t raw_u[112], raw_t[112], au_q3[112], at_q3[112];
    for (int half = 0; half < 2; ++half) {
        const int32_t *v = (half ^ b->side) ? acc->b : acc->w;
        uint8_t *dst = half ? raw_t : raw_u;
        for (int i = 0; i < 56; ++i) {
            uint32_t x = (uint32_t)v[i];
            int a0 = clamp((int16_t)x >> 2, 0, 127);
            int a1 = clamp((int16_t)((x + 32768u) >> 16) >> 2, 0, 127);
            /* Exact integer 3-bit quant matching round(a/128 * 7) = (a * 7 + 64) >> 7 */
            dst[2 * i]     = (uint8_t)((a0 * 7 + 64) >> 7);
            dst[2 * i + 1] = (uint8_t)((a1 * 7 + 64) >> 7);
        }
    }
    for (int i = 0; i < 112; ++i) {
        au_q3[i] = raw_u[H36_PERM[i]];
        at_q3[i] = raw_t[H36_PERM[i]];
    }

    static const int bucket[25] = {0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7};
    uint8_t sq[32], pc[32];
    int nf = 0, wk = 0, bk = 0;
    for (int side = 0; side < 2; ++side) {
        int base = side * 6;
        for (int i = 0; i < b->npcount[side]; ++i) {
            uint8_t s88 = b->nplist[side][i];
            int s64 = SQ64_TBL[s88];
            int c = base + (b->sq[s88] & 7) - 1;
            sq[nf] = (uint8_t)s64; pc[nf] = (uint8_t)c;
            if (c == 5) wk = s64; else if (c == 11) bk = s64;
            ++nf;
        }
        for (int i = 0; i < b->pwcount[side]; ++i) {
            sq[nf] = SQ64_TBL[b->pwlist[side][i]]; pc[nf] = (uint8_t)base; ++nf;
        }
    }

    order_quiets(b, list, ply);
    int n = list->count;
    uint8_t mv_pt[256], mv_fr[256], mv_to[256];
    int hist_sc[256], pol_sc[256];
    for (int i = 0; i < n; ++i) {
        HMove m = list->move[i];
        hist_sc[i] = list->score[i];
        mv_pt[i] = (uint8_t)((b->sq[MV_FROM88(m)] & 7) - 1);
        mv_fr[i] = (uint8_t)MV_FROM64(m);
        mv_to[i] = (uint8_t)MV_TO64(m);
    }
    pol_any_score(au_q3, at_q3, sq, pc, nf, b->side, wk, bk, bucket[clamp(b->phase, 0, 24)],
                  mv_pt, mv_fr, mv_to, n, g_pol_noatt, pol_sc);

    int best_p = -1000000;
    for (int i = 0; i < n; ++i) {
        uint16_t fl = MV_FLAGS(list->move[i]);
        if (fl != MF_CASTLE_K && fl != MF_CASTLE_Q && pol_sc[i] > best_p) best_p = pol_sc[i];
    }
    if (best_p <= -999999) best_p = 0;
    for (int i = 0; i < n; ++i) {
        uint16_t fl = MV_FLAGS(list->move[i]);
        if (fl == MF_CASTLE_K || fl == MF_CASTLE_Q) pol_sc[i] = -300;
        else pol_sc[i] -= best_p;
    }
    if (g_pol_mode >= 2) {
        for (int i = 0; i < n; ++i) pol_sc[i] = hist_sc[i] + pol_sc[i] * g_pol_weight;
    }
    for (int i = 0; i < n; ++i) if (hist_sc[i] >= 10000) pol_sc[i] += 100000;

    for (int i = 1; i < n; ++i) {
        HMove mv = list->move[i]; int ps = pol_sc[i], hs = hist_sc[i];
        int j = i - 1;
        while (j >= 0 && pol_sc[j] < ps) {
            list->move[j + 1] = list->move[j]; pol_sc[j + 1] = pol_sc[j]; hist_sc[j + 1] = hist_sc[j]; --j;
        }
        list->move[j + 1] = mv; pol_sc[j + 1] = ps; hist_sc[j + 1] = hs;
    }
    for (int i = 0; i < n; ++i) list->score[i] = hist_sc[i];
}

/* --- Search directly from research/simple/search.c --- */
static Ply stack[MAX_PLY + 6];
Ply *const path = stack + 6;

typedef struct {
    uint32_t nodes, limit;
    bool stopped;
    int iteration;
    HMove best, raised;
    int raised_score;
} Turn;
static Turn turn;

static bool exhausted(void) {
    ++turn.nodes;
    if (turn.limit && turn.nodes % 64 == 0 && turn.nodes >= turn.limit) turn.stopped = true;
    return turn.stopped;
}
static bool insufficient(const Board *b) {
    if (b->pwcount[WHITE] || b->pwcount[BLACK]) return false;
    int total = b->npcount[WHITE] + b->npcount[BLACK];
    if (total == 2) return true;
    if (total != 3) return false;
    int side = b->npcount[WHITE] == 2 ? WHITE : BLACK;
    int piece = PC_TYPE(b->sq[b->nplist[side][1]]);
    return piece == PT_KNIGHT || piece == PT_BISHOP;
}
static bool proves_bound(const TTEntry *entry, int score, int alpha, int beta) {
    return TT_FLAG(entry) == TT_EXACT ||
           (TT_FLAG(entry) == TT_LOWER && score >= beta) ||
           (TT_FLAG(entry) == TT_UPPER && score <= alpha);
}
static bool losing_capture(const Board *b, HMove m) {
    return !MV_IS_PROMO(m) && victim(b, m) < PC_TYPE(b->sq[MV_FROM88(m)]) && !see_ge(b, m, 0);
}
static int stand_pat(const Board *b, int alpha, int beta, int ply, bool frontier) {
    int mat = material(b);
    if (b->phase > 4 && (mat >= beta + T_QLZ || mat <= alpha - T_QLZ)) return mat;
    if (frontier && b->phase > 6 && ply && beta == alpha + 1 && abs(beta) < SCORE_MATE_IN_MAX) {
        int cached = cached_eval(b);
        if (cached != NO_EVAL) return cached;
        Ply parent = path[ply-1];
        int flags = MV_FLAGS(parent.move);
        if (parent.move && (flags == MF_QUIET || flags == MF_DBL_PAWN) &&
            parent.eval != NO_EVAL && -parent.eval >= beta + Q_MARGIN)
            return beta;
    }
    int vq = eval_position(b);
    return g_ram_mode ? corrected(b, ply, vq) : vq;
}
static int minimum_victim(int needed) {
    if (needed > PIECE_VAL_MG[PT_QUEEN]) return PT_KING;
    if (needed > PIECE_VAL_MG[PT_ROOK]) return PT_QUEEN;
    if (needed > PIECE_VAL_MG[PT_BISHOP]) return PT_ROOK;
    if (needed > PIECE_VAL_MG[PT_PAWN]) return PT_KNIGHT;
    return PT_PAWN;
}
static int quiescence(Board *b, int alpha, int beta, int ply, bool check, bool frontier);
static int tactical_reply(Board *b, HMove move, int alpha, int beta, int ply, int stand) {
    if (stand != -SCORE_INF && !MV_IS_PROMO(move) &&
        (stand + PIECE_VAL_MG[victim(b, move)] + T_QDELTA < alpha || losing_capture(b, move)))
        return -SCORE_INF;
    Undo undo;
    if (!make_move(b, move, &undo)) return -SCORE_INF;
    if (g_ram_mode) { path[ply].move = move; path[ply].destination = b->sq[MV_TO88(move)] * 64 + MV_TO64(move); }
    int score = -quiescence(b, -beta, -alpha, ply+1, in_check(b, b->side), false);
    unmake_move(b, &undo);
    return score;
}
static int quiescence(Board *b, int alpha, int beta, int ply, bool check, bool frontier) {
    if (exhausted()) return 0;
    if (ply >= MAX_PLY - 1) return eval_position(b);
    TTEntry *entry = tt_probe(b->hash, b->hash_hi);
    HMove hash = entry ? entry->move : MV_NONE;
    if (entry) {
        int score = tt_score_to_search(entry->score, ply);
        if (proves_bound(entry, score, alpha, beta)) return score;
    }
    int original = alpha, stand = -SCORE_INF, best = -SCORE_INF;
    HMove winner = MV_NONE;
    MoveList list;
    if (check) {
        if (is_repetition_or_fifty(b)) return 0;
        list.count = movegen_all(b, list.move);
    } else {
        stand = stand_pat(b, alpha, beta, ply, frontier);
        if (stand > best) {
            best = stand;
            if (best >= beta) return best;
            if (best > alpha) alpha = best;
        }
        if (MV_IS_TACTICAL(hash) && is_pseudo_legal(b, hash)) {
            int score = tactical_reply(b, hash, alpha, beta, ply, stand);
            if (turn.stopped) return 0;
            if (score > best) { winner = hash; best = score; if (score > alpha) alpha = score; }
        }
        if (best >= beta) { tt_store(b->hash, b->hash_hi, winner, best, 0, TT_LOWER, ply); return best; }
        int min = minimum_victim((int16_t)(alpha - stand - T_QDELTA));
        list.count = movegen_tactical_q(b, list.move, min);
        if (!list.count) return best;
    }
    order_tactics(b, &list, hash, check);
    for (int i = 0; i < list.count; ++i) {
        HMove move = list.move[i];
        if (!check && move == hash) continue;
        int score = tactical_reply(b, move, alpha, beta, ply, stand);
        if (turn.stopped) return 0;
        if (score > best) { best = score; winner = move; if (score > alpha) alpha = score; if (score >= beta) break; }
    }
    if (check && !winner) return -SCORE_MATE + ply;
    if (best > original) tt_store(b->hash, b->hash_hi, winner, best, 0, best >= beta ? TT_LOWER : TT_EXACT, ply);
    return best;
}

typedef struct {
    int ply, depth, alpha, beta, eval;
    bool pv, check, cut, improving, prune_quiets, end_quiets;
    HMove hash, excluded, killer, counter, winner;
    int extension, best, legal;
    Tried tried;
} Node;
static int search(Board *b, int alpha, int beta, int ply, int depth, bool check, bool cut, bool allow_pass, HMove excluded);

static int reduction(const Node *n, HMove move, int hist, bool gives_check, bool cut) {
    static const int log256[] = {
          0,   0, 177, 281, 355, 412, 459, 498, 532, 562, 589, 614, 636, 657, 676, 693,
        710, 725, 740, 754, 767, 779, 791, 803, 814, 824, 834, 844, 853, 862, 871, 879,
        887, 895, 903, 910, 917, 924, 931, 938, 944, 951, 957, 963, 969, 975, 980, 986,
        991, 996,1002,1007,1012,1017,1021,1026,1031,1035,1040,1044,1049,1053,1057,1061
    };
    if (n->depth < 3 || n->legal < 2) return 0;
    int d = clamp(n->depth, 0, 63), m = clamp(n->legal + 1, 0, 63);
    int r = (T_LMRB + log256[d] * log256[m] / T_LMRD) >> 8;
    r = clamp(r, 1, d - 2);
    if (n->pv) --r;
    if (!n->improving) ++r;
    if (move == n->killer || move == n->counter) --r;
    r -= (hist * T_LMRH) >> 14;
    if (gives_check) --r;
    if (!n->pv && cut) ++r;
    if (g_pol_mode == 3 && g_cur_has_pol[n->ply]) {
        int rk = g_cur_pol_rank[n->ply];
        if (rk >= 0) {
            if (rk <= 1) --r;
            else if (rk >= 10) r += 2;
            else if (rk >= 5) ++r;
        }
    }
    return clamp(r, 0, n->depth - 2);
}
static bool can_prune(const Node *n) { return !n->pv && !n->check && n->legal && n->best > -SCORE_MATE_IN_MAX; }
static bool enough_quiets(const Node *n) {
    static const int limit[2][5] = {
        {T_LMPN0, T_LMPN1, T_LMPN2, T_LMPN3, T_LMPN4},
        {T_LMPI0, T_LMPI1, T_LMPI2, T_LMPI3, T_LMPI4}
    };
    return n->depth <= 4 && n->tried.nquiet >= limit[n->improving][n->depth];
}
static bool futile(int eval, int child_depth, int alpha) {
    int margin = child_depth ? child_depth * T_RFP : T_QMARGIN;
    return child_depth <= 6 && eval + margin <= alpha;
}
static bool skip_quiet(const Board *b, Node *n, HMove m, int hist) {
    int depth = n->depth;
    if (enough_quiets(n) || n->prune_quiets) { n->end_quiets = true; return true; }
    int child = depth - 1 - reduction(n, m, hist, false, false);
    if (futile(n->eval, child, n->alpha)) {
        int bound = child ? n->eval : n->alpha;
        if (bound > n->best) n->best = bound;
        n->end_quiets = true;
        return true;
    }
    if (depth <= 3 && n->legal >= 4 && hist < -depth * T_HPRUNE) return true;
    return depth <= 4 && !see_ge(b, m, -depth * T_SEEQ);
}
static bool try_move(Board *b, Node *n, HMove move, int hist, bool deferred) {
    if (move == n->excluded) return false;
    bool ordinary = !MV_IS_TACTICAL(move) && !seventh_rank(b, move);
    int depth = n->depth, ply = n->ply;
    if (can_prune(n)) {
        if (ordinary && skip_quiet(b, n, move, hist)) return false;
        if (deferred && depth <= 4 && !see_ge(b, move, -depth * T_SEEC)) return false;
    }
    Undo undo;
    if (!make_move(b, move, &undo)) return false;
    path[ply].move = move;
    path[ply].destination = b->sq[MV_TO88(move)] * 64 + MV_TO64(move);
    bool check = in_check(b, b->side);
    int alpha = n->alpha, beta = n->beta, score;
    if (!n->legal) {
        int extension = move == n->hash ? n->extension : 0;
        score = -search(b, -beta, -alpha, ply+1, depth-1+extension, check, !n->pv && !n->cut, true, MV_NONE);
    } else {
        int r = ordinary && !n->check ? reduction(n, move, hist, check, n->cut) : 0;
        bool cut = n->pv || !n->cut;
        score = -search(b, -alpha-1, -alpha, ply+1, depth-1-r, check, r || cut, true, MV_NONE);
        if (!turn.stopped && r && score > alpha)
            score = -search(b, -alpha-1, -alpha, ply+1, depth-1, check, cut, true, MV_NONE);
        if (!turn.stopped && score > alpha && score < beta)
            score = -search(b, -beta, -alpha, ply+1, depth-1, check, false, true, MV_NONE);
    }
    unmake_move(b, &undo);
    if (turn.stopped) return true;
    ++n->legal;
    if (score > n->best) {
        n->best = score; n->winner = move;
        if (!ply) turn.best = move;
        if (score > alpha) {
            n->alpha = score;
            if (!ply) { turn.raised = move; turn.raised_score = score; }
            if (score >= beta) { learn_cutoff(b, ply, depth, move, &n->tried); return true; }
            if (ply && depth > 3 && depth < 12 && abs(score) < SCORE_MATE_IN_MAX) --n->depth;
        }
    }
    Tried *t = &n->tried;
    if (!MV_IS_TACTICAL(move) && t->nquiet < 64) t->quiet[t->nquiet++] = move;
    if (MV_IS_CAP(move) && t->ncapture < 32) t->capture[t->ncapture++] = move;
    return false;
}
static void children(Board *b, Node *n) {
    g_cur_pol_rank[n->ply] = -1;
    g_cur_has_pol[n->ply] = false;
    if (n->hash && is_pseudo_legal(b, n->hash) &&
        try_move(b, n, n->hash, history(b->side, n->hash), false)) return;
    MoveList list;
    HMove deferred[32];
    int count = 0;
    list.count = movegen_tactical(b, list.move);
    order_tactics(b, &list, MV_NONE, false);
    for (int i = 0; i < list.count; ++i) {
        HMove m = list.move[i];
        if (m == n->hash) continue;
        if (losing_capture(b, m)) { if (count < 32) deferred[count++] = m; }
        else if (try_move(b, n, m, 0, false)) return;
    }
    HMove preferred[] = {n->killer, n->counter};
    for (int i = 0; i < 2; ++i) {
        HMove m = preferred[i];
        if (!m || m == n->hash || (i && m == n->killer) || MV_IS_TACTICAL(m)) continue;
        if (is_pseudo_legal(b, m) && try_move(b, n, m, history(b->side, m), false)) return;
    }
    bool only_pushes = can_prune(n) && (n->prune_quiets || enough_quiets(n));
    list.count = movegen_quiet(b, list.move);
    order_quiets_pol(b, &list, n->ply, n->depth, n->check, only_pushes);
    n->end_quiets = false;
    for (int i = 0; i < list.count && !n->end_quiets; ++i) {
        g_cur_pol_rank[n->ply] = i;
        HMove m = list.move[i];
        if (only_pushes && !seventh_rank(b, m)) break;
        if (m == n->hash || m == n->killer || m == n->counter) continue;
        if (try_move(b, n, m, list.score[i], false)) return;
    }
    g_cur_pol_rank[n->ply] = -1;
    g_cur_has_pol[n->ply] = false;
    if (n->prune_quiets && can_prune(n)) {
        int bound = n->depth == 1 ? n->alpha : n->eval;
        if (bound > n->best) n->best = bound;
    }
    for (int i = 0; i < count; ++i) if (try_move(b, n, deferred[i], 0, true)) return;
}
static int search(Board *b, int alpha, int beta, int ply, int depth, bool check, bool cut, bool allow_pass, HMove excluded) {
    if (exhausted()) return 0;
    int original = alpha;
    bool pv = beta - alpha > 1;
    if (ply) {
        if (is_repetition_or_fifty(b) || insufficient(b)) return 0;
        if (alpha < -SCORE_MATE + ply) alpha = -SCORE_MATE + ply;
        if (beta > SCORE_MATE - ply - 1) beta = SCORE_MATE - ply - 1;
        if (alpha >= beta) return alpha;
    }
    if (ply >= MAX_PLY - 1) return eval_position(b);
    if (check && ply < 2 * turn.iteration) ++depth;
    if (depth <= 0) return quiescence(b, alpha, beta, ply, check, !check);
    path[ply+1].killer = MV_NONE;
    TTEntry *entry = tt_probe(b->hash, b->hash_hi);
    HMove hash = entry && !excluded ? entry->move : MV_NONE;
    int stored = entry ? tt_score_to_search(entry->score, ply) : SCORE_NONE;
    if (entry && !excluded && ply && !pv && entry->depth >= depth && proves_bound(entry, stored, alpha, beta)) return stored;

    int raw = SCORE_NONE, eval = SCORE_NONE;
    bool improving = false;
    path[ply].eval = NO_EVAL;
    if (!check) {
        int pad = 542 + 60 * depth, mat = material(b);
        if (!pv && depth <= 4 && b->phase > 4 && (mat >= beta + pad || mat <= alpha - pad)) eval = mat;
        else {
            raw = eval_position(b);
            path[ply].eval = eval = corrected(b, ply, raw);
            improving = eval > path[ply-2].eval;
        }
    }
    if (!pv && !check && !excluded) {
        int estimate = eval;
        if (entry && proves_bound(entry, stored, eval - 1, eval + 1)) estimate = stored;
        int margin = depth * T_RFP - (improving ? T_RFPI : 0);
        if (depth <= 6 && abs(beta) < SCORE_MATE_IN_MAX && estimate - margin >= beta) return estimate;
        if (depth <= 2 && alpha > -SCORE_MATE_IN_MAX && estimate + 191 + 125*depth <= alpha) {
            int score = quiescence(b, alpha, beta, ply, false, false);
            if (turn.stopped || score <= alpha) return score;
        }
        if (allow_pass && depth >= 3 && estimate >= beta + T_NMPG && has_non_pawn_material(b, b->side)) {
            int extra = clamp((estimate - beta) * T_NMPX / 1024, 0, 3);
            int r = 3 + clamp(depth / 5, 0, 6) + extra;
            int child = clamp(depth - 1 - r, 0, depth);
            path[ply].move = MV_NONE; path[ply].destination = 0;
            Undo undo; make_null_move(b, &undo);
            int score = -search(b, -beta, 1-beta, ply+1, child, false, false, false, MV_NONE);
            unmake_null_move(b, &undo);
            if (turn.stopped) return 0;
            if (score >= beta) return score >= SCORE_MATE_IN_MAX ? beta : score;
        }
    }
    if (depth >= 4 && !hash && !excluded) --depth;
    int extension = 0;
    if (entry) stored = tt_score_to_search(entry->score, ply);
    if (depth >= 6 && hash && ply && ply < 2 * turn.iteration &&
        (TT_FLAG(entry) == TT_LOWER || TT_FLAG(entry) == TT_EXACT) &&
        entry->depth >= depth - 3 && abs(stored) < SCORE_MATE_IN_MAX && is_pseudo_legal(b, hash)) {
        int target = stored - 2 * depth;
        int other = search(b, target-1, target, ply, (depth-1)/2, check, cut, false, hash);
        if (turn.stopped) return 0;
        if (other < target) extension = !pv && other < target - 20 ? 2 : 1;
        else if (target >= beta) return target;
        else if (stored >= beta) extension = -2;
    }
    HMove previous = path[ply-1].move;
    Node n = {
        .ply = ply, .depth = depth, .alpha = alpha, .beta = beta, .eval = eval,
        .pv = pv, .check = check, .cut = cut, .improving = improving,
        .hash = hash, .excluded = excluded, .extension = extension,
        .killer = path[ply].killer, .counter = counter_move(b->side ^ 1, previous),
        .prune_quiets = !pv && !check && futile(eval, depth-1, alpha), .best = -SCORE_INF
    };
    children(b, &n);
    if (turn.stopped) return 0;
    if (!n.legal) return excluded ? alpha : (check ? -SCORE_MATE + ply : 0);
    if (excluded) return n.best;
    int flag = n.best <= original ? TT_UPPER : n.best >= beta ? TT_LOWER : TT_EXACT;
    if (raw != SCORE_NONE && !MV_IS_TACTICAL(n.winner) && abs(n.best) < SCORE_MATE_IN_MAX) {
        int ref = g_ram_mode ? eval : raw;
        if (flag == TT_EXACT || (flag == TT_LOWER ? n.best > ref : n.best < ref))
            learn_error(b, ply, n.depth, n.best - ref);
    }
    if (flag == TT_UPPER && n.depth >= 2 && previous && !MV_IS_TACTICAL(previous))
        credit_parent(b->side ^ 1, previous, n.depth);
    tt_store(b->hash, b->hash_hi, n.winner, n.best, n.depth, flag, ply);
    return n.best;
}
static Result body_choose(Board *b, uint32_t nodes) {
    turn = (Turn){.limit = nodes};
    memset(stack, 0, sizeof stack);
    path[-1].eval = path[-2].eval = NO_EVAL;
    tt_new_age(); age_history();
    HMove moves[256];
    int legal = movegen_legal(b, moves);
    bool check = in_check(b, b->side);
    if (!legal) return (Result){.score = check ? -SCORE_MATE : 0};
    if (legal == 1) return (Result){moves[0], eval_position(b), 1, 1};
    Result result = {.move = moves[0]};
    for (int d = 1; d < MAX_PLY; ++d) {
        turn.iteration = d; turn.raised = MV_NONE;
        int delta = T_ASP, alpha = -SCORE_INF, beta = SCORE_INF;
        if (d >= 4 && abs(result.score) < SCORE_MATE_IN_MAX) { alpha = result.score - delta; beta = result.score + delta; }
        int score;
        for (;;) {
            score = search(b, alpha, beta, 0, d, check, false, true, MV_NONE);
            if (turn.stopped || (score > alpha && score < beta)) break;
            int wider = delta * 2 + delta / 2;
            if (score <= alpha) alpha = wider > 1000 ? -SCORE_INF : alpha - delta;
            else beta = wider > 1000 ? SCORE_INF : beta + delta;
            delta = wider;
        }
        if (turn.stopped && d > 1) {
            if (turn.raised && turn.raised != result.move && turn.raised_score >= result.score) {
                result.move = turn.raised; result.score = turn.raised_score;
            }
            break;
        }
        if (turn.best) result = (Result){turn.best, score, d, turn.nodes};
        if (turn.stopped || abs(score) > SCORE_MATE_IN_MAX) break;
    }
    result.nodes = turn.nodes;
    return result;
}
static void load_line(Board *b, char *line) {
    line[strcspn(line, "\r\n")] = 0;
    char *history = strchr(line, '\t');
    if (history) *history++ = 0;
    if (!board_set_fen(b, line)) abort();
    if (history) for (char *s = strtok(history, " "); s; s = strtok(NULL, " ")) {
        Undo undo; HMove m = move_from_str(b, s);
        if (!m || !make_move(b, m, &undo)) abort();
    }
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "Usage: pol_ram <nodes> <mode> [pol_path]\n"); return 1; }
    nnue_init();
    unsigned cap = (unsigned)strtoul(argv[1], NULL, 10);
    const char *mode = argv[2];
    bool small = strstr(mode, "+S") != NULL;
    bool small_eval = small || (strstr(mode, "+E") != NULL);
    if (small_eval) g_eval_mask = 65535u;
    if (!cap || cap % 64 || !tt_init(small ? (1u << 19) : (1u << 20))) return 2;
    if (strstr(mode, "+RC32")) { g_ram_mode = 4; g_rc_mask0 = 32767u; g_rc_mask2 = 32767u; }
    else if (strstr(mode, "+RC64")) { g_ram_mode = 4; g_rc_mask2 = 65535u; }
    else if (strstr(mode, "+RC")) g_ram_mode = 4;
    if (strstr(mode, "+NOATT")) g_pol_noatt = 1;

    if (strncmp(mode, "POL", 3) == 0) {
        if (argc < 4 || !pol_any_load(argv[3])) { fprintf(stderr, "Failed to load policy\n"); return 3; }
        int d = 3, w = 2, mq = 2;
        if (strncmp(mode, "POLLMR:", 7) == 0) { g_pol_mode = 3; sscanf(mode + 7, "%d:%d:%d", &d, &w, &mq); }
        else if (strncmp(mode, "POLB:", 5) == 0) { g_pol_mode = 2; sscanf(mode + 5, "%d:%d:%d", &d, &w, &mq); }
        else if (strncmp(mode, "POL:", 4) == 0) { g_pol_mode = 1; sscanf(mode + 4, "%d:%d", &d, &mq); }
        g_pol_depth = d; g_pol_weight = w; g_pol_minq = mq;
    }

    Board b; board_set_startpos(&b); forget();
    char input[8192], text[8];
    printf("ready\n"); fflush(stdout);
    while (fgets(input, sizeof input, stdin)) {
        if (!strncmp(input, "quit", 4)) break;
        if (!strncmp(input, "new", 3)) { forget(); printf("ready\n"); }
        else if (!strncmp(input, "evalpol ", 8)) {
            load_line(&b, input + 8);
            MoveList ql; ql.count = movegen_quiet(&b, ql.move);
            NnueAcc ta; nnue_refresh_slot(&b, &ta);
            static const uint8_t P112[112] = {
                1, 3, 5, 6, 9, 11, 12, 14, 16, 19, 21, 22, 25, 26, 18, 4,
                28, 13, 31, 32, 34, 37, 39, 35, 27, 40, 43, 44, 46, 47, 30, 49,
                51, 53, 50, 55, 56, 59, 60, 63, 64, 66, 69, 71, 72, 74, 77, 38,
                23, 79, 42, 81, 80, 83, 84, 86, 89, 90, 52, 78, 93, 88, 65, 8,
                62, 20, 76, 54, 94, 29, 36, 17, 96, 2, 99, 101, 10, 103, 104, 91,
                82, 41, 106, 15, 98, 97, 108, 57, 70, 107, 100, 7, 102, 73, 24, 109,
                33, 85, 111, 67, 105, 87, 58, 45, 95, 75, 48, 110, 61, 92, 68, 0
            };
            uint8_t ru[112], rt[112], au[112], at[112], sq[32], pc[32], mpt[256], mfr[256], mto[256];
            for (int half = 0; half < 2; ++half) {
                const int32_t *v = (half ^ b.side) ? ta.b : ta.w;
                uint8_t *dst = half ? rt : ru;
                for (int i = 0; i < 56; ++i) {
                    uint32_t x = (uint32_t)v[i];
                    int a0 = clamp((int16_t)x >> 2, 0, 127), a1 = clamp((int16_t)((x + 32768u) >> 16) >> 2, 0, 127);
                    dst[2*i] = (uint8_t)((a0*7 + 64) >> 7); dst[2*i+1] = (uint8_t)((a1*7 + 64) >> 7);
                }
            }
            for (int i = 0; i < 112; ++i) { au[i] = ru[P112[i]]; at[i] = rt[P112[i]]; }
            int nf = 0, wk = 0, bk = 0;
            for (int sd = 0; sd < 2; ++sd) {
                int bs = sd * 6;
                for (int i = 0; i < b.npcount[sd]; ++i) {
                    uint8_t s88 = b.nplist[sd][i]; int s64 = SQ64_TBL[s88], c = bs + (b.sq[s88] & 7) - 1;
                    sq[nf] = (uint8_t)s64; pc[nf] = (uint8_t)c; if (c == 5) wk = s64; else if (c == 11) bk = s64; ++nf;
                }
                for (int i = 0; i < b.pwcount[sd]; ++i) { sq[nf] = SQ64_TBL[b.pwlist[sd][i]]; pc[nf] = (uint8_t)bs; ++nf; }
            }
            static const int bkt_t[25] = {0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7};
            int psc[256];
            for (int i = 0; i < ql.count; ++i) {
                HMove m = ql.move[i];
                mpt[i] = (uint8_t)((b.sq[MV_FROM88(m)] & 7) - 1); mfr[i] = (uint8_t)MV_FROM64(m); mto[i] = (uint8_t)MV_TO64(m);
            }
            pol_any_score(au, at, sq, pc, nf, b.side, wk, bk, bkt_t[clamp(b.phase, 0, 24)], mpt, mfr, mto, ql.count, g_pol_noatt, psc);
            printf("[");
            for (int i = 0; i < ql.count; ++i) { move_to_str(ql.move[i], text); printf("%s[\"%s\",%d]", i?",":"", text, psc[i]); }
            printf("]\n");
        }
        else {
            load_line(&b, input);
            g_net_all = 0; g_pol_calls = 0; g_pol_moves = 0;
            Result r = body_choose(&b, cap);
            move_to_str(r.move, text);
            printf("[\"%s\",%d,%d,%u,%u,%u,%u]\n",
                   text, r.score, r.depth, (unsigned)r.nodes, g_net_all, g_pol_calls, g_pol_moves);
        }
        fflush(stdout);
    }
    return 0;
}
"""


def build():
    from common_reply_play import make_incs
    make_incs()
    h = (OUT / "cr_history.inc").read_text(encoding="utf8")
    old_ret = "return &ram_mem.cont[slot][rc_xor_prev[prev & 1023] ^ rc_xor_cur[cur & 1023]];"
    new_ret = "uint32_t idx = rc_xor_prev[prev & 1023] ^ rc_xor_cur[cur & 1023];\n    return &ram_mem.cont[slot][idx & (slot == 2 ? g_rc_mask2 : g_rc_mask0)];"
    assert h.count(old_ret) == 1
    (OUT / "pr_history.inc").write_text(h.replace(old_ret, new_ret), encoding="utf8")
    (OUT / "pol2_eval.cpp").write_text(POL2_EVAL_CPP, encoding="utf8")
    (OUT / "pol_ram.c").write_text(DRIVER_C, encoding="utf8")
    subprocess.run([
        os.getenv("CC", "gcc"), "-std=gnu11", "-O3", "-march=native", "-fwrapv", "-ffast-math",
        "-I", str(OUT), "-I", str(SIMPLE), "-I", str(ENGINE),
        "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
        "-c", str(OUT / "pol_ram.c"), "-o", str(OUT / "pr_main.o"),
    ], check=True)
    subprocess.run([
        os.getenv("CXX", "g++"), "-std=c++20", "-O3", "-march=native", "-fwrapv", "-ffast-math",
        "-I", str(BIG), "-I", str(ENV),
        "-c", str(OUT / "pol2_eval.cpp"), "-o", str(OUT / "pr_eval.o"),
    ], check=True)
    objs = [str(OUT / f"pb_{n}.o") for n in ("board", "movegen", "nnue")]
    subprocess.run([
        os.getenv("CXX", "g++"), "-static", "-Wl,--stack,33554432",
        str(OUT / "pr_main.o"), str(OUT / "pr_eval.o"), *objs, "-o", str(EXE),
    ], check=True)
    print(f"Built {EXE}", flush=True)


def spawn(cap, mode, pol_path=None):
    cmd = [str(EXE), str(cap), mode]
    if pol_path and mode.startswith("POL"):
        cmd.append(str(pol_path))
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1, creationflags=0x4000)
    assert p.stdout.readline().strip() == "ready"
    return p


def ask(p, line):
    p.stdin.write(line + "\n"); p.stdin.flush()
    out = p.stdout.readline()
    if not out: raise RuntimeError(f"Engine died on {line}")
    return out.strip()


def bench_modes(cap, n_pos, pol_path):
    with gzip.open(REF / "starts.jsonl.gz", "rt") as f:
        starts = [json.loads(s) for s in f][:n_pos]
    for mode in ("H", "H+RC+S", "POLB:2:2+RC+S", "POLB:3:2+RC+S", "POLB:3:2:4+RC+S", "POLB:4:2+RC+S", "POLB:3:2+NOATT+RC+S"):
        p = spawn(cap, mode, pol_path)
        t0 = time.monotonic()
        st = []
        for s in starts:
            assert ask(p, "new") == "ready"
            st.append(json.loads(ask(p, s["fen"]))[2:])
        dt = time.monotonic() - t0; p.kill()
        arr = np.array(st, float).mean(0)
        rate = 100.0 * arr[3] / max(arr[1], 1)
        mpm = arr[4] / max(arr[3], 1e-9)
        print(f"{mode:22s} | d={arr[0]:5.2f} | ev={arr[2]:7.0f} | pCalls={arr[3]:6.1f} ({rate:4.2f}%) | mvs/call={mpm:4.1f} | {dt:5.2f}s", flush=True)


def play_game(fen, players, chall_white):
    board = chess.Board(fen); line, turns = [], []; first = board.turn
    for p in players: assert ask(p, "new") == "ready"
    while True:
        end = board.outcome(claim_draw=True)
        if end:
            mine = end.winner is not None and (end.winner == first) == chall_white
            return [1 if end.winner is None else 2 * int(mine), end.termination.name, turns]
        if len(line) >= 400: return [1, "cap", turns]
        who = 0 if (board.turn == first) == chall_white else 1
        ans = json.loads(ask(players[who], fen + ("\t" + " ".join(line) if line else "")))
        board.push_uci(ans[0]); line.append(ans[0]); turns.append(ans[:7])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("name", nargs="?")
    p.add_argument("mode", nargs="?")
    p.add_argument("--opp", default="H")
    p.add_argument("--pol", default=str(BIG / "models/P1c_Policy68k_T80_K16_R16.pol68k"))
    p.add_argument("--opp-pol", default=None)
    p.add_argument("--cap", type=int, default=65536)
    p.add_argument("--other", type=int, default=None)
    p.add_argument("--first", type=int, default=0)
    p.add_argument("--n", type=int, default=256)
    p.add_argument("-j", type=int, default=6)
    p.add_argument("--build", action="store_true")
    p.add_argument("--bench", type=int, default=0)
    a = p.parse_args()
    if a.build or not EXE.exists():
        build()
        if a.build and not a.name and not a.bench: return
    if a.bench:
        bench_modes(a.cap, a.bench, a.pol)
        return

    other_cap = a.other or a.cap
    with gzip.open(REF / "starts.jsonl.gz", "rt") as f:
        starts = [json.loads(s) for s in f]
    cluster_map = {r["id"]: r["cluster"] for r in starts}
    items = starts[a.first:a.first + a.n]

    def work(k):
        pa = spawn(a.cap, a.mode, a.pol)
        pb = spawn(other_cap, a.opp, a.opp_pol or a.pol)
        res = []
        try:
            for s in items[k::a.j]:
                res.append({"id": s["id"], "games": [play_game(s["fen"], (pa, pb), True), play_game(s["fen"], (pa, pb), False)]})
        finally:
            for proc in (pa, pb): proc.kill()
        return res

    t0 = time.monotonic()
    with ThreadPoolExecutor(a.j) as pool:
        rows = sorted((r for part in pool.map(work, range(a.j)) for r in part), key=lambda r: r["id"])
    dt = time.monotonic() - t0

    out_path = BIG / "matches" / f"{a.name}.jsonl.gz"
    hdr = dict(name=a.name, mode=a.mode, opp=a.opp, pol=Path(a.pol).name, cap=a.cap, other=other_cap,
               book="referee/starts", seconds=round(dt, 1))
    with gzip.open(out_path, "wt") as f:
        f.write(json.dumps(hdr) + "\n")
        for r in rows: f.write(json.dumps(r, separators=(",", ":")) + "\n")

    pairs = [sum(g[0] for g in r["games"]) / 4.0 for r in rows]
    games = [g for r in rows for g in r["games"]]
    w = Counter(g[0] for g in games)
    m, lo, hi = cluster_ci(pairs, [cluster_map[r["id"]] for r in rows])
    mine = np.array([t[2:6] for r in rows for k, g in enumerate(r["games"]) for t in g[2][k::2]], float).mean(0)
    base = np.array([t[2:6] for r in rows for k, g in enumerate(r["games"]) for t in g[2][1 - k::2]], float).mean(0)
    p_rate = 100.0 * mine[3] / max(mine[1], 1)
    print(f"{a.name:28s} {a.mode:>16s}@{a.cap} v {a.opp}@{other_cap} | +{w[2]:3d} ={w[1]:3d} -{w[0]:3d} | "
          f"{100*m:5.2f}% [{100*lo:5.2f},{100*hi:5.2f}] | {elo(m):+6.1f} [{elo(lo):+6.1f},{elo(hi):+6.1f}] | "
          f"d {mine[0]:.2f}/{base[0]:.2f} | pCall={p_rate:.2f}% | {dt:.0f}s", flush=True)


if __name__ == "__main__":
    main()
