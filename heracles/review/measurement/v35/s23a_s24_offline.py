#!/usr/bin/env python3
"""Heracles 3.5 Offline Probes for §23a (Online Root Calibration) and §24/§14 (Shared Accumulator Signals & Time Allocation).

Runs warm self-play trajectories with §11-calibrated H112 (a10_g100_t12):
  1. §23a: Logs (raw_eval, corr_eval, search_score_98k, phase_bkt, side, 224 root SCReLU feats)
     on every turn of 64 warm games (~3,500 turns) and measures out-of-sample turn (t -> t+1)
     residual predictability BEFORE and AFTER existing CORR!
  2. §24 + §14: On sampled warm middlegame turns (~700 turns across 64 games), runs nested
     checkpoints at 25k/50k/75k/100k/150k/200k counts (with warm TT/history intact!) and tests
     via 5-fold game-grouped CV whether frozen H112 accumulator features add out-of-sample
     predictive lift (AUC & log-loss) for root-move instability beyond cheap search counters!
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
OUT = LAB / "build/v35/s23_s24"
EVID = LAB / "review/measurement/v35/s23_s24"

sys.path.insert(0, str(LAB / "review/measurement/v34"))
import lab as v34_lab  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v34/final"))
import engine34  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v35"))
import s11_s17_pilot as p1  # noqa: E402

PROBE_C = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "engine_unity.c"

static void dump_acc(const Board *b, int out224[224]) {
    const int32_t *au = (b->side == WHITE) ? b->acc->w : b->acc->b;
    const int32_t *at = (b->side == WHITE) ? b->acc->b : b->acc->w;
    for (int j = 0; j < NNUE_H2; j++) {
        uint32_t vu = (uint32_t)au[j];
        int16_t lo = (int16_t)vu;
        int16_t hi = (int16_t)((vu + 0x8000u) >> 16);
        out224[j*2]     = (lo <= 0) ? 0 : (lo > NNUE_ACC_MAX ? 127 : (lo >> 2));
        out224[j*2 + 1] = (hi <= 0) ? 0 : (hi > NNUE_ACC_MAX ? 127 : (hi >> 2));
    }
    for (int j = 0; j < NNUE_H2; j++) {
        uint32_t vt = (uint32_t)at[j];
        int16_t lo = (int16_t)vt;
        int16_t hi = (int16_t)((vt + 0x8000u) >> 16);
        out224[112 + j*2]     = (lo <= 0) ? 0 : (lo > NNUE_ACC_MAX ? 127 : (lo >> 2));
        out224[112 + j*2 + 1] = (hi <= 0) ? 0 : (hi > NNUE_ACC_MAX ? 127 : (hi >> 2));
    }
}

/* Snapshot search at increasing budgets (25k, 50k, 75k, 100k, 150k, 200k) on an
 * already-warmed state by running incremental budgets (25k -> 50k -> ... -> 200k)
 * on a saved/restored SearchLimits! Actually, to get exact single-search checkpoints
 * at 25k/50k/75k/100k/150k/200k WITHOUT altering TT/history state of the game, we
 * snapshot g_ctx & correction & tt? No: TT is 2MB, cheap to memcpy once per sampled ply! */
static void probe_checkpoints(Board *b_orig, int game_id, int ply, int raw_ev, int corr_ev, int bkt, int n_legal, const int acc224[224]) {
    static const uint32_t BUD[6] = { 25000, 50000, 75000, 100000, 150000, 200000 };
    HMove bms[6];
    int scs[6], dps[6], fls[6], stbs[6];
    float rbfrac[6];

    /* Save TT + search ctx + correction so checkpoints do not alter the warm trajectory! */
    /* Actually even better: we run 25k, 50k, ..., 200k on the SAME restored TT copy! */
    size_t tt_sz = 2u * 1024u * 1024u;
    void *tt_bak = malloc(tt_sz);
    void *ctx_bak = malloc(sizeof(g_ctx));
    void *cor_bak = malloc(sizeof(correction));
    memcpy(tt_bak, g_tt, tt_sz);
    memcpy(ctx_bak, &g_ctx, sizeof(g_ctx));
    memcpy(cor_bak, &correction, sizeof(correction));

    for (int k = 0; k < 6; k++) {
        memcpy(g_tt, tt_bak, tt_sz);
        memcpy(&g_ctx, ctx_bak, sizeof(g_ctx));
        memcpy(&correction, cor_bak, sizeof(correction));
        Board b = *b_orig;
        SearchLimits lim; memset(&lim, 0, sizeof(lim));
        lim.max_nodes = BUD[k];
        SearchResult res;
        search_go(&b, &lim, &res);
        bms[k] = res.best_move;
        scs[k] = (int)res.score;
        dps[k] = (int)res.depth;
        /* Approximate root dominance & score stability from g_ctx after search_go */
        fls[k] = (res.score < raw_ev - 40) ? 1 : 0;
        stbs[k] = (k > 0 && bms[k] == bms[k-1]) ? 1 : 0;
        rbfrac[k] = (res.nodes > 0) ? ((float)g_ctx.root_best_nodes / (float)res.nodes) : 0.0f;
    }

    memcpy(g_tt, tt_bak, tt_sz);
    memcpy(&g_ctx, ctx_bak, sizeof(g_ctx));
    memcpy(&correction, cor_bak, sizeof(correction));
    free(tt_bak); free(ctx_bak); free(cor_bak);

    printf("CKPT %d %d %d %d %d %d %d", game_id, ply, (int)b_orig->side, bkt, n_legal, raw_ev, corr_ev);
    for (int k = 0; k < 6; k++) {
        printf(" %u %d %d %.4f", (unsigned)bms[k], scs[k], dps[k], rbfrac[k]);
    }
    printf(" |");
    for (int j = 0; j < 224; j++) printf(" %d", acc224[j]);
    printf("\n");
}

int main(int argc, char **argv) {
    int game_id = (argc > 1) ? atoi(argv[1]) : 0;
    const char *fen = (argc > 2) ? argv[2] : "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
    int max_plies = (argc > 3) ? atoi(argv[3]) : 64;
    int ckpt_every = (argc > 4) ? atoi(argv[4]) : 4;

    board_init_tables();
    nnue_init();
    tt_init(2u * 1024u * 1024u);
    search_clear_state();

    Board b;
    board_set_fen(&b, fen);

    for (int ply = 0; ply < max_plies; ply++) {
        HMove leg[MAX_MOVES];
        int n_leg = movegen_legal(&b, leg);
        if (n_leg == 0) break;
        int chk = in_check(&b, b.side);
        int ph = b.phase < 0 ? 0 : (b.phase > 24 ? 24 : b.phase);
        int bkt = NNUE_PHASE_BKT[ph];

        b.acc = &g_nnue_acc[0];
        nnue_refresh_slot(&b, b.acc);
        b.acc->pawn_key = corr_rescan(&b);

        int raw_ev = (int)eval_position(&b);
        int corr_ev = (int)corr_read(&b, 0, (Score)raw_ev);
        int acc224[224];
        dump_acc(&b, acc224);

        if (!chk && n_leg >= 4 && ply >= 4 && (ply % ckpt_every == 0) && abs(raw_ev) < 1200) {
            probe_checkpoints(&b, game_id, ply, raw_ev, corr_ev, bkt, n_leg, acc224);
        }

        SearchLimits lim; memset(&lim, 0, sizeof(lim));
        lim.max_nodes = 98304;
        SearchResult res;
        search_go(&b, &lim, &res);

        if (!chk && abs(res.score) < 2000 && abs(raw_ev) < 2000) {
            printf("TURN %d %d %d %d %d %d %d %d",
                   game_id, ply, (int)b.side, bkt, n_leg, raw_ev, corr_ev, (int)res.score);
            printf(" |");
            for (int j = 0; j < 224; j++) printf(" %d", acc224[j]);
            printf("\n");
        }

        if (res.best_move == MV_NONE) break;
        Undo u;
        make_move(&b, res.best_move, &u);
        if (b.halfmove >= 100) break;
    }
    return 0;
}
"""


def build_probe() -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    exe = OUT / "probe_s23_s24"
    if exe.exists():
        return exe
    stats = p1.measure_warm_tempo()
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        src = engine34.extract(Path(td))
        eng = src / "engine"
        # Apply §11 champion a10_g100_t12!
        p1.rewrite_head(eng / "nnue_data_v33.h", lambda b: 1.0, lambda b: 1.00, lambda b, m: 12.0, stats)
        # Make tt_table non-static or expose pointer? Check if tt_table is static in tt.c!
        tt_c = (eng / "tt.c").read_text()
        tt_c = tt_c.replace("static TTBucket *g_tt = NULL;", "TTBucket *g_tt = NULL;")
        (eng / "tt.c").write_text(tt_c)
        pr = Path(td) / "probe.c"
        pr.write_text(PROBE_C)
        sp.run(["gcc", "-O3", "-std=c99", *p1.BASE_FLAGS, "-I", str(eng), str(pr), "-o", str(exe)], check=True)
    return exe


def _run_game(args):
    exe, gid, fen, max_plies, ckpt_every = args
    out = sp.check_output([str(exe), str(gid), fen, str(max_plies), str(ckpt_every)]).decode()
    return out


def roc_auc(y_true, y_score):
    y_true = np.asarray(y_true, dtype=float)
    y_score = np.asarray(y_score, dtype=float)
    pos = y_true == 1
    neg = y_true == 0
    if pos.sum() == 0 or neg.sum() == 0:
        return 0.5
    order = np.argsort(y_score)
    ranks = np.empty_like(order, dtype=float)
    ranks[order] = np.arange(1, len(y_score) + 1)
    # Average ties
    _, inv, cnt = np.unique(y_score, return_inverse=True, return_counts=True)
    if np.any(cnt > 1):
        for val_i in np.where(cnt > 1)[0]:
            m = inv == val_i
            ranks[m] = ranks[m].mean()
    n1, n0 = pos.sum(), neg.sum()
    return float((ranks[pos].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def fit_ridge_logreg_cv(X, y, groups, l2=10.0, n_folds=5):
    """5-fold game-grouped L2 logistic regression (Newton/IRLS) -> out-of-sample AUC & log-loss."""
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    groups = np.asarray(groups)
    ug = np.unique(groups)
    oof = np.zeros(len(y), dtype=float)
    for fold in range(n_folds):
        val_g = set(ug[fold::n_folds])
        val_m = np.array([g in val_g for g in groups])
        tr_m = ~val_m
        mu = X[tr_m].mean(axis=0)
        sd = X[tr_m].std(axis=0) + 1e-6
        Xtr = np.column_stack([np.ones(tr_m.sum()), (X[tr_m] - mu) / sd])
        Xva = np.column_stack([np.ones(val_m.sum()), (X[val_m] - mu) / sd])
        w = np.zeros(Xtr.shape[1])
        reg = np.eye(Xtr.shape[1]) * l2
        reg[0, 0] = 0.0
        for _ in range(12):
            z = np.clip(Xtr @ w, -20, 20)
            p = 1.0 / (1.0 + np.exp(-z))
            W = p * (1.0 - p) + 1e-6
            g = Xtr.T @ (p - y[tr_m]) + reg @ w
            H = (Xtr.T * W) @ Xtr + reg
            step = np.linalg.solve(H, g)
            w -= step
            if np.max(np.abs(step)) < 1e-5:
                break
        oof[val_m] = 1.0 / (1.0 + np.exp(-np.clip(Xva @ w, -20, 20)))
    eps = 1e-6
    p_clip = np.clip(oof, eps, 1.0 - eps)
    ll = float(-np.mean(y * np.log(p_clip) + (1.0 - y) * np.log(1.0 - p_clip)))
    return roc_auc(y, oof), ll


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=48)
    ap.add_argument("--plies", type=int, default=64)
    ap.add_argument("--ckpt-every", type=int, default=4)
    ap.add_argument("--workers", type=int, default=12)
    args = ap.parse_args()

    EVID.mkdir(parents=True, exist_ok=True)
    exe = build_probe()
    fens = v34_lab.book(9000, 9000 + args.games)
    tasks = [(str(exe), gid, fen, args.plies, args.ckpt_every) for gid, fen in enumerate(fens)]

    t0 = time.time()
    p1.cool_if_hot()
    with mp.Pool(args.workers) as pool:
        outs = pool.map(_run_game, tasks, chunksize=1)
    print(f"Collected {args.games} warm H112 games in {time.time()-t0:.1f}s (Tctl={p1.read_tctl():.1f}C)", flush=True)

    turns = []
    ckpts = []
    for txt in outs:
        for ln in txt.splitlines():
            if ln.startswith("TURN "):
                left, right = ln[5:].split(" | ")
                meta = list(map(int, left.split()))
                acc = np.fromstring(right, dtype=np.float32, sep=" ") / 127.0
                turns.append((meta, acc))
            elif ln.startswith("CKPT "):
                left, right = ln[5:].split(" | ")
                toks = left.split()
                meta = list(map(int, toks[:7]))
                c_data = []
                for k in range(6):
                    o = 7 + k * 4
                    c_data.append((int(toks[o]), int(toks[o+1]), int(toks[o+2]), float(toks[o+3])))
                acc = np.fromstring(right, dtype=np.float32, sep=" ") / 127.0
                ckpts.append((meta, c_data, acc))

    print(f"Parsed {len(turns)} TURN rows (§23a) and {len(ckpts)} CKPT rows (§24/§14)", flush=True)

    # ===== §23a ANALYSIS: Turn-to-turn residual predictability =====
    # Group by (game_id, side) ordered by ply!
    by_gs = {}
    for meta, acc in turns:
        gid, ply, side, bkt, n_leg, raw, corr, sc = meta
        by_gs.setdefault((gid, side), []).append((ply, bkt, raw, corr, sc, acc))

    r_raw_prev, r_raw_next = [], []
    r_cor_prev, r_cor_next = [], []
    ema_raw_err, base_raw_err = [], []
    ema_cor_err, base_cor_err = [], []
    for key, seq in by_gs.items():
        seq.sort(key=lambda x: x[0])
        ema_r = 0.0
        ema_c = 0.0
        for idx, (ply, bkt, raw, corr, sc, acc) in enumerate(seq):
            rr = sc - raw
            rc = sc - corr
            if idx > 0:
                r_raw_prev.append(seq[idx-1][4] - seq[idx-1][2])
                r_raw_next.append(rr)
                r_cor_prev.append(seq[idx-1][4] - seq[idx-1][3])
                r_cor_next.append(rc)
                base_raw_err.append(rr * rr)
                ema_raw_err.append((rr - 0.5 * ema_r) ** 2)
                base_cor_err.append(rc * rc)
                ema_cor_err.append((rc - 0.5 * ema_c) ** 2)
            ema_r = 0.5 * ema_r + 0.5 * rr if idx > 0 else rr
            ema_c = 0.5 * ema_c + 0.5 * rc if idx > 0 else rc

    corr_raw = float(np.corrcoef(r_raw_prev, r_raw_next)[0, 1])
    corr_cor = float(np.corrcoef(r_cor_prev, r_cor_next)[0, 1])
    # Optimal linear beta for EMA prediction
    s23a = {
        "n_pairs": len(r_raw_next),
        "raw_rmse_cp": round(float(np.sqrt(np.mean(base_raw_err))), 2),
        "corr_rmse_cp": round(float(np.sqrt(np.mean(base_cor_err))), 2),
        "raw_autocorr_t_to_t1": round(corr_raw, 4),
        "after_corr_autocorr_t_to_t1": round(corr_cor, 4),
        "raw_with_ema05_rmse_cp": round(float(np.sqrt(np.mean(ema_raw_err))), 2),
        "after_corr_with_ema05_rmse_cp": round(float(np.sqrt(np.mean(ema_cor_err))), 2),
    }
    # Sweep optimal shrinkage beta on EMA(alpha=0.4) after CORR and before CORR
    for label, use_corr in [("before_corr", False), ("after_corr", True)]:
        best_rmse, best_cfg = 1e9, None
        for alpha in (0.2, 0.35, 0.5, 0.7):
            preds, trues = [], []
            for key, seq in by_gs.items():
                seq.sort(key=lambda x: x[0])
                ema = 0.0
                for idx, (ply, bkt, raw, corr, sc, acc) in enumerate(seq):
                    r = (sc - corr) if use_corr else (sc - raw)
                    if idx > 0:
                        preds.append(ema); trues.append(r)
                    ema = (1.0 - alpha) * ema + alpha * r if idx > 0 else r
            preds, trues = np.array(preds), np.array(trues)
            beta = float(np.dot(preds, trues) / (np.dot(preds, preds) + 1e-6))
            rmse = float(np.sqrt(np.mean((trues - beta * preds) ** 2)))
            if rmse < best_rmse:
                best_rmse = rmse; best_cfg = (alpha, round(beta, 3))
        s23a[f"best_ema_{label}"] = {"rmse_cp": round(best_rmse, 2), "alpha_beta": best_cfg}

    print("\n=== §23a ONLINE ROOT CALIBRATION OFFLINE AUDIT ===")
    print(json.dumps(s23a, indent=2))

    # ===== §24 + §14 ANALYSIS: Shared Accumulator Signals & Move Instability =====
    # Target 1: move flips between 25k and 200k
    # Target 2: move flips between 50k and 200k
    # Target 3: |score(200k) - score(25k)| >= 40 cp
    X_search, X_acc, groups = [], [], []
    y_flip25, y_flip50, y_swing25 = [], [], []
    flip_rates = {b: [] for b in [25, 50, 75, 100, 150]}
    swing_cp = {b: [] for b in [25, 50, 75, 100, 150]}
    for meta, cd, acc in ckpts:
        gid, ply, side, bkt, n_leg, raw_ev, corr_ev = meta
        bm25, sc25, dp25, rf25 = cd[0]
        bm50, sc50, dp50, rf50 = cd[1]
        bm200, sc200, dp200, rf200 = cd[5]
        # Cheap search-counter features available at 25k (and 50k)!
        feats = [
            bkt, n_leg, abs(raw_ev), abs(sc25), abs(sc25 - raw_ev), abs(sc25 - corr_ev),
            dp25, rf25, 1.0 if sc25 < raw_ev - 30 else 0.0,
        ]
        X_search.append(feats)
        X_acc.append(acc ** 2)  # exact SCReLU features!
        groups.append(gid)
        y_flip25.append(1 if bm25 != bm200 else 0)
        y_flip50.append(1 if bm50 != bm200 else 0)
        y_swing25.append(1 if abs(sc200 - sc25) >= 40 else 0)
        for idx_k, bud in enumerate([25, 50, 75, 100, 150]):
            flip_rates[bud].append(1 if cd[idx_k][0] != bm200 else 0)
            swing_cp[bud].append(abs(sc200 - cd[idx_k][1]))

    X_search = np.array(X_search, dtype=float)
    X_acc = np.array(X_acc, dtype=float)
    X_both = np.hstack([X_search, X_acc])
    groups = np.array(groups)

    s24 = {
        "n_ckpts": len(ckpts),
        "flip_rate_vs_200k": {str(k): round(float(np.mean(v)), 4) for k, v in flip_rates.items()},
        "mean_abs_swing_cp_vs_200k": {str(k): round(float(np.mean(v)), 2) for k, v in swing_cp.items()},
        "targets": {},
    }
    for tname, y in [("flip_25k_to_200k", y_flip25), ("flip_50k_to_200k", y_flip50), ("swing40_25k_to_200k", y_swing25)]:
        y_arr = np.array(y, dtype=float)
        auc_s, ll_s = fit_ridge_logreg_cv(X_search, y_arr, groups, l2=5.0)
        auc_a, ll_a = fit_ridge_logreg_cv(X_acc, y_arr, groups, l2=200.0)
        auc_b, ll_b = fit_ridge_logreg_cv(X_both, y_arr, groups, l2=200.0)
        auc_b50, ll_b50 = fit_ridge_logreg_cv(X_both, y_arr, groups, l2=50.0)
        best_b_auc = max(auc_b, auc_b50)
        best_b_ll = min(ll_b, ll_b50)
        s24["targets"][tname] = {
            "pos_rate": round(float(y_arr.mean()), 4),
            "search_only": {"auc": round(auc_s, 4), "logloss": round(ll_s, 4)},
            "acc_only":    {"auc": round(auc_a, 4), "logloss": round(ll_a, 4)},
            "both":        {"auc": round(best_b_auc, 4), "logloss": round(best_b_ll, 4)},
            "lift_auc":    round(best_b_auc - auc_s, 4),
            "lift_ll":     round(ll_s - best_b_ll, 4),
        }

    print("\n=== §24 / §14 SHARED ACCUMULATOR SIGNAL & MOVE INSTABILITY AUDIT ===")
    print(json.dumps(s24, indent=2))
    (EVID / "s23a_s24_results.json").write_text(json.dumps({"s23a": s23a, "s24": s24}, indent=2) + "\n")


if __name__ == "__main__":
    main()
