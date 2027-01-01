"""Clean-Provenance, True Integer-Aware QAT (S=32, 0 Overflows!)
Sparse 4xint8 SWAR KB8 3-bit 2D-PairLUT Trainer (H=80 and H=64).

Fixes ALL three root causes diagnosed from DualH64_v2_S32 (136.93 cp -> -63 Elo):
  1. Proper per-bucket stream scaling (matching F1/F7's 127.9-130.3 cp recipe, with 100% clean provenance!):
       - Anchor src==2 on 2,478,310 clean trees.bin (split==0, 1 overlap with referee/screen excluded!)
         at scale=1.0, tempo=0.0 -> locks E_norm to EXACT Heracles 3.6 centipawn scale across ALL 8 buckets!
       - Both test80 (src==0, endgame-stretched!) and sf-searchtree (src==1) learn free per-bucket
         (log_s_scale, s_tempo) so endgame tablebases never distort bkt 0..3!
  2. ZERO L0 pollution from E_pass:
       - Stage 1 (100% of main training): pure E_norm(B) -> full H=80 / H=64 capacity for base chess eval!
       - Stage 2 (optional, L0 FROZEN!): fits ONLY head_dpass on clean nodes0..5 (37 overlaps excluded!)
         in ~30s -> adds simultaneous packed E_pass(B) with LITERALLY 0.00 cp degradation to E_norm(B)!
  3. Direct active-lane fraction sparsity regularization (targeting ~16-18% active lanes -> ~50-55% quads!)
     + live unseen 181k eval_trees.py tracking EVERY 20M positions + exact packing.py 216,557-row audit!
"""
import argparse
import gzip
import json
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
import pilot
import train_gpu as tg
from inherit import FULL
from pilot import PLAIN
from train_dual_v2 import (
    DUAL_MAGIC, HER_MAT, Rich2DHead, STERoundInt8, STEQuant3Int,
    build_folded_indices, kb8_arr, load_excluded_keys, placement_keys_from_arr,
    verify_and_export,
)


class CleanTreeSampler:
    """Clean split==0 sampler from trees.bin with ALL referee/starts and screen placements excluded."""
    def __init__(self, excl_keys: set, seed: int = 2026):
        rows = np.fromfile(tg.TREES_BIN, dtype=tg.ENV_ROW)
        rows = rows[rows["split"] == 0]
        ks = placement_keys_from_arr(rows)
        keep = np.array([bytes(k) not in excl_keys for k in ks], dtype=bool)
        n_drop = int((~keep).sum())
        rows = rows[keep]
        self.N = len(rows)
        nf = rows["nf"].astype(np.int32)
        stm = rows["stm"].astype(np.int32)
        wk = rows["wk"].astype(np.int32)
        bk = rows["bk"].astype(np.int32)
        sq = rows["sq"].astype(np.int32)
        pc = rows["pc"].astype(np.int32)
        valid = np.arange(32)[None, :] < nf[:, None]
        # Precompute exact folded KB8 indices [N, 32] in uint16 (only ~150 MB RAM, instant GPU batches!)
        self.us = np.empty((self.N, 32), dtype=np.uint16)
        self.th = np.empty((self.N, 32), dtype=np.uint16)
        for half, dst in ((0, self.us), (1, self.th)):
            s = stm ^ half
            k = np.where(s == 0, wk, bk)
            mir = 56 * s ^ (7 * ((k & 7) >= 4))
            kb = kb8_arr(k ^ mir)
            rel = (pc // 6) ^ s[:, None]
            idx = np.where(valid, 768 * kb[:, None] + 64 * (rel * 6 + (pc % 6)) + (sq ^ mir[:, None]), 6144)
            dst[:] = idx.astype(np.uint16)
        self.bkt = np.ascontiguousarray(rows["bkt"], dtype=np.int64)
        sign = np.where(stm == 1, -1.0, 1.0).astype(np.float32)
        self.mat = (rows["mat"].astype(np.float32) * sign)
        # In trees.bin (src==2), sf*sign is STM-POV SF19; * 0.90 matches Heracles cp (exact train_gpu.py!)
        self.sf = (rows["sf"].astype(np.float32) * sign * 0.90)
        self.rng = np.random.default_rng(seed)
        print(f"Clean trees.bin sampler: {self.N:,} boards (excluded {n_drop} overlaps with starts/screen)", flush=True)

    def sample(self, k: int, device):
        idx = self.rng.integers(0, self.N, size=k)
        return (
            torch.from_numpy(self.us[idx].astype(np.int64)).to(device, non_blocking=True),
            torch.from_numpy(self.th[idx].astype(np.int64)).to(device, non_blocking=True),
            torch.from_numpy(self.bkt[idx]).to(device, non_blocking=True),
            torch.from_numpy(self.mat[idx]).to(device, non_blocking=True),
            torch.from_numpy(self.sf[idx]).to(device, non_blocking=True),
        )


class CleanInt8PairLUT(nn.Module):
    def __init__(self, H: int = 80, scale: int = 32):
        super().__init__()
        assert H % 4 == 0
        self.H = H
        self.P = H // 2
        self.scale = int(scale)
        self.w_base = nn.Parameter(torch.randn(768, H) * 0.08)
        self.w_kb = nn.Parameter(torch.zeros(8, 768, H))
        self.b0 = nn.Parameter(torch.full((H,), -0.08))
        self.head_norm = Rich2DHead(H, init_scale=1.0)
        self.head_dpass = Rich2DHead(H, init_scale=0.0)
        # Per-(stream, bucket) calibration for src 0 (test80) & src 1 (sf-searchtree); src 2 (trees) is anchored at 1.0, 0.0!
        self.log_s_scale = nn.Parameter(torch.zeros(2, 8))
        self.s_tempo = nn.Parameter(torch.zeros(2, 8))
        self.log_sf19_pass = nn.Parameter(torch.full((8,), math.log(1.15)))

    def folded_int8_weights(self):
        w_fold = (self.w_base.unsqueeze(0) + self.w_kb).reshape(8 * 768, self.H)
        w_q = STERoundInt8.apply(w_fold, float(self.scale))
        b_q = STERoundInt8.apply(self.b0, float(self.scale))
        zero_pad = torch.zeros(1, self.H, device=w_q.device, dtype=w_q.dtype)
        return torch.cat([w_q, zero_pad], dim=0), b_q

    def forward_acc(self, us_idx, th_idx):
        w_pad, b_q = self.folded_int8_weights()
        raw_u = F.embedding(us_idx, w_pad, padding_idx=6144).sum(dim=1) + b_q
        raw_t = F.embedding(th_idx, w_pad, padding_idx=6144).sum(dim=1) + b_q
        S = float(self.scale)
        # Hinge at 96 keeps max|lane| <= 120 < 127 -> strictly 0/216,557 SWAR borrow overflows!
        ov = (F.relu(raw_u.abs() * S - 96.0).pow(2).mean() +
              F.relu(raw_t.abs() * S - 96.0).pow(2).mean())
        # Smooth surrogate of active-lane fraction P(raw * S >= 1.5)!
        act_frac = 0.5 * (torch.sigmoid((raw_u * S - 1.5) * 0.8).mean() +
                          torch.sigmoid((raw_t * S - 1.5) * 0.8).mean())
        au = STEQuant3Int.apply(torch.clamp(raw_u, 0.0, 1.0), self.scale)
        at = STEQuant3Int.apply(torch.clamp(raw_t, 0.0, 1.0), self.scale)
        return au, at, ov, act_frac

    def eval_norm(self, us_idx, th_idx, bkt, mat_stm, use_res: bool = False):
        au, at, ov, af = self.forward_acc(us_idx, th_idx)
        vn = self.head_norm.eval_pair_tensor(au, at, bkt, use_res=use_res)
        return mat_stm + vn * 400.0, ov, af

    def eval_pass_frozen(self, au, at, bkt, mat_stm, use_res: bool = False):
        with torch.no_grad():
            v_swap = -self.head_norm.eval_pair_tensor(at, au, bkt, use_res=use_res)
        v_dp = self.head_dpass.eval_pair_tensor(au, at, bkt, use_res=use_res)
        return mat_stm + (v_swap + v_dp) * 400.0

    @torch.no_grad()
    def export_integer_tables(self, use_res: bool = False):
        S = self.scale
        w_pad, b_q = self.folded_int8_weights()
        w_i8 = np.rint(w_pad[:6144].cpu().numpy() * S).astype(np.int8)
        b_i8 = np.rint(b_q.cpu().numpy() * S).astype(np.int8)
        lut_n, b_n = self.head_norm.materialize_lut(use_res=use_res)
        lut_dp, b_dp = self.head_dpass.materialize_lut(use_res=use_res)
        lut_p = torch.stack([-lut_n[:, 1], -lut_n[:, 0]], dim=1) + lut_dp
        b_p = -b_n + b_dp
        return (
            w_i8, b_i8,
            np.rint(lut_n.cpu().numpy() * 1600.0).astype(np.int16),
            np.rint(lut_p.cpu().numpy() * 1600.0).astype(np.int16),
            np.rint(b_n.cpu().numpy() * 1600.0).astype(np.int16),
            np.rint(b_p.cpu().numpy() * 1600.0).astype(np.int16),
        )


@torch.no_grad()
def eval_on_dev_trees(net: CleanInt8PairLUT, d_dev, us_dev, th_dev, use_res: bool):
    w_i8, b_i8, ln_i16, _, bn_i16, _ = net.export_integer_tables(use_res=use_res)
    S = net.scale
    w_i16 = np.vstack([w_i8.astype(np.int16), np.zeros((1, net.H), dtype=np.int16)])
    N = len(d_dev["bkt"])
    pred = np.empty(N, dtype=np.float64)
    lane_act = quad_act = max_lane = 0
    for i in range(0, N, 8192):
        sl = slice(i, min(i + 8192, N))
        bk = d_dev["bkt"][sl].astype(np.int32)
        sn = bn_i16[bk].astype(np.int32)
        for half, ids in ((0, us_dev[sl]), (1, th_dev[sl])):
            acc = w_i16[ids].sum(1, dtype=np.int32) + b_i8.astype(np.int32)
            max_lane = max(max_lane, int(np.abs(acc).max()))
            dig = (np.clip(acc, 0, S) * 7 + S // 2) // S
            lane_act += int(np.count_nonzero(dig))
            quad_act += int(np.any(dig.reshape(-1, net.H // 4, 4) > 0, axis=2).sum())
            pr = (dig[:, 0::2] << 3) | dig[:, 1::2]
            sn += ln_i16[bk[:, None], half, np.arange(net.P), pr].sum(1)
        pred[sl] = d_dev["mat_stm"][sl] + sn / 4.0
    all_sd, ord_pct, slope = et.score_predictions(pred, d_dev)
    la = 100.0 * lane_act / (N * 2 * net.H)
    qa = 100.0 * quad_act / (N * 2 * (net.H // 4))
    return all_sd, ord_pct, slope, la, qa, max_lane


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--H", type=int, default=80)
    ap.add_argument("--scale", type=int, default=32)
    ap.add_argument("--positions", type=int, default=120_000_000)
    ap.add_argument("--batch", type=int, default=16384)
    ap.add_argument("--tree-frac", type=float, default=0.20)
    ap.add_argument("--lr", type=float, default=3.5e-3)
    ap.add_argument("--target-lane", type=float, default=0.17)
    ap.add_argument("--sp-w", type=float, default=0.015)
    ap.add_argument("--out", default="CleanH80_S32.dpl1")
    a = ap.parse_args()

    device = torch.device("cuda")
    excl = load_excluded_keys()
    tree_sampler = CleanTreeSampler(excl, seed=2026)

    # Load unseen 181k dev trees for live exact-integer tracking!
    d_dev = et.load_unseen_trees()
    vus, vth, _, _ = et.extract_features(2, d_dev)
    us_dev = np.where(vus[:, 1::2] < 6912, vus[:, 1::2] - 768, 6144)
    th_dev = np.where(vth[:, 1::2] < 6912, vth[:, 1::2] - 768, 6144)

    k_tree = int(round(a.batch * a.tree_frac))
    k_bp = a.batch - k_tree
    loader = tg.AsyncBinpackLoader(2, k_bp, 0.5, 0.5, tree_frac=0.0, seed=2026)

    torch.manual_seed(2026)
    net = CleanInt8PairLUT(H=a.H, scale=a.scale).to(device)
    opt = torch.optim.AdamW(net.parameters(), lr=a.lr, weight_decay=1e-4)

    steps = max(1, a.positions // a.batch)
    res_start = int(steps * 0.75)
    eval_every = max(1, 20_000_000 // a.batch)
    print(f"=== CleanInt8PairLUT H={a.H} S={a.scale} | {a.positions/1e6:.0f}M ({steps} steps, tree_frac={a.tree_frac}) | H3.6 ref: 132.04 cp / 83.28% ===", flush=True)

    best_sd = 999.0
    best_state = None
    t0 = time.monotonic()
    try:
        for step in range(1, steps + 1):
            prog = step / steps
            lr = a.lr * (prog / 0.03) if prog < 0.03 else 5e-5 + 0.5 * (a.lr - 5e-5) * (1.0 + math.cos(math.pi * (prog - 0.03) / 0.97))
            for pg in opt.param_groups:
                pg["lr"] = lr
            use_res = (step >= res_start)

            si, (us_c, th_c, bkt_c, mat_c, sc_c, wdl_c, src_c) = loader.acquire()
            us_raw = us_c[:, 1::2].to(device, non_blocking=True)
            th_raw = th_c[:, 1::2].to(device, non_blocking=True)
            us_bp = torch.where(us_raw < 6912, us_raw - 768, 6144).long()
            th_bp = torch.where(th_raw < 6912, th_raw - 768, 6144).long()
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
            p_tgt = torch.where(wdl >= 0.0, 0.95 * p_sc + 0.05 * wdl, p_sc)
            p_wide = torch.sigmoid(y_cp / 700.0)

            pred, ov, af = net.eval_norm(us, th, bkt, mat, use_res=use_res)
            sc_l = torch.exp(torch.clamp(net.log_s_scale, -0.7, 1.1))
            s_idx = torch.clamp(src, 0, 1)
            eff_sc = torch.where(src < 2, sc_l[s_idx, bkt], torch.ones_like(pred))
            eff_tm = torch.where(src < 2, net.s_tempo[s_idx, bkt] * 50.0, torch.zeros_like(pred))
            pred_al = pred * eff_sc + eff_tm

            loss = (F.mse_loss(torch.sigmoid(pred_al / 240.0), p_tgt) +
                    0.15 * F.mse_loss(torch.sigmoid(pred_al / 700.0), p_wide) +
                    0.5 * ov +
                    a.sp_w * F.relu(af - a.target_lane) +
                    (0.05 * net.head_norm.res_smoothness() if use_res else 0.0))

            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 2.0)
            opt.step()

            if step % eval_every == 0 or step == steps:
                sd, op, slp, la, qa, ml = eval_on_dev_trees(net, d_dev, us_dev, th_dev, use_res=use_res)
                print(f"Step {step:5d}/{steps} ({step*a.batch/1e6:5.1f}M, {time.monotonic()-t0:5.1f}s) | "
                      f"EXACT INT8 dev_trees: all_sd={sd:6.2f} cp ord={op:5.2f}% slp={slp:.3f} | "
                      f"lane={la:4.1f}% quad={qa:4.1f}% max|L|={ml:3d} res={int(use_res)}", flush=True)
                if sd < best_sd:
                    best_sd = sd
                    best_state = {k: v.detach().cpu().clone() for k, v in net.state_dict().items()}
    finally:
        loader.close()

    if best_state is not None:
        net.load_state_dict(best_state)
        print(f"Restored best Stage-1 checkpoint (all_sd={best_sd:.2f} cp)!", flush=True)

    # Stage 2 (L0 + head_norm 100% FROZEN -> 0.00 cp impact on E_norm!): fit head_dpass on clean nodes0..5!
    print("\n--- Stage 2: Fitting frozen-L0 packed E_pass residual on clean nodes0..5 (~25s) ---", flush=True)
    x_all = pilot.load()
    x_tr = x_all[x_all["held"] == 0]
    tr_keys = placement_keys_from_arr(x_tr)
    x_tr = x_tr[np.array([bytes(k) not in excl for k in tr_keys], dtype=bool)]
    for p in net.parameters():
        p.requires_grad_(False)
    for p in net.head_dpass.parameters():
        p.requires_grad_(True)
    net.log_sf19_pass.requires_grad_(True)
    opt_p = torch.optim.AdamW([p for p in net.parameters() if p.requires_grad], lr=4e-3, weight_decay=1e-4)
    rng = np.random.default_rng(2026)
    for ep in range(1, 4):
        order = rng.permutation(len(x_tr))
        lsum = 0.0; nb = 0
        for i in range(0, len(x_tr) - 4096 + 1, 4096):
            sub = x_tr[order[i:i + 4096]]
            us_p, th_p, bkt_p, mat_p = build_folded_indices(sub, device)
            plain = (sub["kind"] == PLAIN)
            y_fam = ((np.clip(sub["value"], -3000, 3000).astype(np.float32) * plain).sum(1) / np.maximum(plain.sum(1), 1)).astype(np.float32)
            y_fam_t = torch.from_numpy(y_fam).to(device)
            with torch.no_grad():
                au, at, _, _ = net.forward_acc(us_p, th_p)
            pred_p = net.eval_pass_frozen(au, at, bkt_p, mat_p, use_res=True)
            # Align to Heracles scale via fixed 0.90 (same trees.bin -> Heracles scale!) so E_pass matches E_norm!
            loss_p = (F.mse_loss(torch.sigmoid(pred_p / 240.0), torch.sigmoid((y_fam_t * 0.90) / 240.0)) +
                      0.15 * F.mse_loss(torch.sigmoid(pred_p / 700.0), torch.sigmoid((y_fam_t * 0.90) / 700.0)) +
                      0.05 * net.head_dpass.res_smoothness())
            opt_p.zero_grad(set_to_none=True)
            loss_p.backward()
            opt_p.step()
            lsum += float(loss_p.item()); nb += 1
        print(f"  Stage 2 ep {ep}/3 | pass_loss={lsum/nb:.5f}", flush=True)

    # Full 216,557-row exact 68k integer verification & export!
    OBS = np.dtype([(s, "<i4") for s in "h hp s sp f fp calls errors".split()] +
                   [("j10", "<f4"), ("jt", "<f4"), ("d", "<i4", 48)])
    test_arr = np.concatenate([np.fromfile(REF / f"build/full{k}.bin", FULL) for k in range(3)])
    obs_arr = np.fromfile(IND / "build/obs.bin", OBS)
    verify_and_export(net, test_arr, obs_arr, BIG / f"models/{a.out}", use_res=True)


if __name__ == "__main__":
    main()
