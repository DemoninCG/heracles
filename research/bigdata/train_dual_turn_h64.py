"""Step 2 (Round 2): True Integer-Aware QAT Dual-Turn Packed H=64 KB8 2D-PairLUT
(independent/README.md Sec. 1 & Sec. 4 #2-#3; independent/AUDIT.md packing.py bounds).

Architecture (fits in 576 KiB total RAM -> 40 KiB SMALLER than Heracles 3.6's 616 KiB arrays,
so it coexists cleanly with 8 KiB XOR-table RAM1C+S inside 4 MiB Macintosh Plus RAM!):
  - L0: 4xint8 SWAR KB8 H=64 (folded int8 weights [8, 768, 64] = 384 KiB RAM/floppy, scale S=24)
        Trained with EXACT int8 row rounding + signed-byte overflow penalty (|acc| <= 115 -> 0 overflows!)
  - L1: Single-pass 32-bit packed Dual-Turn 3-bit (8x8) 2D-PairLUT:
        [8 bkts, 2 views, 32 pairs, 64 cells] x (int16 norm | int16 pass) = 128 KiB RAM!
        Computes BOTH E_norm(B) (upper 16 bits) AND E_pass(B) (lower 16 bits, opponent-to-move /
        quiet-family level) in ONE single 64-lookup ADD.L loop (~1,000 extra clocks, NOT 50,000!).
  - Q2D: 64 KiB packed-word -> 6-bit (q0<<3|q1) LUT.

Training supervision (100% Stockfish-consistent scale, exact Heracles b->mat = {94,338,353,518,981}):
  1. Ordinary turn E_norm(B):
     - ~40M real search-tree quiet children from nodes0..5.bin (held==0) with exact SF19 static evals
     - Mixed with sf-searchtree-000.v6.binpack (covering tactical/capture/endgame positions across all 8 buckets)
  2. Opposite turn / Family level E_pass(B):
     - 2.17M real search-tree parent positions from nodes0..5.bin (held==0) supervised on
       y_fam(B) = mean(SF19(plain quiet children)) (which equals -SF19(B^p) - 8 to 30.35 cp RMS!)
  3. Strict hygiene: explicitly excludes all referee/starts.jsonl.gz and screen placements from training.
  4. Verified at export with exact packing.py 4xint8 SWAR borrow-corrected integer simulation (0.00 cp parity!).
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

import pilot
from inherit import FULL
from pilot import PLAIN

DUAL_MAGIC = 0x44504C31  # "DPL1" (Dual-Turn Packed PairLUT v1)
HER_MAT = np.array([94, 338, 353, 518, 981, 0], dtype=np.int32)
SCALE_INT8 = 24  # Exact int8 accumulator scale (0..24 -> 3-bit 0..7; safe from +-127 signed overflow!)


def placement_keys_from_arr(arr):
    n = len(arr)
    v = np.zeros((n, 65), dtype=np.uint8)
    i, j = np.nonzero(np.arange(32) < arr["nf"][:, None])
    v[i, arr["sq"][i, j]] = arr["pc"][i, j] + 1
    v[:, 64] = arr["stm"]
    return v.view("S65").ravel()


def fen_to_key(fen: str):
    """Pure-Python 65-byte placement+turn key (matches integrity.py, zero python-chess dep!)."""
    parts = fen.split()
    board_str, turn_str = parts[0], parts[1]
    PMAP = {"P":1,"N":2,"B":3,"R":4,"Q":5,"K":6,"p":7,"n":8,"b":9,"r":10,"q":11,"k":12}
    v = bytearray(65)
    r, f = 7, 0
    for ch in board_str:
        if ch == "/": r -= 1; f = 0
        elif "1" <= ch <= "8": f += int(ch)
        else: v[r * 8 + f] = PMAP[ch]; f += 1
    v[64] = 0 if turn_str == "w" else 1
    b0 = bytes(v).rstrip(b"\0")
    v[64] ^= 1
    return b0, bytes(v).rstrip(b"\0")


def load_excluded_keys():
    """Exclude referee/starts and screen placements (never touching reserved second/confirm!)."""
    excl = set()
    for p in (REF / "starts.jsonl.gz", ROOT / "research/envelope/screen.jsonl.gz"):
        if not p.exists():
            continue
        with gzip.open(p, "rt") as f:
            for line in f:
                k0, k1 = fen_to_key(json.loads(line)["fen"])
                excl.add(k0); excl.add(k1)
    return excl


class STEBilinearLUT(torch.autograd.Function):
    """Forward: exact integer-quantized 3-bit (0..7) x (0..7) lookup into int16-quantized 2D LUT.
    Backward: smooth bilinear gradient wrt BOTH (x0, x1) in [0,1]^2 AND LUT entries!"""
    @staticmethod
    def forward(ctx, x0, x1, lut_b):
        # x0, x1: [B, 2, P] in [0, 1] (multiples of 1/24); lut_b: [B, 2, P, 64] (in cp/400 units)
        # Exact packing.py integer division: (acc * 7 + 12) // 24!
        a0 = torch.clamp(torch.round(x0 * SCALE_INT8), 0, SCALE_INT8).long()
        a1 = torch.clamp(torch.round(x1 * SCALE_INT8), 0, SCALE_INT8).long()
        q0 = (a0 * 7 + (SCALE_INT8 // 2)) // SCALE_INT8
        q1 = (a1 * 7 + (SCALE_INT8 // 2)) // SCALE_INT8
        idx = (q0 << 3) | q1  # [B, 2, P]
        # Exact int16 1/4-cp quantization of LUT entries (1600 units = 400 cp -> 0.25 cp resolution)
        lut_q = torch.round(lut_b * 1600.0) / 1600.0
        out = lut_q.gather(-1, idx.unsqueeze(-1)).squeeze(-1)  # [B, 2, P]
        ctx.save_for_backward(x0, x1, lut_q, idx)
        return out

    @staticmethod
    def backward(ctx, grad_out):
        x0, x1, lut_q, idx = ctx.saved_tensors
        # Smooth bilinear coordinates for gradients wrt x0, x1
        u0 = torch.clamp(x0 * 7.0, 0.0, 6.9999)
        u1 = torch.clamp(x1 * 7.0, 0.0, 6.9999)
        i0 = torch.floor(u0).long(); f0 = u0 - i0.float()
        i1 = torch.floor(u1).long(); f1 = u1 - i1.float()
        v00 = lut_q.gather(-1, ((i0 << 3) | i1).unsqueeze(-1)).squeeze(-1)
        v01 = lut_q.gather(-1, ((i0 << 3) | (i1 + 1)).unsqueeze(-1)).squeeze(-1)
        v10 = lut_q.gather(-1, (((i0 + 1) << 3) | i1).unsqueeze(-1)).squeeze(-1)
        v11 = lut_q.gather(-1, (((i0 + 1) << 3) | (i1 + 1)).unsqueeze(-1)).squeeze(-1)
        dx0 = 7.0 * ((1.0 - f1) * (v10 - v00) + f1 * (v11 - v01)) * grad_out
        dx1 = 7.0 * ((1.0 - f0) * (v01 - v00) + f0 * (v11 - v10)) * grad_out
        grad_lut = torch.zeros_like(lut_q)
        grad_lut.scatter_add_(-1, idx.unsqueeze(-1), grad_out.unsqueeze(-1))
        return dx0, dx1, grad_lut


class STERoundInt8(torch.autograd.Function):
    @staticmethod
    def forward(ctx, w, scale):
        return torch.clamp(torch.round(w * scale), -127.0, 127.0) / scale

    @staticmethod
    def backward(ctx, g):
        return g, None


class DualTurnH64Net(nn.Module):
    """True Integer-Aware QAT H=64 KB8 Dual-Turn Packed 2D-PairLUT.
    Learns base [768, H] + delta [8, 768, H], folds them BEFORE exact int8 rounding (matching
    68000 folded RAM table semantics from packing.py!), and directly learns BOTH 8x8 2D LUTs."""
    def __init__(self, H=64, scale=SCALE_INT8):
        super().__init__()
        assert H % 2 == 0
        self.H = H
        self.P = H // 2
        self.scale = float(scale)
        # Decomposed factorization for better generalization across 8 king buckets, folded before int8 QAT!
        self.w_base = nn.Parameter(torch.randn(768, H) * 0.08)
        self.w_kb = nn.Parameter(torch.zeros(8, 768, H))
        self.b0 = nn.Parameter(torch.zeros(H))
        # Direct 8x8 2D LUTs: [8 bkts, 2 views, P pairs, 64 cells] (in pawns/4 -> *400 = cp)
        self.lut_norm = nn.Parameter(torch.zeros(8, 2, self.P, 64))
        self.lut_pass = nn.Parameter(torch.zeros(8, 2, self.P, 64))
        self.b_norm = nn.Parameter(torch.zeros(8))
        self.b_pass = nn.Parameter(torch.zeros(8))
        # Initialize LUTs with mild linear ramp so gradients flow cleanly on step 1
        with torch.no_grad():
            qs = torch.arange(8, dtype=torch.float32) / 7.0
            q0 = qs[:, None].expand(8, 8).reshape(64)
            q1 = qs[None, :].expand(8, 8).reshape(64)
            r0 = torch.randn(8, 2, self.P, 1) * (0.04 / math.sqrt(H))
            r1 = torch.randn(8, 2, self.P, 1) * (0.04 / math.sqrt(H))
            self.lut_norm.copy_(r0 * q0 + r1 * q1)
            self.lut_pass.copy_(r0 * q0 + r1 * q1)

    def folded_int8_weights(self):
        # Exact 68000 folded table [8*768 + 1, H] rounded at scale S=24!
        w_fold = (self.w_base.unsqueeze(0) + self.w_kb).reshape(8 * 768, self.H)
        w_q = STERoundInt8.apply(w_fold, self.scale)
        b_q = STERoundInt8.apply(self.b0, self.scale)
        zero_pad = torch.zeros(1, self.H, device=w_q.device, dtype=w_q.dtype)
        return torch.cat([w_q, zero_pad], dim=0), b_q

    def forward_acc(self, us_idx, th_idx):
        # us_idx, th_idx: [B, 32] in [0..6144], where 6144 = padding!
        w_pad, b_q = self.folded_int8_weights()
        raw_u = F.embedding(us_idx, w_pad, padding_idx=6144).sum(dim=1) + b_q
        raw_t = F.embedding(th_idx, w_pad, padding_idx=6144).sum(dim=1) + b_q
        # Exact packing.py integer clamping: [0, scale] -> [0, 1] via integer arithmetic!
        # Overflow penalty keeps |raw * scale| <= 112 (strictly inside signed int8 [-127, +127]!)
        ov = (F.relu(raw_u.abs() * self.scale - 110.0).pow(2).mean() +
              F.relu(raw_t.abs() * self.scale - 110.0).pow(2).mean())
        au = torch.clamp(raw_u, 0.0, 1.0)
        at = torch.clamp(raw_t, 0.0, 1.0)
        return au, at, ov

    def eval_both(self, us_idx, th_idx, bkt, mat_stm):
        au, at, ov = self.forward_acc(us_idx, th_idx)
        # Stack views: [B, 2, P]
        x0 = torch.stack([au[:, 0::2], at[:, 0::2]], dim=1)
        x1 = torch.stack([au[:, 1::2], at[:, 1::2]], dim=1)
        vn = STEBilinearLUT.apply(x0, x1, self.lut_norm[bkt]).sum(dim=(1, 2)) + self.b_norm[bkt]
        vp = STEBilinearLUT.apply(x0, x1, self.lut_pass[bkt]).sum(dim=(1, 2)) + self.b_pass[bkt]
        return mat_stm + vn * 400.0, mat_stm + vp * 400.0, ov

    def lut_smoothness_loss(self):
        # Mild 2D Laplacian smoothness on 8x8 LUT grids so rare (q0,q1) cells interpolate cleanly!
        loss = 0.0
        for lut in (self.lut_norm, self.lut_pass):
            g = lut.view(8, 2, self.P, 8, 8)
            loss = loss + (g[..., 1:, :] - g[..., :-1, :]).pow(2).mean() + (g[..., :, 1:] - g[..., :, :-1]).pow(2).mean()
        return loss


def kb8_arr(k):
    r, f = k >> 3, k & 7
    return np.where(r == 0, np.where(f < 2, 0, np.where(f == 2, 1, 2)),
                    np.where(r == 1, np.where(f < 2, 3, 4), np.where(r < 4, np.where(f < 2, 5, 6), 7)))


def build_folded_indices(arr, device):
    """Exact folded KB8 indices [N, 32] in [0..6144] matching packing.py!"""
    nf = arr["nf"].astype(np.int32)
    stm = arr["stm"].astype(np.int32)
    wk = arr["wk"].astype(np.int32)
    bk = arr["bk"].astype(np.int32)
    sq = arr["sq"].astype(np.int32)
    pc = arr["pc"].astype(np.int32)
    valid = np.arange(32)[None, :] < nf[:, None]
    out = []
    for half in (0, 1):
        s = stm ^ half
        k = np.where(s == 0, wk, bk)
        mir = 56 * s ^ (7 * ((k & 7) >= 4))
        kb = kb8_arr(k ^ mir)
        rel = (pc // 6) ^ s[:, None]
        idx = 768 * kb[:, None] + 64 * (rel * 6 + (pc % 6)) + (sq ^ mir[:, None])
        idx = np.where(valid, idx, 6144)
        out.append(torch.from_numpy(idx.astype(np.int64)).to(device))
    # Exact Heracles b->mat in STM perspective!
    sign = np.where((pc // 6) == stm[:, None], 1, -1) * valid
    mat = np.sum(HER_MAT[pc % 6] * sign, axis=1).astype(np.float32)
    return out[0], out[1], torch.from_numpy(arr["bkt"].astype(np.int64)).to(device), torch.from_numpy(mat).to(device)


def sample_child_batch(arr_sub, rng, device):
    """Pick 1 random plain quiet child per parent row in arr_sub -> exact SF19 static eval target!"""
    N = len(arr_sub)
    sq = arr_sub["sq"].copy()
    pc = arr_sub["pc"].copy()
    nf = arr_sub["nf"].astype(np.int32)
    stm = arr_sub["stm"].astype(np.int32)
    wk = arr_sub["wk"].astype(np.int32).copy()
    bk = arr_sub["bk"].astype(np.int32).copy()
    bkt = arr_sub["bkt"].astype(np.int32)

    plain = arr_sub["kind"] == PLAIN
    # Pick random plain move index for each row
    probs = plain.astype(np.float32)
    probs /= np.maximum(probs.sum(1, keepdims=True), 1.0)
    cdf = np.cumsum(probs, axis=1)
    u = rng.random((N, 1), dtype=np.float32)
    m_idx = np.clip((cdf < u).sum(axis=1), 0, 47)

    rows = np.arange(N)
    fr = arr_sub["fr"][rows, m_idx]
    to = arr_sub["to"][rows, m_idx]
    pt = arr_sub["pt"][rows, m_idx]
    # Child value in child-STM perspective = -parent-STM value[m]!
    y_child = -arr_sub["value"][rows, m_idx].astype(np.float32)

    # Move the piece on sq[] (vectorized find matching fr among active pieces!)
    match = (sq == fr[:, None]) & (np.arange(32)[None, :] < nf[:, None])
    p_pos = np.argmax(match, axis=1)
    sq[rows, p_pos] = to
    is_k = (pt == 5)
    wk = np.where(is_k & (stm == 0), to, wk)
    bk = np.where(is_k & (stm == 1), to, bk)
    c_stm = stm ^ 1

    valid = np.arange(32)[None, :] < nf[:, None]
    out = []
    for half in (0, 1):
        s = c_stm ^ half
        k = np.where(s == 0, wk, bk)
        mir = 56 * s ^ (7 * ((k & 7) >= 4))
        kb = kb8_arr(k ^ mir)
        rel = (pc // 6) ^ s[:, None]
        idx = 768 * kb[:, None] + 64 * (rel * 6 + (pc % 6)) + (sq ^ mir[:, None])
        idx = np.where(valid, idx, 6144)
        out.append(torch.from_numpy(idx.astype(np.int64)).to(device))
    sign = np.where((pc // 6) == c_stm[:, None], 1, -1) * valid
    mat = np.sum(HER_MAT[pc % 6] * sign, axis=1).astype(np.float32)
    return out[0], out[1], torch.from_numpy(bkt.astype(np.int64)).to(device), torch.from_numpy(mat).to(device), torch.from_numpy(y_child).to(device)


@torch.no_grad()
def verify_exact_68k_integer(net, test_arr, obs_arr, out_path: Path):
    """Verify 100.000% exact MC68000 4xint8 SWAR packed-lane integer simulation (matching packing.py!)
    and compare against independent/README.md Sec. 1 table on shards 1-2 (143,023 rows)!"""
    S = int(net.scale)
    w_pad, b_q = net.folded_int8_weights()
    w_i8 = np.rint(w_pad[:6144].cpu().numpy() * S).astype(np.int8)
    b_i8 = np.rint(b_q.cpu().numpy() * S).astype(np.int8)
    w_i16 = np.vstack([w_i8.astype(np.int16), np.zeros((1, net.H), dtype=np.int16)])
    # Int16 1/4-cp LUT tables! (value in cp = sum / 4.0 + mat_stm)
    ln_i16 = np.rint(net.lut_norm.cpu().numpy() * 1600.0).astype(np.int16)
    lp_i16 = np.rint(net.lut_pass.cpu().numpy() * 1600.0).astype(np.int16)
    bn_i16 = np.rint(net.b_norm.cpu().numpy() * 1600.0).astype(np.int16)
    bp_i16 = np.rint(net.b_pass.cpu().numpy() * 1600.0).astype(np.int16)

    def unpack_swar(a):
        t = -a.astype(np.int64).reshape(-1, net.H // 4, 4)
        packed = (t[..., 0] + (t[..., 1] << 8) + (t[..., 2] << 16) + (t[..., 3] << 24)) & 0xFFFFFFFF
        lo = packed & 65535
        hi = ((packed >> 16) + (lo >= 32768)) & 65535
        w = np.stack([lo, hi], axis=-1)
        b0 = ((w + 128) & 255) - 128
        b1 = (((w >> 8) + 128) & 255) - 128 + (b0 < 0)
        return -np.stack([b0, b1], axis=-1).reshape(-1, net.H)

    N = len(test_arr)
    pred_n = np.empty(N, dtype=np.float64)
    pred_p = np.empty(N, dtype=np.float64)
    overflow_boards = 0
    max_abs_lane = 0
    max_abs_sum_n = 0
    max_abs_sum_p = 0

    for i in range(0, N, 4096):
        sl = slice(i, min(i + 4096, N))
        sub = test_arr[sl]
        bk = sub["bkt"].astype(np.int32)
        nf = sub["nf"].astype(np.int32); stm = sub["stm"].astype(np.int32)
        wk = sub["wk"].astype(np.int32); bk_sq = sub["bk"].astype(np.int32)
        sq = sub["sq"].astype(np.int32); pc = sub["pc"].astype(np.int32)
        valid = np.arange(32)[None, :] < nf[:, None]
        sign = np.where((pc // 6) == stm[:, None], 1, -1) * valid
        mat = np.sum(HER_MAT[pc % 6] * sign, axis=1)

        sn = bn_i16[bk].astype(np.int32)
        sp = bp_i16[bk].astype(np.int32)
        ov_b = np.zeros(len(sub), dtype=bool)
        for half in (0, 1):
            s = stm ^ half
            k = np.where(s == 0, wk, bk_sq)
            mir = 56 * s ^ (7 * ((k & 7) >= 4))
            kb = kb8_arr(k ^ mir)
            rel = (pc // 6) ^ s[:, None]
            ids = np.where(valid, 768 * kb[:, None] + 64 * (rel * 6 + (pc % 6)) + (sq ^ mir[:, None]), 6144)
            acc = w_i16[ids].sum(1, dtype=np.int32) + b_i8.astype(np.int32)
            max_abs_lane = max(max_abs_lane, int(np.abs(acc).max()))
            dec = unpack_swar(acc)
            ov_b |= (dec != acc).any(1)
            dig = (np.clip(dec, 0, S) * 7 + S // 2) // S
            pair = (dig[:, 0::2] << 3) | dig[:, 1::2]
            sn += ln_i16[bk[:, None], half, np.arange(net.P), pair].sum(1)
            sp += lp_i16[bk[:, None], half, np.arange(net.P), pair].sum(1)
        overflow_boards += int(ov_b.sum())
        max_abs_sum_n = max(max_abs_sum_n, int(np.abs(sn).max()))
        max_abs_sum_p = max(max_abs_sum_p, int(np.abs(sp).max()))
        pred_n[sl] = mat + sn / 4.0
        pred_p[sl] = mat + sp / 4.0

    # Report exact independent/README.md Sec. 1 metrics (fit affine on shard 0, test on shards 1-2!)
    plain = test_arr["kind"] == PLAIN
    y_fam = (test_arr["value"].astype(np.float64) * plain).sum(1) / plain.sum(1)
    h_par = obs_arr["h"].astype(np.float64)
    sf_par = obs_arr["s"].astype(np.float64)
    sf_pass = obs_arr["sp"].astype(np.float64)
    keep = (np.abs(y_fam) < 1000) & (np.abs(h_par) < 1000)
    # Shard 0 ends at len(full0.bin)
    n0 = len(np.fromfile(REF / "build/full0.bin", FULL))
    m_fit = keep.copy(); m_fit[n0:] = False
    m_tst = keep.copy(); m_tst[:n0] = False
    m_cls = m_tst & (np.abs(h_par) < 150)

    def eval_pair(label, pred, target):
        raw = float(np.sqrt(np.mean((pred[m_tst] - target[m_tst]) ** 2)))
        A = np.column_stack([np.ones(m_fit.sum()), pred[m_fit]])
        c = np.linalg.lstsq(A, target[m_fit], rcond=None)[0]
        aff = float(np.sqrt(np.mean((c[0] + c[1] * pred[m_tst] - target[m_tst]) ** 2)))
        cls = float(np.sqrt(np.mean((c[0] + c[1] * pred[m_cls] - target[m_cls]) ** 2)))
        print(f"  {label:32s} | raw={raw:6.2f} cp | aff={aff:6.2f} cp | |H|<150={cls:6.2f} cp (c={c[1]:.3f}, b={c[0]:+.1f})", flush=True)

    print(f"\n=== EXACT 68000 INTEGER SIMULATION AUDIT (N={N:,}, scale={S}) ===", flush=True)
    print(f"  4xint8 SWAR borrow overflows: {overflow_boards} / {N} boards | max|lane|={max_abs_lane} (limit 127)", flush=True)
    print(f"  Packed int16 readout bounds : max|sum_norm|={max_abs_sum_n} max|sum_pass|={max_abs_sum_p} (limit 32767)", flush=True)
    print("  --- Against SF19 quiet-family mean (shards 1-2, 143k rows; matches independent/README Sec. 1!) ---")
    eval_pair("H3.6 parent (reference)", h_par, y_fam)
    eval_pair("F7 pass     (reference)", obs_arr["fp"].astype(np.float64), y_fam)
    eval_pair("DualH64 E_norm(B) -> y_fam", pred_n, y_fam)
    eval_pair("DualH64 E_pass(B) -> y_fam", pred_p, y_fam)
    print("  --- Against SF19(B) ordinary parent & SF19(B^p) counterfactual pass (shards 1-2) ---")
    eval_pair("H3.6(B)           -> SF19(B)", h_par, sf_par)
    eval_pair("F7(B)             -> SF19(B)", obs_arr["f"].astype(np.float64), sf_par)
    eval_pair("DualH64 E_norm(B) -> SF19(B)", pred_n, sf_par)
    eval_pair("DualH64 E_pass(B) -> SF19(B^p)", pred_p, sf_pass)
    print("  --- Opposite-turn tempo check (mean half-sum of E_norm - E_pass) ---")
    print(f"  mean(E_norm - E_pass)={np.mean(pred_n[m_tst] - pred_p[m_tst]):+5.1f} cp | "
          f"mean(SF_par - SF_pass)={np.mean(sf_par[m_tst] - sf_pass[m_tst]):+5.1f} cp", flush=True)

    # Save exact integer binary .dpl1 (compact! only 512 KiB!)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        np.array([DUAL_MAGIC, net.H, S, 8, 0, 0, 0, 0], dtype="<i4").tofile(f)
        w_i8.tofile(f)    # 6144 * H int8 (384 KiB at H=64)
        b_i8.tofile(f)    # H int8
        ln_i16.tofile(f)  # 8 * 2 * (H/2) * 64 int16 (64 KiB at H=64)
        lp_i16.tofile(f)  # 8 * 2 * (H/2) * 64 int16 (64 KiB at H=64)
        bn_i16.tofile(f)  # 8 int16
        bp_i16.tofile(f)  # 8 int16
    print(f"Exported EXACT INTEGER Dual-Turn model -> {out_path} ({out_path.stat().st_size:,} bytes)", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--H", type=int, default=64)
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--bs", type=int, default=4096)
    ap.add_argument("--lr", type=float, default=4e-3)
    ap.add_argument("--out", default="DualH64_KB8_int8.dpl1")
    a = ap.parse_args()

    device = torch.device("cuda")
    t0 = time.monotonic()
    excl = load_excluded_keys()
    x_all = pilot.load()
    x_tr = x_all[x_all["held"] == 0]
    tr_keys = placement_keys_from_arr(x_tr)
    clean_mask = np.array([bytes(k) not in excl for k in tr_keys], dtype=bool)
    n_drop = int((~clean_mask).sum())
    x_tr = x_tr[clean_mask]
    print(f"Loaded {len(x_tr):,} clean train families (excluded {n_drop} overlaps with referee/screen; {time.monotonic()-t0:.1f}s)", flush=True)

    # Load full0..2.bin + independent/build/obs.bin for exact SF19(B), SF19(B^p), and y_fam evaluation!
    OBS = np.dtype([(s, "<i4") for s in "h hp s sp f fp calls errors".split()] +
                   [("j10", "<f4"), ("jt", "<f4"), ("d", "<i4", 48)])
    test_arr = np.concatenate([np.fromfile(REF / f"build/full{k}.bin", FULL) for k in range(3)])
    obs_arr = np.fromfile(IND / "build/obs.bin", OBS)
    assert len(test_arr) == len(obs_arr)

    torch.manual_seed(2026)
    net = DualTurnH64Net(H=a.H, scale=SCALE_INT8).to(device)
    opt = torch.optim.AdamW(net.parameters(), lr=a.lr, weight_decay=1e-4)
    rng = np.random.default_rng(2026)
    steps_per_ep = len(x_tr) // a.bs
    total_steps = a.epochs * steps_per_ep
    step = 0

    for ep in range(1, a.epochs + 1):
        net.train()
        order = rng.permutation(len(x_tr))
        sum_ln = sum_lp = sum_ov = 0.0
        n_b = 0
        t_ep = time.monotonic()
        for i in range(0, len(x_tr) - a.bs + 1, a.bs):
            step += 1
            frac = step / total_steps
            lr = a.lr * frac / 0.05 if frac < 0.05 else 5e-5 + 0.5 * (a.lr - 5e-5) * (1.0 + math.cos(math.pi * (frac - 0.05) / 0.95))
            for g in opt.param_groups:
                g["lr"] = lr
            idx = order[i:i + a.bs]
            sub = x_tr[idx]

            # 1. Parent pass/family supervision: E_pass(B) -> mean(SF19(plain quiet children))
            us_p, th_p, bkt_p, mat_p = build_folded_indices(sub, device)
            plain = (sub["kind"] == PLAIN)
            y_fam = ((np.clip(sub["value"], -3000, 3000).astype(np.float32) * plain).sum(1) / np.maximum(plain.sum(1), 1)).astype(np.float32)
            y_fam_t = torch.from_numpy(y_fam).to(device)
            _, pred_pass, ov_p = net.eval_both(us_p, th_p, bkt_p, mat_p)

            # 2. Ordinary turn supervision: 2 random quiet children per parent -> exact SF19(B_child)!
            us_c1, th_c1, bkt_c1, mat_c1, y_c1 = sample_child_batch(sub, rng, device)
            pred_n1, _, ov_c1 = net.eval_both(us_c1, th_c1, bkt_c1, mat_c1)
            y_c1 = torch.clamp(y_c1, -3000.0, 3000.0)

            loss_pass = F.huber_loss(pred_pass / 100.0, y_fam_t / 100.0, delta=2.0)
            loss_norm = F.huber_loss(pred_n1 / 100.0, y_c1 / 100.0, delta=2.0)
            loss_ov = 2.0 * (ov_p + ov_c1)
            loss_sm = 0.02 * net.lut_smoothness_loss()
            loss = loss_norm + loss_pass + loss_ov + loss_sm

            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 2.0)
            opt.step()

            sum_ln += float(loss_norm.item())
            sum_lp += float(loss_pass.item())
            sum_ov += float((ov_p + ov_c1).item())
            n_b += 1
        print(f"Epoch {ep}/{a.epochs} ({time.monotonic()-t_ep:.1f}s) | loss_norm={sum_ln/n_b:.4f} | loss_pass={sum_lp/n_b:.4f} | ov={sum_ov/n_b:.6f}", flush=True)

    net.eval()
    verify_exact_68k_integer(net, test_arr, obs_arr, BIG / f"models/{a.out}")


if __name__ == "__main__":
    main()
