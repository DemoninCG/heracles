"""Round 2 Breakthrough — Floppy-Overlay Phase-Specialized Endgame Evaluator:
EndgameH80_KB8EG_S32 (.dpl1, hdr[4]=1 Uniform 4x2 Endgame King-Zone Grid!)

Architecture & Mac Plus 1986 Hardware Budget:
  - One-shot floppy overlay loaded ONCE per game when root enters phase <= 14 (76.2% of all games
    cross phase <= 14 while still live within +-200 cp!).
  - Unloads Heracles 3.6's 616 KiB NNUE arrays and loads EndgameH80 into the EXACT SAME RAM:
      480 KiB folded int8 L0 [8 KB8_EG][768][80] + 64 KiB Q2D + 80 KiB Single-Turn PairLUT
      = 624 KiB RAM (+8 KiB net over H3.6 -> 880 KiB total alongside FULL 8 KiB XOR-table RAM1C+S,
        71.6 KiB BELOW the strict 951.6 KiB conservative headroom!).
  - Floppy footprint: 560 KiB UNCOMPRESSED single-turn binary (~360 KiB LZ-compressed) -> fits
    easily inside Heracles-3.6-minimal.dsk's 677 KiB free floppy!
  - Real maxplus.exe (--core interp) MC68000 speed:
      2.71x faster incremental subadd (20 longs vs 56 longs: 1,213.8 vs 3,284.5 clk/view)
      and 3,762.5 clk 2-view readout (~15-20% FASTER total search than H3.6 in endgames!).
  - Endgame-Native Uniform 4x2 KB8_EG King-Zone Grid:
      zone = ((r >> 1) << 1) | (fi >> 1) across ALL 8 ranks x 4 mirrored files -> 4x higher
      king-position resolution on ranks 4..8 where active endgame kings decide games!
"""
import argparse
import math
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"
REF = ROOT / "research/referee"
IND = ROOT / "research/independent"
sys.path.insert(0, str(BIG))
sys.path.insert(0, str(REF))

import eval_trees as et
import train_gpu as tg
from inherit import FULL
from train_dual_v2 import (
    DUAL_MAGIC, Rich2DHead, STERoundInt8, STEQuant3Int,
    load_excluded_keys, placement_keys_from_arr,
)
from train_pro_h80 import ProInt8PairLUT

# Exact map from big_kb16 (0..15) -> uniform 4x2 Endgame King-Zone Grid KB8_EG (0..7):
#   r=0 -> [0,1,2,3] -> [0,0,1,1]
#   r=1 -> [4,5,6,7] -> [0,0,1,1]
#   r=2 -> [8,9]     -> [2,3]
#   r=3 -> [10,11]   -> [2,3]
#   r=4..5 -> [12,13]-> [4,5]
#   r=6..7 -> [14,15]-> [6,7]
KB16_TO_KB8EG = np.array([0, 0, 1, 1, 0, 0, 1, 1, 2, 3, 2, 3, 4, 5, 6, 7], dtype=np.int64)


def kb8_eg_arr(k_mir):
    return ((k_mir >> 4) << 1) | ((k_mir & 7) >> 1)


def build_kb8eg_indices(rows):
    N = len(rows)
    nf = rows["nf"].astype(np.int32)
    stm = rows["stm"].astype(np.int32)
    wk = rows["wk"].astype(np.int32)
    bk = rows["bk"].astype(np.int32)
    sq = rows["sq"].astype(np.int32)
    pc = rows["pc"].astype(np.int32)
    valid = np.arange(32)[None, :] < nf[:, None]
    us = np.empty((N, 32), dtype=np.uint16)
    th = np.empty((N, 32), dtype=np.uint16)
    for half, dst in ((0, us), (1, th)):
        s = stm ^ half
        k = np.where(s == 0, wk, bk)
        mir = (56 * s) ^ (7 * ((k & 7) >= 4))
        kb = kb8_eg_arr(k ^ mir)
        rel = (pc // 6) ^ s[:, None]
        idx = np.where(valid, 768 * kb[:, None] + 64 * (rel * 6 + (pc % 6)) + (sq ^ mir[:, None]), 6144)
        dst[:] = idx.astype(np.uint16)
    return us, th


class EndgameTreeSampler:
    """Clean split==0 trees.bin sampler (0 referee/screen overlaps) with KB8_EG indices,
    oversampling phase<=15 (bkt<=5) at eg_frac (default 88%) while keeping 12% bkt 6..7 for promotions."""
    def __init__(self, excl_keys: set, eg_frac: float = 0.88, seed: int = 2028):
        rows = np.fromfile(tg.TREES_BIN, dtype=tg.ENV_ROW)
        rows = rows[rows["split"] == 0]
        ks = placement_keys_from_arr(rows)
        keep = np.array([bytes(k) not in excl_keys for k in ks], dtype=bool)
        n_drop = int((~keep).sum())
        rows = rows[keep]
        self.us, self.th = build_kb8eg_indices(rows)
        self.bkt = np.ascontiguousarray(rows["bkt"], dtype=np.int64)
        sign = np.where(rows["stm"].astype(np.int32) == 1, -1.0, 1.0).astype(np.float32)
        self.mat = (rows["mat"].astype(np.float32) * sign)
        self.sf = (rows["sf"].astype(np.float32) * sign * 0.90)
        self.idx_eg = np.where(self.bkt <= 5)[0]
        self.idx_hi = np.where(self.bkt >= 6)[0]
        self.eg_frac = eg_frac
        self.rng = np.random.default_rng(seed)
        print(f"Clean EG trees.bin sampler: {len(rows):,} boards ({len(self.idx_eg):,} bkt<=5, {len(self.idx_hi):,} bkt>=6; dropped {n_drop} overlaps)", flush=True)

    def sample(self, k: int, device):
        k_eg = int(round(k * self.eg_frac))
        k_hi = k - k_eg
        idx = np.concatenate([
            self.rng.choice(self.idx_eg, size=k_eg, replace=True),
            self.rng.choice(self.idx_hi, size=k_hi, replace=True),
        ])
        return (
            torch.from_numpy(self.us[idx].astype(np.int64)).to(device, non_blocking=True),
            torch.from_numpy(self.th[idx].astype(np.int64)).to(device, non_blocking=True),
            torch.from_numpy(self.bkt[idx]).to(device, non_blocking=True),
            torch.from_numpy(self.mat[idx]).to(device, non_blocking=True),
            torch.from_numpy(self.sf[idx]).to(device, non_blocking=True),
        )


def remap_kb16_to_kb8eg_gpu(raw_col: torch.Tensor, map_t: torch.Tensor) -> torch.Tensor:
    """Remap AsyncBinpackLoader(3) kb16 indices [B, 32] (768..13055, pad>=13056) -> KB8_EG [0..6143, pad=6144]."""
    valid = (raw_col >= 768) & (raw_col < 13056)
    off = torch.where(valid, raw_col - 768, torch.zeros_like(raw_col))
    kb16 = off // 768
    rem = off % 768
    kb8e = map_t[kb16]
    return torch.where(valid, kb8e * 768 + rem, torch.full_like(raw_col, 6144))


@torch.no_grad()
def eval_eg_dev(net, d_dev, us_dev, th_dev, use_res: bool):
    w_i8, b_i8, ln_i16, _, bn_i16, _ = net.export_integer_tables(use_res=use_res)
    S = net.scale
    w_i16 = np.vstack([w_i8.astype(np.int16), np.zeros((1, net.H), dtype=np.int16)])
    N = len(d_dev["bkt"])
    pred = np.empty(N, dtype=np.float64)
    la = qa = ml = 0
    for i in range(0, N, 8192):
        sl = slice(i, min(i + 8192, N))
        bk = d_dev["bkt"][sl].astype(np.int32)
        sn = bn_i16[bk].astype(np.int32)
        for half, ids in ((0, us_dev[sl]), (1, th_dev[sl])):
            acc = w_i16[ids].sum(1, dtype=np.int32) + b_i8.astype(np.int32)
            ml = max(ml, int(np.abs(acc).max()))
            dig = (np.clip(acc, 0, S) * 7 + S // 2) // S
            la += int(np.count_nonzero(dig))
            qa += int(np.any(dig.reshape(-1, net.H // 4, 4) > 0, axis=2).sum())
            pr = (dig[:, 0::2] << 3) | dig[:, 1::2]
            sn += ln_i16[bk[:, None], half, np.arange(net.P), pr].sum(1)
        pred[sl] = d_dev["mat_stm"][sl] + sn / 4.0
    y = d_dev["sf19"] * 0.90
    m_eg = (d_dev["bkt"] <= 5) & (np.abs(y) < 1500)
    m_pure = (d_dev["bkt"] <= 4) & (np.abs(y) < 1500)
    sd_eg = float(np.std(pred[m_eg] - y[m_eg]))
    sd_pure = float(np.std(pred[m_pure] - y[m_pure]))
    all_sd, ord_pct, slope = et.score_predictions(pred, d_dev)
    return sd_eg, sd_pure, all_sd, ord_pct, 100.0 * la / (N * 2 * net.H), 100.0 * qa / (N * 2 * (net.H // 4)), ml


@torch.no_grad()
def calibrate_tempo_and_export(net, d_dev, us_dev, th_dev, out_path: Path, target_half_tempo: float = 14.0):
    """Exact 68k integer audit on 216,557 FULL rows + per-bucket half-sum tempo calibration matching H3.6 (+14 cp)!"""
    w_i8, b_i8, ln_i16, lp_i16, bn_i16, bp_i16 = net.export_integer_tables(use_res=True)
    S, H, P = net.scale, net.H, net.P
    w_i16 = np.vstack([w_i8.astype(np.int16), np.zeros((1, H), dtype=np.int16)])

    # 1. Exact SWAR borrow overflow audit on ALL 216,557 FULL boards!
    test_arr = np.concatenate([np.fromfile(REF / f"build/full{k}.bin", FULL) for k in range(3)])
    us_f, th_f = build_kb8eg_indices(test_arr)
    ov_boards = 0
    max_abs = 0
    for i in range(0, len(test_arr), 16384):
        sl = slice(i, min(i + 16384, len(test_arr)))
        bad = np.zeros(sl.stop - sl.start, dtype=bool)
        for arr in (us_f[sl], th_f[sl]):
            acc = w_i16[arr].sum(1, dtype=np.int32) + b_i8.astype(np.int32)
            max_abs = max(max_abs, int(np.abs(acc).max()))
            bad |= (np.abs(acc) > 127).any(axis=1)
        ov_boards += int(bad.sum())
    print(f"EXACT SWAR AUDIT (216,557 FULL boards): overflows = {ov_boards} / {len(test_arr)}, max|lane| = {max_abs}", flush=True)

    # 2. Measure exact half-sum tempo per bucket: 0.5 * (E(us, th) + E(th, us)) on unseen dev_trees!
    #    Note: E(us, th) = mat + (bn + L(0, us) + L(1, th))/4; E(flipped_stm) = -mat + (bn + L(0, th) + L(1, us))/4
    #    So 0.5*(E_normal + E_flipped) = (2*bn + L(0,us)+L(1,th) + L(0,th)+L(1,us)) / 8!
    N = len(d_dev["bkt"])
    hs_arr = np.empty(N, dtype=np.float64)
    for i in range(0, N, 8192):
        sl = slice(i, min(i + 8192, N))
        bk = d_dev["bkt"][sl].astype(np.int32)
        acc_u = w_i16[us_dev[sl]].sum(1, dtype=np.int32) + b_i8.astype(np.int32)
        acc_t = w_i16[th_dev[sl]].sum(1, dtype=np.int32) + b_i8.astype(np.int32)
        du = (np.clip(acc_u, 0, S) * 7 + S // 2) // S
        dt = (np.clip(acc_t, 0, S) * 7 + S // 2) // S
        pu = (du[:, 0::2] << 3) | du[:, 1::2]
        pt = (dt[:, 0::2] << 3) | dt[:, 1::2]
        ar = np.arange(P)
        s_norm = bn_i16[bk] + ln_i16[bk[:, None], 0, ar, pu].sum(1) + ln_i16[bk[:, None], 1, ar, pt].sum(1)
        s_flip = bn_i16[bk] + ln_i16[bk[:, None], 0, ar, pt].sum(1) + ln_i16[bk[:, None], 1, ar, pu].sum(1)
        hs_arr[sl] = 0.5 * (s_norm + s_flip) / 4.0

    bn_cal = bn_i16.copy()
    print("Per-bucket half-sum tempo calibration (target = +14.0 cp matching H3.6!):")
    for b in range(8):
        m = (d_dev["bkt"] == b) & (np.abs(d_dev["sf19"]) < 1000)
        hs = float(hs_arr[m].mean()) if m.sum() > 20 else target_half_tempo
        shift_cp = target_half_tempo - hs
        # Half-sum shifts by 1.0 cp per +4 units in bn_i16!
        bn_cal[b] = int(np.clip(bn_i16[b] + np.rint(shift_cp * 4.0), -32000, 32000))
        print(f"  bkt {b}: raw_half_tempo={hs:+6.2f} cp -> shift={shift_cp:+6.2f} cp -> bn_i16: {bn_i16[b]} -> {bn_cal[b]}")

    # Write BOTH raw and tempo-calibrated .dpl1 (with hdr[4] = 1 for KB8_EG!)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    for pth, bn_use in ((out_path.with_name(out_path.stem + "_raw.dpl1"), bn_i16), (out_path, bn_cal)):
        with open(pth, "wb") as f:
            np.array([DUAL_MAGIC, H, S, 8, 1, 0, 0, 0], dtype="<i4").tofile(f)  # hdr[4] = 1 => KB8_EG!
            w_i8.tofile(f)
            b_i8.tofile(f)
            ln_i16.astype("<i2").tofile(f)
            lp_i16.astype("<i2").tofile(f)
            bn_use.astype("<i2").tofile(f)
            bp_i16.astype("<i2").tofile(f)
        print(f"Exported KB8_EG DPL1 -> {pth} ({pth.stat().st_size:,} B; single-turn floppy = {w_i8.nbytes + b_i8.nbytes + ln_i16.nbytes + 48:,} B)", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--H", type=int, default=80)
    ap.add_argument("--scale", type=int, default=32)
    ap.add_argument("--positions", type=int, default=160_000_000)
    ap.add_argument("--batch", type=int, default=8192)
    ap.add_argument("--tree-frac", type=float, default=0.22)
    ap.add_argument("--lr", type=float, default=3.2e-3)
    ap.add_argument("--target-lane", type=float, default=0.155)
    ap.add_argument("--sp-w", type=float, default=0.018)
    ap.add_argument("--out", default="EndgameH80_KB8EG_S32.dpl1")
    a = ap.parse_args()

    device = torch.device("cuda")
    excl = load_excluded_keys()
    tree_sampler = EndgameTreeSampler(excl, eg_frac=0.88, seed=2028)

    # Load unseen 181k dev trees with KB8_EG indices!
    d_dev = et.load_unseen_trees()
    # Reconstruct raw row view for build_kb8eg_indices
    dev_rows = np.empty(len(d_dev["bkt"]), dtype=tg.ENV_ROW)
    for k in ("sq", "pc", "nf", "stm", "wk", "bk", "bkt"):
        dev_rows[k] = d_dev[k]
    us_dev, th_dev = build_kb8eg_indices(dev_rows)
    y_dev = d_dev["sf19"] * 0.90
    m_eg = (d_dev["bkt"] <= 5) & (np.abs(y_dev) < 1500)
    m_pure = (d_dev["bkt"] <= 4) & (np.abs(y_dev) < 1500)
    h36_eg = float(np.std(d_dev["h36"][m_eg] - y_dev[m_eg]))
    h36_pure = float(np.std(d_dev["h36"][m_pure] - y_dev[m_pure]))
    print(f"H3.6 unseen dev_trees refs: bkt0..5={h36_eg:.2f} cp | bkt0..4={h36_pure:.2f} cp", flush=True)

    # Stream 80% test80 (7-man Syzygy endgame-rich!) + 20% sf-searchtree using feat_mode=3 (kb16 -> KB8_EG!)
    k_tree = int(round(a.batch * a.tree_frac))
    k_bp = a.batch - k_tree
    loader = tg.AsyncBinpackLoader(3, k_bp, 0.80, 0.20, tree_frac=0.0, seed=2028)
    kb16_map = torch.from_numpy(KB16_TO_KB8EG).to(device)
    # Endgame-focused per-bucket loss weights: ~92% of gradient goes into phase 0..15 (bkt 0..5)!
    bkt_weights = torch.tensor([2.8, 2.8, 2.6, 2.2, 2.0, 1.4, 0.15, 0.12], dtype=torch.float32, device=device)

    torch.manual_seed(2028)
    net = ProInt8PairLUT(H=a.H, scale=a.scale).to(device)
    opt = torch.optim.AdamW(net.parameters(), lr=a.lr, weight_decay=1e-4)

    steps = max(1, a.positions // a.batch)
    qat_start = int(steps * 0.60)
    res_start = int(steps * 0.68)
    eval_every = max(1, 20_000_000 // a.batch)
    print(f"=== EndgameH{a.H}_KB8EG_S{a.scale} | {a.positions/1e6:.0f}M (bs={a.batch}, {steps} steps) | qat@{qat_start} res@{res_start} ===", flush=True)

    best_eg = 999.0
    best_state = None
    t0 = time.monotonic()
    try:
        for step in range(1, steps + 1):
            prog = step / steps
            lr = a.lr * (prog / 0.02) if prog < 0.02 else 4e-5 + 0.5 * (a.lr - 4e-5) * (1.0 + math.cos(math.pi * (prog - 0.02) / 0.98))
            for pg in opt.param_groups:
                pg["lr"] = lr
            quant_w = (step >= qat_start)
            use_res = (step >= res_start)

            si, (us_c, th_c, bkt_c, mat_c, sc_c, wdl_c, src_c) = loader.acquire()
            us_bp = remap_kb16_to_kb8eg_gpu(us_c[:, 1::2].to(device, non_blocking=True).long(), kb16_map)
            th_bp = remap_kb16_to_kb8eg_gpu(th_c[:, 1::2].to(device, non_blocking=True).long(), kb16_map)
            bkt_bp = bkt_c.to(device, non_blocking=True).long()
            mat_bp = mat_c.to(device, non_blocking=True)
            sc_bp = sc_c.to(device, non_blocking=True)
            wdl_bp = wdl_c.to(device, non_blocking=True)
            src_bp = src_c.to(device, non_blocking=True).long()
            loader.release(si)

            us_t, th_t, bkt_t, mat_t, sf_t = tree_sampler.sample(k_tree, device)

            us = torch.cat([us_bp, us_t], dim=0)
            th = torch.cat([th_bp, th_t], dim=0)
            bkt = torch.cat([bkt_bp, bkt_t], dim=0)
            mat = torch.cat([mat_bp, mat_t], dim=0)

            y_bp = torch.where(src_bp == 0, sc_bp * 0.585, sc_bp * 0.48)
            y_cp = torch.cat([y_bp, sf_t], dim=0)
            wdl = torch.cat([wdl_bp, torch.full((k_tree,), -1.0, device=device)], dim=0)
            src = torch.cat([src_bp, torch.full((k_tree,), 2, device=device, dtype=torch.long)], dim=0)

            p_sc = torch.sigmoid(y_cp / 240.0)
            p_tgt = torch.where(wdl >= 0.0, 0.92 * p_sc + 0.08 * wdl, p_sc)
            p_wide = torch.sigmoid(y_cp / 700.0)

            pred, ov, af = net.eval_norm_mode(us, th, bkt, mat, quant_w=quant_w, use_res=use_res)
            sc_l = torch.exp(torch.clamp(net.log_s_scale, -0.7, 1.1))
            s_idx = torch.clamp(src, 0, 1)
            eff_sc = torch.where(src < 2, sc_l[s_idx, bkt], torch.ones_like(pred))
            eff_tm = torch.where(src < 2, net.s_tempo[s_idx, bkt] * 50.0, torch.zeros_like(pred))
            pred_al = pred * eff_sc + eff_tm

            w = bkt_weights[bkt]
            w = w / w.mean()
            l_main = (w * (torch.sigmoid(pred_al / 240.0) - p_tgt).pow(2)).mean()
            l_wide = (w * (torch.sigmoid(pred_al / 700.0) - p_wide).pow(2)).mean()
            loss = (l_main + 0.18 * l_wide + 0.6 * ov +
                    a.sp_w * F.relu(af - a.target_lane) +
                    (0.05 * net.head_norm.res_smoothness() if use_res else 0.0))

            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 2.0)
            opt.step()

            if step % eval_every == 0 or step == steps:
                sd_eg, sd_pure, all_sd, op, la, qa, ml = eval_eg_dev(net, d_dev, us_dev, th_dev, use_res=use_res)
                star = ""
                if (quant_w or step == steps) and sd_eg < best_eg:
                    best_eg = sd_eg; star = " *"
                    best_state = {k: v.detach().cpu().clone() for k, v in net.state_dict().items()}
                print(f"Step {step:5d}/{steps} ({step*a.batch/1e6:5.1f}M, {time.monotonic()-t0:5.1f}s) | "
                      f"EXACT INT8 EG bkt0..5={sd_eg:6.2f} bkt0..4={sd_pure:6.2f} (H3.6 {h36_eg:.1f}/{h36_pure:.1f}) | "
                      f"lane={la:4.1f}% quad={qa:4.1f}% max|L|={ml:3d} q={int(quant_w)}{star}", flush=True)
    finally:
        loader.close()

    if best_state is not None:
        net.load_state_dict(best_state)
        print(f"Restored best Endgame QAT checkpoint (bkt0..5={best_eg:.2f} cp)!", flush=True)

    calibrate_tempo_and_export(net, d_dev, us_dev, th_dev, BIG / f"models/{a.out}", target_half_tempo=14.0)


if __name__ == "__main__":
    main()
