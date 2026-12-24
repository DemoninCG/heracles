#!/usr/bin/env python3
"""Heracles 3.5 §14: Cyclic 40-Move Shared-Clock Time Management Pilot.

Uses `search.c`'s exact 68000 `soft_ticks` / `hard_ticks` / `ticks_fn` dynamic time-management
logic with `ticks_fn()` returning exact `node_count()` under a real cyclic 40-move shared
node bank (40 moves in 3,276,800 counts = 81,920 counts/move avg, crediting +3,276,800 every
40 own moves and carrying surplus, exact host analog of cyclic 40/2 on Max Plus!).

Compares 4 arms directly against `tm_stock` over 256 reversed pairs (lines 11500..11756):
  - `tm_stock`:      Exact shipped search.c soft/hard time-management multipliers!
  - `tm_fixed`:      Uniform flat budget per move (rem / moves_left, zero adaptation)
  - `tm_rand_ctrl`:  Matched-variance random spending multiplier independent of position (§14 control!)
  - `tm_tuned`:      Stronger adaptive search-counter rule (bigger fail-low/contested boost +60%,
                     steeper dominant/stable early-stop -48%, higher hard cap 3.5x, tighter phase weighting!)
"""
import argparse
import json
import multiprocessing as mp
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time

LAB = Path("/home/corban/heracles/heracles")
OUT = LAB / "build/v35/s14_time"
EVID = LAB / "review/measurement/v35/s14_time"

sys.path.insert(0, str(LAB / "review/measurement/v34"))
import lab as v34_lab  # noqa: E402
sys.path.insert(0, str(v34_lab.TUNE_DIR))
from sprt import elo_ci  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v34/final"))
import engine34  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v35"))
import s11_s17_pilot as p1  # noqa: E402

RUNNER_C = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "engine_unity.c"

/* Both players share the exact same §11-calibrated H112 engine, differing ONLY in TM mode!
 * Modes: 0=stock, 1=fixed, 2=rand_ctrl, 3=tuned */
static uint32_t g_node_ticks(void) { return node_count(); }

static uint64_t g_tm_rng = 0x123456789ABCDEF0ULL;
static uint32_t tm_rand(void) {
    uint64_t x = g_tm_rng; x ^= x >> 12; x ^= x << 25; x ^= x >> 27;
    g_tm_rng = x; return (uint32_t)((x * 0x2545F4914F6CDD1DULL) >> 32);
}

static void pick_budget(int mode, uint32_t rem, int mleft, int phase, uint32_t *soft, uint32_t *hard) {
    if (mleft < 1) mleft = 1;
    uint32_t base = rem / (uint32_t)mleft;
    if (mode == 1) { /* Fixed uniform budget: no dynamic adaptation */
        *soft = 0;
        *hard = base;
        return;
    }
    if (mode == 2) { /* Matched-variance random spending independent of position */
        /* Uniform multiplier in [0.50, 1.50] with mean 1.0 */
        uint32_t r = 64u + (tm_rand() % 129u); /* 64..192 / 128 */
        uint32_t b = (uint32_t)(((uint64_t)base * r) >> 7);
        uint32_t cap = rem / 3u; if (cap < 2048u) cap = rem;
        if (b > cap) b = cap;
        if (b < 2048u) b = 2048u;
        *soft = 0;
        *hard = b;
        return;
    }
    if (mode == 0) { /* Stock Heracles 40/2 allocation: soft = rem/(mleft+1), hard = min(3*soft, rem/2) */
        uint32_t s = rem / (uint32_t)(mleft + 1);
        uint32_t h = s * 3u;
        if (h > rem / 2u) h = rem / 2u;
        if (mleft == 1) { s = rem * 3u / 4u; h = rem - 512u; }
        if (s < 1024u) s = 1024u;
        if (h < s) h = s;
        *soft = s;
        *hard = h;
        return;
    }
    /* Mode 3: Tuned phase-aware + aggressive adaptive budget (more time in rich middlegames,
     * higher hard cap on sharp positions, steeper savings on easy moves via search.c hook!) */
    uint32_t ph_mul = (phase >= 14) ? 148u : (phase >= 6 ? 128u : 108u); /* /128 */
    uint32_t s = (uint32_t)(((uint64_t)rem * ph_mul) / ((uint64_t)(mleft + 2) * 128u));
    uint32_t h = (s * 7u) >> 1; /* 3.5x soft cap for fail-lows */
    if (h > (rem * 3u) / 5u) h = (rem * 3u) / 5u;
    if (mleft == 1) { s = rem * 4u / 5u; h = rem - 512u; }
    if (s < 1024u) s = 1024u;
    if (h < s) h = s;
    *soft = s;
    *hard = h;
}

extern int g_tm_tuned_flag;

/* Independent per-side TT & search state for fair self-play! */
typedef struct {
    TTBucket *tt;
    SearchCtx ctx;
    int16_t corr_p[2][16384], corr_c[2][16384];
    uint16_t corr_d[MAX_PLY + 2];
} SideState;

static void save_side(SideState *s) {
    memcpy(s->tt, g_tt, 1024u * 1024u);
    s->ctx = g_ctx;
    memcpy(s->corr_p, correction.pawn, sizeof(s->corr_p));
    memcpy(s->corr_c, correction.cont, sizeof(s->corr_c));
    memcpy(s->corr_d, correction.dest, sizeof(s->corr_d));
}
static void load_side(const SideState *s) {
    memcpy(g_tt, s->tt, 1024u * 1024u);
    g_ctx = s->ctx;
    memcpy(correction.pawn, s->corr_p, sizeof(s->corr_p));
    memcpy(correction.cont, s->corr_c, sizeof(s->corr_c));
    memcpy(correction.dest, s->corr_d, sizeof(s->corr_d));
}

static double play_one(const char *fen, int mode_w, int mode_b, uint64_t seed, int *out_plies, uint64_t *out_n0, uint64_t *out_n1, int *out_flag) {
    g_tm_rng = seed ^ 0x9E3779B97F4A7C15ULL;
    SideState st[2];
    for (int c = 0; c < 2; c++) {
        st[c].tt = calloc(1, 1024u * 1024u);
        search_clear_state();
        tt_clear();
        save_side(&st[c]);
    }
    Board b;
    board_set_fen(&b, fen);

    const uint32_t PERIOD = 40u * 65536u; /* 2,621,440 counts per 40 moves! */
    uint32_t bank[2] = { PERIOD, PERIOD };
    int own_mv[2] = { 0, 0 };
    uint64_t tot_nodes[2] = { 0, 0 };
    int modes[2] = { mode_w, mode_b };
    double res_w = 0.5;
    int ply = 0, flagged = 0;

    for (ply = 0; ply < 320; ply++) {
        int sd = (int)b.side;
        HMove leg[MAX_MOVES];
        int nl = movegen_legal(&b, leg);
        if (nl == 0) {
            res_w = in_check(&b, b.side) ? (sd == WHITE ? 0.0 : 1.0) : 0.5;
            break;
        }
        if (is_repetition_or_fifty(&b) || is_insufficient_material(&b)) {
            res_w = 0.5; break;
        }
        int mleft = 40 - (own_mv[sd] % 40);
        uint32_t soft = 0, hard = 0;
        pick_budget(modes[sd], bank[sd], mleft, (int)b.phase, &soft, &hard);

        load_side(&st[sd]);
        g_tm_tuned_flag = (modes[sd] == 3) ? 1 : 0;
        SearchLimits lim; memset(&lim, 0, sizeof(lim));
        lim.ticks_fn = g_node_ticks;
        lim.soft_ticks = soft;
        lim.hard_ticks = hard;
        lim.max_nodes = hard;
        SearchResult sr;
        search_go(&b, &lim, &sr);
        save_side(&st[sd]);

        uint32_t spent = sr.nodes;
        tot_nodes[sd] += spent;
        if (spent > bank[sd]) {
            /* Flagged! */
            flagged = sd + 1;
            res_w = (sd == WHITE) ? 0.0 : 1.0;
            break;
        }
        bank[sd] -= spent;
        own_mv[sd]++;
        if (own_mv[sd] % 40 == 0) bank[sd] += PERIOD;

        if (sr.best_move == MV_NONE) { res_w = (sd == WHITE ? 0.0 : 1.0); break; }
        Undo u;
        make_move(&b, sr.best_move, &u);
    }

    free(st[0].tt); free(st[1].tt);
    *out_plies = ply; *out_n0 = tot_nodes[0]; *out_n1 = tot_nodes[1]; *out_flag = flagged;
    return res_w;
}

int main(int argc, char **argv) {
    int mode_a = atoi(argv[1]), mode_b = atoi(argv[2]), line = atoi(argv[3]);
    const char *fen = argv[4];
    board_init_tables();
    nnue_init();
    tt_init(1024u * 1024u);

    int p1, p2, f1, f2;
    uint64_t n10, n11, n20, n21;
    double s1 = play_one(fen, mode_a, mode_b, (uint64_t)line * 1315423911ULL + 1ULL, &p1, &n10, &n11, &f1);
    double s2 = 1.0 - play_one(fen, mode_b, mode_a, (uint64_t)line * 1315423911ULL + 2ULL, &p2, &n20, &n21, &f2);
    printf("%.1f %.1f %d %d %d %d %llu %llu\n", s1, s2, p1, p2, f1, f2,
           (unsigned long long)(n10 + n21), (unsigned long long)(n11 + n20));
    return 0;
}
"""


def build_runner() -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    exe = OUT / "tm_runner"
    stats = p1.measure_warm_tempo()
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        src = engine34.extract(Path(td))
        eng = src / "engine"
        p1.rewrite_head(eng / "nnue_data_v33.h", lambda b: 1.0, lambda b: 1.00, lambda b, m: 12.0, stats)

        tt_c = (eng / "tt.c").read_text()
        tt_c = tt_c.replace("static TTBucket *g_tt = NULL;", "TTBucket *g_tt = NULL;")
        (eng / "tt.c").write_text(tt_c)

        # Hook tuned TM multipliers inside search.c when g_tm_tuned_flag == 1
        sc_c = (eng / "search.c").read_text()
        sc_c = "int g_tm_tuned_flag = 0;\n" + sc_c
        old_tm = """                if (failed_low || score_drop) {
                    soft_lim = (soft_lim * 173u) >> 7; /* +35% on fail-low / score drop */
                    if (lim->hard_ticks && soft_lim > lim->hard_ticks) soft_lim = lim->hard_ticks;
                } else if (d >= 5 && iter_nodes > 256u && g_ctx.root_best_nodes * 4u >= iter_nodes * 3u && stable_iters >= 2) {
                    soft_lim = (soft_lim * 82u) >> 7;  /* -36% easy/dominant bestmove */
                } else if (stable_iters >= 3) {
                    soft_lim = (soft_lim * 96u) >> 7;  /* -25% stable bestmove */
                } else if (d >= 5 && iter_nodes > 256u && g_ctx.root_best_nodes * 5u < iter_nodes * 2u) {
                    soft_lim = (soft_lim * 154u) >> 7; /* +20% contested root moves */
                    if (lim->hard_ticks && soft_lim > lim->hard_ticks) soft_lim = lim->hard_ticks;
                }"""
        new_tm = """                if (failed_low || score_drop) {
                    soft_lim = (soft_lim * (g_tm_tuned_flag ? 205u : 173u)) >> 7;
                    if (lim->hard_ticks && soft_lim > lim->hard_ticks) soft_lim = lim->hard_ticks;
                } else if (d >= 5 && iter_nodes > 256u && g_ctx.root_best_nodes * 4u >= iter_nodes * 3u && stable_iters >= 2) {
                    soft_lim = (soft_lim * (g_tm_tuned_flag ? 68u : 82u)) >> 7;
                } else if (stable_iters >= 3) {
                    soft_lim = (soft_lim * (g_tm_tuned_flag ? 84u : 96u)) >> 7;
                } else if (d >= 5 && iter_nodes > 256u && g_ctx.root_best_nodes * 5u < iter_nodes * 2u) {
                    soft_lim = (soft_lim * (g_tm_tuned_flag ? 176u : 154u)) >> 7;
                    if (lim->hard_ticks && soft_lim > lim->hard_ticks) soft_lim = lim->hard_ticks;
                }"""
        assert sc_c.count(old_tm) == 1
        sc_c = sc_c.replace(old_tm, new_tm, 1)
        (eng / "search.c").write_text(sc_c)

        rc = Path(td) / "runner.c"
        rc.write_text(RUNNER_C)
        sp.run(["gcc", "-O3", "-std=c99", *p1.BASE_FLAGS, "-I", str(eng), str(rc), "-o", str(exe)], check=True)
    return exe


def _run_pair(args):
    exe, ma, mb, line, fen = args
    out = sp.check_output([str(exe), str(ma), str(mb), str(line), fen]).decode().strip().split()
    return (line, float(out[0]), float(out[1]), int(out[2]), int(out[3]), int(out[4]), int(out[5]), int(out[6]), int(out[7]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", type=int, default=256)
    ap.add_argument("--workers", type=int, default=12)
    args = ap.parse_args()

    EVID.mkdir(parents=True, exist_ok=True)
    exe = build_runner()
    fens = v34_lab.book(11500, 11500 + args.pairs)

    # Modes: 0=stock, 1=fixed, 2=rand_ctrl, 3=tuned
    matches = [
        ("tm_stock_vs_fixed",     0, 1),
        ("tm_tuned_vs_stock",     3, 0),
        ("tm_rand_ctrl_vs_stock", 2, 0),
    ]
    all_res = []
    for name, ma, mb in matches:
        t0 = time.time()
        p1.cool_if_hot()
        tasks = [(str(exe), ma, mb, 11500 + i, f) for i, f in enumerate(fens)]
        rows = []
        with mp.Pool(args.workers) as pool:
            for off in range(0, len(tasks), 64):
                p1.cool_if_hot()
                rows.extend(pool.map(_run_pair, tasks[off : off + 64], chunksize=1))
        penta = [0] * 5
        wdl = [0, 0, 0]
        flags_a = flags_b = 0
        na = nb = 0
        for _, s1, s2, _, _, f1, f2, n0, n1 in rows:
            penta[int(round(2 * (s1 + s2)))] += 1
            for s in (s1, s2):
                wdl[0 if s == 1.0 else (1 if s == 0.5 else 2)] += 1
            if f1 == 1 or f2 == 2: flags_a += 1
            if f1 == 2 or f2 == 1: flags_b += 1
            na += n0; nb += n1
        elo, low, high, sc = elo_ci(penta)
        r = {
            "match": name, "wdl": wdl, "penta": penta, "elo": round(elo, 2),
            "ci95": [round(low, 2), round(high, 2)], "flags_a": flags_a, "flags_b": flags_b,
            "nodes_ratio_a_over_b": round(na / max(1, nb), 4), "elapsed_s": round(time.time() - t0, 1),
        }
        all_res.append(r)
        print(f"==> {name:24s}: Elo {elo:+6.2f} [{low:+6.2f}, {high:+6.2f}] WDL={wdl} flags=({flags_a},{flags_b}) nodes_ratio={r['nodes_ratio_a_over_b']:.3f} ({r['elapsed_s']}s)", flush=True)
    (EVID / "summary.json").write_text(json.dumps(all_res, indent=2) + "\n")


if __name__ == "__main__":
    main()
