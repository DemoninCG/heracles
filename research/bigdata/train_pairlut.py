"""Faster-Than-3.6 Architecture: 2D Bilinear Paired-Lane RAM LUTs (2D-PairLUT).

Uses 448 KiB of the newly freed 4 MiB RAM to fuse each adjacent pair of 4-bit quantized L1 lanes
(q_{2i}, q_{2i+1}) in [0..15]^2 into ONE 256-entry 16-bit RAM lookup table T[bkt][view][pair][q0*16+q1]:
  - HALF as many readout lookups as Heracles 3.6 (112 vs 224) -> ~10-12% faster (~+20-25 free Elo!)
  - Adds 112 pairwise cross-feature interactions w_xy * q_{2i} * q_{2i+1} at ZERO extra clocks!
  - Only +12 KiB on floppy (8*2*56*1 bytes for w_xy; tables expanded in RAM at boot).
"""
import argparse
import math
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

import eval_trees as et
import train_gpu as tg

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"


class STEQuantN(torch.autograd.Function):
    @staticmethod
    def forward(ctx, x, levels: int):
        s = float(levels - 1)
        return torch.round(x * s) * (1.0 / s)

    @staticmethod
    def backward(ctx, grad_output):
        return grad_output, None


class PairLUTNet(nn.Module):
    def __init__(self, feat_mode: int, feat_dim: int, H: int = 112, q4: bool = True,
                 levels: int = 16, rich2d: bool = False):
        super().__init__()
        assert H % 2 == 0
        self.feat_mode = feat_mode
        self.feat_dim = feat_dim
        self.H = H
        self.q4 = q4
        self.levels = levels
        self.rich2d = rich2d
        self.emb = nn.EmbeddingBag(feat_dim + 1, H, mode="sum", padding_idx=feat_dim)
        self.b0 = nn.Parameter(torch.zeros(H))
        # Exact 3-basis univariate terms + 2D nonlinear interactions!
        # ALL collapsed into ONE (levels x levels) RAM lookup table per pair on 68000 (ZERO extra clocks)!
        self.w1 = nn.Parameter(torch.zeros(8, 2, H))
        self.u1 = nn.Parameter(torch.zeros(8, 2, H))
        self.h1 = nn.Parameter(torch.zeros(8, 2, H))
        self.w_xy = nn.Parameter(torch.zeros(8, 2, H // 2))
        self.w_min = nn.Parameter(torch.zeros(8, 2, H // 2))
        if rich2d:
            self.w_max = nn.Parameter(torch.zeros(8, 2, H // 2))
            self.w_dif = nn.Parameter(torch.zeros(8, 2, H // 2))
            self.w_sum = nn.Parameter(torch.zeros(8, 2, H // 2))
            self.w_hxy = nn.Parameter(torch.zeros(8, 2, H // 2))
        self.b1 = nn.Parameter(torch.zeros(8))
        self.log_s_scale = nn.Parameter(torch.zeros(2, 8))
        self.s_tempo = nn.Parameter(torch.zeros(2, 8))

        with torch.no_grad():
            self.emb.weight.zero_()
            self.emb.weight[:min(768, feat_dim)].normal_(0.0, 0.10)
            s1 = 0.05 / math.sqrt(H)
            self.w1.normal_(0.0, s1)
            self.u1.normal_(0.0, s1)

    def load_x1_warmstart(self, path: Path):
        with open(path, "rb") as f:
            hdr = np.fromfile(f, dtype=np.int32, count=8)
            _, _, _, H0, in0, _, _, _ = hdr
            assert H0 == 112 and in0 == 768
            w0 = np.fromfile(f, dtype=np.float32, count=in0 * H0).reshape(in0, H0)
            b0 = np.fromfile(f, dtype=np.float32, count=256)[:H0]
            w1 = np.fromfile(f, dtype=np.float32, count=8 * 2 * 256).reshape(8, 2, 256)[:, :, :H0]
            u1 = np.fromfile(f, dtype=np.float32, count=8 * 2 * 256).reshape(8, 2, 256)[:, :, :H0]
            h1 = np.fromfile(f, dtype=np.float32, count=8 * 2 * 256).reshape(8, 2, 256)[:, :, :H0]
            b1 = np.fromfile(f, dtype=np.float32, count=8)
        k = min(H0, self.H)
        with torch.no_grad():
            self.emb.weight[:768, :k].copy_(torch.from_numpy(w0[:, :k]))
            self.b0[:k].copy_(torch.from_numpy(b0[:k]))
            self.w1[:, :, :k].copy_(torch.from_numpy(w1[:, :, :k]))
            self.u1[:, :, :k].copy_(torch.from_numpy(u1[:, :, :k]))
            self.h1[:, :, :k].copy_(torch.from_numpy(h1[:, :, :k]))
            self.b1.copy_(torch.from_numpy(b1))

    def forward(self, us_idx, th_idx, bkt, mat_stm):
        raw_u = self.emb(us_idx) + self.b0
        raw_t = self.emb(th_idx) + self.b0
        au = torch.clamp(raw_u, 0.0, 1.0)
        at = torch.clamp(raw_t, 0.0, 1.0)
        if self.q4:
            au = STEQuantN.apply(au, self.levels)
            at = STEQuantN.apply(at, self.levels)
        hu, ht = F.relu(au - 0.5), F.relu(at - 0.5)
        w1_b, u1_b, h1_b = self.w1[bkt], self.u1[bkt], self.h1[bkt]
        o = self.b1[bkt] + (
            w1_b[:, 0] * (au * au) + w1_b[:, 1] * (at * at)
            + u1_b[:, 0] * au + u1_b[:, 1] * at
            + h1_b[:, 0] * (hu * hu) + h1_b[:, 1] * (ht * ht)
        ).sum(dim=1)
        # 2D paired interactions (adjacent pairs (2i, 2i+1) already packed in one 68k word!)
        au0, au1 = au[:, 0::2], au[:, 1::2]
        at0, at1 = at[:, 0::2], at[:, 1::2]
        wxy = self.w_xy[bkt]
        wmn = self.w_min[bkt]
        o = o + (
            wxy[:, 0] * (au0 * au1) + wxy[:, 1] * (at0 * at1)
            + wmn[:, 0] * torch.minimum(au0, au1) + wmn[:, 1] * torch.minimum(at0, at1)
        ).sum(dim=1)
        if self.rich2d:
            wmx, wdf, wsm, whx = self.w_max[bkt], self.w_dif[bkt], self.w_sum[bkt], self.w_hxy[bkt]
            su = F.relu(au0 + au1 - 1.0); st = F.relu(at0 + at1 - 1.0)
            hu0, hu1 = hu[:, 0::2], hu[:, 1::2]; ht0, ht1 = ht[:, 0::2], ht[:, 1::2]
            o = o + (
                wmx[:, 0] * torch.maximum(au0, au1) + wmx[:, 1] * torch.maximum(at0, at1)
                + wdf[:, 0] * (au0 - au1).pow(2) + wdf[:, 1] * (at0 - at1).pow(2)
                + wsm[:, 0] * (su * su) + wsm[:, 1] * (st * st)
                + whx[:, 0] * (hu0 * hu1) + whx[:, 1] * (ht0 * ht1)
            ).sum(dim=1)
        return mat_stm + o * 400.0, au, at, raw_u, raw_t


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--name", default="F1_2DPairLUT_KB8_H112")
    p.add_argument("--feat", choices=["plain", "kb8"], default="kb8")
    p.add_argument("--H", type=int, default=112)
    p.add_argument("--levels", type=int, default=16, help="Quantization levels (16=4-bit, 8=3-bit)")
    p.add_argument("--rich2d", action="store_true", help="6-basis rich 2D pair interaction (free in RAM LUT)")
    p.add_argument("--positions", type=int, default=80_000_000)
    p.add_argument("--batch", type=int, default=16384)
    p.add_argument("--lr", type=float, default=2.5e-3)
    p.add_argument("--lr-min", type=float, default=5e-5)
    p.add_argument("--tree-frac", type=float, default=0.20)
    p.add_argument("--int8-bound", type=float, default=0.0, help=">0: soft-clamp raw accumulator inside [-B,+B] for 4x int8 SIMD (e.g. 2.6)")
    p.add_argument("--eval-every", type=int, default=20_000_000)
    args = p.parse_args()

    device = torch.device("cuda")
    fm = tg.FEAT_MAP[args.feat]
    d = et.load_unseen_trees()
    vus, vth, fdim, _ = et.extract_features(fm, d)
    vt = (torch.from_numpy(vus), torch.from_numpy(vth), torch.from_numpy(d["bkt"]), torch.from_numpy(d["mat_stm"]))

    model = PairLUTNet(fm, fdim, args.H, q4=True, levels=args.levels, rich2d=args.rich2d).to(device)
    model.load_x1_warmstart(tg.X1_ENVNET)
    print(f"=== {args.name} | feat={args.feat}({fdim}) H={args.H} {args.levels}-lv rich2d={args.rich2d} | params={sum(p.numel() for p in model.parameters()):,} ===", flush=True)

    opt = torch.optim.AdamW([
        {"params": [model.emb.weight], "weight_decay": 0.0},
        {"params": [p for n, p in model.named_parameters() if n != "emb.weight"], "weight_decay": 1e-4},
    ], lr=args.lr)
    loader = tg.AsyncBinpackLoader(fm, args.batch, 0.5, 0.5, tree_frac=args.tree_frac, twic_only=True, seed=42)
    steps = max(1, args.positions // args.batch)
    ev = max(1, args.eval_every // args.batch)
    base_n = min(768, fdim)
    best_sd = 1e9
    t0 = time.perf_counter()

    try:
        for step in range(1, steps + 1):
            prog = step / steps
            lr = args.lr * (prog / 0.02) if prog < 0.02 else args.lr_min + 0.5 * (args.lr - args.lr_min) * (1 + math.cos(math.pi * (prog - 0.02) / 0.98))
            for pg in opt.param_groups:
                pg["lr"] = lr
            si, (us_c, th_c, bkt_c, mat_c, sc_c, wdl_c, src_c) = loader.acquire()
            us = us_c.to(device); th = th_c.to(device); bkt = bkt_c.to(device).long()
            mat = mat_c.to(device); sc = sc_c.to(device); wdl = wdl_c.to(device); src = src_c.to(device)
            loader.release(si)

            y_cp = torch.where(src == 0, sc * 0.585, torch.where(src == 1, sc * 0.48, sc))
            p_sc = torch.sigmoid(y_cp / 240.0)
            p_tgt = torch.where(wdl >= 0.0, 0.95 * p_sc + 0.05 * wdl, p_sc)
            p_wide = torch.sigmoid(y_cp / 700.0)

            opt.zero_grad(set_to_none=True)
            pred_cp, _, _, raw_u, raw_t = model(us, th, bkt, mat)
            sc_l = torch.exp(torch.clamp(model.log_s_scale, -0.7, 1.1))
            s_idx = torch.clamp(src.long(), 0, 1)
            pred_al = pred_cp * torch.where(src < 2, sc_l[s_idx, bkt], torch.ones_like(pred_cp)) + torch.where(src < 2, model.s_tempo[s_idx, bkt] * 50.0, torch.zeros_like(pred_cp))
            loss = F.mse_loss(torch.sigmoid(pred_al / 240.0), p_tgt) + 0.15 * F.mse_loss(torch.sigmoid(pred_al / 700.0), p_wide)
            if args.int8_bound > 0.0:
                B = args.int8_bound
                loss = loss + 0.01 * (
                    F.relu(raw_u.abs() - B).pow(2).mean() + F.relu(raw_t.abs() - B).pow(2).mean()
                )
            loss.backward()
            opt.step()
            with torch.no_grad():
                model.emb.weight[:base_n].mul_(1.0 - lr * 1e-4)
                if fdim > base_n:
                    model.emb.weight[base_n:fdim].mul_(1.0 - lr * 4e-4)
                model.emb.weight[fdim].zero_()

            if step % ev == 0 or step == steps:
                model.eval()
                N = len(vt[2]); preds = np.empty(N, np.float32); act = 0.0; max_abs = 0.0
                with torch.no_grad():
                    for i in range(0, N, 32768):
                        j = min(N, i + 32768)
                        out, au, at, ru, rt = model(vt[0][i:j].to(device), vt[1][i:j].to(device), vt[2][i:j].to(device).long(), vt[3][i:j].to(device))
                        preds[i:j] = out.cpu().numpy()
                        act += float((au > 0).float().sum().item() + (at > 0).float().sum().item())
                        max_abs = max(max_abs, float(ru.abs().max().item()), float(rt.abs().max().item()))
                model.train()
                sd, ord_, sl = et.score_predictions(preds, d, "sf19")
                (q, _), (t, _) = et.score_quiet_tactical(preds, d)
                pos_m = step * args.batch / 1e6
                star = ""
                if sd < best_sd:
                    best_sd = sd; star = " *"
                    torch.save({"args": vars(args), "state_dict": model.state_dict(), "unseen_sd": sd}, BIG / f"models/{args.name}.pt")
                print(f"  step {step:5d} ({pos_m:5.1f}M) | loss={loss.item():.5f} | all={sd:5.1f} q={q:5.1f} t={t:5.1f} "
                      f"ord={ord_:5.2f}% sl={sl:.3f} act={100*act/(N*2*args.H):4.1f}% maxR={max_abs:.2f} | {pos_m/(time.perf_counter()-t0):.2f}M/s{star}", flush=True)
    finally:
        loader.close()
    print(f"BEST {args.name}: all_sd={best_sd:.2f}", flush=True)


if __name__ == "__main__":
    main()
