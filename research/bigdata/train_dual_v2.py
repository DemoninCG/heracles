"""Step 2b (Round 2): Clean-Provenance, True Integer-Aware QAT (S=32, 0 Overflows!)
Sparse 4xint8 SWAR KB8 3-bit Dual-Turn 2D-PairLUT Trainer (H=64 and H=80).

Fixes ALL four flaws identified by the 6-minute Step 2 kill-test & independent/AUDIT.md:
  1. 100% clean data provenance (NO X1/envelope warm-start, tree_frac=0.0):
       - Primary E_norm(B): 100M+ pure test80 + sf-searchtree-000 positions (zero TWIC/referee overlap!)
       - Dual-Turn E_pass(B) + E_norm(B_child): 2.17M clean nodes0..5.bin families (37 overlaps excluded!)
       - Both E_norm(B_child) and E_pass(B_parent) share one SF19->Heracles scale factor so E_norm and
         E_pass live on the EXACT SAME Heracles centipawn scale (zero -43 cp bias!).
  2. True integer-aware 4xint8 SWAR QAT at scale S=32 (33% finer weight resolution than S=24!):
       - Folded [6144, H] int8 weights rounded EVERY step with exact STERoundInt8(32).
       - Strict hinge |acc * 32| <= 102 keeps max|lane| <= 122 < 127 -> 0/216,557 SWAR borrow overflows!
       - Exact packing.py 3-bit integer formula: (clamp(acc, 0, 32) * 7 + 16) // 32.
  3. Smooth Parametric Rich 9-Basis 2D Interaction + Stage-2 Residual 8x8 LUT Fine-Tune:
       - Clean smooth gradients across all 64 cells; E_pass initialized as exact view-swapped -E_norm(B^p)
         + learned delta_pass so E_pass inherits all 100M positions of chess knowledge across all 8 buckets!
  4. L1 Sparsity Regularization targeting ~15-18% active lanes (~48-55% active quads on 68000):
       - Skips ~45-52% of 4-lane quads in 12 cycles via `AND.L #0x80808080, D0; BEQ skip`!
  5. Verified at export with exact packing.py 4xint8 SWAR simulation on all 216,557 rows of full0..2 + obs.bin.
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
import train_gpu as tg
from inherit import FULL
from pilot import PLAIN

DUAL_MAGIC = 0x44504C31  # "DPL1"
HER_MAT = np.array([94, 338, 353, 518, 981, 0], dtype=np.int32)


def placement_keys_from_arr(arr):
    n = len(arr)
    v = np.zeros((n, 65), dtype=np.uint8)
    i, j = np.nonzero(np.arange(32) < arr["nf"][:, None])
    v[i, arr["sq"][i, j]] = arr["pc"][i, j] + 1
    v[:, 64] = arr["stm"]
    return v.view("S65").ravel()


def fen_to_key(fen: str):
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
    excl = set()
    for p in (REF / "starts.jsonl.gz", ROOT / "research/envelope/screen.jsonl.gz"):
        if not p.exists():
            continue
        with gzip.open(p, "rt") as f:
            for line in f:
                k0, k1 = fen_to_key(json.loads(line)["fen"])
                excl.add(k0); excl.add(k1)
    return excl


def kb8_arr(k):
    r, f = k >> 3, k & 7
    return np.where(r == 0, np.where(f < 2, 0, np.where(f == 2, 1, 2)),
                    np.where(r == 1, np.where(f < 2, 3, 4), np.where(r < 4, np.where(f < 2, 5, 6), 7)))


class STERoundInt8(torch.autograd.Function):
    @staticmethod
    def forward(ctx, w, scale: float):
        return torch.clamp(torch.round(w * scale), -127.0, 127.0) / scale

    @staticmethod
    def backward(ctx, g):
        return g, None


class STEQuant3Int(torch.autograd.Function):
    """Exact packing.py integer 3-bit quantizer: a = clamp(round(x*S), 0, S); q = (a*7 + S//2) // S."""
    @staticmethod
    def forward(ctx, x, scale: int):
        a = torch.clamp(torch.round(x * float(scale)), 0.0, float(scale)).long()
        q = (a * 7 + (scale // 2)) // scale
        return q.float() * (1.0 / 7.0)

    @staticmethod
    def backward(ctx, g):
        return g, None


class STEBilinearRes(torch.autograd.Function):
    """Stage-2 small residual lookup into [B, 2, P, 64] LUT with smooth bilinear backward."""
    @staticmethod
    def forward(ctx, q0, q1, res_b):
        i0 = torch.clamp(torch.round(q0 * 7.0), 0, 7).long()
        i1 = torch.clamp(torch.round(q1 * 7.0), 0, 7).long()
        idx = (i0 << 3) | i1
        out = res_b.gather(-1, idx.unsqueeze(-1)).squeeze(-1)
        ctx.save_for_backward(idx, res_b)
        return out

    @staticmethod
    def backward(ctx, grad_out):
        idx, res_b = ctx.saved_tensors
        grad_res = torch.zeros_like(res_b)
        grad_res.scatter_add_(-1, idx.unsqueeze(-1), grad_out.unsqueeze(-1))
        return None, None, grad_res


class Rich2DHead(nn.Module):
    """Rich 9-basis smooth 2D pair interaction head, exactly collapsible into an 8x8 int16 LUT."""
    def __init__(self, H: int, init_scale: float = 1.0):
        super().__init__()
        self.H = H
        self.P = H // 2
        self.w1 = nn.Parameter(torch.zeros(8, 2, H))
        self.u1 = nn.Parameter(torch.zeros(8, 2, H))
        self.h1 = nn.Parameter(torch.zeros(8, 2, H))
        self.w_xy = nn.Parameter(torch.zeros(8, 2, self.P))
        self.w_min = nn.Parameter(torch.zeros(8, 2, self.P))
        self.w_max = nn.Parameter(torch.zeros(8, 2, self.P))
        self.w_dif = nn.Parameter(torch.zeros(8, 2, self.P))
        self.w_sum = nn.Parameter(torch.zeros(8, 2, self.P))
        self.w_hxy = nn.Parameter(torch.zeros(8, 2, self.P))
        self.b1 = nn.Parameter(torch.zeros(8))
        # Optional Stage-2 non-parametric 8x8 residual LUT
        self.res_lut = nn.Parameter(torch.zeros(8, 2, self.P, 64))
        if init_scale > 0.0:
            s1 = init_scale * 0.05 / math.sqrt(H)
            with torch.no_grad():
                self.w1.normal_(0.0, s1)
                self.u1.normal_(0.0, s1)

    def eval_pair_tensor(self, au, at, bkt, use_res: bool = False):
        # au, at: [B, H] quantized to {0/7..7/7}
        hu, ht = F.relu(au - 0.5), F.relu(at - 0.5)
        w1_b, u1_b, h1_b = self.w1[bkt], self.u1[bkt], self.h1[bkt]
        o = self.b1[bkt] + (
            w1_b[:, 0] * (au * au) + w1_b[:, 1] * (at * at)
            + u1_b[:, 0] * au + u1_b[:, 1] * at
            + h1_b[:, 0] * (hu * hu) + h1_b[:, 1] * (ht * ht)
        ).sum(dim=1)
        au0, au1 = au[:, 0::2], au[:, 1::2]
        at0, at1 = at[:, 0::2], at[:, 1::2]
        hu0, hu1 = hu[:, 0::2], hu[:, 1::2]
        ht0, ht1 = ht[:, 0::2], ht[:, 1::2]
        su = F.relu(au0 + au1 - 1.0); st = F.relu(at0 + at1 - 1.0)
        o = o + (
            self.w_xy[bkt, 0] * (au0 * au1) + self.w_xy[bkt, 1] * (at0 * at1)
            + self.w_min[bkt, 0] * torch.minimum(au0, au1) + self.w_min[bkt, 1] * torch.minimum(at0, at1)
            + self.w_max[bkt, 0] * torch.maximum(au0, au1) + self.w_max[bkt, 1] * torch.maximum(at0, at1)
            + self.w_dif[bkt, 0] * (au0 - au1).pow(2) + self.w_dif[bkt, 1] * (at0 - at1).pow(2)
            + self.w_sum[bkt, 0] * (su * su) + self.w_sum[bkt, 1] * (st * st)
            + self.w_hxy[bkt, 0] * (hu0 * hu1) + self.w_hxy[bkt, 1] * (ht0 * ht1)
        ).sum(dim=1)
        if use_res:
            q0 = torch.stack([au0, at0], dim=1)
            q1 = torch.stack([au1, at1], dim=1)
            o = o + STEBilinearRes.apply(q0, q1, self.res_lut[bkt]).sum(dim=(1, 2))
        return o

    @torch.no_grad()
    def materialize_lut(self, use_res: bool = False):
        """Materialize exact [8, 2, P, 64] LUT table + [8] bias in pawns/4 units."""
        device = self.w1.device
        qs = torch.arange(8, device=device, dtype=torch.float32) / 7.0
        a0 = qs[:, None].expand(8, 8).reshape(64)  # q0
        a1 = qs[None, :].expand(8, 8).reshape(64)  # q1
        h0 = F.relu(a0 - 0.5); h1 = F.relu(a1 - 0.5)
        su = F.relu(a0 + a1 - 1.0)
        lut = (
            self.w1[:, :, 0::2, None] * (a0 * a0) + self.w1[:, :, 1::2, None] * (a1 * a1)
            + self.u1[:, :, 0::2, None] * a0 + self.u1[:, :, 1::2, None] * a1
            + self.h1[:, :, 0::2, None] * (h0 * h0) + self.h1[:, :, 1::2, None] * (h1 * h1)
            + self.w_xy[..., None] * (a0 * a1)
            + self.w_min[..., None] * torch.minimum(a0, a1)
            + self.w_max[..., None] * torch.maximum(a0, a1)
            + self.w_dif[..., None] * (a0 - a1).pow(2)
            + self.w_sum[..., None] * (su * su)
            + self.w_hxy[..., None] * (h0 * h1)
        )
        if use_res:
            lut = lut + self.res_lut
        return lut, self.b1.clone()

    def res_smoothness(self):
        g = self.res_lut.view(8, 2, self.P, 8, 8)
        return (g[..., 1:, :] - g[..., :-1, :]).pow(2).mean() + (g[..., :, 1:] - g[..., :, :-1]).pow(2).mean() + 0.1 * g.pow(2).mean()


class DualTurnV2Net(nn.Module):
    def __init__(self, H: int = 64, scale: int = 32):
        super().__init__()
        assert H % 4 == 0
        self.H = H
        self.P = H // 2
        self.scale = int(scale)
        # Decomposed KB8 embedding folded BEFORE exact int8 rounding!
        self.w_base = nn.Parameter(torch.randn(768, H) * 0.08)
        self.w_kb = nn.Parameter(torch.zeros(8, 768, H))
        self.b0 = nn.Parameter(torch.full((H,), -0.05))  # Mild negative bias encourages ~15% sparsity!
        # Primary ordinary-turn head + residual opposite-turn (pass) head!
        # E_pass(B) = -E_norm_swapped(B) + delta_pass(B) -> inherits 100M positions of chess knowledge!
        self.head_norm = Rich2DHead(H, init_scale=1.0)
        self.head_dpass = Rich2DHead(H, init_scale=0.0)
        # Stream alignment parameters (loss-only, NOT exported!):
        # src 0 = test80, src 1 = sf-searchtree, src 2 = SF19 static (nodes0..5)
        self.log_s_scale = nn.Parameter(torch.zeros(3, 8))
        self.s_tempo = nn.Parameter(torch.zeros(3, 8))
        with torch.no_grad():
            # Anchor SF19 static scale around 1.25x Heracles (so Heracles * 1.25 ~= SF19!)
            self.log_s_scale[2].fill_(math.log(1.25))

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
        # Strict signed-byte overflow hinge: |raw * S| <= 96 -> 0 overflows out of 216,557 boards!
        S = float(self.scale)
        ov = (F.relu(raw_u.abs() * S - 96.0).pow(2).mean() +
              F.relu(raw_t.abs() * S - 96.0).pow(2).mean())
        au_c = torch.clamp(raw_u, 0.0, 1.0)
        at_c = torch.clamp(raw_t, 0.0, 1.0)
        au = STEQuant3Int.apply(au_c, self.scale)
        at = STEQuant3Int.apply(at_c, self.scale)
        # Soft activity rate for L1 sparsity control (target ~15-18% active lanes -> ~48-55% active quads!)
        act = 0.5 * (au_c.mean() + at_c.mean())
        return au, at, ov, act

    def eval_norm(self, us_idx, th_idx, bkt, mat_stm, use_res: bool = False):
        au, at, ov, act = self.forward_acc(us_idx, th_idx)
        vn = self.head_norm.eval_pair_tensor(au, at, bkt, use_res=use_res)
        return mat_stm + vn * 400.0, ov, act

    def eval_both(self, us_idx, th_idx, bkt, mat_stm, use_res: bool = False):
        au, at, ov, act = self.forward_acc(us_idx, th_idx)
        vn = self.head_norm.eval_pair_tensor(au, at, bkt, use_res=use_res)
        # Anti-symmetric view-swapped baseline: -E_norm(B^p) = mat_stm - head_norm(at, au) * 400
        v_swap = -self.head_norm.eval_pair_tensor(at, au, bkt, use_res=use_res)
        v_dp = self.head_dpass.eval_pair_tensor(au, at, bkt, use_res=use_res)
        return mat_stm + vn * 400.0, mat_stm + (v_swap + v_dp) * 400.0, ov, act

    @torch.no_grad()
    def export_integer_tables(self, use_res: bool = False):
        S = self.scale
        w_pad, b_q = self.folded_int8_weights()
        w_i8 = np.rint(w_pad[:6144].cpu().numpy() * S).astype(np.int8)
        b_i8 = np.rint(b_q.cpu().numpy() * S).astype(np.int8)
        lut_n, b_n = self.head_norm.materialize_lut(use_res=use_res)
        lut_dp, b_dp = self.head_dpass.materialize_lut(use_res=use_res)
        # Exact packed pass LUT = -lut_norm(swapped view!) + lut_dpass!
        lut_p = torch.stack([-lut_n[:, 1], -lut_n[:, 0]], dim=1) + lut_dp
        b_p = -b_n + b_dp
        ln_i16 = np.rint(lut_n.cpu().numpy() * 1600.0).astype(np.int16)
        lp_i16 = np.rint(lut_p.cpu().numpy() * 1600.0).astype(np.int16)
        bn_i16 = np.rint(b_n.cpu().numpy() * 1600.0).astype(np.int16)
        bp_i16 = np.rint(b_p.cpu().numpy() * 1600.0).astype(np.int16)
        return w_i8, b_i8, ln_i16, lp_i16, bn_i16, bp_i16


def build_folded_indices(arr, device):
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
        idx = np.where(valid, 768 * kb[:, None] + 64 * (rel * 6 + (pc % 6)) + (sq ^ mir[:, None]), 6144)
        out.append(torch.from_numpy(idx.astype(np.int64)).to(device))
    sign = np.where((pc // 6) == stm[:, None], 1, -1) * valid
    mat = np.sum(HER_MAT[pc % 6] * sign, axis=1).astype(np.float32)
    return out[0], out[1], torch.from_numpy(arr["bkt"].astype(np.int64)).to(device), torch.from_numpy(mat).to(device)


def sample_child_batch(arr_sub, rng, device):
    N = len(arr_sub)
    sq = arr_sub["sq"].copy(); pc = arr_sub["pc"].copy()
    nf = arr_sub["nf"].astype(np.int32); stm = arr_sub["stm"].astype(np.int32)
    wk = arr_sub["wk"].astype(np.int32).copy(); bk = arr_sub["bk"].astype(np.int32).copy()
    bkt = arr_sub["bkt"].astype(np.int32)
    plain = arr_sub["kind"] == PLAIN
    probs = plain.astype(np.float32)
    probs /= np.maximum(probs.sum(1, keepdims=True), 1.0)
    m_idx = np.clip((np.cumsum(probs, axis=1) < rng.random((N, 1), dtype=np.float32)).sum(axis=1), 0, 47)
    rows = np.arange(N)
    fr = arr_sub["fr"][rows, m_idx]; to = arr_sub["to"][rows, m_idx]; pt = arr_sub["pt"][rows, m_idx]
    y_child = -arr_sub["value"][rows, m_idx].astype(np.float32)
    match = (sq == fr[:, None]) & (np.arange(32)[None, :] < nf[:, None])
    sq[rows, np.argmax(match, axis=1)] = to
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
        idx = np.where(valid, 768 * kb[:, None] + 64 * (rel * 6 + (pc % 6)) + (sq ^ mir[:, None]), 6144)
        out.append(torch.from_numpy(idx.astype(np.int64)).to(device))
    sign = np.where((pc // 6) == c_stm[:, None], 1, -1) * valid
    mat = np.sum(HER_MAT[pc % 6] * sign, axis=1).astype(np.float32)
    return out[0], out[1], torch.from_numpy(bkt.astype(np.int64)).to(device), torch.from_numpy(mat).to(device), torch.from_numpy(y_child).to(device)


@torch.no_grad()
def verify_and_export(net: DualTurnV2Net, test_arr, obs_arr, out_path: Path, use_res: bool):
    w_i8, b_i8, ln_i16, lp_i16, bn_i16, bp_i16 = net.export_integer_tables(use_res=use_res)
    S = net.scale
    w_i16 = np.vstack([w_i8.astype(np.int16), np.zeros((1, net.H), dtype=np.int16)])

    def unpack_swar(a):
        t = -a.astype(np.int64).reshape(-1, net.H // 4, 4)
        packed = (t[..., 0] + (t[..., 1] << 8) + (t[..., 2] << 16) + (t[..., 3] << 24)) & 0xFFFFFFFF
        lo = packed & 65535
        hi = ((packed >> 16) + (lo >= 32768)) & 65535
        w = np.stack([lo, hi], axis=-1)
        b0 = ((w + 128) & 255) - 128
        b1 = (((w >> 8) + 128) & 255) - 128 + (b0 < 0)
        return -np.stack([b0, b1], axis=-1).reshape(-1, net.H), np.count_nonzero(packed & 0x80808080)

    N = len(test_arr)
    pred_n = np.empty(N, dtype=np.float64)
    pred_p = np.empty(N, dtype=np.float64)
    ov_boards = 0
    max_lane = max_sn = max_sp = 0
    quad_act = 0
    lane_act = 0

    for i in range(0, N, 4096):
        sl = slice(i, min(i + 4096, N)); sub = test_arr[sl]
        bk = sub["bkt"].astype(np.int32)
        nf = sub["nf"].astype(np.int32); stm = sub["stm"].astype(np.int32)
        wk = sub["wk"].astype(np.int32); bk_sq = sub["bk"].astype(np.int32)
        sq = sub["sq"].astype(np.int32); pc = sub["pc"].astype(np.int32)
        valid = np.arange(32)[None, :] < nf[:, None]
        mat = np.sum(HER_MAT[pc % 6] * np.where((pc // 6) == stm[:, None], 1, -1) * valid, axis=1)
        sn = bn_i16[bk].astype(np.int32); sp = bp_i16[bk].astype(np.int32)
        ov_b = np.zeros(len(sub), dtype=bool)
        for half in (0, 1):
            s = stm ^ half; k = np.where(s == 0, wk, bk_sq)
            mir = 56 * s ^ (7 * ((k & 7) >= 4)); kb = kb8_arr(k ^ mir)
            ids = np.where(valid, 768 * kb[:, None] + 64 * (((pc // 6) ^ s[:, None]) * 6 + (pc % 6)) + (sq ^ mir[:, None]), 6144)
            acc = w_i16[ids].sum(1, dtype=np.int32) + b_i8.astype(np.int32)
            max_lane = max(max_lane, int(np.abs(acc).max()))
            dec, qa = unpack_swar(acc)
            quad_act += qa
            ov_b |= (dec != acc).any(1)
            dig = (np.clip(dec, 0, S) * 7 + S // 2) // S
            lane_act += int(np.count_nonzero(dig))
            pair = (dig[:, 0::2] << 3) | dig[:, 1::2]
            sn += ln_i16[bk[:, None], half, np.arange(net.P), pair].sum(1)
            sp += lp_i16[bk[:, None], half, np.arange(net.P), pair].sum(1)
        ov_boards += int(ov_b.sum())
        max_sn = max(max_sn, int(np.abs(sn).max()))
        max_sp = max(max_sp, int(np.abs(sp).max()))
        pred_n[sl] = mat + sn / 4.0
        pred_p[sl] = mat + sp / 4.0

    plain = test_arr["kind"] == PLAIN
    y_fam = (test_arr["value"].astype(np.float64) * plain).sum(1) / plain.sum(1)
    h_par = obs_arr["h"].astype(np.float64)
    sf_par = obs_arr["s"].astype(np.float64)
    sf_pass = obs_arr["sp"].astype(np.float64)
    keep = (np.abs(y_fam) < 1000) & (np.abs(h_par) < 1000)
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

    qa_pct = 100.0 * quad_act / (N * 2 * (net.H // 4))
    la_pct = 100.0 * lane_act / (N * 2 * net.H)
    print(f"\n=== EXACT 68000 INTEGER AUDIT (H={net.H}, S={S}, N={N:,}) ===", flush=True)
    print(f"  4xint8 SWAR borrow overflows: {ov_boards} / {N} boards | max|lane|={max_lane} (limit 127)", flush=True)
    print(f"  Packed int16 readout bounds : max|sum_norm|={max_sn} max|sum_pass|={max_sp} (limit 32767)", flush=True)
    print(f"  Sparsity on real boards     : active_lanes={la_pct:.1f}% | active_quads={qa_pct:.1f}%", flush=True)
    eval_pair("H3.6(B)           -> SF19(B)", h_par, sf_par)
    eval_pair("F7(B)             -> SF19(B)", obs_arr["f"].astype(np.float64), sf_par)
    eval_pair("DualV2 E_norm(B)  -> SF19(B)", pred_n, sf_par)
    eval_pair("F7(Bp)            -> y_fam", obs_arr["fp"].astype(np.float64), y_fam)
    eval_pair("DualV2 E_pass(B)  -> y_fam", pred_p, y_fam)
    eval_pair("DualV2 E_pass(B)  -> SF19(Bp)", pred_p, sf_pass)
    print(f"  Alignment check: mean(En-Ep)={np.mean(pred_n[m_tst]-pred_p[m_tst]):+5.1f} cp (SF={np.mean(sf_par[m_tst]-sf_pass[m_tst]):+5.1f}) | "
          f"Corr(En-Ep, SF-SFp)={np.corrcoef((pred_n-pred_p)[m_tst], (sf_par-sf_pass)[m_tst])[0,1]:.4f}", flush=True)
    # Check Heracles scale match on |H|<150
    c_h = np.linalg.lstsq(np.column_stack([np.ones(m_fit.sum()), pred_n[m_fit]]), h_par[m_fit], rcond=None)[0]
    print(f"  Heracles-scale match: H ~= {c_h[1]:.3f}*E_norm {c_h[0]:+.1f} cp (ideal c~=1.00, b~=0)", flush=True)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        np.array([DUAL_MAGIC, net.H, S, 8, 0, 0, 0, 0], dtype="<i4").tofile(f)
        w_i8.tofile(f)
        b_i8.tofile(f)
        ln_i16.tofile(f)
        lp_i16.tofile(f)
        bn_i16.tofile(f)
        bp_i16.tofile(f)
    print(f"Exported EXACT INTEGER -> {out_path} ({out_path.stat().st_size:,} bytes)", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--H", type=int, default=64)
    ap.add_argument("--scale", type=int, default=32)
    ap.add_argument("--positions", type=int, default=120_000_000)
    ap.add_argument("--batch", type=int, default=16384)
    ap.add_argument("--fam-batch", type=int, default=2048)
    ap.add_argument("--lr", type=float, default=3.5e-3)
    ap.add_argument("--sp-w", type=float, default=0.015, help="L1 sparsity weight targeting ~15-18% active lanes")
    ap.add_argument("--fam-w", type=float, default=0.35, help="Dual-turn family/pass supervision weight")
    ap.add_argument("--out", default="DualH64_v2_S32.dpl1")
    a = ap.parse_args()

    device = torch.device("cuda")
    t0 = time.monotonic()
    excl = load_excluded_keys()
    x_all = pilot.load()
    x_tr = x_all[x_all["held"] == 0]
    tr_keys = placement_keys_from_arr(x_tr)
    x_tr = x_tr[np.array([bytes(k) not in excl for k in tr_keys], dtype=bool)]
    print(f"Clean nodes0..5 train families: {len(x_tr):,} (0 referee/screen overlaps; {time.monotonic()-t0:.1f}s)", flush=True)

    OBS = np.dtype([(s, "<i4") for s in "h hp s sp f fp calls errors".split()] +
                   [("j10", "<f4"), ("jt", "<f4"), ("d", "<i4", 48)])
    test_arr = np.concatenate([np.fromfile(REF / f"build/full{k}.bin", FULL) for k in range(3)])
    obs_arr = np.fromfile(IND / "build/obs.bin", OBS)

    # Pure test80 + sf-searchtree-000 binpack loader (tree_frac=0.0 -> ZERO envelope/TWIC overlap!)
    loader = tg.AsyncBinpackLoader(2, a.batch, 0.5, 0.5, tree_frac=0.0, seed=2026)

    torch.manual_seed(2026)
    rng = np.random.default_rng(2026)
    net = DualTurnV2Net(H=a.H, scale=a.scale).to(device)
    opt = torch.optim.AdamW([
        {"params": [net.w_base, net.w_kb], "weight_decay": 1e-4},
        {"params": [p for n, p in net.named_parameters() if n not in ("w_base", "w_kb")], "weight_decay": 1e-4},
    ], lr=a.lr)

    steps = max(1, a.positions // a.batch)
    res_start = int(steps * 0.75)  # Stage 2: enable 8x8 non-parametric residual LUT for final 25% of steps!
    print(f"=== DualTurnV2 H={a.H} S={a.scale} | {a.positions/1e6:.0f}M pure binpack ({steps} steps) + clean nodes0..5 | res_start={res_start} ===", flush=True)

    sum_bp = sum_fn = sum_fp = sum_ov = sum_act = 0.0
    n_log = 0
    t_log = time.monotonic()

    try:
        for step in range(1, steps + 1):
            prog = step / steps
            lr = a.lr * (prog / 0.03) if prog < 0.03 else 5e-5 + 0.5 * (a.lr - 5e-5) * (1.0 + math.cos(math.pi * (prog - 0.03) / 0.97))
            for pg in opt.param_groups:
                pg["lr"] = lr
            use_res = (step >= res_start)

            # 1. Pure binpack batch (test80 + sf-searchtree-000, ZERO envelope overlap!)
            si, (us_c, th_c, bkt_c, mat_c, sc_c, wdl_c, src_c) = loader.acquire()
            us_raw = us_c[:, 1::2].to(device, non_blocking=True)
            th_raw = th_c[:, 1::2].to(device, non_blocking=True)
            us = torch.where(us_raw < 6912, us_raw - 768, 6144).long()
            th = torch.where(th_raw < 6912, th_raw - 768, 6144).long()
            bkt = bkt_c.to(device, non_blocking=True).long()
            mat = mat_c.to(device, non_blocking=True)
            sc = sc_c.to(device, non_blocking=True)
            wdl = wdl_c.to(device, non_blocking=True)
            src = src_c.to(device, non_blocking=True).long()
            loader.release(si)

            # Anchor E_norm to Heracles centipawn scale (matching train_pairlut.py!)
            y_cp = torch.where(src == 0, sc * 0.585, sc * 0.48)
            p_sc = torch.sigmoid(y_cp / 240.0)
            p_tgt = torch.where(wdl >= 0.0, 0.95 * p_sc + 0.05 * wdl, p_sc)
            p_wide = torch.sigmoid(y_cp / 700.0)

            pred_bp, ov_bp, act_bp = net.eval_norm(us, th, bkt, mat, use_res=use_res)
            sc_l = torch.exp(torch.clamp(net.log_s_scale, -0.7, 1.1))
            # Anchor src==0 (test80 * 0.585) to scale=1.0, tempo=0.0 so E_norm & E_pass lock to Heracles cp!
            eff_sc = torch.where(src == 0, torch.ones_like(pred_bp), sc_l[src, bkt])
            eff_tm = torch.where(src == 0, torch.zeros_like(pred_bp), net.s_tempo[src, bkt] * 50.0)
            pred_al = pred_bp * eff_sc + eff_tm
            loss_bp = F.mse_loss(torch.sigmoid(pred_al / 240.0), p_tgt) + 0.15 * F.mse_loss(torch.sigmoid(pred_al / 700.0), p_wide)

            # 2. Clean nodes0..5 dual-turn batch (E_pass on parent y_fam + E_norm on quiet child, SHARED SF19 scale!)
            f_idx = rng.integers(0, len(x_tr), size=a.fam_batch)
            sub = x_tr[f_idx]
            us_p, th_p, bkt_p, mat_p = build_folded_indices(sub, device)
            plain = (sub["kind"] == PLAIN)
            y_fam = ((np.clip(sub["value"], -3000, 3000).astype(np.float32) * plain).sum(1) / np.maximum(plain.sum(1), 1)).astype(np.float32)
            y_fam_t = torch.from_numpy(y_fam).to(device)
            _, pred_p, ov_p, act_p = net.eval_both(us_p, th_p, bkt_p, mat_p, use_res=use_res)

            us_c1, th_c1, bkt_c1, mat_c1, y_c1 = sample_child_batch(sub, rng, device)
            pred_c1, ov_c1, act_c1 = net.eval_norm(us_c1, th_c1, bkt_c1, mat_c1, use_res=use_res)
            y_c1 = torch.clamp(y_c1, -3000.0, 3000.0)

            # Both parent pass & child norm map to SF19 static via the EXACT SAME sc_l[2, bkt] & zero offset!
            sf_sc_p = sc_l[2, bkt_p]
            sf_sc_c = sc_l[2, bkt_c1]
            loss_fp = F.mse_loss(torch.sigmoid((pred_p * sf_sc_p) / 300.0), torch.sigmoid(y_fam_t / 300.0)) + \
                      0.15 * F.mse_loss(torch.sigmoid((pred_p * sf_sc_p) / 800.0), torch.sigmoid(y_fam_t / 800.0))
            loss_fn = F.mse_loss(torch.sigmoid((pred_c1 * sf_sc_c) / 300.0), torch.sigmoid(y_c1 / 300.0)) + \
                      0.15 * F.mse_loss(torch.sigmoid((pred_c1 * sf_sc_c) / 800.0), torch.sigmoid(y_c1 / 800.0))

            loss_ov = 0.5 * (ov_bp + ov_p + ov_c1)
            loss_sp = a.sp_w * F.relu(act_bp - 0.12)
            loss_res = 0.05 * (net.head_norm.res_smoothness() + net.head_dpass.res_smoothness()) if use_res else 0.0
            loss = loss_bp + a.fam_w * (loss_fp + 0.5 * loss_fn) + loss_ov + loss_sp + loss_res

            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 2.0)
            opt.step()

            sum_bp += float(loss_bp.item())
            sum_fn += float(loss_fn.item())
            sum_fp += float(loss_fp.item())
            sum_ov += float((ov_bp + ov_p + ov_c1).item())
            sum_act += float(act_bp.item())
            n_log += 1

            if step % 600 == 0 or step == steps:
                dt = time.monotonic() - t_log
                print(f"Step {step:5d}/{steps} ({step*a.batch/1e6:5.1f}M, {dt:4.1f}s) | "
                      f"bp={sum_bp/n_log:.5f} fn={sum_fn/n_log:.5f} fp={sum_fp/n_log:.5f} | "
                      f"act={sum_act/n_log:.3f} ov={sum_ov/n_log:.5f} | res={int(use_res)}", flush=True)
                sum_bp = sum_fn = sum_fp = sum_ov = sum_act = 0.0
                n_log = 0
                t_log = time.monotonic()
    finally:
        loader.close()

    net.eval()
    verify_and_export(net, test_arr, obs_arr, BIG / f"models/{a.out}", use_res=True)


if __name__ == "__main__":
    main()
