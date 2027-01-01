"""Fast GPU Ceiling Probe: How much evaluation error is STILL trapped in X1_WISE_4T's H=112 architecture?
Tests four strictly Mac-Plus-plausible (0 to <8 KiB RAM) architectural extensions on top of frozen
X1_WISE_4T H=112 quantized activations (train on split==0 trees.bin + test80? No! Train cleanly on
16M fresh search37-excluded test80+sf-st streams on GPU, evaluate on 181k unseen dev_trees!):
  0. Baseline X1_WISE_4T (8 standard phase buckets)
  1. Arch A: Q-Phase 8-bucket routing (0 B RAM, 0 B floppy, ~8 clk/eval: separates Q=0, Q=1, Q>=2!)
  2. Arch B: Sparse Bilinear Rank-4 / Rank-8 cross-interaction on H=112 (au, at) (~300 clk, <4 KiB RAM)
  3. Arch C: Full 2-layer L1 (224 -> 16 -> 1) upper bound on frozen X1_WISE_4T activations!
  4. Arch D: Tiny Imbalance / Bishop-Pair / Opp-Bishop / Q-Imbalance / Wing-Castle feature head (~150 clk, <2 KiB RAM)
"""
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


def qphase_bucket_from_counts(nq, ph):
    """Exact 8-bucket Q-Phase routing (0 B extra RAM, ~8 cycles/eval):
      0: Q=0, ph<=3   (pawn & pure minor/single-rook EG)
      1: Q=0, ph 4..6 (rook+minor EG)
      2: Q=0, ph>=7   (queenless MG / heavy EG)
      3: Q==1         (asymmetric queen imbalance!)
      4: Q>=2, ph<=12 (queen EG / late queen MG)
      5: Q>=2, ph 13..16 (sharp queen MG)
      6: Q>=2, ph 17..20 (early queen MG)
      7: Q>=2, ph>=21 (opening / full board)
    """
    b = np.zeros_like(ph)
    b[(nq == 0) & (ph <= 3)] = 0
    b[(nq == 0) & (ph >= 4) & (ph <= 6)] = 1
    b[(nq == 0) & (ph >= 7)] = 2
    b[nq == 1] = 3
    b[(nq >= 2) & (ph <= 12)] = 4
    b[(nq >= 2) & (ph >= 13) & (ph <= 16)] = 5
    b[(nq >= 2) & (ph >= 17) & (ph <= 20)] = 6
    b[(nq >= 2) & (ph >= 21)] = 7
    return b


def extract_global_feats_from_indices(us_idx, th_idx):
    """Extract ultra-cheap board-level structural features directly from already-extracted (us_idx, th_idx)!
    Note: us_idx has 64*(rel*6 + pt) + sq_mir (pad=768).
      rel=0: our pieces (pt 0..5 = P,N,B,R,Q,K); rel=1: their pieces (pt 0..5).
    Also checks light/dark square color via ((sq>>3)+(sq&7))&1 (preserved up to parity under file mirror!).
    Returns float32 [N, 26] structural interaction vector (costs ~100 clk total on 68000!)."""
    # us_idx: [N, 32]
    valid = us_idx < 768
    pc = np.where(valid, us_idx // 64, 12)  # 0..5 us P..K, 6..11 th P..K
    sq = us_idx & 63
    sq_col = ((sq >> 3) + (sq & 7)) & 1  # 0 or 1 (note: file mirror flips sq&7 -> 7-(sq&7) which flips color uniformly for BOTH sides!)

    def cnt(p):
        return (pc == p).sum(axis=1).astype(np.float32)

    uP, uN, uB, uR, uQ = cnt(0), cnt(1), cnt(2), cnt(3), cnt(4)
    tP, tN, tB, tR, tQ = cnt(6), cnt(7), cnt(8), cnt(9), cnt(10)
    # Light/dark bishops (exact opposite-color bishop detection even after file mirror!)
    uB0 = ((pc == 2) & (sq_col == 0)).sum(axis=1) > 0
    uB1 = ((pc == 2) & (sq_col == 1)).sum(axis=1) > 0
    tB0 = ((pc == 8) & (sq_col == 0)).sum(axis=1) > 0
    tB1 = ((pc == 8) & (sq_col == 1)).sum(axis=1) > 0
    u_bpair = (uB0 & uB1).astype(np.float32)
    t_bpair = (tB0 & tB1).astype(np.float32)
    opp_b = ((uB == 1) & (tB == 1) & ((uB0 & tB1) | (uB1 & tB0))).astype(np.float32)
    opp_b_pure = opp_b * ((uN == 0) & (tN == 0) & (uR == 0) & (tR == 0) & (uQ == 0) & (tQ == 0)).astype(np.float32)
    opp_b_rook = opp_b * ((uN == 0) & (tN == 0) & (uQ == 0) & (tQ == 0) & ((uR + tR) <= 2)).astype(np.float32)

    # King squares in us_idx (our king is mirrored to files a..d; opp king file >= 4 means opposite wing!)
    # Find our king & their king squares
    uk_mask = (pc == 5)
    tk_mask = (pc == 11)
    uk_sq = (sq * uk_mask).sum(axis=1)
    tk_sq = (sq * tk_mask).sum(axis=1)
    opp_wing = (((tk_sq & 7) >= 4) & ((uQ + tQ) >= 2)).astype(np.float32)
    k_dist = (np.abs((uk_sq & 7) - (tk_sq & 7)) + np.abs((uk_sq >> 3) - (tk_sq >> 3))).astype(np.float32) / 14.0

    # Queen & exchange imbalances
    q_only_u = ((uQ > 0) & (tQ == 0)).astype(np.float32)
    q_only_t = ((tQ > 0) & (uQ == 0)).astype(np.float32)
    q_both = ((uQ > 0) & (tQ > 0)).astype(np.float32)
    q_none = ((uQ == 0) & (tQ == 0)).astype(np.float32)
    no_pawns_u = (uP == 0).astype(np.float32)
    no_pawns_t = (tP == 0).astype(np.float32)
    tot_pawns = (uP + tP) / 16.0
    minor_u = (uN + uB) / 4.0
    minor_t = (tN + tB) / 4.0
    ph = np.clip(uN + uB + tN + tB + 2 * (uR + tR) + 4 * (uQ + tQ), 0, 24).astype(np.int32)
    nq = (uQ + tQ).astype(np.int32)
    qbkt = qphase_bucket_from_counts(nq, ph)

    feats = np.stack([
        uP / 8, tP / 8, uN / 2, tN / 2, uB / 2, tB / 2, uR / 2, tR / 2, uQ, tQ,
        u_bpair, t_bpair, opp_b, opp_b_pure, opp_b_rook,
        opp_wing, k_dist, q_only_u, q_only_t, q_both, q_none,
        no_pawns_u, no_pawns_t, tot_pawns,
        (uR - tR) * (minor_t - minor_u),  # exchange imbalance!
        (uQ - tQ) * ((tR + minor_t) - (uR + minor_u)),  # Q vs pieces!
    ], axis=1).astype(np.float32)
    return feats, qbkt, ph, nq


def main():
    dev = torch.device("cuda")
    d_dev = et.load_unseen_trees()
    vus, vth, _, _ = et.extract_features(0, d_dev)

    # Load X1_WISE_4T frozen L0 activations on dev_trees AND on 2M held-out-clean training boards!
    w0, b0, w1, b1, u1, h1 = tx.read_h36_net(BIG / "models/X1_WISE_4T.net")
    # Compute exact quantized integer activations [N, 112] in [0, 1] using X1_WISE_4T's exact CB codebook!
    idx_q, b0_q, W_q, B_q, U_q, H_q = tx.quant_export36(w0, b0, w1, b1, u1, h1)
    w_full = np.zeros((769, 112), dtype=np.int32)
    w_full[tx.ROWS] = tx.CB[idx_q]

    def get_acts_and_base(us_a, th_a, bkt_a, mat_a):
        N = len(bkt_a)
        au = np.empty((N, 112), dtype=np.float32)
        at = np.empty((N, 112), dtype=np.float32)
        for i in range(0, N, 8192):
            sl = slice(i, min(i + 8192, N))
            au[sl] = np.clip(w_full[us_a[sl]].sum(1, dtype=np.int32) + b0_q, 0, 127) / 128.0
            at[sl] = np.clip(w_full[th_a[sl]].sum(1, dtype=np.int32) + b0_q, 0, 127) / 128.0
        # Also get exact calibrated X1_WISE_4T prediction from header!
        ref_h = tx.parse_header(BIG / "models/X1_WISE_4T.nnue_data_v33.h")
        perm = tx.get_x1_perm()
        pred, _, _, _, _, _ = tx.eval_exact_integer_h112(
            idx_q[:, perm], b0_q[perm],
            ref_h["NNUE_W1"].reshape(8, 2, 112), ref_h["NNUE_B1"],
            ref_h["NNUE_U1"].reshape(8, 2, 112), ref_h["NNUE_H1"].reshape(8, 2, 112),
            us_a, th_a, bkt_a, mat_a,
        )
        return au, at, pred.astype(np.float32)

    print("Extracting X1_WISE_4T activations & global features on 181k unseen dev_trees...", flush=True)
    au_dev, at_dev, base_dev = get_acts_and_base(vus, vth, d_dev["bkt"], d_dev["mat_stm"])
    gf_dev, qb_dev, ph_dev, nq_dev = extract_global_feats_from_indices(vus, vth)
    sd0, op0, slp0 = et.score_predictions(base_dev, d_dev, "sf19")
    qsd0, qop0, _ = et.score_predictions(base_dev, d_dev, "sf19_q")
    (qu0, _), (ta0, _) = et.score_quiet_tactical(base_dev, d_dev)
    print(f"BASELINE X1_WISE_4T       | sf19={sd0:6.2f} ord={op0:5.2f}% | q_sd={qsd0:6.2f} q_ord={qop0:5.2f}% | qui={qu0:6.2f} tac={ta0:6.2f}", flush=True)

    # Now draw 1.5M fresh training rows from test80+sf-st (zero overlap with dev_trees!) and fit residual heads on GPU!
    # Wait: ALSO test oracle ceiling directly via 5-fold split on dev_trees? NO — train on split==0 trees.bin (clean SF19 static, 100% disjoint from dev_trees!)
    # AND test on 181k unseen dev_trees — ZERO teacher-mismatch confound, pure apples-to-apples architectural ceiling!
    rows = np.fromfile(tg.TREES_BIN, dtype=tg.ENV_ROW)
    rows = rows[rows["split"] == 0]
    N_tr = len(rows)
    nf = rows["nf"].astype(np.int32); stm = rows["stm"].astype(np.int32)
    wk = rows["wk"].astype(np.int32); bk = rows["bk"].astype(np.int32)
    sq = rows["sq"].astype(np.int32); pc = rows["pc"].astype(np.int32)
    valid = np.arange(32)[None, :] < nf[:, None]
    us_tr = np.empty((N_tr, 32), dtype=np.int32)
    th_tr = np.empty((N_tr, 32), dtype=np.int32)
    for half, dst in ((0, us_tr), (1, th_tr)):
        s = stm ^ half
        k = np.where(s == 0, wk, bk)
        mir = (56 * s) ^ (7 * ((k & 7) >= 4))
        rel = (pc // 6) ^ s[:, None]
        dst[:] = np.where(valid, 64 * (rel * 6 + (pc % 6)) + (sq ^ mir[:, None]), 768)
    bkt_tr = rows["bkt"].astype(np.int32)
    sign = np.where(stm == 1, -1.0, 1.0).astype(np.float32)
    mat_tr = rows["mat"].astype(np.float32) * sign
    y_tr = rows["sf"].astype(np.float32) * sign * 0.90  # exact Heracles cp!
    print(f"Extracting X1_WISE_4T activations on {N_tr:,} disjoint split==0 SF19 tree boards...", flush=True)
    au_tr, at_tr, base_tr = get_acts_and_base(us_tr, th_tr, bkt_tr, mat_tr)
    gf_tr, qb_tr, _, _ = extract_global_feats_from_indices(us_tr, th_tr)
    res_tr = np.clip(y_tr - base_tr, -600.0, 600.0)

    # Move compact tensors to GPU
    AU_t = torch.from_numpy(au_tr).to(dev); AT_t = torch.from_numpy(at_tr).to(dev)
    GF_t = torch.from_numpy(gf_tr).to(dev); QB_t = torch.from_numpy(qb_tr.astype(np.int64)).to(dev)
    BK_t = torch.from_numpy(bkt_tr.astype(np.int64)).to(dev)
    Y_t = torch.from_numpy(y_tr).to(dev); B_t = torch.from_numpy(base_tr).to(dev); M_t = torch.from_numpy(mat_tr).to(dev)

    AU_d = torch.from_numpy(au_dev).to(dev); AT_d = torch.from_numpy(at_dev).to(dev)
    GF_d = torch.from_numpy(gf_dev).to(dev); QB_d = torch.from_numpy(qb_dev.astype(np.int64)).to(dev)
    BK_d = torch.from_numpy(d_dev["bkt"].astype(np.int64)).to(dev)

    def fit_and_eval(label, model, steps=1200, bs=16384, lr=3e-3, is_residual=True):
        model = model.to(dev)
        opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
        ks = 0.005756462732 / 1.57
        for st in range(steps):
            idx = torch.randint(0, N_tr, (bs,), device=dev)
            out = model(AU_t[idx], AT_t[idx], BK_t[idx], QB_t[idx], GF_t[idx])
            pred = (B_t[idx] + out) if is_residual else (M_t[idx] + out)
            loss = ((torch.sigmoid(pred * ks) - torch.sigmoid(Y_t[idx] * ks)) ** 2).mean()
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step()
        model.eval()
        with torch.no_grad():
            outs = []
            for i in range(0, len(au_dev), 16384):
                sl = slice(i, min(i + 16384, len(au_dev)))
                outs.append(model(AU_d[sl], AT_d[sl], BK_d[sl], QB_d[sl], GF_d[sl]).cpu().numpy())
            out_d = np.concatenate(outs)
        p_d = (base_dev + out_d) if is_residual else (d_dev["mat_stm"] + out_d)
        sd, op, slp = et.score_predictions(p_d, d_dev, "sf19")
        qsd, qop, _ = et.score_predictions(p_d, d_dev, "sf19_q")
        (qu, _), (ta, _) = et.score_quiet_tactical(p_d, d_dev)
        print(f"{label:26s}| sf19={sd:6.2f} ({sd-sd0:+5.2f}) ord={op:5.2f}% ({op-op0:+5.2f}) | q_sd={qsd:6.2f} q_ord={qop:5.2f}% | qui={qu:6.2f} tac={ta:6.2f}", flush=True)

    # Control 0: Refit standard 8-bucket basis-3 head on split==0 (measures pure SF19 head-refit baseline!)
    class Basis3Head(nn.Module):
        def __init__(self, use_qphase=False):
            super().__init__()
            self.use_qphase = use_qphase
            self.w = nn.Parameter(torch.zeros(8, 2, 112))
            self.u = nn.Parameter(torch.zeros(8, 2, 112))
            self.h = nn.Parameter(torch.zeros(8, 2, 112))
            self.b = nn.Parameter(torch.zeros(8))
        def forward(self, au, at, bk, qb, gf):
            k = qb if self.use_qphase else bk
            hu = F.relu(au - 0.5); ht = F.relu(at - 0.5)
            return (self.b[k]
                    + (self.w[k, 0] * au * au + self.w[k, 1] * at * at).sum(1)
                    + (self.u[k, 0] * au + self.u[k, 1] * at).sum(1)
                    + (self.h[k, 0] * hu * hu + self.h[k, 1] * ht * ht).sum(1)) * 628.0

    # Arch B: Bilinear cross-perspective interaction rank R: sum_r (A_r @ au) * (B_r @ at) (residual!)
    class BilinearHead(nn.Module):
        def __init__(self, rank=4):
            super().__init__()
            self.A = nn.Linear(112, rank)
            self.B = nn.Linear(112, rank)
            self.g = nn.Parameter(torch.zeros(8, rank))
        def forward(self, au, at, bk, qb, gf):
            return (self.A(au) * self.B(at) * self.g[bk]).sum(1) * 100.0

    # Arch C: 2-layer L1 MLP (224 -> H2 -> 1) residual on frozen H=112 activations!
    class MLPHead(nn.Module):
        def __init__(self, h2=16):
            super().__init__()
            self.fc1 = nn.Linear(224, h2)
            self.fc2 = nn.Parameter(torch.zeros(8, h2))
            self.b2 = nn.Parameter(torch.zeros(8))
        def forward(self, au, at, bk, qb, gf):
            z = F.relu(self.fc1(torch.cat([au, at], dim=1)))
            return (z * self.fc2[bk]).sum(1) * 100.0 + self.b2[bk] * 50.0

    # Arch D: Tiny Imbalance/Global-Structure MLP (26 -> 16 -> 1, ~150 clk, <2 KiB RAM!)
    class ImbalanceHead(nn.Module):
        def __init__(self):
            super().__init__()
            self.net = nn.Sequential(nn.Linear(26, 24), nn.ReLU(), nn.Linear(24, 1))
        def forward(self, au, at, bk, qb, gf):
            return self.net(gf).squeeze(1) * 100.0

    # Arch E: Combined Q-Phase 8-bkt + Imbalance + Rank-8 Bilinear!
    class CombinedHead(nn.Module):
        def __init__(self):
            super().__init__()
            self.b3 = Basis3Head(use_qphase=True)
            self.im = ImbalanceHead()
            self.bi = BilinearHead(rank=8)
        def forward(self, au, at, bk, qb, gf):
            return self.b3(au, at, bk, qb, gf) + self.im(au, at, bk, qb, gf) + self.bi(au, at, bk, qb, gf)

    fit_and_eval("0. Refit std 8-bkt head",   Basis3Head(use_qphase=False), steps=1200, lr=2e-3, is_residual=True)
    fit_and_eval("1. Q-Phase 8-bkt (0B RAM!)", Basis3Head(use_qphase=True),  steps=1200, lr=2e-3, is_residual=True)
    fit_and_eval("2. Bilinear R=4 (~300 clk)", BilinearHead(rank=4),         steps=1200, lr=3e-3, is_residual=True)
    fit_and_eval("3. Bilinear R=8 (~500 clk)", BilinearHead(rank=8),         steps=1200, lr=3e-3, is_residual=True)
    fit_and_eval("4. 2-Layer 224->16->1 UB",   MLPHead(h2=16),               steps=1500, lr=3e-3, is_residual=True)
    fit_and_eval("5. Imbalance 26->24->1",     ImbalanceHead(),              steps=1200, lr=3e-3, is_residual=True)
    fit_and_eval("6. QPhase + Imbal + BiR8",   CombinedHead(),               steps=1500, lr=2e-3, is_residual=True)


if __name__ == "__main__":
    main()
