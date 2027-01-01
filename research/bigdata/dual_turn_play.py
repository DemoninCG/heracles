"""Step 2-3 (Round 2): Exact-Integer MC68000 Dual-Turn Packed H=64 KB8 2D-PairLUT Engine
(independent/README.md Sec. 1 & Sec. 4 #2-#3; independent/AUDIT.md packing.py exact integer math).

Exact MC68000 RAM & Arithmetic Model:
  - Folded int8 L0 table: [8 KB][12 pc][64 sq][H/4 uint32_t] = 384 KiB (4xint8 negated SWAR longs!)
  - Q2D lookup table: uint8_t[65536] = 64 KiB (exact packing.py borrow-corrected signed-byte unpack!)
  - Single-pass 32-bit packed Dual-Turn LUT: [8 bkt][2 view][H/2 pair][64 cell] uint32_t = 128 KiB
      High 16 bits = E_norm(B) (1/4 cp units); Low 16 bits = E_pass(B) (1/4 cp units)
      Both accumulated simultaneously via ONE 32-bit ADD.L per active pair, with (0,0) zero-folded
      into bias so (quad & 0x80808080u) == 0 skips ALL 4 lanes in ONE bit-test!
  - Total DualH64 RAM: 384 + 64 + 128 = 576 KiB (40 KiB SMALLER than Heracles 3.6's 616 KiB arrays!)
  - Optional +RC+S: exact 8 KiB zero-MULS XOR-table RAM1C (872 KiB) + halved TT (512 KiB) & EvalTT (256 KiB)
      Total RAM delta vs Heracles 3.6: +64 KiB (or +128 KiB with 64 KiB tempo-byte cache) -> fits in 4 MiB!

Modes:
  H           Exact unmodified Heracles 3.6 baseline
  DUAL        Exact-integer DualH64 E_norm(B) replacing H3.6 NNUE (E_pass unused -> pure base test)
  DUAL_FP     DUAL + frontier quiet stand_pat uses free -parent.pass_eval >= beta + M_fp (default M=31)
  DUAL_SAFEFP DUAL + threat-aware frontier quiet stand_pat using E_pass + tempo_gap guard
  DUAL_NMP    DUAL + E_pass NMP gate (skip doomed NMP when E_pass(B) < beta - M_nmp, default 120)
  DUAL_BOTH   DUAL + SAFEFP + NMP gate
  Optional suffixes: :M (margin override), +RC+S (8 KiB XOR-table RAM1C + halved TT/EvalTT)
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
OUT = BIG / "build"
EXE = OUT / "dual_turn.exe"

sys.path.insert(0, str(BIG))
from match_big import cluster_ci, elo  # noqa: E402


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

extern const uint8_t NNUE_PHASE_BKT[25];

#define DUAL_MAGIC 0x44504C31u
#define DUAL_MAX_H 128

/* Runtime modes:
 *   g_use_dual  : 0 = H3.6 NNUE, 1 = Exact-Integer Dual-Turn Packed 2D-PairLUT (.dpl1)
 *   g_fp_mode   : 0 = H3.6 frontier (-parent.eval >= beta+31),
 *                 1 = DUAL_FP (-parent.pass_eval >= beta + g_fp_margin),
 *                 2 = DUAL_SAFEFP (-parent.pass_eval >= beta + g_fp_margin + max(0, gap-60)/2)
 *   g_nmp_gate  : >0 -> skip NMP when pass_eval < beta - g_nmp_gate
 *   g_ram_mode  : 0 = off, 4 = exact 8 KiB XOR-table RAM1C
 */
static int g_use_dual = 0;
static int g_swap_phase = -1; /* >=0: one-shot floppy overlay swap H3.6 -> .dpl1 when root phase <= g_swap_phase! */
static int g_swapped = 0;
static unsigned g_cap_lo = 0; /* Optional endgame node cap once swapped (0 = same as cap) */
static int g_fp_mode = 0;
static int g_fp_margin = 31;
static int g_nmp_gate = 0;
static int g_scale_q8 = 256; /* Global exact integer scale (256=1.00x, 192=0.75x = x - (x>>2) on 68000!) */
int g_ram_mode = 0;
unsigned g_net_all = 0;
static unsigned g_fp_cuts = 0, g_nmp_skips = 0, g_quad_active = 0, g_quad_total = 0;

/* Exact MC68000 Dual-Turn tables (576 KiB at H=64!) */
static int g_dpl_H = 0, g_dpl_Q = 0, g_dpl_P = 0, g_dpl_S = 24;
static uint32_t g_dpl_w[6144][DUAL_MAX_H / 4];   /* 384 KiB at H=64 (4xint8 negated SWAR) */
static uint32_t g_dpl_b[DUAL_MAX_H / 4];         /* 64 B */
static uint8_t  g_dpl_q2d[65536];                /* 64 KiB exact borrow-corrected Q2D LUT */
static uint32_t g_dpl_lut[8][2][DUAL_MAX_H / 2][64]; /* 128 KiB at H=64: [hi=norm | lo=pass] */
static uint32_t g_dpl_bias[8];                   /* 32 B */
static uint8_t  g_kb8_sq[64];                    /* 64 B king-bucket LUT on mirrored king sq64 */

/* Parallel 1-byte tempo delta cache for EvalTT (64 KiB under +S: stores clamp((norm-pass+1)>>1, -127, 127)) */
static int8_t g_eval_tempo[131072];

static int load_dpl1(const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) { fprintf(stderr, "Cannot open %s\n", path); return 0; }
    int32_t hdr[8];
    if (fread(hdr, 4, 8, f) != 8 || (uint32_t)hdr[0] != DUAL_MAGIC) {
        fprintf(stderr, "Bad DPL1 header in %s\n", path); fclose(f); return 0;
    }
    int H = hdr[1], S = hdr[2], nb = hdr[3], kb_mode = hdr[4];
    if (H <= 0 || H > DUAL_MAX_H || (H & 3) != 0 || nb != 8) {
        fprintf(stderr, "Unsupported DPL1 shape H=%d S=%d nb=%d\n", H, S, nb); fclose(f); return 0;
    }
    g_dpl_H = H; g_dpl_Q = H / 4; g_dpl_P = H / 2; g_dpl_S = S;

    int8_t *w_i8 = (int8_t *)malloc((size_t)6144 * H);
    int8_t *b_i8 = (int8_t *)malloc((size_t)H);
    size_t lut_n = (size_t)8 * 2 * g_dpl_P * 64;
    int16_t *ln_i16 = (int16_t *)malloc(lut_n * 2);
    int16_t *lp_i16 = (int16_t *)malloc(lut_n * 2);
    int16_t bn_i16[8], bp_i16[8];

    bool ok = (fread(w_i8, 1, (size_t)6144 * H, f) == (size_t)6144 * H &&
               fread(b_i8, 1, (size_t)H, f) == (size_t)H &&
               fread(ln_i16, 2, lut_n, f) == lut_n &&
               fread(lp_i16, 2, lut_n, f) == lut_n &&
               fread(bn_i16, 2, 8, f) == 8 &&
               fread(bp_i16, 2, 8, f) == 8);
    fclose(f);
    if (!ok) { fprintf(stderr, "Truncated DPL1 %s\n", path); return 0; }

    /* Pack folded int8 weights into negated 4xint8 SWAR 32-bit longs (bit-exact with packing.py!) */
    for (int i = 0; i < 6144; ++i) {
        const int8_t *row = w_i8 + (size_t)i * H;
        for (int q = 0; q < g_dpl_Q; ++q) {
            int32_t t0 = -(int32_t)row[4*q + 0];
            int32_t t1 = -(int32_t)row[4*q + 1];
            int32_t t2 = -(int32_t)row[4*q + 2];
            int32_t t3 = -(int32_t)row[4*q + 3];
            g_dpl_w[i][q] = (uint32_t)(t0 + (t1 << 8) + (t2 << 16) + (t3 << 24));
        }
    }
    for (int q = 0; q < g_dpl_Q; ++q) {
        int32_t t0 = -(int32_t)b_i8[4*q + 0];
        int32_t t1 = -(int32_t)b_i8[4*q + 1];
        int32_t t2 = -(int32_t)b_i8[4*q + 2];
        int32_t t3 = -(int32_t)b_i8[4*q + 3];
        g_dpl_b[q] = (uint32_t)(t0 + (t1 << 8) + (t2 << 16) + (t3 << 24));
    }

    /* Build exact 64 KiB Q2D borrow-corrected decoding table (bit-exact with packing.py!) */
    for (uint32_t w = 0; w < 65536u; ++w) {
        int b0 = (int)((w + 128u) & 255u) - 128;
        int b1 = (int)(((w >> 8) + 128u) & 255u) - 128 + (b0 < 0 ? 1 : 0);
        int a0 = -b0, a1 = -b1;
        if (a0 < 0) a0 = 0; else if (a0 > S) a0 = S;
        if (a1 < 0) a1 = 0; else if (a1 > S) a1 = S;
        int q0 = (a0 * 7 + (S >> 1)) / S;
        int q1 = (a1 * 7 + (S >> 1)) / S;
        g_dpl_q2d[w] = (uint8_t)((q0 << 3) | q1);
    }

    /* Zero-fold (q0=0,q1=0) baseline into bias and pack [hi=norm | lo=pass] into ONE 32-bit LUT! */
    for (int bkt = 0; bkt < 8; ++bkt) {
        int32_t bn0 = bn_i16[bkt], bp0 = bp_i16[bkt];
        for (int v = 0; v < 2; ++v) {
            for (int p = 0; p < g_dpl_P; ++p) {
                size_t base = (((size_t)bkt * 2 + v) * g_dpl_P + p) * 64;
                int16_t zn = ln_i16[base], zp = lp_i16[base];
                bn0 += zn; bp0 += zp;
                for (int c = 0; c < 64; ++c) {
                    int32_t dn = (int32_t)ln_i16[base + c] - zn;
                    int32_t dp = (int32_t)lp_i16[base + c] - zp;
                    g_dpl_lut[bkt][v][p][c] = ((uint32_t)dn << 16) + (uint32_t)dp;
                }
            }
        }
        g_dpl_bias[bkt] = ((uint32_t)bn0 << 16) + (uint32_t)bp0;
    }

    for (int k = 0; k < 64; ++k) {
        int r = k >> 3, fi = k & 7;
        g_kb8_sq[k] = (kb_mode == 1)
            ? (uint8_t)(((r >> 1) << 1) | (fi >> 1))
            : (uint8_t)(r == 0 ? (fi < 2 ? 0 : (fi == 2 ? 1 : 2)) :
                        r == 1 ? (fi < 2 ? 3 : 4) :
                        r < 4  ? (fi < 2 ? 5 : 6) : 7);
    }
    free(w_i8); free(b_i8); free(ln_i16); free(lp_i16);
    return 1;
}

/* Exact MC68000 4xint8 SWAR + Single-Pass Packed [hi=norm | lo=pass] ADD.L Evaluator!
 * Returns E_norm(B) in centipawns, writes exact E_pass(B) to *out_pass. */
static int dual_eval_exact(const Board *b, int *out_pass) {
    int stm = b->side;
    int wk64 = SQ64_TBL[b->nplist[WHITE][0]];
    int bk64 = SQ64_TBL[b->nplist[BLACK][0]];
    int bkt = NNUE_PHASE_BKT[b->phase];
    uint32_t acc32 = g_dpl_bias[bkt];
    const int Q = g_dpl_Q;

    for (int half = 0; half < 2; ++half) {
        int s = stm ^ half;
        int k = (s == WHITE) ? wk64 : bk64;
        int mir = (56 * s) ^ (7 * ((k & 7) >= 4));
        int kb = g_kb8_sq[k ^ mir];
        int kb_off = 768 * kb;
        uint32_t acc[DUAL_MAX_H / 4];
        for (int q = 0; q < Q; ++q) acc[q] = g_dpl_b[q];

        for (int c = 0; c < 2; ++c) {
            int rel = c ^ s;
            int n_np = b->npcount[c];
            for (int i = 0; i < n_np; ++i) {
                uint8_t sq88 = b->nplist[c][i];
                int pt = PC_TYPE(b->sq[sq88]) - 1;
                int idx = kb_off + 64 * (rel * 6 + pt) + (SQ64_TBL[sq88] ^ mir);
                const uint32_t *w = g_dpl_w[idx];
                for (int q = 0; q < Q; ++q) acc[q] += w[q];
            }
            int n_pw = b->pwcount[c];
            int pw_base = kb_off + 64 * (rel * 6);
            for (int i = 0; i < n_pw; ++i) {
                int idx = pw_base + (SQ64_TBL[b->pwlist[c][i]] ^ mir);
                const uint32_t *w = g_dpl_w[idx];
                for (int q = 0; q < Q; ++q) acc[q] += w[q];
            }
        }

        /* Single-pass 0x80808080 quad-skip + Q2D + ONE 32-bit ADD.L per pair for BOTH turns! */
        for (int q = 0; q < Q; ++q) {
            uint32_t p = acc[q];
            ++g_quad_total;
            if ((p & 0x80808080u) == 0u) continue;
            ++g_quad_active;
            uint32_t lo = p & 0xFFFFu;
            uint32_t hi = ((p >> 16) + (lo >= 32768u ? 1u : 0u)) & 0xFFFFu;
            acc32 += g_dpl_lut[bkt][half][2*q + 0][g_dpl_q2d[lo]];
            acc32 += g_dpl_lut[bkt][half][2*q + 1][g_dpl_q2d[hi]];
        }
    }

    int16_t sp = (int16_t)(acc32 & 0xFFFFu);
    int16_t sn = (int16_t)((acc32 + 0x8000u) >> 16);
    int mat_stm = (stm == WHITE) ? (int)b->mat : -(int)b->mat;
    /* Round to nearest integer cp (half-away-from-zero; matches np.rint to within +-0.5 cp) */
    int vn = mat_stm + ((sn >= 0) ? ((sn + 2) >> 2) : -((-sn + 2) >> 2));
    int vp = mat_stm + ((sp >= 0) ? ((sp + 2) >> 2) : -((-sp + 2) >> 2));
    if (g_scale_q8 != 256) {
        vn = (vn * g_scale_q8 + (vn >= 0 ? 128 : -128)) / 256;
        vp = (vp * g_scale_q8 + (vp >= 0 ? 128 : -128)) / 256;
    }
    if (vn > SCORE_MATE_IN_MAX - 100) vn = SCORE_MATE_IN_MAX - 100;
    if (vn < -SCORE_MATE_IN_MAX + 100) vn = -SCORE_MATE_IN_MAX + 100;
    if (vp > SCORE_MATE_IN_MAX - 100) vp = SCORE_MATE_IN_MAX - 100;
    if (vp < -SCORE_MATE_IN_MAX + 100) vp = -SCORE_MATE_IN_MAX + 100;
    *out_pass = vp;
    return vn;
}

/* Last pass_eval computed alongside eval_position_dual() */
static int g_last_pass_eval = NO_EVAL;

#include "tt.c"
#include "cr_eval.inc"
#include "cr_history.inc"

void clear_evaluation(void) {
    memset(g_eval_tt, 0, sizeof g_eval_tt);
    memset(g_eval_tempo, 0, sizeof g_eval_tempo);
}

int cached_eval(const Board *b) {
    uint32_t slot = b->hash & EVAL_TT_MASK;
    const EvalEntry *entry = &g_eval_tt[slot];
    if (entry->key16 == (b->hash_hi | 1u)) {
        g_last_pass_eval = g_use_dual ? ((int)entry->score - 2 * (int)g_eval_tempo[slot]) : NO_EVAL;
        return entry->score;
    }
    return NO_EVAL;
}

/* Drop-in wrapper around eval_position(b) that also populates g_last_pass_eval when g_use_dual == 1! */
static int eval_pos_both(const Board *b) {
    if (!g_use_dual) {
        g_last_pass_eval = NO_EVAL;
        return eval_position(b);
    }
    /* Exact KPK bitbase & pawnless endgame recognizer (identical to eval.c!) */
    if (b->npcount[WHITE] == 1 && b->npcount[BLACK] == 1 &&
        (b->pwcount[WHITE] + b->pwcount[BLACK] == 1)) {
        int sc = probe_kpk(b);
        g_last_pass_eval = sc;
        return sc;
    }
    if ((b->pwcount[WHITE] | b->pwcount[BLACK]) == 0 && b->phase <= 6) {
        Score eg_sc;
        if (eval_pawnless_endgame(b, &eg_sc)) {
            g_last_pass_eval = eg_sc;
            return eg_sc;
        }
    }
    uint16_t k16 = (uint16_t)(b->hash_hi | 1u);
    uint32_t slot = b->hash & EVAL_TT_MASK;
    EvalEntry *ee = &g_eval_tt[slot];
    if (ee->key16 == k16) {
        g_last_pass_eval = (int)ee->score - 2 * (int)g_eval_tempo[slot];
        return (int)ee->score;
    }
    ++g_net_all;
    int vp = 0;
    int vn = dual_eval_exact(b, &vp);
    ee->key16 = k16;
    ee->score = (int16_t)vn;
    int gap = (vn - vp + (vn >= vp ? 1 : -1)) / 2;
    if (gap > 127) gap = 127; else if (gap < -127) gap = -127;
    g_eval_tempo[slot] = (int8_t)gap;
    g_last_pass_eval = vp;
    return vn;
}

static void forget(void) {
    tt_clear(); clear_evaluation(); clear_history();
    if (g_swap_phase >= 0) { g_swapped = 0; g_use_dual = 0; }
}

/* --- Search directly from research/simple/search.c + DualH64 pass_eval plumbing --- */
static Ply stack[MAX_PLY + 4];
Ply *const path = stack + 4;
static int g_pass_stack[MAX_PLY + 8];
#define PASS_AT(p) g_pass_stack[(p) + 4]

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
        if (parent.move && (flags == MF_QUIET || flags == MF_DBL_PAWN)) {
            if (g_use_dual && g_fp_mode > 0 && PASS_AT(ply-1) != NO_EVAL) {
                int p_pass = PASS_AT(ply-1);
                int margin = g_fp_margin;
                if (g_fp_mode == 2 && parent.eval != NO_EVAL) {
                    /* Threat-aware guard: widen margin when parent has a hanging piece (eval - pass_eval > 60) */
                    int gap = parent.eval - p_pass;
                    if (gap > 60) margin += (gap - 60) >> 1;
                }
                if (-p_pass >= beta + margin) {
                    ++g_fp_cuts;
                    return beta;
                }
            } else if (parent.eval != NO_EVAL && -parent.eval >= beta + Q_MARGIN) {
                ++g_fp_cuts;
                return beta;
            }
        }
    }
    int vq = eval_pos_both(b);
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
    if (ply >= MAX_PLY - 1) return eval_pos_both(b);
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
            if (score > best) {
                winner = hash;
                best = score;
                if (score > alpha) alpha = score;
            }
        }
        if (best >= beta) {
            tt_store(b->hash, b->hash_hi, winner, best, 0, TT_LOWER, ply);
            return best;
        }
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
        if (score > best) {
            best = score;
            winner = move;
            if (score > alpha) alpha = score;
            if (score >= beta) break;
        }
    }
    if (check && !winner) return -SCORE_MATE + ply;
    if (best > original)
        tt_store(b->hash, b->hash_hi, winner, best, 0, best >= beta ? TT_LOWER : TT_EXACT, ply);
    return best;
}

typedef struct {
    int ply, depth, alpha, beta, eval;
    bool pv, check, cut, improving, prune_quiets, end_quiets;
    HMove hash, excluded, killer, counter, winner;
    int extension, best, legal;
    Tried tried;
} Node;

static int search(Board *b, int alpha, int beta, int ply, int depth,
                  bool check, bool cut, bool allow_pass, HMove excluded);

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
    return clamp(r, 0, n->depth - 2);
}

static bool can_prune(const Node *n) {
    return !n->pv && !n->check && n->legal && n->best > -SCORE_MATE_IN_MAX;
}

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
        score = -search(b, -beta, -alpha, ply+1, depth-1+extension, check,
                        !n->pv && !n->cut, true, MV_NONE);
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
        n->best = score;
        n->winner = move;
        if (!ply) turn.best = move;
        if (score > alpha) {
            n->alpha = score;
            if (!ply) { turn.raised = move; turn.raised_score = score; }
            if (score >= beta) {
                learn_cutoff(b, ply, depth, move, &n->tried);
                return true;
            }
            if (ply && depth > 3 && depth < 12 && abs(score) < SCORE_MATE_IN_MAX)
                --n->depth;
        }
    }
    Tried *t = &n->tried;
    if (!MV_IS_TACTICAL(move) && t->nquiet < 64) t->quiet[t->nquiet++] = move;
    if (MV_IS_CAP(move) && t->ncapture < 32) t->capture[t->ncapture++] = move;
    return false;
}

static void children(Board *b, Node *n) {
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
        if (losing_capture(b, m)) {
            if (count < 32) deferred[count++] = m;
        } else if (try_move(b, n, m, 0, false)) return;
    }

    HMove preferred[] = {n->killer, n->counter};
    for (int i = 0; i < 2; ++i) {
        HMove m = preferred[i];
        if (!m || m == n->hash || (i && m == n->killer) || MV_IS_TACTICAL(m)) continue;
        if (is_pseudo_legal(b, m) && try_move(b, n, m, history(b->side, m), false)) return;
    }

    bool only_pushes = can_prune(n) && (n->prune_quiets || enough_quiets(n));
    list.count = movegen_quiet(b, list.move);
    order_quiets(b, &list, n->ply);
    n->end_quiets = false;
    for (int i = 0; i < list.count && !n->end_quiets; ++i) {
        HMove m = list.move[i];
        if (only_pushes && !seventh_rank(b, m)) break;
        if (m == n->hash || m == n->killer || m == n->counter) continue;
        if (try_move(b, n, m, list.score[i], false)) return;
    }

    if (n->prune_quiets && can_prune(n)) {
        int bound = n->depth == 1 ? n->alpha : n->eval;
        if (bound > n->best) n->best = bound;
    }
    for (int i = 0; i < count; ++i)
        if (try_move(b, n, deferred[i], 0, true)) return;
}

static int search(Board *b, int alpha, int beta, int ply, int depth,
                  bool check, bool cut, bool allow_pass, HMove excluded) {
    if (exhausted()) return 0;
    int original = alpha;
    bool pv = beta - alpha > 1;
    if (ply) {
        if (is_repetition_or_fifty(b) || insufficient(b)) return 0;
        if (alpha < -SCORE_MATE + ply) alpha = -SCORE_MATE + ply;
        if (beta > SCORE_MATE - ply - 1) beta = SCORE_MATE - ply - 1;
        if (alpha >= beta) return alpha;
    }
    if (ply >= MAX_PLY - 1) return eval_pos_both(b);
    if (check && ply < 2 * turn.iteration) ++depth;
    if (depth <= 0) return quiescence(b, alpha, beta, ply, check, !check);

    path[ply+1].killer = MV_NONE;
    TTEntry *entry = tt_probe(b->hash, b->hash_hi);
    HMove hash = entry && !excluded ? entry->move : MV_NONE;
    int stored = entry ? tt_score_to_search(entry->score, ply) : SCORE_NONE;
    if (entry && !excluded && ply && !pv && entry->depth >= depth &&
        proves_bound(entry, stored, alpha, beta))
        return stored;

    int raw = SCORE_NONE, eval = SCORE_NONE, pass_ev = NO_EVAL;
    bool improving = false;
    path[ply].eval = NO_EVAL;
    PASS_AT(ply) = NO_EVAL;
    if (!check) {
        int pad = 542 + 60 * depth;
        int mat = material(b);
        if (!pv && depth <= 4 && b->phase > 4 && (mat >= beta + pad || mat <= alpha - pad))
            eval = mat;
        else {
            raw = eval_pos_both(b);
            pass_ev = g_last_pass_eval;
            int corr = corrected(b, ply, raw);
            path[ply].eval = eval = corr;
            if (pass_ev != NO_EVAL) PASS_AT(ply) = pass_ev = pass_ev + (corr - raw);
            improving = eval > path[ply-2].eval;
        }
    }

    if (!pv && !check && !excluded) {
        int estimate = eval;
        if (entry && proves_bound(entry, stored, eval - 1, eval + 1)) estimate = stored;
        int margin = depth * T_RFP - (improving ? T_RFPI : 0);
        if (depth <= 6 && abs(beta) < SCORE_MATE_IN_MAX && estimate - margin >= beta)
            return estimate;
        if (depth <= 2 && alpha > -SCORE_MATE_IN_MAX && estimate + 191 + 125*depth <= alpha) {
            int score = quiescence(b, alpha, beta, ply, false, false);
            if (turn.stopped || score <= alpha) return score;
        }
        if (allow_pass && depth >= 3 && estimate >= beta + T_NMPG && has_non_pawn_material(b, b->side)) {
            bool do_nmp = true;
            if (g_use_dual && g_nmp_gate > 0 && pass_ev != NO_EVAL && pass_ev < beta - g_nmp_gate) {
                do_nmp = false;
                ++g_nmp_skips;
            }
            if (do_nmp) {
                int extra = clamp((estimate - beta) * T_NMPX / 1024, 0, 3);
                int reduction = 3 + clamp(depth / 5, 0, 6) + extra;
                int child = clamp(depth - 1 - reduction, 0, depth);
                path[ply].move = MV_NONE;
                path[ply].destination = 0;
                Undo undo;
                make_null_move(b, &undo);
                int score = -search(b, -beta, 1-beta, ply+1, child, false, false, false, MV_NONE);
                unmake_null_move(b, &undo);
                if (turn.stopped) return 0;
                if (score >= beta) return score >= SCORE_MATE_IN_MAX ? beta : score;
            }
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
        .prune_quiets = !pv && !check && futile(eval, depth-1, alpha),
        .best = -SCORE_INF
    };
    children(b, &n);
    if (turn.stopped) return 0;
    if (!n.legal) {
        if (excluded) return alpha;
        return check ? -SCORE_MATE + ply : 0;
    }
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
    for (int i = 0; i < MAX_PLY + 8; ++i) g_pass_stack[i] = NO_EVAL;
    path[-1].eval = path[-2].eval = NO_EVAL;
    tt_new_age();
    age_history();

    HMove moves[256];
    int legal = movegen_legal(b, moves);
    bool check = in_check(b, b->side);
    if (!legal) return (Result){.score = check ? -SCORE_MATE : 0};
    if (legal == 1) return (Result){moves[0], eval_pos_both(b), 1, 1};

    Result result = {.move = moves[0]};
    for (int d = 1; d < MAX_PLY; ++d) {
        turn.iteration = d;
        turn.raised = MV_NONE;
        int delta = T_ASP, alpha = -SCORE_INF, beta = SCORE_INF;
        if (d >= 4 && abs(result.score) < SCORE_MATE_IN_MAX) {
            alpha = result.score - delta;
            beta = result.score + delta;
        }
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
                result.move = turn.raised;
                result.score = turn.raised_score;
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
    if (argc < 3) { fprintf(stderr, "Usage: dual_turn <nodes> <mode> [dpl1_path]\n"); return 1; }
    nnue_init();
    unsigned cap = (unsigned)strtoul(argv[1], NULL, 10);
    const char *mode = argv[2];
    bool small = strstr(mode, "+S") != NULL;
    if (small) g_eval_mask = 65535u;
    if (!cap || cap % 64 || !tt_init(small ? (1u << 19) : (1u << 20))) return 2;
    if (strstr(mode, "+RC")) g_ram_mode = 4;

    if (strncmp(mode, "SWAP", 4) == 0) {
        if (argc < 4 || !load_dpl1(argv[3])) return 3;
        g_swap_phase = 14;
        const char *col = strchr(mode, ':');
        if (col) {
            int t = 14, clo = 0;
            int nrd = sscanf(col + 1, "%d:%d", &t, &clo);
            if (nrd >= 1) g_swap_phase = t;
            if (nrd >= 2 && clo > 0) g_cap_lo = (unsigned)clo;
        }
        g_use_dual = 0;
        g_swapped = 0;
    } else if (strncmp(mode, "DUAL", 4) == 0) {
        if (argc < 4 || !load_dpl1(argv[3])) return 3;
        g_use_dual = 1;
        if (strncmp(mode, "DUAL_SAFEFP", 11) == 0) g_fp_mode = 2;
        else if (strncmp(mode, "DUAL_FP", 7) == 0) g_fp_mode = 1;
        else if (strncmp(mode, "DUAL_NMP", 8) == 0) g_nmp_gate = 120;
        else if (strncmp(mode, "DUAL_BOTH", 9) == 0) { g_fp_mode = 2; g_nmp_gate = 120; }
        const char *col = strchr(mode, ':');
        if (col) {
            int val = atoi(col + 1);
            if (g_fp_mode) g_fp_margin = val;
            else if (g_nmp_gate) g_nmp_gate = val;
        }
        const char *at = strchr(mode, '@');
        if (at) g_scale_q8 = atoi(at + 1);
    }

    Board b; board_set_startpos(&b); forget();
    char input[8192], text[8];
    printf("ready\n"); fflush(stdout);
    while (fgets(input, sizeof input, stdin)) {
        if (!strncmp(input, "quit", 4)) break;
        if (!strncmp(input, "new", 3)) { forget(); printf("ready\n"); }
        else if (!strncmp(input, "eval ", 5)) {
            load_line(&b, input + 5);
            int vp = 0, vn = g_use_dual ? dual_eval_exact(&b, &vp) : eval_position(&b);
            printf("[%d,%d]\n", vn, vp);
        } else {
            load_line(&b, input);
            if (g_swap_phase >= 0 && !g_swapped && b.phase <= g_swap_phase) {
                g_swapped = 1;
                g_use_dual = 1;
                tt_clear();
                clear_evaluation();
            }
            unsigned use_cap = (g_swapped && g_cap_lo > 0) ? g_cap_lo : cap;
            g_net_all = 0; g_fp_cuts = g_nmp_skips = 0;
            g_quad_active = g_quad_total = 0;
            Result r = body_choose(&b, use_cap);
            move_to_str(r.move, text);
            printf("[\"%s\",%d,%d,%u,%u,%u,%u,%u,%u]\n",
                   text, r.score, r.depth, (unsigned)r.nodes, g_net_all,
                   g_fp_cuts, g_nmp_skips, g_quad_active, g_quad_total);
        }
        fflush(stdout);
    }
    return 0;
}
"""


def build():
    from common_reply_play import make_incs
    make_incs()
    (OUT / "dual_turn.c").write_text(DRIVER_C, encoding="utf8")
    subprocess.run([
        os.getenv("CC", "gcc"), "-std=gnu11", "-O3", "-march=native", "-fwrapv", "-ffast-math",
        "-I", str(OUT), "-I", str(SIMPLE), "-I", str(ENGINE),
        "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
        "-c", str(OUT / "dual_turn.c"), "-o", str(OUT / "dt_main.o"),
    ], check=True)
    objs = [str(OUT / f"pb_{n}.o") for n in ("board", "movegen", "nnue")]
    subprocess.run([
        os.getenv("CC", "gcc"), "-static", "-Wl,--stack,33554432",
        str(OUT / "dt_main.o"), *objs, "-o", str(EXE),
    ], check=True)
    print(f"Built {EXE}", flush=True)


def spawn(cap, mode, dpl_path=None):
    cmd = [str(EXE), str(cap), mode]
    if dpl_path:
        cmd.append(str(dpl_path))
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1, creationflags=0x4000)
    assert p.stdout.readline().strip() == "ready"
    return p


def ask(p, line):
    p.stdin.write(line + "\n"); p.stdin.flush()
    out = p.stdout.readline()
    if not out:
        raise RuntimeError(f"Engine died on {line}")
    return out.strip()


def verify_parity(dpl_path: Path, n_pos: int = 256):
    """Verify 100.000% bit-exact integer parity between C dual_eval_exact() and Python packing.py SWAR!"""
    with open(dpl_path, "rb") as f:
        hdr = np.fromfile(f, "<i4", 8)
        magic, H, S, nb, kb_mode = int(hdr[0]), int(hdr[1]), int(hdr[2]), int(hdr[3]), int(hdr[4])
        assert magic == 0x44504C31 and nb == 8
        P = H // 2
        w_i8 = np.fromfile(f, np.int8, 6144 * H).reshape(6144, H)
        b_i8 = np.fromfile(f, np.int8, H)
        ln_i16 = np.fromfile(f, "<i2", 8 * 2 * P * 64).reshape(8, 2, P, 64)
        lp_i16 = np.fromfile(f, "<i2", 8 * 2 * P * 64).reshape(8, 2, P, 64)
        bn_i16 = np.fromfile(f, "<i2", 8)
        bp_i16 = np.fromfile(f, "<i2", 8)

    HER_MAT = np.array([94, 338, 353, 518, 981, 0], dtype=np.int32)
    PHASE_WT = [0, 1, 1, 2, 4, 0]
    PHASE_BKT = [0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7]

    def kb8(k):
        r, fi = k >> 3, k & 7
        if kb_mode == 1:
            return ((r >> 1) << 1) | (fi >> 1)
        return (0 if fi < 2 else (1 if fi == 2 else 2)) if r == 0 else (
               (3 if fi < 2 else 4) if r == 1 else ((5 if fi < 2 else 6) if r < 4 else 7))

    def py_eval(fen: str):
        b = chess.Board(fen)
        stm = 0 if b.turn == chess.WHITE else 1
        wk = b.king(chess.WHITE); bk = b.king(chess.BLACK)
        ph = 0; mat_w = 0
        pcs = []
        for sq, pc in b.piece_map().items():
            c = 0 if pc.color == chess.WHITE else 1
            pt = pc.piece_type - 1
            pcs.append((c, pt, sq))
            ph += PHASE_WT[pt]
            mat_w += HER_MAT[pt] * (1 if c == 0 else -1)
        bkt = PHASE_BKT[min(ph, 24)]
        sn = int(bn_i16[bkt]); sp = int(bp_i16[bkt])
        for half in (0, 1):
            s = stm ^ half
            k = wk if s == 0 else bk
            mir = (56 * s) ^ (7 * ((k & 7) >= 4))
            kb = kb8(k ^ mir)
            acc = b_i8.astype(np.int32).copy()
            for c, pt, sq in pcs:
                rel = c ^ s
                acc += w_i8[768 * kb + 64 * (rel * 6 + pt) + (sq ^ mir)]
            # Exact SWAR unpack
            t = -acc.astype(np.int64).reshape(H // 4, 4)
            pk = (t[:, 0] + (t[:, 1] << 8) + (t[:, 2] << 16) + (t[:, 3] << 24)) & 0xFFFFFFFF
            lo = pk & 65535
            hi = ((pk >> 16) + (lo >= 32768)) & 65535
            w = np.stack([lo, hi], axis=-1)
            b0 = ((w + 128) & 255) - 128
            b1 = (((w >> 8) + 128) & 255) - 128 + (b0 < 0)
            dec = -np.stack([b0, b1], axis=-1).reshape(H)
            dig = (np.clip(dec, 0, S) * 7 + S // 2) // S
            pair = (dig[0::2] << 3) | dig[1::2]
            sn += int(ln_i16[bkt, half, np.arange(P), pair].sum())
            sp += int(lp_i16[bkt, half, np.arange(P), pair].sum())
        mat_stm = mat_w if stm == 0 else -mat_w
        rn = mat_stm + ((sn + 2) >> 2 if sn >= 0 else -((-sn + 2) >> 2))
        rp = mat_stm + ((sp + 2) >> 2 if sp >= 0 else -((-sp + 2) >> 2))
        return rn, rp

    with gzip.open(REF / "starts.jsonl.gz", "rt") as f:
        fens = [json.loads(s)["fen"] for s in f][:n_pos]

    p = spawn(64, "DUAL", dpl_path)
    max_dn = max_dp = 0
    for fen in fens:
        cn, cp = json.loads(ask(p, "eval " + fen))
        pn, pp = py_eval(fen)
        max_dn = max(max_dn, abs(cn - pn))
        max_dp = max(max_dp, abs(cp - pp))
    p.kill()
    print(f"C vs Python SWAR Exact-Integer Parity ({n_pos} FENs): max|dNorm|={max_dn} cp, max|dPass|={max_dp} cp", flush=True)
    assert max_dn == 0 and max_dp == 0, f"PARITY MISMATCH: {max_dn}, {max_dp}"


def bench_modes(cap, n_pos, dpl_path: Path):
    with gzip.open(REF / "starts.jsonl.gz", "rt") as f:
        starts = [json.loads(s) for s in f][:n_pos]
    for mode in ("H", "DUAL", "DUAL_FP", "DUAL_SAFEFP", "DUAL_NMP", "DUAL_BOTH", "H+RC+S", "DUAL+RC+S", "DUAL_SAFEFP+RC+S"):
        p = spawn(cap, mode, dpl_path if mode.startswith("DUAL") else None)
        t0 = time.monotonic()
        stats = []
        for s in starts:
            assert ask(p, "new") == "ready"
            ans = json.loads(ask(p, s["fen"]))
            stats.append(ans[2:])
        dt = time.monotonic() - t0
        p.kill()
        arr = np.array(stats, dtype=float).mean(0)
        q_pct = 100.0 * arr[5] / max(arr[6], 1e-9)
        print(f"{mode:18s} | d={arr[0]:5.2f} | ev={arr[2]:7.0f} | fpCut={arr[3]:6.0f} | nmpSkip={arr[4]:4.0f} | quadAct={q_pct:4.1f}% | {dt:5.2f}s", flush=True)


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
        board.push_uci(ans[0]); line.append(ans[0]); turns.append(ans[:6])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("name", nargs="?")
    p.add_argument("mode", nargs="?")
    p.add_argument("--opp", default="H")
    p.add_argument("--dpl", default=str(BIG / "models/DualH64_KB8_int8.dpl1"))
    p.add_argument("--opp-dpl", default=None)
    p.add_argument("--cap", type=int, default=65536)
    p.add_argument("--other", type=int, default=None)
    p.add_argument("--first", type=int, default=0)
    p.add_argument("--n", type=int, default=256)
    p.add_argument("-j", type=int, default=6)
    p.add_argument("--build", action="store_true")
    p.add_argument("--verify", type=int, default=0)
    p.add_argument("--bench", type=int, default=0)
    a = p.parse_args()
    if a.build or not EXE.exists():
        build()
        if a.build and not a.name and not a.bench and not a.verify:
            return
    if a.verify:
        verify_parity(Path(a.dpl), a.verify)
        if not a.name and not a.bench:
            return
    if a.bench:
        bench_modes(a.cap, a.bench, Path(a.dpl))
        return

    other_cap = a.other or a.cap
    with gzip.open(REF / "starts.jsonl.gz", "rt") as f:
        starts = [json.loads(s) for s in f]
    cluster_map = {r["id"]: r["cluster"] for r in starts}
    items = starts[a.first:a.first + a.n]

    def work(k):
        need_a = a.mode.startswith("DUAL") or a.mode.startswith("SWAP")
        need_b = a.opp.startswith("DUAL") or a.opp.startswith("SWAP")
        pa = spawn(a.cap, a.mode, a.dpl if need_a else None)
        pb = spawn(other_cap, a.opp, (a.opp_dpl or a.dpl) if need_b else None)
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
    hdr = dict(name=a.name, mode=a.mode, opp=a.opp, dpl=Path(a.dpl).name, cap=a.cap, other=other_cap,
               book="referee/starts", seconds=round(dt, 1))
    with gzip.open(out_path, "wt") as f:
        f.write(json.dumps(hdr) + "\n")
        for r in rows: f.write(json.dumps(r, separators=(",", ":")) + "\n")

    pairs = [sum(g[0] for g in r["games"]) / 4.0 for r in rows]
    games = [g for r in rows for g in r["games"]]
    w = Counter(g[0] for g in games)
    m, lo, hi = cluster_ci(pairs, [cluster_map[r["id"]] for r in rows])
    mine = np.array([t[2:5] for r in rows for k, g in enumerate(r["games"]) for t in g[2][k::2]], float).mean(0)
    base = np.array([t[2:5] for r in rows for k, g in enumerate(r["games"]) for t in g[2][1 - k::2]], float).mean(0)
    saved_pct = 100.0 * (1.0 - (mine[2] / max(mine[1], 1)) / (base[2] / max(base[1], 1)))
    print(f"{a.name:28s} {a.mode:>14s}@{a.cap} v {a.opp}@{other_cap} | +{w[2]:3d} ={w[1]:3d} -{w[0]:3d} | "
          f"{100*m:5.2f}% [{100*lo:5.2f},{100*hi:5.2f}] | {elo(m):+6.1f} [{elo(lo):+6.1f},{elo(hi):+6.1f}] | "
          f"d {mine[0]:.2f}/{base[0]:.2f} | ev {mine[2]:.0f}/{base[2]:.0f} (save {saved_pct:+.1f}%) | {dt:.0f}s", flush=True)


if __name__ == "__main__":
    main()
