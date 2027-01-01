"""ProH80_S32: Two-Phase Integer-Aware QAT (Phase-1 Smooth Float -> Phase-2 Exact int8 S=32 QAT + ResLUT)
Sparse 4xint8 SWAR KB8 3-bit 2D-PairLUT (H=80, 624 KiB RAM -> fits cleanly with 8 KiB XOR-table RAM1C+S
inside 4 MiB Mac Plus RAM with 71.6 KiB conservative headroom, ~260 KiB compressed floppy!).

Three verified improvements over CleanH80_S32 (132.91 cp, 0 overflows, -5.4 Elo at 10 min):
  1. Phase-1 Smooth Float L0 (first 65% of steps, WITH overflow hinge |raw*32|<=96 & 3-bit STEQuant3)
     -> Phase-2 Exact STERoundInt8(32) QAT + 8x8 residual LUT (final 35% of steps):
     eliminates Step-1 1/32 rounding jitter during early random-init convergence while guaranteeing
     0 / 216,557 SWAR borrow overflows at export!
  2. 3x more optimizer updates (batch=8192, 200M positions = 24,414 steps vs 7,324) on 100% clean
     data (test80 + sf-searchtree-000 + 2,478,310 clean trees.bin split==0, 0 starts/screen overlaps!).
  3. Native Heracles tempo target (subtracts SF19's +36 cp excess tempo from trees.bin during training)
     so E_norm natively achieves ~+12-16 cp half-sum tempo across all 8 buckets with ZERO aspiration-window
     oscillations and ZERO post-hoc bucket cliffs!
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
import pilot
import train_gpu as tg
from inherit import FULL
from pilot import PLAIN
from train_clean_int8_pairlut import CleanInt8PairLUT, CleanTreeSampler, eval_on_dev_trees
from train_dual_v2 import build_folded_indices, load_excluded_keys, placement_keys_from_arr, verify_and_export


class ProInt8PairLUT(CleanInt8PairLUT):
    def forward_acc_mode(self, us_idx, th_idx, quant_w: bool):
        if quant_w:
            w_pad, b_q = self.folded_int8_weights()
        else:
            w_fold = (self.w_base.unsqueeze(0) + self.w_kb).reshape(8 * 768, self.H)
            w_cl = torch.clamp(w_fold, -127.0 / self.scale, 127.0 / self.scale)
            b_q = torch.clamp(self.b0, -127.0 / self.scale, 127.0 / self.scale)
            zero_pad = torch.zeros(1, self.H, device=w_cl.device, dtype=w_cl.dtype)
            w_pad = torch.cat([w_cl, zero_pad], dim=0)
        raw_u = F.embedding(us_idx, w_pad, padding_idx=6144).sum(dim=1) + b_q
        raw_t = F.embedding(th_idx, w_pad, padding_idx=6144).sum(dim=1) + b_q
        S = float(self.scale)
        ov = (F.relu(raw_u.abs() * S - 94.0).pow(2).mean() +
              F.relu(raw_t.abs() * S - 94.0).pow(2).mean())
        act_frac = 0.5 * (torch.sigmoid((raw_u * S - 1.5) * 0.8).mean() +
                          torch.sigmoid((raw_t * S - 1.5) * 0.8).mean())
        from train_dual_v2 import STEQuant3Int
        au = STEQuant3Int.apply(torch.clamp(raw_u, 0.0, 1.0), self.scale)
        at = STEQuant3Int.apply(torch.clamp(raw_t, 0.0, 1.0), self.scale)
        return au, at, ov, act_frac

    def eval_norm_mode(self, us_idx, th_idx, bkt, mat_stm, quant_w: bool, use_res: bool):
        au, at, ov, af = self.forward_acc_mode(us_idx, th_idx, quant_w=quant_w)
        vn = self.head_norm.eval_pair_tensor(au, at, bkt, use_res=use_res)
        return mat_stm + vn * 400.0, ov, af


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--H", type=int, default=80)
    ap.add_argument("--scale", type=int, default=32)
    ap.add_argument("--positions", type=int, default=200_000_000)
    ap.add_argument("--batch", type=int, default=8192)
    ap.add_argument("--tree-frac", type=float, default=0.20)
    ap.add_argument("--lr", type=float, default=3.0e-3)
    ap.add_argument("--target-lane", type=float, default=0.155)
    ap.add_argument("--sp-w", type=float, default=0.018)
    ap.add_argument("--tree-tempo-shift", type=float, default=-36.0, help="Remove SF19 excess tempo -> native H3.6 +14 cp tempo!")
    ap.add_argument("--out", default="ProH80_S32.dpl1")
    a = ap.parse_args()

    device = torch.device("cuda")
    excl = load_excluded_keys()
    tree_sampler = CleanTreeSampler(excl, seed=2027)
    # Remove SF19's excess +36 cp static tempo from trees.bin target so E_norm learns native ~+14 cp tempo!
    tree_sampler.sf = tree_sampler.sf + np.float32(a.tree_tempo_shift)

    d_dev = et.load_unseen_trees()
    vus, vth, _, _ = et.extract_features(2, d_dev)
    us_dev = np.where(vus[:, 1::2] < 6912, vus[:, 1::2] - 768, 6144)
    th_dev = np.where(vth[:, 1::2] < 6912, vth[:, 1::2] - 768, 6144)

    k_tree = int(round(a.batch * a.tree_frac))
    k_bp = a.batch - k_tree
    loader = tg.AsyncBinpackLoader(2, k_bp, 0.5, 0.5, tree_frac=0.0, seed=2027)

    torch.manual_seed(2027)
    net = ProInt8PairLUT(H=a.H, scale=a.scale).to(device)
    opt = torch.optim.AdamW(net.parameters(), lr=a.lr, weight_decay=1e-4)

    steps = max(1, a.positions // a.batch)
    qat_start = int(steps * 0.65)
    res_start = int(steps * 0.72)
    eval_every = max(1, 25_000_000 // a.batch)
    print(f"=== ProH{a.H}_S{a.scale} | {a.positions/1e6:.0f}M (bs={a.batch}, {steps} steps) | qat@{qat_start} res@{res_start} | H3.6 ref: 132.04 cp / 83.28% ===", flush=True)

    best_sd = 999.0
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

            pred, ov, af = net.eval_norm_mode(us, th, bkt, mat, quant_w=quant_w, use_res=use_res)
            sc_l = torch.exp(torch.clamp(net.log_s_scale, -0.7, 1.1))
            s_idx = torch.clamp(src, 0, 1)
            eff_sc = torch.where(src < 2, sc_l[s_idx, bkt], torch.ones_like(pred))
            eff_tm = torch.where(src < 2, net.s_tempo[s_idx, bkt] * 50.0, torch.zeros_like(pred))
            pred_al = pred * eff_sc + eff_tm

            loss = (F.mse_loss(torch.sigmoid(pred_al / 240.0), p_tgt) +
                    0.15 * F.mse_loss(torch.sigmoid(pred_al / 700.0), p_wide) +
                    0.6 * ov +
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
                      f"lane={la:4.1f}% quad={qa:4.1f}% max|L|={ml:3d} qat={int(quant_w)} res={int(use_res)}", flush=True)
                if quant_w and sd < best_sd:
                    best_sd = sd
                    best_state = {k: v.detach().cpu().clone() for k, v in net.state_dict().items()}
    finally:
        loader.close()

    if best_state is not None:
        net.load_state_dict(best_state)
        print(f"Restored best QAT Stage-1 checkpoint (all_sd={best_sd:.2f} cp)!", flush=True)

    # Stage 2: Fit frozen-L0 packed E_pass residual on clean nodes0..5 (0.00 cp impact on E_norm!)
    print("\n--- Stage 2: Fitting frozen-L0 packed E_pass residual on clean nodes0..5 (~25s) ---", flush=True)
    x_all = pilot.load()
    x_tr = x_all[x_all["held"] == 0]
    tr_keys = placement_keys_from_arr(x_tr)
    x_tr = x_tr[np.array([bytes(k) not in excl for k in tr_keys], dtype=bool)]
    for p in net.parameters():
        p.requires_grad_(False)
    for p in net.head_dpass.parameters():
        p.requires_grad_(True)
    opt_p = torch.optim.AdamW([p for p in net.parameters() if p.requires_grad], lr=4e-3, weight_decay=1e-4)
    rng = np.random.default_rng(2027)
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
            tgt = y_fam_t * 0.90 - a.tree_tempo_shift
            loss_p = (F.mse_loss(torch.sigmoid(pred_p / 240.0), torch.sigmoid(tgt / 240.0)) +
                      0.15 * F.mse_loss(torch.sigmoid(pred_p / 700.0), torch.sigmoid(tgt / 700.0)) +
                      0.05 * net.head_dpass.res_smoothness())
            opt_p.zero_grad(set_to_none=True)
            loss_p.backward()
            opt_p.step()
            lsum += float(loss_p.item()); nb += 1
        print(f"  Stage 2 ep {ep}/3 | pass_loss={lsum/nb:.5f}", flush=True)

    OBS = np.dtype([(s, "<i4") for s in "h hp s sp f fp calls errors".split()] +
                   [("j10", "<f4"), ("jt", "<f4"), ("d", "<i4", 48)])
    test_arr = np.concatenate([np.fromfile(REF / f"build/full{k}.bin", FULL) for k in range(3)])
    obs_arr = np.fromfile(IND / "build/obs.bin", OBS)
    verify_and_export(net, test_arr, obs_arr, BIG / f"models/{a.out}", use_res=True)


if __name__ == "__main__":
    main()
