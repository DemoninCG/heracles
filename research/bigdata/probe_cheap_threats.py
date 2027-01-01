"""60-Second GPU Architectural Ceiling Probe: Zero-Ray-Scan 68000-Cheap Threat & Structure Features!
Tests how much of X1_WISE_4T's remaining error on 181k unseen dev_trees (vs refit H112 control)
is captured by features that require ZERO sliding-piece ray scans on a 7.8 MHz MC68000:
  1. Pawn-Threats ONLY: is any N/B/R/Q attacked by an enemy pawn? (~14 mailbox byte reads = ~140 clk!)
  2. Pawn + Knight Threats ONLY: adds knight-jump checks onto enemy R/Q/B (~250 clk, zero sliding rays!)
  3. Pawn-Structure (pawn_key cached, >95% hit rate -> <40 clk amortized): passed pawns by rank,
     protected passers, isolated/doubled/connected pawns, king pawn-shield!
  4. Combined Cheap Bundle (Q-Phase + Pawn/Knight Threats + Cached Pawn Structure + Imbalance)
  5. Full Sliding Attack Map Oracle (T1: pawn+minor+rook+queen attacks, ~15,000 clk — upper bound!)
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
from probe_arch_ceilings import qphase_bucket_from_counts, extract_global_feats_from_indices


def extract_cheap_features_batch(sq_all, pc_all, nf_all, stm_all, wk_all, bk_all):
    """Vectorized extraction of zero-ray-scan 68000-cheap features for N boards:
      - f_pth [N, 12]: Pawn threats on N/B/R/Q (us/them counts, max victim value, undefended flag)
      - f_nth [N, 8]:  Knight threats on B/R/Q/K (zero sliding rays!)
      - f_pst [N, 28]: Pawn structure (passed pawns by rank 2..7, isolated, doubled, connected, shield)
      - f_ray [N, 12]: Full sliding-piece threat oracle (B/R/Q hanging/attacked pieces, for comparison!)
    All features oriented from side-to-move (us=stm, th=stm^1) perspective!
    """
    N = len(nf_all)
    # Build 64-bit bitboards per piece type [N, 12] using vectorized numpy uint64!
    bb = np.zeros((N, 12), dtype=np.uint64)
    idx_n = np.arange(N, dtype=np.int64)[:, None]
    valid = np.arange(32)[None, :] < nf_all[:, None]
    bits = np.uint64(1) << sq_all.astype(np.uint64)
    # Accumulate bitboards per piece slot
    for k in range(32):
        m = valid[:, k]
        if not m.any():
            break
        n_m = np.nonzero(m)[0]
        p_m = pc_all[n_m, k]
        bb[n_m, p_m] |= bits[n_m, k]

    # Swap colors for Black-to-move so index 0..5 = US, 6..11 = THEM, and flip ranks vertically for Black!
    def flip_v(x):
        # Byte-swap uint64 ranks (rank 0 <-> rank 7)
        x = ((x & np.uint64(0x00000000FFFFFFFF)) << np.uint64(32)) | ((x >> np.uint64(32)) & np.uint64(0x00000000FFFFFFFF))
        x = ((x & np.uint64(0x0000FFFF0000FFFF)) << np.uint64(16)) | ((x >> np.uint64(16)) & np.uint64(0x0000FFFF0000FFFF))
        x = ((x & np.uint64(0x00FF00FF00FF00FF)) << np.uint64(8))  | ((x >> np.uint64(8))  & np.uint64(0x00FF00FF00FF00FF))
        return x

    is_b = (stm_all == 1)
    u = np.empty((N, 6), dtype=np.uint64)
    t = np.empty((N, 6), dtype=np.uint64)
    for pt in range(6):
        u[:, pt] = np.where(is_b, flip_v(bb[:, 6 + pt]), bb[:, pt])
        t[:, pt] = np.where(is_b, flip_v(bb[:, pt]), bb[:, 6 + pt])

    NOT_A = np.uint64(0xFEFEFEFEFEFEFEFE)
    NOT_H = np.uint64(0x7F7F7F7F7F7F7F7F)
    NOT_AB = np.uint64(0xFCFCFCFCFCFCFCFC)
    NOT_GH = np.uint64(0x3F3F3F3F3F3F3F3F)

    def popcnt(x):
        x = x - ((x >> np.uint64(1)) & np.uint64(0x5555555555555555))
        x = (x & np.uint64(0x3333333333333333)) + ((x >> np.uint64(2)) & np.uint64(0x3333333333333333))
        x = (x + (x >> np.uint64(4))) & np.uint64(0x0F0F0F0F0F0F0F0F)
        return ((x * np.uint64(0x0101010101010101)) >> np.uint64(56)).astype(np.float32)

    # 1. PAWN THREATS (zero ray scans — literally 2 shifts on bitboard or 2 byte reads/piece on 0x88 mailbox!)
    u_patt = ((u[:, 0] & NOT_A) << np.uint64(7)) | ((u[:, 0] & NOT_H) << np.uint64(9))
    t_patt = ((t[:, 0] & NOT_A) >> np.uint64(9)) | ((t[:, 0] & NOT_H) >> np.uint64(7))
    # Pawn push-fork / pawn-attacking-enemy-piece + undefended by pawn!
    f_pth = np.stack([
        popcnt(t[:, 1] & u_patt), popcnt(t[:, 2] & u_patt), popcnt(t[:, 3] & u_patt), popcnt(t[:, 4] & u_patt),
        popcnt(u[:, 1] & t_patt), popcnt(u[:, 2] & t_patt), popcnt(u[:, 3] & t_patt), popcnt(u[:, 4] & t_patt),
        popcnt((t[:, 1] | t[:, 2] | t[:, 3] | t[:, 4]) & u_patt & ~t_patt),  # enemy piece attacked by our pawn, not defended by their pawn!
        popcnt((u[:, 1] | u[:, 2] | u[:, 3] | u[:, 4]) & t_patt & ~u_patt),  # our piece attacked by their pawn, not defended by our pawn!
        popcnt(t[:, 0] & u_patt), popcnt(u[:, 0] & t_patt),
        # Also safe pawn-push threats (our pawn pushes 1 sq forward onto empty square not attacked by their pawn, attacking their N/B/R/Q!)
        popcnt((((u[:, 0] << np.uint64(8)) & ~(u.sum(1) | t.sum(1)) & ~t_patt) & NOT_A) << np.uint64(7) & (t[:, 1] | t[:, 2] | t[:, 3] | t[:, 4])),
        popcnt((((u[:, 0] << np.uint64(8)) & ~(u.sum(1) | t.sum(1)) & ~t_patt) & NOT_H) << np.uint64(9) & (t[:, 1] | t[:, 2] | t[:, 3] | t[:, 4])),
    ], axis=1).astype(np.float32)

    # 2. KNIGHT THREATS (zero sliding rays!)
    def k_att(kbb):
        return (
            ((kbb & NOT_A)  << np.uint64(15)) | ((kbb & NOT_H)  << np.uint64(17)) |
            ((kbb & NOT_AB) << np.uint64(6))  | ((kbb & NOT_GH) << np.uint64(10)) |
            ((kbb & NOT_H)  >> np.uint64(15)) | ((kbb & NOT_A)  >> np.uint64(17)) |
            ((kbb & NOT_GH) >> np.uint64(6))  | ((kbb & NOT_AB) >> np.uint64(10))
        )
    u_natt = k_att(u[:, 1]); t_natt = k_att(t[:, 1])
    f_nth = np.stack([
        popcnt(t[:, 2] & u_natt), popcnt(t[:, 3] & u_natt), popcnt(t[:, 4] & u_natt), popcnt((t[:, 1] | t[:, 2] | t[:, 3] | t[:, 4]) & u_natt & ~t_patt),
        popcnt(u[:, 2] & t_natt), popcnt(u[:, 3] & t_natt), popcnt(u[:, 4] & t_natt), popcnt((u[:, 1] | u[:, 2] | u[:, 3] | u[:, 4]) & t_natt & ~u_patt),
    ], axis=1).astype(np.float32)

    # 3. PAWN STRUCTURE (100% cacheable by pawn_key — >95% hit rate on 68000 -> <40 clk amortized!)
    def north_fill(x):
        x = x | (x << np.uint64(8))
        x = x | (x << np.uint64(16))
        x = x | (x << np.uint64(32))
        return x
    def south_fill(x):
        x = x | (x >> np.uint64(8))
        x = x | (x >> np.uint64(16))
        x = x | (x >> np.uint64(32))
        return x

    # Enemy pawns blocking our passed pawns (same file or adjacent files ahead)
    t_front = south_fill(t[:, 0] >> np.uint64(8))
    t_span = t_front | ((t_front & NOT_A) >> np.uint64(1)) | ((t_front & NOT_H) << np.uint64(1))
    u_pass = u[:, 0] & ~t_span & ~south_fill(u[:, 0] >> np.uint64(8))  # frontmost passed pawn on file!

    u_front = north_fill(u[:, 0] << np.uint64(8))
    u_span = u_front | ((u_front & NOT_A) >> np.uint64(1)) | ((u_front & NOT_H) << np.uint64(1))
    t_pass = t[:, 0] & ~u_span & ~north_fill(t[:, 0] << np.uint64(8))

    # Isolated, doubled, connected pawns
    u_files = north_fill(south_fill(u[:, 0]))
    t_files = north_fill(south_fill(t[:, 0]))
    u_adj_f = ((u_files & NOT_A) >> np.uint64(1)) | ((u_files & NOT_H) << np.uint64(1))
    t_adj_f = ((t_files & NOT_A) >> np.uint64(1)) | ((t_files & NOT_H) << np.uint64(1))
    u_iso = popcnt(u[:, 0] & ~u_adj_f)
    t_iso = popcnt(t[:, 0] & ~t_adj_f)
    u_dbl = popcnt(u[:, 0] & north_fill(u[:, 0] << np.uint64(8)))
    t_dbl = popcnt(t[:, 0] & south_fill(t[:, 0] >> np.uint64(8)))
    u_conn = popcnt(u[:, 0] & (u_patt | ((u[:, 0] & NOT_A) >> np.uint64(1)) | ((u[:, 0] & NOT_H) << np.uint64(1))))
    t_conn = popcnt(t[:, 0] & (t_patt | ((t[:, 0] & NOT_A) >> np.uint64(1)) | ((t[:, 0] & NOT_H) << np.uint64(1))))

    # Passed pawns by rank (ranks 3..6 for us, flipped 4..1 for them) + protected passers + blocked passers!
    occ = (u[:, 0] | u[:, 1] | u[:, 2] | u[:, 3] | u[:, 4] | u[:, 5] |
           t[:, 0] | t[:, 1] | t[:, 2] | t[:, 3] | t[:, 4] | t[:, 5])
    pst_cols = [u_iso, t_iso, u_dbl, t_dbl, u_conn, t_conn,
                popcnt(u_pass & u_patt), popcnt(t_pass & t_patt),
                popcnt((u_pass << np.uint64(8)) & ~occ), popcnt((t_pass >> np.uint64(8)) & ~occ)]
    for rk in range(2, 7):  # ranks 3..7 (0-indexed 2..6)
        rm_u = np.uint64(0xFF) << np.uint64(rk * 8)
        rm_t = np.uint64(0xFF) << np.uint64((7 - rk) * 8)
        pst_cols.append(popcnt(u_pass & rm_u))
        pst_cols.append(popcnt(t_pass & rm_t))
    # King pawn shield (pawns directly in front of king: 3 squares 1 rank ahead + 3 squares 2 ranks ahead)
    uk_sh1 = (u[:, 5] << np.uint64(8)) | ((u[:, 5] & NOT_A) << np.uint64(7)) | ((u[:, 5] & NOT_H) << np.uint64(9))
    uk_sh2 = uk_sh1 << np.uint64(8)
    tk_sh1 = (t[:, 5] >> np.uint64(8)) | ((t[:, 5] & NOT_A) >> np.uint64(9)) | ((t[:, 5] & NOT_H) >> np.uint64(7))
    tk_sh2 = tk_sh1 >> np.uint64(8)
    pst_cols.extend([
        popcnt(u[:, 0] & uk_sh1), popcnt(u[:, 0] & uk_sh2),
        popcnt(t[:, 0] & tk_sh1), popcnt(t[:, 0] & tk_sh2),
        # Open files on our king / their king!
        (popcnt((u[:, 5] | (u[:, 5] << np.uint64(8))) & ~u_files) > 0).astype(np.float32),
        (popcnt((t[:, 5] | (t[:, 5] >> np.uint64(8))) & ~t_files) > 0).astype(np.float32),
        # Enemy pawns storming our king!
        popcnt(t[:, 0] & (uk_sh2 | (uk_sh2 << np.uint64(8)))),
        popcnt(u[:, 0] & (tk_sh2 | (tk_sh2 >> np.uint64(8)))),
    ])
    f_pst = np.stack(pst_cols, axis=1).astype(np.float32)

    # 4. FULL SLIDING ATTACK ORACLE (Kogge-Stone bitboards — ONLY for oracle comparison, NOT for 68000!)
    empty = ~occ
    def slide(gen, shift_fn, mask):
        g = gen.copy()
        for _ in range(6):
            g |= shift_fn(g & mask) & empty
        return shift_fn(g & mask)
    def rook_att(rbb):
        return (
            slide(rbb, lambda x: x << np.uint64(8), np.uint64(0xFFFFFFFFFFFFFFFF)) |
            slide(rbb, lambda x: x >> np.uint64(8), np.uint64(0xFFFFFFFFFFFFFFFF)) |
            slide(rbb, lambda x: x << np.uint64(1), NOT_H) |
            slide(rbb, lambda x: x >> np.uint64(1), NOT_A)
        )
    def bish_att(bbb):
        return (
            slide(bbb, lambda x: x << np.uint64(9), NOT_H) |
            slide(bbb, lambda x: x << np.uint64(7), NOT_A) |
            slide(bbb, lambda x: x >> np.uint64(7), NOT_H) |
            slide(bbb, lambda x: x >> np.uint64(9), NOT_A)
        )
    u_batt = bish_att(u[:, 2]); t_batt = bish_att(t[:, 2])
    u_ratt = rook_att(u[:, 3]); t_ratt = rook_att(t[:, 3])
    u_qatt = rook_att(u[:, 4]) | bish_att(u[:, 4]); t_qatt = rook_att(t[:, 4]) | bish_att(t[:, 4])
    u_katt = (
        ((u[:, 5] & NOT_A) >> np.uint64(1)) | ((u[:, 5] & NOT_H) << np.uint64(1)) |
        (u[:, 5] << np.uint64(8)) | (u[:, 5] >> np.uint64(8)) |
        ((u[:, 5] & NOT_A) << np.uint64(7)) | ((u[:, 5] & NOT_H) << np.uint64(9)) |
        ((u[:, 5] & NOT_A) >> np.uint64(9)) | ((u[:, 5] & NOT_H) >> np.uint64(7))
    )
    t_katt = (
        ((t[:, 5] & NOT_A) >> np.uint64(1)) | ((t[:, 5] & NOT_H) << np.uint64(1)) |
        (t[:, 5] << np.uint64(8)) | (t[:, 5] >> np.uint64(8)) |
        ((t[:, 5] & NOT_A) << np.uint64(7)) | ((t[:, 5] & NOT_H) << np.uint64(9)) |
        ((t[:, 5] & NOT_A) >> np.uint64(9)) | ((t[:, 5] & NOT_H) >> np.uint64(7))
    )
    u_all = u_patt | u_natt | u_batt | u_ratt | u_qatt | u_katt
    t_all = t_patt | t_natt | t_batt | t_ratt | t_qatt | t_katt
    # Hanging pieces (attacked by opponent & NOT defended by own!) + minor/rook/queen threats + mobility!
    u_minor = u_patt | u_natt | u_batt
    t_minor = t_patt | t_natt | t_batt
    f_ray = np.stack([
        popcnt(t[:, 1] & u_all & ~t_all), popcnt(t[:, 2] & u_all & ~t_all), popcnt(t[:, 3] & u_all & ~t_all), popcnt(t[:, 4] & u_all & ~t_all),
        popcnt(u[:, 1] & t_all & ~u_all), popcnt(u[:, 2] & t_all & ~u_all), popcnt(u[:, 3] & t_all & ~u_all), popcnt(u[:, 4] & t_all & ~u_all),
        popcnt(t[:, 3] & u_minor), popcnt(t[:, 4] & (u_minor | u_ratt)),
        popcnt(u[:, 3] & t_minor), popcnt(u[:, 4] & (t_minor | t_ratt)),
        popcnt(u_batt & ~t_patt) / 10.0, popcnt(t_batt & ~u_patt) / 10.0,
        popcnt(u_ratt & ~t_patt) / 14.0, popcnt(t_ratt & ~u_patt) / 14.0,
        popcnt(u_qatt & ~t_patt) / 20.0, popcnt(t_qatt & ~u_patt) / 20.0,
        popcnt(u_all & t_katt), popcnt(t_all & u_katt),  # king-ring attackers!
    ], axis=1).astype(np.float32)

    return f_pth, f_nth, f_pst, f_ray


def main():
    dev = torch.device("cuda")
    d_dev = et.load_unseen_trees()
    vus, vth, _, _ = et.extract_features(0, d_dev)

    # Exact X1_WISE_4T baseline predictions on dev & split==0 trees.bin
    w0, b0, w1, b1, u1, h1 = tx.read_h36_net(BIG / "models/X1_WISE_4T.net")
    idx_q, b0_q, _, _, _, _ = tx.quant_export36(w0, b0, w1, b1, u1, h1)
    ref_h = tx.parse_header(BIG / "models/X1_WISE_4T.nnue_data_v33.h")
    perm = tx.get_x1_perm()

    def base_pred(us_a, th_a, bkt_a, mat_a):
        p, _, _, _, _, _ = tx.eval_exact_integer_h112(
            idx_q[:, perm], b0_q[perm],
            ref_h["NNUE_W1"].reshape(8, 2, 112), ref_h["NNUE_B1"],
            ref_h["NNUE_U1"].reshape(8, 2, 112), ref_h["NNUE_H1"].reshape(8, 2, 112),
            us_a, th_a, bkt_a, mat_a,
        )
        return p.astype(np.float32)

    print("Extracting cheap & oracle features on 181k unseen dev_trees...", flush=True)
    b_dev = base_pred(vus, vth, d_dev["bkt"], d_dev["mat_stm"])
    pth_d, nth_d, pst_d, ray_d = extract_cheap_features_batch(
        d_dev["sq"], d_dev["pc"], d_dev["nf"], d_dev["stm"], d_dev["wk"], d_dev["bk"])
    gf_d, _, _, _ = extract_global_feats_from_indices(vus, vth)

    rows = np.fromfile(tg.TREES_BIN, dtype=tg.ENV_ROW)
    rows = rows[rows["split"] == 0]
    N_tr = len(rows)
    nf = rows["nf"].astype(np.int32); stm = rows["stm"].astype(np.int32)
    wk = rows["wk"].astype(np.int32); bk = rows["bk"].astype(np.int32)
    sq = rows["sq"].astype(np.int32); pc = rows["pc"].astype(np.int32)
    valid = np.arange(32)[None, :] < nf[:, None]
    us_tr = np.empty((N_tr, 32), dtype=np.int32); th_tr = np.empty((N_tr, 32), dtype=np.int32)
    for half, dst in ((0, us_tr), (1, th_tr)):
        s = stm ^ half; k = np.where(s == 0, wk, bk)
        mir = (56 * s) ^ (7 * ((k & 7) >= 4)); rel = (pc // 6) ^ s[:, None]
        dst[:] = np.where(valid, 64 * (rel * 6 + (pc % 6)) + (sq ^ mir[:, None]), 768)
    bkt_tr = rows["bkt"].astype(np.int32)
    sign = np.where(stm == 1, -1.0, 1.0).astype(np.float32)
    mat_tr = rows["mat"].astype(np.float32) * sign
    y_tr = rows["sf"].astype(np.float32) * sign * 0.90

    print(f"Extracting cheap & oracle features on {N_tr:,} disjoint split==0 boards...", flush=True)
    b_tr = base_pred(us_tr, th_tr, bkt_tr, mat_tr)
    pth_t, nth_t, pst_t, ray_t = extract_cheap_features_batch(
        rows["sq"], rows["pc"], rows["nf"], rows["stm"], rows["wk"], rows["bk"])
    gf_t, _, _, _ = extract_global_feats_from_indices(us_tr, th_tr)

    sd0, op0, _ = et.score_predictions(b_dev, d_dev, "sf19")
    qsd0, qop0, _ = et.score_predictions(b_dev, d_dev, "sf19_q")
    (qu0, _), (ta0, _) = et.score_quiet_tactical(b_dev, d_dev)
    print(f"\n{'Feature Set (residual on frozen X1_WISE_4T)':42s} | {'sf19':>12s} {'ord%':>10s} | {'q_sd':>11s} {'q_ord%':>10s} | {'qui':>7s} {'tac':>7s}", flush=True)
    print("-" * 116, flush=True)
    print(f"{'0. Baseline X1_WISE_4T (no residual)':42s} | {sd0:6.2f}(+0.00) {op0:5.2f}(+0.00)| {qsd0:6.2f}(+0.00) {qop0:5.2f}% | {qu0:7.2f} {ta0:7.2f}", flush=True)

    Y_t = torch.from_numpy(y_tr).to(dev)
    B_t = torch.from_numpy(b_tr).to(dev)
    BK_t = torch.from_numpy(bkt_tr.astype(np.int64)).to(dev)
    BK_d = torch.from_numpy(d_dev["bkt"].astype(np.int64)).to(dev)

    def test_feat(label, x_tr_np, x_dev_np):
        X_t = torch.from_numpy(x_tr_np).to(dev)
        X_d = torch.from_numpy(x_dev_np).to(dev)
        D = X_t.shape[1]
        # Phase-conditioned tiny residual MLP: D -> 32 -> 8 (one output per phase bucket!)
        class TinyRes(nn.Module):
            def __init__(self):
                super().__init__()
                self.net = nn.Sequential(nn.Linear(D, 32), nn.ReLU(), nn.Linear(32, 8))
            def forward(self, x, bk):
                return self.net(x)[torch.arange(len(bk), device=x.device), bk] * 100.0
        m = TinyRes().to(dev)
        opt = torch.optim.AdamW(m.parameters(), lr=3e-3, weight_decay=1e-4)
        ks = 0.005756462732 / 1.57
        for _ in range(1500):
            idx = torch.randint(0, N_tr, (16384,), device=dev)
            p = B_t[idx] + m(X_t[idx], BK_t[idx])
            loss = ((torch.sigmoid(p * ks) - torch.sigmoid(Y_t[idx] * ks)) ** 2).mean()
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step()
        m.eval()
        with torch.no_grad():
            res_d = np.concatenate([m(X_d[i:i+16384], BK_d[i:i+16384]).cpu().numpy() for i in range(0, len(X_d), 16384)])
        p_d = b_dev + res_d
        sd, op, _ = et.score_predictions(p_d, d_dev, "sf19")
        qsd, qop, _ = et.score_predictions(p_d, d_dev, "sf19_q")
        (qu, _), (ta, _) = et.score_quiet_tactical(p_d, d_dev)
        print(f"{label:42s} | {sd:6.2f}({sd-sd0:+5.2f}) {op:5.2f}({op-op0:+5.2f})| {qsd:6.2f}({qsd-qsd0:+5.2f}) {qop:5.2f}% | {qu:7.2f} {ta:7.2f}", flush=True)

    # Control: phase bias/scale only (1 dummy feature = 1.0)
    test_feat("1. Phase bias/temp control (0 clk)",        np.ones((N_tr, 1), np.float32), np.ones((len(b_dev), 1), np.float32))
    test_feat("2. Pawn Threats ONLY (~140 clk, 0 rays)",   pth_t, pth_d)
    test_feat("3. Knight Threats ONLY (~160 clk, 0 rays)", nth_t, nth_d)
    test_feat("4. Pawn + Knight Threats (~250 clk)",       np.hstack([pth_t, nth_t]), np.hstack([pth_d, nth_d]))
    test_feat("5. Pawn Structure Cache (<40 clk amort)",   pst_t, pst_d)
    test_feat("6. Global Imbalance/BishPair (~100 clk)",   gf_t, gf_d)
    test_feat("7. ALL Zero-Ray Cheap (Pth+Nth+Pst+Imbal)", np.hstack([pth_t, nth_t, pst_t, gf_t]), np.hstack([pth_d, nth_d, pst_d, gf_d]))
    test_feat("8. ORACLE: Sliding Ray Threats (~15k clk)", ray_t, ray_d)
    test_feat("9. ORACLE: ALL Cheap + Sliding Rays",       np.hstack([pth_t, nth_t, pst_t, gf_t, ray_t]), np.hstack([pth_d, nth_d, pst_d, gf_d, ray_d]))


if __name__ == "__main__":
    main()
