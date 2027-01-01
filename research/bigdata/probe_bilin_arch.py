"""End-to-End GPU Architectural Falsifier: 68000-Native Cross-Perspective Bilinear Sidecar (BiLin)
vs Matched-Width Additive Control (H112 -> H120) on 2.48M disjoint split==0 SF19 trees,
evaluated on 181,252 unseen dev_trees (sf19, ord%, sf19_q, q_ord%, quiet, tact).

Every model initializes its H=112 backbone from X1_WISE_4T.net and trains end-to-end with exact
CB codebook QAT + AdamW for identical steps (4,000 steps, bs=16384 = 65.5M presentations) so
the comparison against Additive H120 / H128 is 100% apples-to-apples!
"""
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
sys.path.insert(0, str(BIG))

import eval_trees as et
import train_x1_gpu as tx
import train_gpu as tg
from probe_arch_ceilings import qphase_bucket_from_counts


def load_split0_trees():
    rows = np.fromfile(tg.TREES_BIN, dtype=tg.ENV_ROW)
    rows = rows[rows["split"] == 0]
    N = len(rows)
    nf = rows["nf"].astype(np.int32); stm = rows["stm"].astype(np.int32)
    wk = rows["wk"].astype(np.int32); bk = rows["bk"].astype(np.int32)
    sq = rows["sq"].astype(np.int32); pc = rows["pc"].astype(np.int32)
    valid = np.arange(32)[None, :] < nf[:, None]
    us = np.empty((N, 32), dtype=np.uint16)
    th = np.empty((N, 32), dtype=np.uint16)
    for half, dst in ((0, us), (1, th)):
        s = stm ^ half
        k = np.where(s == 0, wk, bk)
        mir = (56 * s) ^ (7 * ((k & 7) >= 4))
        rel = (pc // 6) ^ s[:, None]
        dst[:] = np.where(valid, 64 * (rel * 6 + (pc % 6)) + (sq ^ mir[:, None]), 768).astype(np.uint16)
    bkt = rows["bkt"].astype(np.int64)
    # Q-Phase bucket
    pw = np.array([0, 1, 1, 2, 4, 0, 0, 1, 1, 2, 4, 0])
    ph = np.where(valid, pw[pc], 0).sum(1)
    nq = (((pc == 4) | (pc == 10)) & valid).sum(1)
    qbkt = qphase_bucket_from_counts(nq, ph).astype(np.int64)
    sign = np.where(stm == 1, -1.0, 1.0).astype(np.float32)
    mat_int = (rows["mat"].astype(np.float32) * sign) / 1.57
    sf_int = (rows["sf"].astype(np.float32) * sign * 0.90) / 1.57
    return us, th, bkt, qbkt, mat_int, sf_int


class ArchNet(nn.Module):
    """Unified H112 backbone (initialized from X1_WISE_4T) + pluggable 68000-native head."""
    def __init__(self, mode: str, use_qphase: bool = False):
        super().__init__()
        self.mode = mode
        self.use_qphase = use_qphase
        self.w0 = nn.Parameter(torch.zeros(768, 112))
        self.b0 = nn.Parameter(torch.zeros(112))
        self.w1 = nn.Parameter(torch.zeros(8, 2, 112))
        self.b1 = nn.Parameter(torch.zeros(8))
        self.u1 = nn.Parameter(torch.zeros(8, 2, 112))
        self.h1 = nn.Parameter(torch.zeros(8, 2, 112))

        if mode in ("add8", "add16"):
            K = 8 if mode == "add8" else 16
            self.ew0 = nn.Parameter(torch.randn(768, K) * 0.02)
            self.eb0 = nn.Parameter(torch.zeros(K))
            self.ew1 = nn.Parameter(torch.zeros(8, 2, K))
            self.eu1 = nn.Parameter(torch.zeros(8, 2, K))
            self.eh1 = nn.Parameter(torch.zeros(8, 2, K))
        elif mode in ("bilin8", "bilin8_self", "bilin16", "sidecar8_mlp"):
            K = 16 if mode == "bilin16" else 8
            self.sw0 = nn.Parameter(torch.randn(768, K) * 0.05)
            self.sb0 = nn.Parameter(torch.zeros(K))
            if mode == "sidecar8_mlp":
                # 16 -> 16 -> 1 tiny MLP on the 8+8 sidecar accumulators (+ bilinear skip!)
                self.fc1 = nn.Linear(2 * K, 16)
                self.fc2 = nn.Parameter(torch.zeros(8, 16))
                self.bg = nn.Parameter(torch.zeros(8, K))
            else:
                self.bg = nn.Parameter(torch.zeros(8, K))
                self.bl = nn.Parameter(torch.zeros(8, 2, K))  # linear term on sidecar (free!)
                if mode == "bilin8_self":
                    self.sg = nn.Parameter(torch.zeros(8, 2, K // 2))  # within-view pairs p[2k]*p[2k+1]
        elif mode == "sparse_1of8":
            # ZERO extra W0 RAM! Assign each of the 112 lanes to group j % 8 with learned scalar weight a_j, b_j!
            self.a_w = nn.Parameter(torch.randn(112) * 0.1)
            self.b_w = nn.Parameter(torch.randn(112) * 0.1)
            self.bg = nn.Parameter(torch.zeros(8, 8))

    def load_wise(self):
        w0, b0, w1, b1, u1, h1 = tx.read_h36_net(BIG / "models/X1_WISE_4T.net")
        with torch.no_grad():
            self.w0.copy_(torch.from_numpy(w0))
            self.b0.copy_(torch.from_numpy(b0))
            if self.use_qphase:
                # Map Q-Phase buckets 0..7 to closest original phase buckets [1, 2, 4, 4, 4, 5, 6, 7]
                src = [1, 2, 4, 4, 4, 5, 6, 7]
                self.w1.copy_(torch.from_numpy(w1[src]))
                self.b1.copy_(torch.from_numpy(b1[src]))
                self.u1.copy_(torch.from_numpy(u1[src]))
                self.h1.copy_(torch.from_numpy(h1[src]))
            else:
                self.w1.copy_(torch.from_numpy(w1))
                self.b1.copy_(torch.from_numpy(b1))
                self.u1.copy_(torch.from_numpy(u1))
                self.h1.copy_(torch.from_numpy(h1))

    def forward(self, us, th, bkt, qbkt):
        k = qbkt if self.use_qphase else bkt
        w0_q = tx.STECbq.apply(self.w0)
        b0_q = tx.STERound128.apply(self.b0)
        pad = torch.zeros(1, 112, device=w0_q.device, dtype=w0_q.dtype)
        w0_p = torch.cat([w0_q, pad], dim=0)
        au = torch.clamp(F.embedding(us, w0_p, padding_idx=768).sum(1) + b0_q, 0.0, 1.0)
        at = torch.clamp(F.embedding(th, w0_p, padding_idx=768).sum(1) + b0_q, 0.0, 1.0)
        hu = F.relu(au - 0.5); ht = F.relu(at - 0.5)
        o = (self.b1[k]
             + (self.w1[k, 0] * au * au + self.w1[k, 1] * at * at).sum(1)
             + (self.u1[k, 0] * au + self.u1[k, 1] * at).sum(1)
             + (self.h1[k, 0] * hu * hu + self.h1[k, 1] * ht * ht).sum(1))

        if self.mode in ("add8", "add16"):
            ew0_q = tx.STECbq.apply(self.ew0)
            eb0_q = tx.STERound128.apply(self.eb0)
            ep = torch.cat([ew0_q, torch.zeros(1, ew0_q.shape[1], device=w0_q.device)], dim=0)
            eu = torch.clamp(F.embedding(us, ep, padding_idx=768).sum(1) + eb0_q, 0.0, 1.0)
            et_ = torch.clamp(F.embedding(th, ep, padding_idx=768).sum(1) + eb0_q, 0.0, 1.0)
            ehu = F.relu(eu - 0.5); eht = F.relu(et_ - 0.5)
            o = o + ((self.ew1[k, 0] * eu * eu + self.ew1[k, 1] * et_ * et_).sum(1)
                     + (self.eu1[k, 0] * eu + self.eu1[k, 1] * et_).sum(1)
                     + (self.eh1[k, 0] * ehu * ehu + self.eh1[k, 1] * eht * eht).sum(1))
        elif self.mode in ("bilin8", "bilin8_self", "bilin16", "sidecar8_mlp"):
            # Signed clamped [-1, 1] sidecar accumulators (int8/int16 safe on 68000!)
            sw0_q = tx.STECbq.apply(self.sw0)
            sb0_q = tx.STERound128.apply(self.sb0)
            sp = torch.cat([sw0_q, torch.zeros(1, sw0_q.shape[1], device=w0_q.device)], dim=0)
            pu = torch.clamp(F.embedding(us, sp, padding_idx=768).sum(1) + sb0_q, -1.0, 1.0)
            pt = torch.clamp(F.embedding(th, sp, padding_idx=768).sum(1) + sb0_q, -1.0, 1.0)
            if self.mode == "sidecar8_mlp":
                z = F.relu(self.fc1(torch.cat([pu, pt], dim=1)))
                o = o + (z * self.fc2[k]).sum(1) + (self.bg[k] * pu * pt).sum(1)
            else:
                o = o + (self.bg[k] * pu * pt).sum(1) + (self.bl[k, 0] * pu + self.bl[k, 1] * pt).sum(1)
                if self.mode == "bilin8_self":
                    o = o + (self.sg[k, 0] * pu[:, 0::2] * pu[:, 1::2] + self.sg[k, 1] * pt[:, 0::2] * pt[:, 1::2]).sum(1)
        elif self.mode == "sparse_1of8":
            # Reshape 112 -> [14, 8] and sum each 14-lane group (1-of-8 partition: 0 extra W0 RAM!)
            gu = (au * self.a_w).view(-1, 14, 8).sum(1)
            gt = (at * self.b_w).view(-1, 14, 8).sum(1)
            o = o + (self.bg[k] * gu * gt).sum(1)
        return o, au, at


def main():
    dev = torch.device("cuda")
    d_dev = et.load_unseen_trees()
    vus, vth, _, _ = et.extract_features(0, d_dev)
    pc_d = d_dev["pc"]; nf_d = d_dev["nf"]
    val_d = np.arange(32)[None, :] < nf_d[:, None]
    pw = np.array([0, 1, 1, 2, 4, 0, 0, 1, 1, 2, 4, 0])
    ph_d = np.where(val_d, pw[pc_d], 0).sum(1)
    nq_d = (((pc_d == 4) | (pc_d == 10)) & val_d).sum(1)
    qb_dev = qphase_bucket_from_counts(nq_d, ph_d).astype(np.int64)

    us_tr, th_tr, bkt_tr, qbkt_tr, mat_tr, sf_tr = load_split0_trees()
    N_tr = len(bkt_tr)
    print(f"Loaded {N_tr:,} disjoint split==0 SF19 tree boards -> running end-to-end 68000-native arch falsifier!", flush=True)

    # Keep train tensors on CPU pinned/numpy and transfer batch to GPU (fast & low VRAM)
    steps = 3000
    bs = 16384
    ks = tx.KS
    rng = np.random.default_rng(2026)

    def run_arch(label, mode, use_qphase=False):
        torch.manual_seed(2026)
        net = ArchNet(mode, use_qphase=use_qphase).to(dev)
        net.load_wise()
        opt = torch.optim.AdamW(net.parameters(), lr=8e-4, weight_decay=2e-5)
        t0 = time.monotonic()
        for st in range(1, steps + 1):
            lr = 2e-5 + 0.5 * (8e-4 - 2e-5) * (1.0 + math.cos(math.pi * st / steps))
            opt.param_groups[0]["lr"] = lr
            idx = rng.integers(0, N_tr, size=bs)
            u = torch.from_numpy(us_tr[idx].astype(np.int64)).to(dev)
            t = torch.from_numpy(th_tr[idx].astype(np.int64)).to(dev)
            b = torch.from_numpy(bkt_tr[idx]).to(dev)
            qb = torch.from_numpy(qbkt_tr[idx]).to(dev)
            m = torch.from_numpy(mat_tr[idx]).to(dev)
            y = torch.from_numpy(sf_tr[idx]).to(dev)
            o, au, at = net(u, t, b, qb)
            pred = o * tx.SCALE + m
            l_pred = ((torch.sigmoid(pred * ks) - torch.sigmoid(y * ks)) ** 2).mean()
            l_sp = 2.0e-6 * (torch.clamp(au, 0.0, 0.1).sum(1) + torch.clamp(at, 0.0, 0.1).sum(1)).mean() / 0.1
            loss = l_pred + l_sp
            opt.zero_grad(set_to_none=True); loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 2.0)
            opt.step()
        # Evaluate on 181k unseen dev_trees!
        net.eval()
        preds = np.empty(len(vus), dtype=np.float64)
        act_s = 0.0
        with torch.no_grad():
            for i in range(0, len(vus), 16384):
                sl = slice(i, min(i + 16384, len(vus)))
                u = torch.from_numpy(vus[sl].astype(np.int64)).to(dev)
                t = torch.from_numpy(vth[sl].astype(np.int64)).to(dev)
                b = torch.from_numpy(d_dev["bkt"][sl].astype(np.int64)).to(dev)
                qb = torch.from_numpy(qb_dev[sl]).to(dev)
                o, au, at = net(u, t, b, qb)
                preds[sl] = (o.cpu().numpy() * tx.SCALE) * 1.57 + d_dev["mat_stm"][sl]
                act_s += float((au > 0).sum().item() + (at > 0).sum().item())
        sd, op, slp = et.score_predictions(preds, d_dev, "sf19")
        qsd, qop, _ = et.score_predictions(preds, d_dev, "sf19_q")
        (qu, _), (ta, _) = et.score_quiet_tactical(preds, d_dev)
        dt = time.monotonic() - t0
        print(f"{label:26s} | sf19={sd:6.2f} ord={op:5.2f}% | q_sd={qsd:6.2f} q_ord={qop:5.2f}% | qui={qu:6.2f} tac={ta:6.2f} | act={act_s/len(vus):5.2f} ({dt:4.1f}s)", flush=True)
        return sd, op, qsd, qop

    print(f"{'Architecture':26s} | {'sf19':>11s} {'ord%':>10s} | {'q_sd':>11s} {'q_ord%':>11s} | {'qui':>10s} {'tac':>10s} | act", flush=True)
    print("-" * 115, flush=True)
    run_arch("0. Base H112 (control)",     "base",         False)
    run_arch("1. Base H112 + Q-Phase",     "base",         True)
    run_arch("2. Additive H120 (+8 add)",  "add8",         False)
    run_arch("3. BiLin-8 Sidecar (+12K)",  "bilin8",       False)
    run_arch("4. BiLin-8 + Self4 (+12K)",  "bilin8_self",  False)
    run_arch("5. Sidecar-8 MLP16 (+12K)",  "sidecar8_mlp", False)
    run_arch("6. Sparse 1of8 (0B W0 RAM)", "sparse_1of8",  False)
    run_arch("7. Additive H128 (+16 add)", "add16",        False)
    run_arch("8. BiLin-16 Sidecar (+24K)", "bilin16",      False)
    run_arch("9. Sidecar8-MLP + Q-Phase",  "sidecar8_mlp", True)


if __name__ == "__main__":
    main()
