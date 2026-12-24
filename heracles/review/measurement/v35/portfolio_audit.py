#!/usr/bin/env python3
"""Heracles 3.5 Step 1: Fast Offline RAM/Disk Portfolio & §23b Residual Audit.

Plays 24 warm 98,304-count self-play games with §11-calibrated H112 (a10_g100_t12)
(~1,200 warm turns, ~120M real search nodes!) and measures simultaneously with ZERO
perturbation to the search tree:
  1. Eval Cache Hit Rate Curve: 64 / 128 / 256 (stock) / 512 / 1024 KiB!
  2. §22 PK Cache Miss Rate Curve (on eval-cache misses!): 4K / 8K / 16K / 32K / 64K entries
     (both bucketed and phase-independent, split by Main vs Q-search!).
  3. §13 Partial vs Full D28 Move-Difference Bank Coverage Curve: exact consumed lazy quiet
     accumulator updates ranked by unordered (pc_mirrored, min(f,t), max(f,t)) pair ->
     % of all quiet updates covered vs KiB of RAM (128..933 KiB)!
  4. §15 Main vs Q-Search Actual NNUE Eval Share (post-lazy, post-eval-cache!).
  5. §23b & Larger-CORR Offline Residual RMSE: shadow-trains stock 16K CORR, 32K CORR,
     16K Pawn+King CORR, and 32K Pawn+King CORR on the exact same search updates and
     measures RMSE against actual backed-up main-search scores!
"""
import argparse
import json
import multiprocessing as mp
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time

import numpy as np

LAB = Path("/home/corban/heracles/heracles")
OUT = LAB / "build/v35/portfolio"
EVID = LAB / "review/measurement/v35/portfolio"

sys.path.insert(0, str(LAB / "review/measurement/v34"))
import lab as v34_lab  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v34/final"))
import engine34  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v35"))
import s11_s17_pilot as p1  # noqa: E402

AUDIT_HOOK_H = r"""
#ifndef V35_AUDIT_HOOK_H
#define V35_AUDIT_HOOK_H
#include <stdint.h>

static int g_aud_in_q = 0;
static uint64_t g_aud_eval_calls = 0;
static uint64_t g_aud_eval_calls_q = 0;
static uint64_t g_aud_eval_miss_stock = 0;
static uint64_t g_aud_eval_miss_stock_q = 0;

/* Shadow Eval Caches: 16K (64KB), 32K (128KB), 64K (256KB), 128K (512KB), 256K (1MB) */
static uint16_t g_sh_ec16[16384];
static uint16_t g_sh_ec32[32768];
static uint16_t g_sh_ec64[65536];
static uint16_t g_sh_ec128[131072];
static uint16_t g_sh_ec256[262144];
static uint64_t g_sh_ec_hit[5];

/* Shadow PK Caches (queried ONLY on stock eval-cache misses!): 4K, 8K, 16K, 32K, 64K */
static uint64_t g_sh_pk4[4096], g_sh_pk8[8192], g_sh_pk16[16384], g_sh_pk32[32768], g_sh_pk64[65536];
static uint64_t g_sh_pk_hit[5], g_sh_pk_hit_q[5];
/* Also phase-independent PK cache (16K): */
static uint64_t g_sh_pknb16[16384];
static uint64_t g_sh_pknb_hit = 0;

/* Consumed lazy NNUE single-move delta census (D28 unordered pairs!) */
/* 12 piece codes (c*6+pt) x 64 from x 64 to = 49152 counters (packed unordered f<=t) */
static uint32_t g_d28_cnt[12 * 64 * 64];
static uint64_t g_d28_quiet_steps = 0;
static uint64_t g_d28_cap_steps = 0;
static uint64_t g_d28_castle_steps = 0;
static uint64_t g_d28_refresh_views = 0;

/* Shadow CORR tables for §23b & 32K CORR comparison!
 * 0: stock 16K pawn + 16K cont
 * 1: 32K pawn + 32K cont (larger CORR table!)
 * 2: 16K (pawn ^ kings) + 16K cont (§23b!)
 * 3: 32K (pawn ^ kings) + 16K cont (§23b @ 32K!)
 * 4: 16K pawn + 16K cont + 16K kings-only (additive king term!) */
static int16_t g_sh_p16[2][16384], g_sh_c16[2][16384];
static int16_t g_sh_p32[2][32768], g_sh_c32[2][32768];
static int16_t g_sh_pk16_c[2][16384];
static int16_t g_sh_pk32_c[2][32768];
static int16_t g_sh_konly[2][4096]; /* wk64 * 64 + bk64 = 4096 exact king-pair table! */
static double  g_corr_se[6]; /* 0=raw, 1=stock16, 2=big32, 3=pk16, 4=pk32, 5=stock16+kingpair */
static uint64_t g_corr_n = 0;

static inline uint64_t aud_smix(uint64_t x) {
    x += 0x9e3779b97f4a7c15ULL;
    x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL;
    x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL;
    return x ^ (x >> 31);
}

static inline void aud_clear_all(void) {
    memset(g_sh_ec16, 0, sizeof(g_sh_ec16));
    memset(g_sh_ec32, 0, sizeof(g_sh_ec32));
    memset(g_sh_ec64, 0, sizeof(g_sh_ec64));
    memset(g_sh_ec128, 0, sizeof(g_sh_ec128));
    memset(g_sh_ec256, 0, sizeof(g_sh_ec256));
    memset(g_sh_pk4, 0, sizeof(g_sh_pk4));
    memset(g_sh_pk8, 0, sizeof(g_sh_pk8));
    memset(g_sh_pk16, 0, sizeof(g_sh_pk16));
    memset(g_sh_pk32, 0, sizeof(g_sh_pk32));
    memset(g_sh_pk64, 0, sizeof(g_sh_pk64));
    memset(g_sh_pknb16, 0, sizeof(g_sh_pknb16));
    memset(g_sh_p16, 0, sizeof(g_sh_p16));
    memset(g_sh_c16, 0, sizeof(g_sh_c16));
    memset(g_sh_p32, 0, sizeof(g_sh_p32));
    memset(g_sh_c32, 0, sizeof(g_sh_c32));
    memset(g_sh_pk16_c, 0, sizeof(g_sh_pk16_c));
    memset(g_sh_pk32_c, 0, sizeof(g_sh_pk32_c));
    memset(g_sh_konly, 0, sizeof(g_sh_konly));
}

static inline void aud_grav(int16_t *cell, int16_t bonus, int16_t mag) {
    *cell = (int16_t)(*cell + bonus - (((int32_t)*cell * mag) >> 16));
}

#endif
"""

MAIN_C = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "v35_audit_hook.h"
#include "engine_unity.c"

int main(int argc, char **argv) {
    const char *fen = argv[1];
    int max_plies = atoi(argv[2]);
    board_init_tables();
    nnue_init();
    tt_init(2u * 1024u * 1024u);
    search_clear_state();
    aud_clear_all();

    Board b;
    board_set_fen(&b, fen);

    for (int ply = 0; ply < max_plies; ply++) {
        HMove leg[MAX_MOVES];
        if (movegen_legal(&b, leg) == 0) break;
        SearchLimits lim; memset(&lim, 0, sizeof(lim));
        lim.max_nodes = 98304;
        SearchResult res;
        search_go(&b, &lim, &res);
        if (res.best_move == MV_NONE) break;
        Undo u;
        make_move(&b, res.best_move, &u);
        if (b.halfmove >= 100) break;
    }

    printf("STATS %llu %llu %llu %llu",
           (unsigned long long)g_aud_eval_calls,
           (unsigned long long)g_aud_eval_calls_q,
           (unsigned long long)g_aud_eval_miss_stock,
           (unsigned long long)g_aud_eval_miss_stock_q);
    for (int i = 0; i < 5; i++) printf(" %llu", (unsigned long long)g_sh_ec_hit[i]);
    for (int i = 0; i < 5; i++) printf(" %llu", (unsigned long long)g_sh_pk_hit[i]);
    for (int i = 0; i < 5; i++) printf(" %llu", (unsigned long long)g_sh_pk_hit_q[i]);
    printf(" %llu %llu %llu %llu %llu %llu",
           (unsigned long long)g_sh_pknb_hit,
           (unsigned long long)g_d28_quiet_steps,
           (unsigned long long)g_d28_cap_steps,
           (unsigned long long)g_d28_castle_steps,
           (unsigned long long)g_d28_refresh_views,
           (unsigned long long)g_corr_n);
    for (int i = 0; i < 6; i++) printf(" %.2f", g_corr_se[i]);
    printf("\n");

    /* Emit nonzero D28 pair counts */
    for (int idx = 0; idx < 12 * 64 * 64; idx++) {
        if (g_d28_cnt[idx]) printf("D28 %d %u\n", idx, g_d28_cnt[idx]);
    }
    return 0;
}
"""


def build_auditor() -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    exe = OUT / "portfolio_auditor"
    stats = p1.measure_warm_tempo()
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        src = engine34.extract(Path(td))
        eng = src / "engine"
        # Use §11 calibrated H112 (a10_g100_t12)
        p1.rewrite_head(eng / "nnue_data_v33.h", lambda b: 1.0, lambda b: 1.00, lambda b, m: 12.0, stats)
        (eng / "v35_audit_hook.h").write_text(AUDIT_HOOK_H)

        # 1. Hook eval.c (shadow eval caches + PK caches + main vs Q counts)
        ev_c = (eng / "eval.c").read_text()
        old_ev = """        uint16_t k16 = (uint16_t)(b->hash_hi | 1u);
        ee = &g_eval_tt[b->hash & EVAL_TT_MASK];
        if (ee->key16 == k16) {
            return (Score)ee->score;
        }"""
        new_ev = """        uint16_t k16 = (uint16_t)(b->hash_hi | 1u);
        {
            uint32_t hh = b->hash;
            g_aud_eval_calls++;
            if (g_aud_in_q) g_aud_eval_calls_q++;
            if (g_sh_ec16[hh & 16383u] == k16) g_sh_ec_hit[0]++; else g_sh_ec16[hh & 16383u] = k16;
            if (g_sh_ec32[hh & 32767u] == k16) g_sh_ec_hit[1]++; else g_sh_ec32[hh & 32767u] = k16;
            if (g_sh_ec64[hh & 65535u] == k16) g_sh_ec_hit[2]++; else g_sh_ec64[hh & 65535u] = k16;
            if (g_sh_ec128[hh & 131071u] == k16) g_sh_ec_hit[3]++; else g_sh_ec128[hh & 131071u] = k16;
            if (g_sh_ec256[hh & 262143u] == k16) g_sh_ec_hit[4]++; else g_sh_ec256[hh & 262143u] = k16;
        }
        ee = &g_eval_tt[b->hash & EVAL_TT_MASK];
        if (ee->key16 == k16) {
            return (Score)ee->score;
        }
        {
            g_aud_eval_miss_stock++;
            if (g_aud_in_q) g_aud_eval_miss_stock_q++;
            int wk = SQ64_TBL[b->nplist[0][0]], bk = SQ64_TBL[b->nplist[1][0]];
            int ph = b->phase < 0 ? 0 : (b->phase > 24 ? 24 : b->phase);
            int bkt = NNUE_PHASE_BKT[ph];
            uint64_t h0 = aud_smix(((uint64_t)wk << 7) | ((uint64_t)bk << 1) | (uint64_t)b->side);
            for (int pi = 0; pi < b->pwcount[0]; pi++) h0 ^= aud_smix(0x20000ULL + (uint64_t)b->pwlist[0][pi]);
            for (int pi = 0; pi < b->pwcount[1]; pi++) h0 ^= aud_smix(0x30000ULL + (uint64_t)b->pwlist[1][pi]);
            if (!h0) h0 = 1;
            uint64_t hb = h0 ^ aud_smix(0x50000ULL + (uint64_t)bkt);
            if (!hb) hb = 1;
            if (g_sh_pk4[hb & 4095u] == hb) { g_sh_pk_hit[0]++; if (g_aud_in_q) g_sh_pk_hit_q[0]++; } else g_sh_pk4[hb & 4095u] = hb;
            if (g_sh_pk8[hb & 8191u] == hb) { g_sh_pk_hit[1]++; if (g_aud_in_q) g_sh_pk_hit_q[1]++; } else g_sh_pk8[hb & 8191u] = hb;
            if (g_sh_pk16[hb & 16383u] == hb) { g_sh_pk_hit[2]++; if (g_aud_in_q) g_sh_pk_hit_q[2]++; } else g_sh_pk16[hb & 16383u] = hb;
            if (g_sh_pk32[hb & 32767u] == hb) { g_sh_pk_hit[3]++; if (g_aud_in_q) g_sh_pk_hit_q[3]++; } else g_sh_pk32[hb & 32767u] = hb;
            if (g_sh_pk64[hb & 65535u] == hb) { g_sh_pk_hit[4]++; if (g_aud_in_q) g_sh_pk_hit_q[4]++; } else g_sh_pk64[hb & 65535u] = hb;
            if (g_sh_pknb16[h0 & 16383u] == h0) g_sh_pknb_hit++; else g_sh_pknb16[h0 & 16383u] = h0;
        }"""
        assert ev_c.count(old_ev) == 1
        ev_c = ev_c.replace(old_ev, new_ev, 1)
        (eng / "eval.c").write_text(ev_c)

        # 2. Hook search.c (g_aud_in_q around q_entry)
        sc_c = (eng / "search.c").read_text()
        old_q = "Score q_entry(Board *b, Score alpha, Score beta, int PLY_PARAM, int mode)\n{"
        new_q = "static Score q_entry_aud(Board *b, Score alpha, Score beta, int PLY_PARAM, int mode);\nScore q_entry(Board *b, Score alpha, Score beta, int PLY_PARAM, int mode) { int sv = g_aud_in_q; g_aud_in_q = 1; Score r = q_entry_aud(b, alpha, beta, ply, mode); g_aud_in_q = sv; return r; }\nstatic Score q_entry_aud(Board *b, Score alpha, Score beta, int PLY_PARAM, int mode)\n{"
        assert sc_c.count(old_q) == 1
        sc_c = sc_c.replace(old_q, new_q, 1)
        (eng / "search.c").write_text(sc_c)

        # 3. Hook nnue.c (record EVERY consumed lazy single-move delta in apply_step_w / apply_step_b!)
        nn_c = (eng / "nnue.c").read_text()
        def hook_step(src_txt, fn_sig, is_b):
            idx = src_txt.find(fn_sig)
            assert idx >= 0, f"Cannot find {fn_sig}"
            br = src_txt.find("{", idx)
            xor_expr = "prev->b_xor" if is_b else "prev->w_xor"
            pc_xor = " ^ 8u" if is_b else ""
            code = f"""{{
    {{
        uint8_t xor_m = {xor_expr};
        if (cur->rk_pc) {{
            g_d28_castle_steps++;
        }} else {{
            if (cur->cap_pc) g_d28_cap_steps++; else g_d28_quiet_steps++;
            if (cur->mv_pc == cur->mv_to_pc) {{
                uint8_t pc_v = (uint8_t)(cur->mv_pc{pc_xor});
                int c = pc_v >> 3;
                int pt = (pc_v & 7) - 1;
                int f64 = SQ64_TBL[cur->mv_from ^ xor_m];
                int t64 = SQ64_TBL[cur->mv_to ^ xor_m];
                int a = f64 < t64 ? f64 : t64, bb = f64 < t64 ? t64 : f64;
                g_d28_cnt[(c * 6 + pt) * 4096 + a * 64 + bb]++;
            }}
        }}
    }}"""
            return src_txt[:br] + code + src_txt[br + 1:]

        nn_c = hook_step(nn_c, "static inline void apply_step_w(const NnueAcc *prev, NnueAcc *cur)", False)
        nn_c = hook_step(nn_c, "static inline void apply_step_b(const NnueAcc *prev, NnueAcc *cur)", True)
        for rf_sig in ("static void nnue_refresh_white(", "static void nnue_refresh_black("):
            idx_rf = nn_c.find(rf_sig)
            assert idx_rf >= 0
            br2 = nn_c.find("{", idx_rf)
            nn_c = nn_c[:br2] + "{ g_d28_refresh_views++;" + nn_c[br2 + 1:]
        (eng / "nnue.c").write_text(nn_c)

        # 4. Hook correction.h (shadow CORR evaluation + update on every corr_learn!)
        ch_c = (eng / "correction.h").read_text()
        old_cl = "static void corr_learn(const Board *b, int ply, int16_t depth, Score best, Score raw)\n{"
        new_cl = """static void corr_learn(const Board *b, int ply, int16_t depth, Score best, Score raw)
{
    {
        int sd = b->side;
        uint16_t pk14 = b->acc->pawn_key;
        int wk = SQ64_TBL[b->nplist[0][0]], bk = SQ64_TBL[b->nplist[1][0]];
        /* Reconstruct 15-bit pawn key using hash_hi xor bit for 32K test + exact king-mixed keys */
        uint16_t pk15 = (uint16_t)((pk14 ^ ((b->pwcount[0] ^ (b->pwcount[1] << 2)) << 11) ^ (b->pwcount[0] ? (uint16_t)(b->pwlist[0][0] << 8) : 0u)) & 32767u);
        uint16_t pkk14 = (uint16_t)((pk14 ^ (wk * 257u) ^ (bk * 1031u)) & 16383u);
        uint16_t pkk15 = (uint16_t)((pk15 ^ (wk * 521u) ^ (bk * 2053u)) & 32767u);
        int kp_idx = (wk << 6) | bk;
        int16_t ci = corr_index(ply);
        int16_t ci15 = (ci >= 0) ? (int16_t)(((correction.dest[ply+1] << 5) ^ correction.dest[ply]) & 32767u) : -1;

        if (depth >= 2 && best > -2000 && best < 2000 && raw > -2000 && raw < 2000) {
            int16_t c0 = g_sh_p16[sd][pk14] + (ci >= 0 ? g_sh_c16[sd][ci] : 0);
            int16_t c1 = g_sh_p32[sd][pk15] + (ci15 >= 0 ? g_sh_c32[sd][ci15] : 0);
            int16_t c2 = g_sh_pk16_c[sd][pkk14] + (ci >= 0 ? g_sh_c16[sd][ci] : 0);
            int16_t c3 = g_sh_pk32_c[sd][pkk15] + (ci >= 0 ? g_sh_c16[sd][ci] : 0);
            int16_t c4 = c0 + (g_sh_konly[sd][kp_idx] >> 1);
            double e0 = (double)best - (double)raw;
            double e1 = (double)best - (double)(raw + (c0 >> 4));
            double e2 = (double)best - (double)(raw + (c1 >> 4));
            double e3 = (double)best - (double)(raw + (c2 >> 4));
            double e4 = (double)best - (double)(raw + (c3 >> 4));
            double e5 = (double)best - (double)(raw + (c4 >> 4));
            g_corr_se[0] += e0*e0; g_corr_se[1] += e1*e1; g_corr_se[2] += e2*e2;
            g_corr_se[3] += e3*e3; g_corr_se[4] += e4*e4; g_corr_se[5] += e5*e5;
            g_corr_n++;
        }
        int diff_s = (int)best - raw;
        int16_t bon_s;
        if (diff_s >= 2048) bon_s = 256; else if (diff_s <= -2048) bon_s = -256;
        else { int32_t sc_s = (int32_t)(int16_t)diff_s * depth / 8; bon_s = sc_s > 256 ? 256 : sc_s < -256 ? -256 : (int16_t)sc_s; }
        if (bon_s) {
            int16_t mag_s = (bon_s < 0 ? -bon_s : bon_s) << 6;
            aud_grav(&g_sh_p16[sd][pk14], bon_s, mag_s);
            if (ci >= 0) aud_grav(&g_sh_c16[sd][ci], bon_s, mag_s);
            aud_grav(&g_sh_p32[sd][pk15], bon_s, mag_s);
            if (ci15 >= 0) aud_grav(&g_sh_c32[sd][ci15], bon_s, mag_s);
            aud_grav(&g_sh_pk16_c[sd][pkk14], bon_s, mag_s);
            aud_grav(&g_sh_pk32_c[sd][pkk15], bon_s, mag_s);
            aud_grav(&g_sh_konly[sd][kp_idx], bon_s, mag_s);
        }
    }"""
        assert ch_c.count(old_cl) == 1
        ch_c = ch_c.replace(old_cl, new_cl, 1)
        (eng / "correction.h").write_text(ch_c)

        mc = Path(td) / "main.c"
        mc.write_text(MAIN_C)
        sp.run(["gcc", "-O3", "-std=c99", *p1.BASE_FLAGS, "-I", str(eng), str(mc), "-o", str(exe)], check=True)
    return exe


def _run_one(args):
    exe, fen, plies = args
    return sp.check_output([str(exe), fen, str(plies)]).decode()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=24)
    ap.add_argument("--plies", type=int, default=64)
    ap.add_argument("--workers", type=int, default=12)
    args = ap.parse_args()

    EVID.mkdir(parents=True, exist_ok=True)
    exe = build_auditor()
    fens = v34_lab.book(9500, 9500 + args.games)
    t0 = time.time()
    p1.cool_if_hot()
    with mp.Pool(args.workers) as pool:
        outs = pool.map(_run_one, [(str(exe), f, args.plies) for f in fens], chunksize=1)
    dt = time.time() - t0

    tot_eval = tot_eval_q = tot_miss = tot_miss_q = 0
    ec_hit = np.zeros(5, dtype=np.int64)
    pk_hit = np.zeros(5, dtype=np.int64)
    pk_hit_q = np.zeros(5, dtype=np.int64)
    pknb_hit = d28_q = d28_c = d28_rk = d28_rf = corr_n = 0
    corr_se = np.zeros(6, dtype=np.float64)
    d28_cnt = np.zeros(12 * 64 * 64, dtype=np.int64)

    for txt in outs:
        for ln in txt.splitlines():
            if ln.startswith("STATS "):
                toks = ln.split()[1:]
                tot_eval += int(toks[0]); tot_eval_q += int(toks[1])
                tot_miss += int(toks[2]); tot_miss_q += int(toks[3])
                for i in range(5): ec_hit[i] += int(toks[4 + i])
                for i in range(5): pk_hit[i] += int(toks[9 + i])
                for i in range(5): pk_hit_q[i] += int(toks[14 + i])
                pknb_hit += int(toks[19])
                d28_q += int(toks[20]); d28_c += int(toks[21])
                d28_rk += int(toks[22]); d28_rf += int(toks[23])
                corr_n += int(toks[24])
                for i in range(6): corr_se[i] += float(toks[25 + i])
            elif ln.startswith("D28 "):
                _, idx, c = ln.split()
                d28_cnt[int(idx)] += int(c)

    # 1. Eval cache sizing curve
    ec_sizes = [(64, "64 KiB (16K)"), (128, "128 KiB (32K)"), (256, "256 KiB (64K stock)"), (512, "512 KiB (128K)"), (1024, "1024 KiB (256K)")]
    ec_report = {}
    for i, (kb, lbl) in enumerate(ec_sizes):
        hr = 100.0 * ec_hit[i] / tot_eval
        ec_report[lbl] = {"hit_pct": round(hr, 3), "miss_pct": round(100.0 - hr, 3)}

    # 2. PK cache miss curve (on stock eval-cache misses!)
    pk_sizes = [(16, "4K (16 KiB)"), (32, "8K (32 KiB)"), (64, "16K (64 KiB)"), (128, "32K (128 KiB)"), (256, "64K (256 KiB)")]
    pk_report = {}
    for i, (kb, lbl) in enumerate(pk_sizes):
        mr_all = 100.0 * (1.0 - pk_hit[i] / tot_miss)
        mr_q = 100.0 * (1.0 - pk_hit_q[i] / tot_miss_q)
        mr_m = 100.0 * (1.0 - (pk_hit[i] - pk_hit_q[i]) / (tot_miss - tot_miss_q))
        pk_report[lbl] = {
            "miss_all_pct": round(mr_all, 3),
            "miss_main_pct": round(mr_m, 3),
            "miss_q_pct": round(mr_q, 3),
            "eff_of_total_evals_pct": round(mr_all * (tot_miss / tot_eval), 3),
        }
    pk_report["16K_phase_indep"] = {"miss_all_pct": round(100.0 * (1.0 - pknb_hit / tot_miss), 3)}

    # 3. Partial D28 coverage curve!
    # Each unordered pair (c*6+pt, a<b) takes 112*2 = 224 bytes in RAM (plus ~58 KiB directory, or ~16 KiB compact dir).
    # Note: white & black share the SAME 6*64*64 piece-move geometry or separate 12*64*64?
    # In W2, W0 has 12 piece rows (6 own + 6 opp), so own/opp moves have separate W0 rows!
    # Wait: unordered pair (row, a<b) covers BOTH a->b and b->a (via negate/sub vs add!).
    nz = d28_cnt[d28_cnt > 0]
    nz_sorted = np.sort(nz)[::-1]
    tot_pair_updates = int(nz_sorted.sum())
    d28_curve = {}
    for kib in (64, 128, 192, 256, 384, 512, 640, 768, 896, 1024, 1536, 2048):
        n_vecs = (kib * 1024) // 224
        cov = 100.0 * float(nz_sorted[:n_vecs].sum()) / max(1, tot_pair_updates)
        d28_curve[f"{kib} KiB ({n_vecs} vecs)"] = round(cov, 2)
    # Also collapse c=0..1 (White/Black mirrored own vs opp) check total distinct pairs observed!
    d28_meta = {
        "distinct_nonzero_unordered_pairs": int(len(nz)),
        "full_ram_kib_for_all_seen": round(len(nz) * 224 / 1024.0, 1),
        "quiet_view_steps": int(d28_q),
        "cap_view_steps": int(d28_c),
        "castle_view_steps": int(d28_rk),
        "refresh_views": int(d28_rf),
        "coverage_by_ram": d28_curve,
    }

    # 4. Main vs Q eval share
    q_share = {
        "total_eval_calls": int(tot_eval),
        "q_share_of_eval_calls_pct": round(100.0 * tot_eval_q / tot_eval, 2),
        "total_nnue_runs_post_ec": int(tot_miss),
        "q_share_of_nnue_runs_pct": round(100.0 * tot_miss_q / tot_miss, 2),
        "main_share_of_nnue_runs_pct": round(100.0 * (tot_miss - tot_miss_q) / tot_miss, 2),
    }

    # 5. §23b & 32K CORR residual RMSE
    corr_names = ["raw_no_corr", "stock_16K_pawn_16K_cont", "big_32K_pawn_32K_cont",
                  "s23b_16K_pk_16K_cont", "s23b_32K_pk_16K_cont", "stock_16K_plus_kingpair_4K"]
    corr_report = {"n_main_nodes_d2plus": int(corr_n)}
    for i, nm in enumerate(corr_names):
        rmse = float(np.sqrt(corr_se[i] / max(1, corr_n)))
        corr_report[nm] = round(rmse, 3)

    out = {
        "elapsed_s": round(dt, 1),
        "games": args.games,
        "eval_cache": ec_report,
        "pk_cache": pk_report,
        "d28_partial_bank": d28_meta,
        "q_vs_main_nnue": q_share,
        "corr_s23b_rmse_cp": corr_report,
    }
    (EVID / "portfolio_audit.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
