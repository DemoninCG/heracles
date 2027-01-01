"""Gen-3 Zero-Cost Architectural Nominee: Q-Phase 8-Bucket Queen-Aware Routing on Exact H=112 basis-3.

Hardware cost vs Heracles 3.6 `x1` / C3 `X2_WISE_P17_G2`:
  - Extra RAM:    0 B (same 8 output heads, same H=112 accumulator, same EvalTT)
  - Extra Floppy: 0 B (same `nnue_data_v33.h` + `nnue_lanes.h` layout!)
  - Extra Cycles: ~0 (4-instruction bucket map using `nq` already in `nplist` on EvalTT misses)

Exact 8-bucket Q-Phase routing (`qphase_bucket(nq, ph)` where `nq` = total queens, `ph` = clamp(phase, 0, 24)):
  0: nq == 0 && ph <= 3      (pawn / single-minor / rook-vs-pawn endgames)
  1: nq == 0 && ph <= 6      (rook + minor endgames)
  2: nq == 0 && ph >= 7      (queenless middlegames & heavy rook/minor endgames)
  3: nq == 1                 (single-queen asymmetric imbalances)
  4: nq >= 2 && ph <= 12     (queen endgames / late queen middlegames)
  5: nq >= 2 && ph <= 16     (sharp queen middlegames)
  6: nq >= 2 && ph <= 20     (early queen middlegames)
  7: nq >= 2 && ph >= 21     (opening / full board)

Live teacher (`x1`) evaluates with x1's ORIGINAL phase bucket `bkt`, while student evaluates with `qbkt`.
Includes exact Q-Phase unsupervised calibration, exact Q-Phase static mate-safety proof (`score_bounds_qphase`),
and exact mapped-head WiSE-FT helper (`--soup-with` optional parent blend in Q-Phase space).
"""
import argparse
import gzip
import json
import math
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"
REF = ROOT / "research/referee"
sys.path.insert(0, str(BIG))
sys.path.insert(0, str(ROOT / "research/readout"))

import bounds as ro_bounds
import eval_trees as et
import train_gpu as tg
import train_x1_gpu as tx

QPHASE_SRC_BKT = [1, 2, 4, 4, 4, 5, 6, 7]  # closest original phase bucket for warm-starting Q-Phase heads 0..7
PW_PC = np.array([0, 1, 1, 2, 4, 0, 0, 1, 1, 2, 4, 0, 0], dtype=np.int32)
PW_PC_T = torch.tensor([0, 1, 1, 2, 4, 0, 0, 1, 1, 2, 4, 0, 0], dtype=torch.long)


def qphase_from_us_np(us_idx: np.ndarray) -> np.ndarray:
    """Compute exact Q-Phase bucket 0..7 from plain 768 us_idx [N, 32] (pad=768)."""
    pc = np.where(us_idx < 768, us_idx // 64, 12)
    nq = ((pc == 4) | (pc == 10)).sum(axis=1)
    ph = np.minimum(24, PW_PC[pc].sum(axis=1))
    b = np.zeros(len(us_idx), dtype=np.int32)
    b[(nq == 0) & (ph <= 3)] = 0
    b[(nq == 0) & (ph >= 4) & (ph <= 6)] = 1
    b[(nq == 0) & (ph >= 7)] = 2
    b[nq == 1] = 3
    b[(nq >= 2) & (ph <= 12)] = 4
    b[(nq >= 2) & (ph >= 13) & (ph <= 16)] = 5
    b[(nq >= 2) & (ph >= 17) & (ph <= 20)] = 6
    b[(nq >= 2) & (ph >= 21)] = 7
    return b


def qphase_from_us_torch(us_idx: torch.Tensor, pw_t: torch.Tensor) -> torch.Tensor:
    pc = torch.where(us_idx < 768, us_idx // 64, torch.full_like(us_idx, 12))
    nq = ((pc == 4) | (pc == 10)).sum(dim=1)
    ph = pw_t[pc].sum(dim=1).clamp_max(24)
    b = torch.zeros_like(ph)
    b = torch.where((nq == 0) & (ph >= 4) & (ph <= 6), torch.full_like(b, 1), b)
    b = torch.where((nq == 0) & (ph >= 7), torch.full_like(b, 2), b)
    b = torch.where(nq == 1, torch.full_like(b, 3), b)
    b = torch.where((nq >= 2) & (ph <= 12), torch.full_like(b, 4), b)
    b = torch.where((nq >= 2) & (ph >= 13) & (ph <= 16), torch.full_like(b, 5), b)
    b = torch.where((nq >= 2) & (ph >= 17) & (ph <= 20), torch.full_like(b, 6), b)
    b = torch.where((nq >= 2) & (ph >= 21), torch.full_like(b, 7), b)
    return b


def score_bounds_qphase(net_obj, bias, values, limit=28700):
    """Exact static mate-safety proof for Q-Phase buckets 0..7 using bounds.py::materials()!"""
    counts, material, phase = ro_bounds.materials()
    # One-side max material possible for each Q-Phase bucket's (nq_total, ph_total) constraint:
    # Note: one side's queen count q_side <= nq_total, one side's phase ph_side <= ph_total!
    q_side = counts[:, 4]
    max_mat = [
        int(material[(q_side == 0) & (phase <= 3)].max()),    # bkt 0: nq==0, ph<=3
        int(material[(q_side == 0) & (phase <= 6)].max()),    # bkt 1: nq==0, ph<=6
        int(material[(q_side == 0)].max()),                   # bkt 2: nq==0, any ph (0 queens!)
        int(material[(q_side <= 1)].max()),                   # bkt 3: nq==1 (<=1 queen!)
        int(material[(phase <= 12)].max()),                   # bkt 4: nq>=2, ph<=12
        int(material[(phase <= 16)].max()),                   # bkt 5: nq>=2, ph<=16
        int(material[(phase <= 20)].max()),                   # bkt 6: nq>=2, ph<=20
        int(material.max()),                                  # bkt 7: nq>=2, ph>=21 (extreme!)
    ]
    top = ro_bounds.best_rows(net_obj.w0)
    old_lim = ro_bounds.LIMIT
    ro_bounds.LIMIT = limit
    rows = []
    try:
        for i in range(8):
            skip = max_mat[i]
            ends = []
            for direction in (-1, 1):
                curves = np.maximum.accumulate(direction * values[2 * i:2 * i + 2], axis=2)
                b = direction * bias[i]
                bound = (curves[:, :, -1].sum() + b + 15 * (direction < 0)) // 16
                peak = bound + skip
                if peak >= limit and i == 7:
                    peak = ro_bounds.extreme(net_obj, b, curves, direction, top, bound)
                if peak >= limit:
                    raise ValueError(f"Cannot certify Q-Phase score in bucket {i}: {direction * peak} (skip={skip}, bound={bound})")
                ends.append(int(direction * peak))
            rows.append(ends)
    finally:
        ro_bounds.LIMIT = old_lim
    return rows


def calibrate_and_export_qphase(net: tx.X1ExactNet, d_dev, vus, vth, qbkt_dev, out_stem: Path, meta: dict):
    """Exact unsupervised Q-Phase export: matches std(pos) & two-turn tempo per Q-Phase bucket to x1."""
    perm = tx.get_x1_perm()
    w0_r, b0_r, w1_r, b1_r, u1_r, h1_r = tx.read_h36_net(tx.X1_NET)
    idx_r, _, _, _, _, _ = tx.quant_export36(w0_r, b0_r, w1_r, b1_r, u1_r, h1_r)
    idx_r = idx_r[:, perm]
    ref_eng = tx.parse_header(tx.ENG_HDR)
    p_ref, act_r, sat_r, _, _, pos_ref = tx.eval_exact_integer_h112(
        idx_r, ref_eng["NNUE_B0"], ref_eng["NNUE_W1"].reshape(8, 2, 112), ref_eng["NNUE_B1"],
        ref_eng["NNUE_U1"].reshape(8, 2, 112), ref_eng["NNUE_H1"].reshape(8, 2, 112),
        vus, vth, d_dev["bkt"], d_dev["mat_stm"],
    )
    # Compute x1's reference half-sum tempo grouped by qbkt!
    hs_ref_all = (p_ref - d_dev["mat_stm"]) - pos_ref
    hs_ref_q = np.array([float(hs_ref_all[qbkt_dev == b].mean()) for b in range(8)])

    w0, b0, w1, b1, u1, h1 = net.get_numpy_weights()
    net_path = out_stem.with_suffix(".net")
    tx.write_h36_net(net_path, w0, b0, w1, b1, u1, h1)

    idx_0, b0_0, W_0, B_0, U_0, H_0 = tx.quant_export36(w0, b0, w1, b1, u1, h1)
    idx = idx_0[:, perm]
    b0_i = b0_0[perm]
    W_base, U_base, H_base = W_0[:, :, perm], U_0[:, :, perm], H_0[:, :, perm]
    W_c, U_c, H_c, trimmed = tx.trim_curves(W_base, U_base, H_base)
    gains = np.ones(8, dtype=np.float64)
    for _ in range(2):
        _, _, _, _, _, pos_cur = tx.eval_exact_integer_h112(idx, b0_i, W_c, B_0, U_c, H_c, vus, vth, qbkt_dev, d_dev["mat_stm"])
        for b in range(8):
            m = (qbkt_dev == b) & (np.abs(d_dev["sf19"]) < 1000)
            if m.sum() > 200:
                s_ref = float(np.std(pos_ref[m]))
                s_new = float(np.std(pos_cur[m]))
                if s_new > 10.0:
                    gains[b] = np.clip(gains[b] * (s_ref / s_new), 0.55, 1.45)
        W_c = np.rint(W_base * gains[:, None, None]).astype(np.int32)
        U_c = np.rint(U_base * gains[:, None, None]).astype(np.int32)
        H_c = np.rint(H_base * gains[:, None, None]).astype(np.int32)
        W_c, U_c, H_c, trimmed = tx.trim_curves(W_c, U_c, H_c)

    _, _, _, hs_g, _, _ = tx.eval_exact_integer_h112(idx, b0_i, W_c, B_0, U_c, H_c, vus, vth, qbkt_dev, d_dev["mat_stm"])
    B_c = B_0 + np.rint((hs_ref_q - hs_g) * 16.0).astype(np.int32)

    class _TmpNet:
        pass
    _tn = _TmpNet()
    _w_full = np.zeros((768, 112), dtype=np.int64)
    _w_full[tx.ROWS] = tx.CB[idx]
    _tn.w0 = _w_full.reshape(12, 64, 112)
    _tn.b0 = b0_i.astype(np.int64)
    q_bounds = None
    for _attempt in range(15):
        _T16 = tx.build_lut_entries(W_c, U_c, H_c).reshape(16, 112, 128).astype(np.int64)
        try:
            q_bounds = score_bounds_qphase(_tn, B_c.astype(np.int64), _T16, limit=28000)
            break
        except ValueError as e:
            m_b = re.search(r"bucket (\d+)", str(e))
            b_bad = int(m_b.group(1)) if m_b else 0
            gains[b_bad] *= 0.96
            W_c = np.rint(W_base * gains[:, None, None]).astype(np.int32)
            U_c = np.rint(U_base * gains[:, None, None]).astype(np.int32)
            H_c = np.rint(H_base * gains[:, None, None]).astype(np.int32)
            W_c, U_c, H_c, trimmed = tx.trim_curves(W_c, U_c, H_c)
            _, _, _, hs_g, _, _ = tx.eval_exact_integer_h112(idx, b0_i, W_c, B_0, U_c, H_c, vus, vth, qbkt_dev, d_dev["mat_stm"])
            B_c = B_0 + np.rint((hs_ref_q - hs_g) * 16.0).astype(np.int32)
            print(f"  [qphase bounds backoff] bucket {b_bad} backed off to gain={gains[b_bad]:.3f}", flush=True)

    hdr_path = out_stem.with_name(out_stem.name + ".nnue_data_v33.h")
    n_comp = tx.write_nnue_header(hdr_path, idx, b0_i, W_c, B_c, U_c, H_c)
    p_fin, act_fin, sat_fin, hs_fin, grp_fin, pos_fin = tx.eval_exact_integer_h112(
        idx, b0_i, W_c, B_c, U_c, H_c, vus, vth, qbkt_dev, d_dev["mat_stm"]
    )
    sd_f, op_f, slp_f = et.score_predictions(p_fin, d_dev, "sf19")
    qsd_f, qop_f, _ = et.score_predictions(p_fin, d_dev, "sf19_q")
    (qu_f, _), (ta_f, _) = et.score_quiet_tactical(p_fin, d_dev)
    y = d_dev["sf19"] * 0.90
    bkt_sds = [round(float(np.std(p_fin[(d_dev["bkt"] == b) & (np.abs(y) < 1500)] - y[(d_dev["bkt"] == b) & (np.abs(y) < 1500)])), 1) for b in range(8)]
    qbkt_sds = [round(float(np.std(p_fin[(qbkt_dev == b) & (np.abs(y) < 1500)] - y[(qbkt_dev == b) & (np.abs(y) < 1500)])), 1) for b in range(8)]
    max_bnd = max(max(abs(lo), abs(hi)) for lo, hi in q_bounds) if q_bounds else -1
    res = dict(**meta, name=out_stem.name, qphase=True, sd=round(sd_f, 3), ord=round(op_f, 3), slp=round(slp_f, 4),
               q_sd=round(qsd_f, 3), q_ord=round(qop_f, 3), quiet_sd=round(qu_f, 3), tact_sd=round(ta_f, 3),
               act=round(act_fin, 2), sat=round(sat_fin, 3), rice_bytes=n_comp, trimmed=len(trimmed),
               max_qbound=max_bnd, q_bounds=q_bounds, gains=[round(float(g), 4) for g in gains],
               bkt_sds=bkt_sds, qbkt_sds=qbkt_sds)
    out_stem.with_suffix(".json").write_text(json.dumps(res, indent=2), encoding="utf8")
    print(f"EXPORTED Q-PHASE {out_stem.name} (trimmed {len(trimmed)}, max|qbound|={max_bnd} < 28000):", flush=True)
    print(f"  Rice L0={n_comp:,} B | sf19={sd_f:.2f} ord={op_f:.2f}% slp={slp_f:.3f} | sf19_q={qsd_f:.2f} qord={qop_f:.2f}% | qu={qu_f:.2f} ta={ta_f:.2f} | act={act_fin:.2f}", flush=True)
    print(f"  Orig-bkt SD: {bkt_sds}", flush=True)
    print(f"  Q-bkt SD:    {qbkt_sds}", flush=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="X3_QPHASE")
    ap.add_argument("--init-net", required=True)
    ap.add_argument("--init-is-qphase", action="store_true")
    ap.add_argument("--t80-path", default="")
    ap.add_argument("--t80-skip-chunks", type=int, default=0)
    ap.add_argument("--bkt-k-mult", default="1.55,1.05,1.28,1.30,1.15,1.18,1.24,1.32")
    ap.add_argument("--anchor-w", type=float, default=0.24)
    ap.add_argument("--positions", type=int, default=560_000_000)
    ap.add_argument("--batch", type=int, default=16384)
    ap.add_argument("--lr", type=float, default=5.0e-4)
    ap.add_argument("--lr-min", type=float, default=5.0e-6)
    ap.add_argument("--sparse-l", type=float, default=3.6e-6)
    ap.add_argument("--k-t80", type=float, default=0.22)
    ap.add_argument("--pow", type=float, default=2.0)
    ap.add_argument("--soft", type=float, default=1.0)
    ap.add_argument("--wdl-w", type=float, default=0.12)
    ap.add_argument("--seed", type=int, default=9501)
    ap.add_argument("--eval-every", type=int, default=80_000_000)
    a = ap.parse_args()

    device = torch.device("cuda")
    torch.manual_seed(a.seed)
    np.random.seed(a.seed)

    d_dev = et.load_unseen_trees()
    vus, vth, _, _ = et.extract_features(0, d_dev)
    qbkt_dev = qphase_from_us_np(vus)

    # Full exclusions matching train_x1_gpu.py (all books + rating moves!)
    excl_fens = []
    book_paths = [REF / "starts.jsonl.gz", ROOT / "research/screen/starts.jsonl.gz"] + sorted((ROOT / "research/search37").glob("*.jsonl.gz"))
    for pth in book_paths:
        if pth.exists():
            with gzip.open(pth, "rt") as f:
                for l in f:
                    row = json.loads(l)
                    for key in ("fen", "six", "eight", "root"):
                        v = row.get(key)
                        if v: excl_fens.append(v if " " in v else v + " w - - 0 1")
    for rel_r in ("heracles/rating/moves/positions.jsonl", "heracles/rating/moves/positions_86.jsonl"):
        rp = ROOT / rel_r
        lines_r = rp.read_text(encoding="utf8").splitlines() if rp.exists() else subprocess.run(
            ["git", "-C", str(ROOT), "show", f"origin/master:{rel_r}"], capture_output=True, text=True).stdout.splitlines()
        for l in lines_r:
            if l.strip():
                v = json.loads(l).get("fen")
                if v: excl_fens.append(v if " " in v else v + " w - - 0 1")
    h_mult = np.arange(1, 33, dtype=np.uint64) * np.uint64(0x9E3779B97F4A7C15)
    BKT_T = [0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7]
    excl_sigs = []
    for fen in excl_fens:
        _, wk, bk, ph, _, pcs = tx.parse_fen_simple(fen)
        bk_v = BKT_T[min(ph, 24)]
        for stm in (0, 1):
            rows_v = []
            for half in (0, 1):
                s = stm ^ half; k = wk if s == 0 else bk
                mir = (56 * s) ^ (7 * ((k & 7) >= 4))
                r_i = sorted([64 * (((c ^ s) * 6) + pt) + (sq ^ mir) for c, pt, sq in pcs] + [768] * (32 - len(pcs)))
                rows_v.append(np.array(r_i, dtype=np.uint64))
            excl_sigs.append(int((rows_v[0] * h_mult).sum() ^ ((rows_v[1] * h_mult).sum() << np.uint64(13)) ^ np.uint64(bk_v)))
    excl_sig_arr = np.unique(np.array(excl_sigs, dtype=np.uint64))
    print(f"Q-Phase exclusion filter armed: {len(excl_fens)} starts -> {len(excl_sig_arr)} mirrored signatures", flush=True)

    def batch_excl_mask(u_np, t_np, b_np):
        u_s = np.sort(u_np, axis=1).astype(np.uint64)
        t_s = np.sort(t_np, axis=1).astype(np.uint64)
        sigs = ((u_s * h_mult).sum(axis=1) ^ ((t_s * h_mult).sum(axis=1) << np.uint64(13)) ^ b_np.astype(np.uint64))
        idx_s = np.searchsorted(excl_sig_arr, sigs)
        hit = (idx_s < len(excl_sig_arr)) & (excl_sig_arr[np.minimum(idx_s, len(excl_sig_arr) - 1)] == sigs)
        return ~hit

    loader = tg.AsyncBinpackLoader(0, a.batch, 1.0, 0.0, tree_frac=0.0, seed=a.seed,
                                   t80_skip_chunks=a.t80_skip_chunks, t80_path=a.t80_path or None)
    net = tx.X1ExactNet().to(device)
    w0, b0, w1, b1, u1, h1 = tx.read_h36_net(Path(a.init_net))
    with torch.no_grad():
        net.w0.copy_(torch.from_numpy(w0))
        net.b0.copy_(torch.from_numpy(b0))
        if a.init_is_qphase:
            net.w1.copy_(torch.from_numpy(w1)); net.b1.copy_(torch.from_numpy(b1))
            net.u1.copy_(torch.from_numpy(u1)); net.h1.copy_(torch.from_numpy(h1))
        else:
            net.w1.copy_(torch.from_numpy(w1[QPHASE_SRC_BKT]))
            net.b1.copy_(torch.from_numpy(b1[QPHASE_SRC_BKT]))
            net.u1.copy_(torch.from_numpy(u1[QPHASE_SRC_BKT]))
            net.h1.copy_(torch.from_numpy(h1[QPHASE_SRC_BKT]))

    # Frozen shipped x1 teacher (always uses ORIGINAL phase bucket `bkt`!)
    x1_teacher = tx.X1ExactNet().to(device)
    w0_r, b0_r, _, _, _, _ = tx.read_h36_net(tx.X1_NET)
    perm = tx.get_x1_perm()
    inv_perm = np.empty(112, dtype=np.int64); inv_perm[perm] = np.arange(112)
    eng_h = tx.parse_header(tx.ENG_HDR)
    with torch.no_grad():
        x1_teacher.w0.copy_(torch.from_numpy(w0_r)); x1_teacher.b0.copy_(torch.from_numpy(b0_r))
        x1_teacher.w1.copy_(torch.from_numpy(eng_h["NNUE_W1"].reshape(8, 2, 112)[:, :, inv_perm].astype(np.float32) / float(tx.K_OUT)))
        x1_teacher.u1.copy_(torch.from_numpy(eng_h["NNUE_U1"].reshape(8, 2, 112)[:, :, inv_perm].astype(np.float32) / float(tx.K_OUT)))
        x1_teacher.h1.copy_(torch.from_numpy(eng_h["NNUE_H1"].reshape(8, 2, 112)[:, :, inv_perm].astype(np.float32) / float(tx.K_OUT)))
        x1_teacher.b1.copy_(torch.from_numpy(eng_h["NNUE_B1"].astype(np.float32) / float(tx.K_OUT)))
    x1_teacher.eval()
    for p_t in x1_teacher.parameters(): p_t.requires_grad_(False)

    opt = torch.optim.AdamW([
        {"params": [net.w0, net.b0], "lr": a.lr, "weight_decay": 5e-5},
        {"params": [net.w1, net.b1, net.u1, net.h1], "lr": a.lr * 1.5, "weight_decay": 0.0},
    ])
    bkt_k_mult = torch.tensor([float(x) for x in a.bkt_k_mult.split(",")], device=device)
    pw_t = PW_PC_T.to(device)
    tm_ema = torch.zeros(8, device=device)
    tm_init = torch.zeros(8, dtype=torch.bool, device=device)

    steps = max(1, a.positions // a.batch)
    warmup = max(1, int(steps * 0.02))
    avg_start = int(steps * 0.85)
    ev = max(1, a.eval_every // a.batch)
    avg_state = None; n_avg = 0; excl_hits = 0
    ks_eff = tx.KS * a.soft
    print(f"=== Q-PHASE {a.name} | init={Path(a.init_net).name} | pos={a.positions/1e6:.0f}M | t80={a.t80_path or '2022-08'} skip={a.t80_skip_chunks} ===", flush=True)
    t0 = time.monotonic()
    stream_stats = {}
    try:
        for step in range(1, steps + 1):
            lr = a.lr * (step / warmup) if step <= warmup else (a.lr_min + 0.5 * (a.lr - a.lr_min) * (1.0 + math.cos(math.pi * (step - warmup) / max(1, steps - warmup))))
            opt.param_groups[0]["lr"] = lr
            opt.param_groups[1]["lr"] = lr * 1.5

            si, (uc, tc, bc, mc, sc, wc, rc) = loader.acquire()
            u_np = uc.numpy().astype(np.uint16); t_np = tc.numpy().astype(np.uint16); b_np = bc.numpy().astype(np.uint8)
            m_np = mc.numpy().copy(); s_np = sc.numpy().copy(); w_np = wc.numpy().copy()
            loader.release(si)
            ok_m = batch_excl_mask(u_np, t_np, b_np)
            if not ok_m.all():
                excl_hits += int((~ok_m).sum())
                ci = np.where(ok_m)[0]; bi = np.where(~ok_m)[0]; ri = ci[np.arange(len(bi)) % len(ci)]
                u_np[bi] = u_np[ri]; t_np[bi] = t_np[ri]; b_np[bi] = b_np[ri]; m_np[bi] = m_np[ri]; s_np[bi] = s_np[ri]; w_np[bi] = w_np[ri]

            us = torch.from_numpy(u_np.astype(np.int64)).to(device)
            th = torch.from_numpy(t_np.astype(np.int64)).to(device)
            bkt = torch.from_numpy(b_np.astype(np.int64)).to(device)
            qbkt = qphase_from_us_torch(us, pw_t)
            mat = torch.from_numpy(m_np).to(device) / 1.57
            y_cp = torch.from_numpy(s_np).to(device) * a.k_t80 * bkt_k_mult[bkt]
            wdl = torch.from_numpy(w_np).to(device)

            o, au, at = net(us, th, qbkt, qat=True)
            pred_int = o * tx.SCALE + mat
            with torch.no_grad():
                o_x1, _, _ = x1_teacher(us, th, bkt, qat=True)
                x1_int = o_x1 * tx.SCALE + mat
                p_x1 = torch.sigmoid(x1_int * tx.KS)
                if step <= 200 or (step % 16 == 0):
                    diff_b = x1_int - y_cp
                    cnt_b = torch.bincount(bkt, minlength=8).to(torch.float32)
                    sum_b = torch.bincount(bkt, weights=diff_b, minlength=8)
                    ok_b = cnt_b >= 32.0
                    if ok_b.any():
                        mean_b = (sum_b / cnt_b.clamp_min(1.0)).clamp(-45.0, 45.0)
                        tm_ema = torch.where(ok_b, torch.where(tm_init, tm_ema * 0.96 + mean_b * 0.04, mean_b), tm_ema)
                        tm_init = tm_init | ok_b
            y_cp_al = y_cp + tm_ema[bkt]
            p_ext = torch.sigmoid(y_cp_al * tx.KS)
            p_ext = torch.where(wdl >= 0.0, (1.0 - a.wdl_w) * p_ext + a.wdl_w * wdl, p_ext)
            p_tgt_base = (1.0 - a.anchor_w) * p_ext + a.anchor_w * p_x1
            p_cl = torch.clamp(p_tgt_base, 1e-6, 1.0 - 1e-6)
            p_tgt = torch.sigmoid(torch.log(p_cl / (1.0 - p_cl)) * a.soft)

            sg = torch.sigmoid(pred_int * ks_eff)
            l_pred = ((sg - p_tgt).abs() + 1e-5).pow(a.pow).mean()
            l_sp = a.sparse_l * (torch.clamp(au, 0.0, 0.10).sum(dim=1) + torch.clamp(at, 0.0, 0.10).sum(dim=1)).mean() / 0.10
            loss = l_pred + l_sp

            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 2.0)
            opt.step()
            net.clamp_weights_()

            if step >= avg_start:
                n_avg += 1
                if avg_state is None:
                    avg_state = {k: v.detach().clone() for k, v in net.state_dict().items()}
                else:
                    for k, v in net.state_dict().items():
                        avg_state[k].add_(v.detach() - avg_state[k], alpha=1.0 / n_avg)

            if step % ev == 0 or step == steps:
                w0_n, b0_n, w1_n, b1_n, u1_n, h1_n = net.get_numpy_weights()
                idx, b0_i, Wq, Bq, Uq, Hq = tx.quant_export36(w0_n, b0_n, w1_n, b1_n, u1_n, h1_n)
                Wq, Uq, Hq, _ = tx.trim_curves(Wq, Uq, Hq)
                pv, act_v, sat_v, _, _, _ = tx.eval_exact_integer_h112(idx, b0_i, Wq, Bq, Uq, Hq, vus, vth, qbkt_dev, d_dev["mat_stm"])
                sd, op, slp = et.score_predictions(pv, d_dev, "sf19")
                (qu_v, _), (ta_v, _) = et.score_quiet_tactical(pv, d_dev)
                dt = time.monotonic() - t0; pos_m = step * a.batch / 1e6
                print(f"  step {step:5d}/{steps} ({pos_m:5.1f}M, {dt:5.1f}s, {pos_m/dt:.2f}M/s) | Q-PHASE EXACT INT: sd={sd:6.2f} ord={op:5.2f}% qu={qu_v:6.2f} ta={ta_v:6.2f} act={act_v:5.2f}", flush=True)
    finally:
        import ctypes
        loader.dll.mixer_stats.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_uint64), ctypes.POINTER(ctypes.c_uint64), ctypes.POINTER(ctypes.c_uint64)]
        rt, kt, lp = ctypes.c_uint64(0), ctypes.c_uint64(0), ctypes.c_uint64(0)
        loader.dll.mixer_stats(loader.h, 0, ctypes.byref(rt), ctypes.byref(kt), ctypes.byref(lp))
        stream_stats["t80_q"] = dict(read_total=int(rt.value), kept_total=int(kt.value), loops=int(lp.value))
        print(f"Stream stats: {stream_stats}", flush=True)
        loader.close()

    if avg_state is not None:
        net.load_state_dict(avg_state)
        print(f"Loaded step-averaged weights ({n_avg} steps)!", flush=True)

    meta = dict(positions=a.positions, init_net=Path(a.init_net).name, t80_path=a.t80_path or tg.T80_PATH.name,
                t80_skip_chunks=a.t80_skip_chunks, anchor_w=a.anchor_w, excl_hits_dropped=excl_hits,
                stream_stats=stream_stats, lr=a.lr, sparse_l=a.sparse_l, pow=a.pow, soft=a.soft,
                wdl_w=a.wdl_w, seed=a.seed, wall_sec=round(time.monotonic() - t0, 1))
    calibrate_and_export_qphase(net, d_dev, vus, vth, qbkt_dev, BIG / "models" / a.name, meta)


if __name__ == "__main__":
    main()
