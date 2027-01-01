"""Novel 68000-Native Track B Experiment: Cached Deep Pawn+King Residual Sub-Evaluator (PK_Cache).

On a 68000 Mac Plus, a 16,384-entry Pawn+King hash table (256 KiB RAM) achieves ~97-99% hit rate
inside search trees, making a deep nonlinear Pawn+King network cost <1.5% total CPU time (~-3 Elo).

This script trains a deep nonlinear Pawn+King sub-network (8 king buckets x pawns + enemy king
-> H=128 -> Pairwise + 8-bucket L2(32) -> L3(16) -> residual_cp) directly on top of FROZEN
Heracles 3.6 (x1_check.envnet), using both:
  - 50% big-data (test80 + sf-searchtree-000) + 50% TWIC SF19 (or configurable mix)
  - Exact evaluation on all 181,252 unseen dev search-tree boards (boards.txt.gz):
    measures how much `H3.6 + PK_Cache` reduces static_sd, quiet_sd, tact_sd, and order%!
"""
import argparse
import ctypes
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


class FrozenH36(nn.Module):
    """Exact GPU replica of shipped Heracles 3.6 (x1_check_cal.envnet or x1_check.envnet)."""

    def __init__(self, envnet_path: Path):
        super().__init__()
        with open(envnet_path, "rb") as f:
            hdr = np.fromfile(f, dtype=np.int32, count=8)
            _, _, _, H, in_dim, _, _, _ = hdr
            assert H == 112 and in_dim == 768
            w0 = np.fromfile(f, dtype=np.float32, count=in_dim * H).reshape(in_dim, H)
            b0 = np.fromfile(f, dtype=np.float32, count=256)[:H]
            w1 = np.fromfile(f, dtype=np.float32, count=8 * 2 * 256).reshape(8, 2, 256)[:, :, :H]
            u1 = np.fromfile(f, dtype=np.float32, count=8 * 2 * 256).reshape(8, 2, 256)[:, :, :H]
            h1 = np.fromfile(f, dtype=np.float32, count=8 * 2 * 256).reshape(8, 2, 256)[:, :, :H]
            b1 = np.fromfile(f, dtype=np.float32, count=8)
            skip = (2 * 256 * 16) + 16 + (8 * 32) + (8 * 32 * 16) + (8 * 16) + (8 * 32)
            f.seek(skip * 4, 1)
            cg = np.fromfile(f, dtype=np.float32, count=8)
            ct = np.fromfile(f, dtype=np.float32, count=8)
        w0_pad = np.vstack([w0, np.zeros((1, H), dtype=np.float32)])
        self.register_buffer("w0", torch.from_numpy(w0_pad))
        self.register_buffer("b0", torch.from_numpy(b0))
        self.register_buffer("w1", torch.from_numpy(w1))
        self.register_buffer("u1", torch.from_numpy(u1))
        self.register_buffer("h1", torch.from_numpy(h1))
        self.register_buffer("b1", torch.from_numpy(b1))
        self.register_buffer("cg", torch.from_numpy(cg))
        self.register_buffer("ct", torch.from_numpy(ct))

    @torch.no_grad()
    def forward(self, us_plain, th_plain, bkt, mat_stm):
        au = torch.clamp(F.embedding_bag(us_plain, self.w0, mode="sum", padding_idx=768) + self.b0, 0.0, 1.0)
        at = torch.clamp(F.embedding_bag(th_plain, self.w0, mode="sum", padding_idx=768) + self.b0, 0.0, 1.0)
        hu = F.relu(au - 0.5)
        ht = F.relu(at - 0.5)
        w1_b, u1_b, h1_b = self.w1[bkt], self.u1[bkt], self.h1[bkt]
        o = self.b1[bkt] + (
            w1_b[:, 0] * (au * au) + w1_b[:, 1] * (at * at)
            + u1_b[:, 0] * au + u1_b[:, 1] * at
            + h1_b[:, 0] * (hu * hu) + h1_b[:, 1] * (ht * ht)
        ).sum(dim=1)
        return mat_stm + (o * 400.0) * self.cg[bkt] + self.ct[bkt]


def plain_to_pk_indices(plain_idx: torch.Tensor) -> torch.Tensor:
    """Convert plain [B, 32] feature indices (mirrored per view) -> exact PK_ONLY (feat_mode=16)
    indices [B, 40] directly on GPU!
    Plain encoding: f0 = (rel_c * 6 + pt) * 64 + msq (pad = 768).
      - Own pawn:   rel_c=0, pt=0 -> f0 in [0..63],   msq = f0
      - Own king:   rel_c=0, pt=5 -> f0 in [320..383], mksq = f0 - 320
      - Enemy pawn: rel_c=1, pt=0 -> f0 in [384..447], msq = f0 - 384
      - Enemy king: rel_c=1, pt=5 -> f0 in [704..767], eksq = f0 - 704
    PK_ONLY encoding (dim = 1216, pad = 1216):
      - Base pawns: rel_c * 64 + msq  in [0..127]
      - KB8 pawns:  128 + kb8 * 128 + (rel_c * 64 + msq)  in [128..1151]
      - Enemy king: 1152 + eksq  in [1152..1215]
    """
    B = plain_idx.shape[0]
    device = plain_idx.device
    # Extract own king square (mksq) and enemy king square (eksq) per row
    is_wk = (plain_idx >= 320) & (plain_idx < 384)
    is_ek = (plain_idx >= 704) & (plain_idx < 768)
    mksq = (torch.where(is_wk, plain_idx - 320, 0)).max(dim=1).values  # [B]
    eksq = (torch.where(is_ek, plain_idx - 704, 0)).max(dim=1).values  # [B]

    # Exact env_kb8(mksq)
    f = mksq & 7
    r = mksq >> 3
    kb8 = torch.where(
        r == 0, torch.where(f <= 1, 0, torch.where(f == 2, 1, 2)),
        torch.where(
            r == 1, torch.where(f <= 1, 3, 4),
            torch.where(r <= 3, torch.where(f <= 1, 5, 6), 7),
        ),
    )  # [B]

    is_op = (plain_idx >= 0) & (plain_idx < 64)
    is_ep = (plain_idx >= 384) & (plain_idx < 448)
    is_p = is_op | is_ep
    p_base = torch.where(is_op, plain_idx, torch.where(is_ep, plain_idx - 384 + 64, 1216))  # [B, 32]
    p_kb8 = torch.where(is_p, 128 + kb8.unsqueeze(1) * 128 + p_base, 1216)  # [B, 32]
    ek_feat = (1152 + eksq).unsqueeze(1)  # [B, 1]
    return torch.cat([p_base, p_kb8, ek_feat], dim=1).to(torch.int32)  # [B, 65]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--name", default="N2_PK_Cache")
    p.add_argument("--H", type=int, default=128)
    p.add_argument("--l2", type=int, default=32)
    p.add_argument("--l3", type=int, default=16)
    p.add_argument("--positions", type=int, default=60_000_000)
    p.add_argument("--batch", type=int, default=16384)
    p.add_argument("--lr", type=float, default=3e-3)
    p.add_argument("--lr-min", type=float, default=1e-4)
    p.add_argument("--t80-w", type=float, default=0.45)
    p.add_argument("--st-w", type=float, default=0.45)
    p.add_argument("--tree-frac", type=float, default=0.10)
    p.add_argument("--twic-only", action="store_true")
    p.add_argument("--eval-every", type=int, default=10_000_000)
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()

    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    device = torch.device("cuda")

    cal_x1 = ROOT / "research/envelope/models/x1_check_cal.envnet"
    h36_path = cal_x1 if cal_x1.exists() else tg.X1_ENVNET
    h36 = FrozenH36(h36_path).to(device).eval()

    # Load unseen dev trees (plain features -> both H3.6 and PK_ONLY!)
    trees_data = et.load_unseen_trees()
    val_us_p, val_th_p, _, _ = et.extract_features(0, trees_data)
    val_us_pk, val_th_pk, pk_dim, _ = et.extract_features(16, trees_data)
    val_bkt = torch.from_numpy(trees_data["bkt"])
    val_mat = torch.from_numpy(trees_data["mat_stm"])

    # Precompute frozen H3.6 predictions on unseen trees
    N = len(val_bkt)
    h36_val = np.empty(N, dtype=np.float32)
    with torch.no_grad():
        for i in range(0, N, 32768):
            j = min(N, i + 32768)
            h36_val[i:j] = h36(
                torch.from_numpy(val_us_p[i:j]).to(device),
                torch.from_numpy(val_th_p[i:j]).to(device),
                val_bkt[i:j].to(device).long(),
                val_mat[i:j].to(device),
            ).cpu().numpy()
    sd0, ord0, sl0 = et.score_predictions(h36_val, trees_data, "sf19")
    (q0, _), (t0_, _) = et.score_quiet_tactical(h36_val, trees_data)
    print(f"Baseline frozen H3.6: all={sd0:.2f} q={q0:.1f} t={t0_:.1f} ord={ord0:.2f}% sl={sl0:.3f}", flush=True)

    # PK residual network (head_type=6: un-starved bkt_l2l3, outputs pure residual delta with mat_stm=0!)
    pk_net = tg.BigNet(16, pk_dim, args.H, 6, args.l2, args.l3).to(device)
    # Zero-init readout weights so H3.6 + PK starts at EXACT H3.6!
    with torch.no_grad():
        pk_net.w1.zero_()
        pk_net.u1.zero_()
        pk_net.h1.zero_()
        pk_net.b1.zero_()
        pk_net.w3_out.zero_()

    n_params = sum(p.numel() for p in pk_net.parameters())
    print(f"=== {args.name} | PK_ONLY({pk_dim}) H={args.H} L2={args.l2} L3={args.l3} | params={n_params:,} ===", flush=True)

    opt = torch.optim.AdamW(pk_net.parameters(), lr=args.lr, weight_decay=2e-4)
    loader = tg.AsyncBinpackLoader(
        0, args.batch, args.t80_w, args.st_w,
        tree_frac=args.tree_frac, twic_only=args.twic_only, shuffle_cap=262144, seed=args.seed,
    )

    total_steps = max(1, args.positions // args.batch)
    eval_steps = max(1, args.eval_every // args.batch)
    out_dir = BIG / "models"
    out_dir.mkdir(parents=True, exist_ok=True)
    best_sd = sd0
    t_start = time.perf_counter()

    try:
        for step in range(1, total_steps + 1):
            prog = step / total_steps
            lr = args.lr * (prog / 0.02) if prog < 0.02 else args.lr_min + 0.5 * (args.lr - args.lr_min) * (1 + math.cos(math.pi * (prog - 0.02) / 0.98))
            for pg in opt.param_groups:
                pg["lr"] = lr

            si, (us_c, th_c, bkt_c, mat_c, sc_c, wdl_c, src_c) = loader.acquire()
            us_p = us_c.to(device)
            th_p = th_c.to(device)
            bkt = bkt_c.to(device).long()
            mat = mat_c.to(device)
            sc = sc_c.to(device)
            wdl = wdl_c.to(device)
            src = src_c.to(device)
            loader.release(si)

            with torch.no_grad():
                base_cp = h36(us_p, th_p, bkt, mat)
                us_pk = plain_to_pk_indices(us_p)
                th_pk = plain_to_pk_indices(th_p)

            y_cp = torch.where(src == 0, sc * 0.585, torch.where(src == 1, sc * 0.48, sc))
            p_sc = torch.sigmoid(y_cp / 240.0)
            has_wdl = (wdl >= 0.0)
            p_tgt = torch.where(has_wdl, 0.95 * p_sc + 0.05 * wdl, p_sc)
            p_wide = torch.sigmoid(y_cp / 700.0)

            opt.zero_grad(set_to_none=True)
            delta_cp, _, _ = pk_net(us_pk, th_pk, bkt, torch.zeros_like(mat))
            pred_cp = base_cp + delta_cp

            s_scales = torch.exp(torch.clamp(pk_net.log_s_scale, -0.7, 1.1))
            s_idx = torch.clamp(src.long(), 0, 1)
            eff_scale = torch.where(src < 2, s_scales[s_idx, bkt], torch.ones_like(pred_cp))
            eff_tempo = torch.where(src < 2, pk_net.s_tempo[s_idx, bkt] * 50.0, torch.zeros_like(pred_cp))
            pred_aligned = pred_cp * eff_scale + eff_tempo

            loss = F.mse_loss(torch.sigmoid(pred_aligned / 240.0), p_tgt) + 0.15 * F.mse_loss(torch.sigmoid(pred_aligned / 700.0), p_wide)
            loss.backward()
            opt.step()
            with torch.no_grad():
                pk_net.emb.weight[pk_dim].zero_()

            if step % eval_steps == 0 or step == total_steps:
                pk_net.eval()
                deltas = np.empty(N, dtype=np.float32)
                with torch.no_grad():
                    for i in range(0, N, 32768):
                        j = min(N, i + 32768)
                        d_out, _, _ = pk_net(
                            torch.from_numpy(val_us_pk[i:j]).to(device),
                            torch.from_numpy(val_th_pk[i:j]).to(device),
                            val_bkt[i:j].to(device).long(),
                            torch.zeros(j - i, device=device),
                        )
                        deltas[i:j] = d_out.cpu().numpy()
                pk_net.train()
                comb = h36_val + deltas
                sd, ord_, sl = et.score_predictions(comb, trees_data, "sf19")
                (sd_q, _), (sd_t, _) = et.score_quiet_tactical(comb, trees_data)
                dt = time.perf_counter() - t_start
                pos_m = (step * args.batch) / 1e6
                star = ""
                if sd < best_sd:
                    best_sd = sd
                    star = " *"
                    torch.save({"state_dict": pk_net.state_dict(), "args": vars(args), "unseen_sd": sd}, out_dir / f"{args.name}.pt")
                    tg.export_bignet(pk_net, 16, out_dir / f"{args.name}.bignet")
                print(f"  step {step:5d} ({pos_m:5.1f}M) | loss={loss.item():.5f} | H3.6+PK: all={sd:5.1f} q={sd_q:5.1f} "
                      f"t={sd_t:5.1f} ord={ord_:5.2f}% sl={sl:.3f} | std(delta)={deltas.std():.1f} cp | "
                      f"{pos_m/max(dt,1e-6):.2f}M/s{star}", flush=True)
    finally:
        loader.close()


if __name__ == "__main__":
    main()
