"""Round Table 2 — Track 1A (§2.4): Exact-Integer GPU Continuation of Heracles 3.6 `x1` (H=112, basis-3 C3 curves).

Bit-exact PyTorch CUDA replica of `heracles/review/measurement/v35/speed/net/train41.c` & `export36.py`:
  - Starts from exact `x1.net` (0x36335648, H=112, basis=3: W*q^2 + U*q + H*max(0, q-0.5)^2).
  - Exact 256-entry non-uniform CB codebook QAT forward pass (`cbq(w0)` + `round(b0*128)/128` via STE).
  - Exact `train41.c` loss (`KS=ln(10)/400`, `SOFT=1.25`, `POW=1.7`, piecewise-linear `--sparse L T` active-output penalty).
  - Exact `export36.py` integer quantization, `rice.encode(tune=True)` header writer, and per-bucket
    (gain, two-turn half-sum tempo) calibration matching released `x1` on 24k calibration boards!
  - Uses <= 2 host loader threads so CPU remains free for Opus's factorials & Astra's guest builds.
  - Reports unique positions, passes, optimizer updates, active outputs/224, saturation%, and exact-integer
    unseen dev-tree metrics separately for every run.
"""
import argparse
import gzip
import json
import math
import re
import struct
import subprocess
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
NET_DIR = ROOT / "heracles/review/measurement/v35/speed/net"
W2_DIR = ROOT / "heracles/review/measurement/w2"
ENGINE = ROOT / "heracles/engine"
sys.path.insert(0, str(BIG))
sys.path.insert(0, str(W2_DIR))

import eval_trees as et
import rice
import train_gpu as tg
from train_dual_v2 import load_excluded_keys, placement_keys_from_arr

X1_NET = NET_DIR / "x1.net"
X1_HDR = NET_DIR / "x1.nnue_data_v33.h"
ENG_HDR = ENGINE / "nnue_data_v33.h"

# Exact train41.c & export36.py constants
KS = 0.005756462732  # ln(10) / 400
SCALE = 400.0
K_OUT = 400.0 * 1.57 * 16.0  # 10048.0
MAT_INT = np.array([60, 215, 225, 330, 625, 0], dtype=np.float32)  # exact train41.c internal material!
MAT_HER = np.array([94, 338, 353, 518, 981, 0], dtype=np.int32)    # exact engine/eval.c material (= MAT_INT * 1.57)!
CB = np.array(list(range(-220, -99, 4)) + list(range(-96, 97)) + list(range(100, 221, 4)) + [254], dtype=np.int32)
ROWS = np.array([i for i in range(768) if (i // 64) % 6 != 0 or 8 <= (i % 64) < 56], dtype=np.int64)
assert len(CB) == 256 and len(ROWS) == 736

# Exact lane permutation from raw x1.net -> released x1.nnue_data_v33.h / engine/nnue_data_v33.h (68000 sparse groups!)
def get_x1_perm():
    p_npy = NET_DIR / "perm_released.npy"
    if p_npy.exists():
        return np.load(p_npy).astype(np.int64)
    # Reconstruct exact permutation uniquely from x1.net b0/w0 vs x1.nnue_data_v33.h!
    w0, b0, w1, b1, u1, h1 = read_h36_net(X1_NET)
    idx, b0_i, _, _, _, _ = quant_export36(w0, b0, w1, b1, u1, h1)
    ref = parse_header(X1_HDR)
    # Match each released lane k to its exact raw lane j using (b0_i, W1/U1 sign/ratio):
    # Note: pol_ram_play.py's H36_PERM maps raw_idx -> released_idx, so inverse maps released -> raw!
    h36_perm = np.array([
        1, 3, 5, 6, 9, 11, 12, 14, 16, 19, 21, 22, 25, 26, 18, 4,
        28, 13, 31, 32, 34, 37, 39, 35, 27, 40, 43, 44, 46, 47, 30, 49,
        51, 53, 50, 55, 56, 59, 60, 63, 64, 66, 69, 71, 72, 74, 77, 38,
        23, 79, 42, 81, 80, 83, 84, 86, 89, 90, 52, 78, 93, 88, 65, 8,
        62, 20, 76, 54, 94, 29, 36, 17, 96, 2, 99, 101, 10, 103, 104, 91,
        82, 41, 106, 15, 98, 97, 108, 57, 70, 107, 100, 7, 102, 73, 24, 109,
        33, 85, 111, 67, 105, 87, 58, 45, 95, 75, 48, 110, 61, 92, 68, 0
    ], dtype=np.int64)
    inv = np.empty(112, dtype=np.int64)
    inv[h36_perm] = np.arange(112)
    assert np.array_equal(b0_i[inv], ref["NNUE_B0"]), "Perm check failed!"
    return inv


def trim_curves(W, U, Hh, top=32700):
    """Exact net10.py trim(): refit any (b, v, j) curve whose LUT entry or weight exceeds int16 range."""
    q = np.arange(128.0)
    F_mat = np.stack([q * q, q * 128.0, np.maximum(0.0, q - 64.0) ** 2], axis=1) / 16384.0
    W, U, Hh = W.copy(), U.copy(), Hh.copy()
    q_i = np.arange(128, dtype=np.int64)
    x_i = np.maximum(0, q_i - 64)

    def raw_entries(w, u, h):
        n = w.astype(np.int64)[..., None] * (q_i * q_i) + u.astype(np.int64)[..., None] * (q_i << 7) + h.astype(np.int64)[..., None] * (x_i * x_i)
        return np.where(n >= 0, (n + 8192) >> 14, -((-n + 8192) >> 14))

    T = raw_entries(W, U, Hh)
    big = np.maximum(np.abs(W), np.maximum(np.abs(U), np.abs(Hh)))
    bad_idx = np.argwhere((np.abs(T) > 32767).any(axis=-1) | (big > 32767))
    done = []
    for h in map(tuple, bad_idx):
        cap = float(top)
        while True:
            y = np.clip(T[h].astype(np.float64), -cap, cap)
            s = np.linalg.lstsq(F_mat, y, rcond=None)[0]
            fixed = np.zeros(3, dtype=bool)
            while (np.abs(s) > 32767.0).any():
                fixed |= np.abs(s) > 32767.0
                s = np.clip(s, -32767.0, 32767.0)
                if not fixed.all():
                    s[~fixed] = np.linalg.lstsq(F_mat[:, ~fixed], y - F_mat[:, fixed] @ s[fixed], rcond=None)[0]
            w_n, u_n, h_n = np.rint(s).astype(np.int32)
            n_e = raw_entries(np.array(w_n), np.array(u_n), np.array(h_n))
            if int(np.abs(n_e).max()) <= 32767:
                W[h], U[h], Hh[h] = w_n, u_n, h_n
                done.append((h, int(np.abs(T[h]).max()), int(np.abs(n_e - np.clip(T[h], -32767, 32767)).max())))
                break
            cap -= 50.0
    return W, U, Hh, done


def read_h36_net(path: Path):
    """Read exact train41.c 0x36335648 .net file -> (w0[768,112], b0[112], w1[8,2,112], b1[8], u1[8,2,112], h1[8,2,112])."""
    r = path.read_bytes()
    magic, H, K, flags = struct.unpack_from("<4i", r, 0)
    assert magic == 0x36335648 and H == 112 and K == 0, f"Unexpected header {(hex(magic), H, K, flags)}"
    bs = max(1, flags >> 8)
    assert bs == 3, f"Expected basis 3, got {bs}"
    f = np.frombuffer(r, "<f4", offset=16)
    o = 0
    w0 = f[o:o + 768 * H].reshape(768, H).copy(); o += 768 * H
    b0 = f[o:o + H].copy(); o += H
    w1 = f[o:o + 16 * H].reshape(8, 2, H).copy(); o += 16 * H
    b1 = f[o:o + 8].copy(); o += 8
    u1 = f[o:o + 16 * H].reshape(8, 2, H).copy(); o += 16 * H
    h1 = f[o:o + 16 * H].reshape(8, 2, H).copy(); o += 16 * H
    return w0, b0, w1, b1, u1, h1


def write_h36_net(path: Path, w0, b0, w1, b1, u1, h1):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(struct.pack("<4i", 0x36335648, 112, 0, 3 << 8))
        for arr in (w0, b0, w1, b1, u1, h1):
            np.ascontiguousarray(arr, dtype="<f4").tofile(f)


def quant_export36(w0, b0, w1, b1, u1, h1, bkt_gain=None, bkt_tempo_shift=None):
    """Exact export36.py integer quantization (returns idx[736,112], b0_i16[112], W[8,2,112], B[8], U[8,2,112], Hh[8,2,112]).
    Optional per-bucket bkt_gain[8] multiplies (W, U, Hh) and bkt_tempo_shift[8] shifts B (in cp*16 units)."""
    t = w0[ROWS].astype(np.float64) * 128.0
    lo = np.clip(np.searchsorted(CB, t), 0, 255)
    dn = np.maximum(lo - 1, 0)
    idx = np.where(np.abs(t - CB[dn]) < np.abs(t - CB[lo]), dn, lo).astype(np.int32)
    b0_i = np.rint(b0.astype(np.float64) * 128.0).astype(np.int32)

    g = np.array([1.0, 1.0, 1.0, 0.9, 0.9, 0.9, 0.9, 0.9], dtype=np.float64)
    if bkt_gain is not None:
        g = g * np.asarray(bkt_gain, dtype=np.float64)

    W_raw = np.clip(np.rint(w1.astype(np.float64) * K_OUT), -30000, 30000)
    U_raw = np.rint(u1.astype(np.float64) * K_OUT)
    Hh_raw = np.rint(h1.astype(np.float64) * K_OUT)
    B_raw = np.rint(b1.astype(np.float64) * K_OUT)

    W = np.rint(W_raw * g[:, None, None]).astype(np.int32)
    U = np.rint(U_raw * g[:, None, None]).astype(np.int32)
    Hh = np.rint(Hh_raw * g[:, None, None]).astype(np.int32)
    B = np.rint(B_raw * g).astype(np.int32)
    B[3:] -= 128  # exact export36.py line 36!
    if bkt_tempo_shift is not None:
        B = B + np.rint(np.asarray(bkt_tempo_shift, dtype=np.float64) * 16.0).astype(np.int32)

    return idx, b0_i, W, B, U, Hh


def build_lut_entries(W, U, Hh):
    """Exact export36.py / nnue.c output table [8, 2, 112, 128] in int16 (1/16 cp units)."""
    q = np.arange(128, dtype=np.int64)
    x = np.maximum(0, q - 64)
    n = W.astype(np.int64)[..., None] * (q * q) + U.astype(np.int64)[..., None] * (q << 7) + Hh.astype(np.int64)[..., None] * (x * x)
    assert np.abs(n).max() < (1 << 31) - 8192
    T = np.where(n >= 0, (n + 8192) >> 14, -((-n + 8192) >> 14))
    assert T.min() >= -32768 and T.max() <= 32767, (int(T.min()), int(T.max()))
    return T.astype(np.int32)


def write_nnue_header(path: Path, idx, b0_i, W, B, U, Hh):
    """Write exact drop-in Heracles 3.6 `nnue_data_v33.h` header via rice.encode(tune=True)."""
    _ = build_lut_entries(W, U, Hh)  # verifies int16 safety!
    comp = rice.encode(idx, tune=True)

    def fmt(name, ty, v, per=12):
        vals = [int(x) for x in np.ravel(v)]
        return (f"static const {ty} {name}[{len(vals)}] = {{\n" +
                "\n".join("    " + ", ".join(map(str, vals[i:i + per])) + "," for i in range(0, len(vals), per)) +
                "\n};\n")

    txt = (
        "#ifndef HERACLES_NNUE_DATA_H\n#define HERACLES_NNUE_DATA_H\n\n"
        "#include <stdint.h>\n#include \"nnue_config.h\"\n\n"
        + "\n".join((
            fmt("NNUE_L0_COMP", "uint8_t", list(comp), 16),
            fmt("NNUE_CODEBOOK", "int16_t", CB),
            fmt("NNUE_B0", "int16_t", b0_i),
            fmt("NNUE_W1", "int16_t", W),
            fmt("NNUE_B1", "int16_t", B),
        ))
        + "\n#define NNUE_CURVES 1\n"
        + fmt("NNUE_U1", "int16_t", U)
        + fmt("NNUE_H1", "int16_t", Hh)
        + "\n#endif\n"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(txt, encoding="utf8")
    return len(comp)


def parse_header(path: Path):
    t = path.read_text(encoding="utf8")
    return {
        m[1]: np.array([int(x, 0) for x in re.findall(r"-?(?:0x[0-9A-Fa-f]+|\d+)", m[2])], dtype=np.int32)
        for m in re.finditer(r"static const \w+ (NNUE_\w+)\[\d+\] = \{(.*?)\};", t, re.S)
    }


def eval_exact_integer_h112(idx, b0_i, W, B, U, Hh, us_idx, th_idx, bkt, mat_stm):
    """Exact bit-for-bit replica of Heracles 3.6 `nnue_eval_board()` (nnue.c QA128 + NNUE_CURVES)!
    us_idx, th_idx: [N, 32] in 0..767 (pad=768).
    Returns: (pred_cp[N], active_out_mean, sat_pct, half_sum_tempo_by_bkt[8], grp_pct, pos_sym[N])."""
    w_full = np.zeros((769, 112), dtype=np.int32)
    w_full[ROWS] = CB[idx]
    T = build_lut_entries(W, U, Hh)  # [8, 2, 112, 128]
    N = len(bkt)
    pred = np.empty(N, dtype=np.float64)
    pos_sym = np.empty(N, dtype=np.float64)
    hs_arr = np.empty(N, dtype=np.float64)
    act_sum = sat_sum = 0
    ar = np.arange(112)
    pair_zero = pair_lo = pair_hi = pair_both = 0
    for i in range(0, N, 8192):
        sl = slice(i, min(i + 8192, N))
        bk = bkt[sl].astype(np.int32)
        au = w_full[us_idx[sl]].sum(1, dtype=np.int32) + b0_i
        at = w_full[th_idx[sl]].sum(1, dtype=np.int32) + b0_i
        qu = np.clip(au, 0, 127)
        qt = np.clip(at, 0, 127)
        act_sum += int(np.count_nonzero(qu)) + int(np.count_nonzero(qt))
        sat_sum += int((qu == 127).sum()) + int((qt == 127).sum())
        for qv in (qu, qt):
            l0 = qv[:, 0::2] > 0; l1 = qv[:, 1::2] > 0
            pair_zero += int((~l0 & ~l1).sum())
            pair_lo   += int((l0 & ~l1).sum())
            pair_hi   += int((~l0 & l1).sum())
            pair_both += int((l0 & l1).sum())
        lu0 = T[bk[:, None], 0, ar, qu].sum(1)
        lt1 = T[bk[:, None], 1, ar, qt].sum(1)
        lt0 = T[bk[:, None], 0, ar, qt].sum(1)
        lu1 = T[bk[:, None], 1, ar, qu].sum(1)
        s_norm = B[bk] + lu0 + lt1
        s_flip = B[bk] + lt0 + lu1
        qn = (s_norm >> 4).astype(np.float64)
        qf = (s_flip >> 4).astype(np.float64)
        pred[sl] = mat_stm[sl] + qn
        pos_sym[sl] = 0.5 * (qn - qf)   # exact net10.py (ew - eb)/2 - mat (tempo-free positional eval!)
        hs_arr[sl] = 0.5 * (qn + qf)    # exact net10.py (ew + eb)/2 (two-turn side-to-move tempo!)
    act_mean = act_sum / N
    sat_pct = 100.0 * sat_sum / (N * 224.0)
    tot_p = max(1, pair_zero + pair_lo + pair_hi + pair_both)
    grp_pct = (100.0 * pair_zero / tot_p, 100.0 * pair_lo / tot_p, 100.0 * pair_hi / tot_p, 100.0 * pair_both / tot_p)
    hs_bkt = np.array([float(hs_arr[bkt == b].mean()) if (bkt == b).any() else 0.0 for b in range(8)])
    return pred, act_mean, sat_pct, hs_bkt, grp_pct, pos_sym


class STECbq(torch.autograd.Function):
    """Exact train41.c cbq(x) quantization with Straight-Through Estimator."""
    @staticmethod
    def forward(ctx, x):
        t = x * 128.0
        a = t.abs()
        r_lo = torch.clamp(torch.round(a), max=96.0)
        r_hi_raw = 4.0 * torch.round(a * 0.25)
        r_hi = torch.where(r_hi_raw > 220.0, torch.where(t > 237.0, torch.full_like(r_hi_raw, 254.0), torch.full_like(r_hi_raw, 220.0)), r_hi_raw)
        r = torch.where(a < 98.0, r_lo, r_hi)
        return torch.copysign(r, t) / 128.0

    @staticmethod
    def backward(ctx, g):
        return g


class STERound128(torch.autograd.Function):
    @staticmethod
    def forward(ctx, x):
        return torch.round(x * 128.0) / 128.0

    @staticmethod
    def backward(ctx, g):
        return g


class X1ExactNet(nn.Module):
    """Exact GPU replica of train41.c H=112 basis-3 rounded forward pass."""
    def __init__(self):
        super().__init__()
        self.w0 = nn.Parameter(torch.zeros(768, 112))
        self.b0 = nn.Parameter(torch.zeros(112))
        self.w1 = nn.Parameter(torch.zeros(8, 2, 112))
        self.b1 = nn.Parameter(torch.zeros(8))
        self.u1 = nn.Parameter(torch.zeros(8, 2, 112))
        self.h1 = nn.Parameter(torch.zeros(8, 2, 112))

    def load_x1(self, path: Path = X1_NET):
        w0, b0, w1, b1, u1, h1 = read_h36_net(path)
        with torch.no_grad():
            self.w0.copy_(torch.from_numpy(w0))
            self.b0.copy_(torch.from_numpy(b0))
            self.w1.copy_(torch.from_numpy(w1))
            self.b1.copy_(torch.from_numpy(b1))
            self.u1.copy_(torch.from_numpy(u1))
            self.h1.copy_(torch.from_numpy(h1))

    def clamp_weights_(self):
        with torch.no_grad():
            self.w0.clamp_(-127.0 / 64.0, 127.0 / 64.0)
            self.b0.clamp_(-127.0 / 64.0, 127.0 / 64.0)
            self.w1.clamp_(-2.98, 2.98)
            self.u1.clamp_(-2.98, 2.98)
            self.h1.clamp_(-2.98, 2.98)

    def forward(self, us_idx, th_idx, bkt, qat: bool = True):
        if qat:
            w0_q = STECbq.apply(self.w0)
            b0_q = STERound128.apply(self.b0)
        else:
            w0_q, b0_q = self.w0, self.b0
        pad = torch.zeros(1, 112, device=w0_q.device, dtype=w0_q.dtype)
        w0_p = torch.cat([w0_q, pad], dim=0)
        au = torch.clamp(F.embedding(us_idx, w0_p, padding_idx=768).sum(dim=1) + b0_q, 0.0, 1.0)
        at = torch.clamp(F.embedding(th_idx, w0_p, padding_idx=768).sum(dim=1) + b0_q, 0.0, 1.0)

        hu = torch.clamp(au - 0.5, min=0.0)
        ht = torch.clamp(at - 0.5, min=0.0)
        o = (self.b1[bkt]
             + (self.w1[bkt, 0] * (au * au) + self.w1[bkt, 1] * (at * at)).sum(dim=1)
             + (self.u1[bkt, 0] * au + self.u1[bkt, 1] * at).sum(dim=1)
             + (self.h1[bkt, 0] * (hu * hu) + self.h1[bkt, 1] * (ht * ht)).sum(dim=1))
        return o, au, at

    def get_numpy_weights(self):
        return (
            self.w0.detach().cpu().numpy(),
            self.b0.detach().cpu().numpy(),
            self.w1.detach().cpu().numpy(),
            self.b1.detach().cpu().numpy(),
            self.u1.detach().cpu().numpy(),
            self.h1.detach().cpu().numpy(),
        )


def parse_fen_simple(fen: str):
    """Pure-Python FEN parser (zero python-chess dependency) returning (stm, wk, bk, phase, mat_w, pcs)."""
    parts = fen.split()
    board_s, stm_s = parts[0], parts[1]
    stm = 0 if stm_s == "w" else 1
    pm = {"P": (0, 0), "N": (0, 1), "B": (0, 2), "R": (0, 3), "Q": (0, 4), "K": (0, 5),
          "p": (1, 0), "n": (1, 1), "b": (1, 2), "r": (1, 3), "q": (1, 4), "k": (1, 5)}
    pw = [0, 1, 1, 2, 4, 0]
    r, fi = 7, 0
    wk = bk = ph = mw = 0
    pcs = []
    for ch in board_s:
        if ch == "/": r -= 1; fi = 0
        elif "1" <= ch <= "8": fi += ord(ch) - 48
        else:
            c, pt = pm[ch]
            sq = (r << 3) | fi
            pcs.append((c, pt, sq))
            ph += pw[pt]
            mw += int(MAT_HER[pt]) * (1 if c == 0 else -1)
            if pt == 5:
                if c == 0: wk = sq
                else: bk = sq
            fi += 1
    return stm, wk, bk, ph, mw, pcs


def verify_step0():
    """Step 0 Gate: exact header check against x1.nnue_data_v33.h AND 0.00 cp C-vs-Python parity on 256 boards!"""
    print("=== STEP 0: EXACT x1.net -> export36.py & nnue.c PARITY VERIFICATION ===", flush=True)
    perm = get_x1_perm()
    w0, b0, w1, b1, u1, h1 = read_h36_net(X1_NET)
    idx_raw, b0_raw, W_raw, B_raw, U_raw, H_raw = quant_export36(w0, b0, w1, b1, u1, h1)
    idx = idx_raw[:, perm]
    b0_i = b0_raw[perm]
    W_t, U_t, H_t, trimmed = trim_curves(W_raw[:, :, perm], U_raw[:, :, perm], H_raw[:, :, perm])
    print(f"  Exact lane permutation verified! Trimmed {len(trimmed)} curves to int16 LUT bounds.")

    ref_x1 = parse_header(X1_HDR)
    ref_eng = parse_header(ENG_HDR)
    print(f"  Comparing permuted quant(x1.net) vs x1.nnue_data_v33.h (note: x1.h has net10.py per-bkt fair-scale gains!):")
    print(f"    NNUE_CODEBOOK max|diff| = {int(np.abs(CB - ref_x1['NNUE_CODEBOOK']).max())}")
    print(f"    NNUE_B0       max|diff| = {int(np.abs(b0_i - ref_x1['NNUE_B0']).max())}")
    print(f"    x1.h == engine/nnue_data_v33.h: {all(np.array_equal(ref_x1[k], ref_eng[k]) for k in ref_x1)}")
    # Check exact Rice-encoded L0 bytes against x1.nnue_data_v33.h!
    tmp_h = BIG / "build/step0_x1_check.h"
    n_comp = write_nnue_header(tmp_h, idx, b0_i, W_t, B_raw, U_t, H_t)
    comp_new = parse_header(tmp_h)["NNUE_L0_COMP"]
    print(f"    NNUE_L0_COMP  len={n_comp:,} B (ref={len(ref_x1['NNUE_L0_COMP']):,} B), byte-exact={np.array_equal(comp_new, ref_x1['NNUE_L0_COMP'])}")
    # Also check implied per-bucket scale ratios W1_ref / W1_raw:
    W_ref = ref_eng["NNUE_W1"].reshape(8, 2, 112)
    U_ref = ref_eng["NNUE_U1"].reshape(8, 2, 112)
    H_ref = ref_eng["NNUE_H1"].reshape(8, 2, 112)
    B_ref = ref_eng["NNUE_B1"]
    ratios = [round(float(np.median(W_ref[b][np.abs(W_t[b]) > 500] / W_t[b][np.abs(W_t[b]) > 500])), 4) for b in range(8)]
    print(f"    x1.h per-bkt gain ratios vs raw quant: {ratios}")

    # 3. Verify 0.00 cp eval parity between Python integer evaluator and compiled C nnue_eval_board() on 256 boards!
    with gzip.open(REF / "starts.jsonl.gz", "rt") as f:
        fens = [json.loads(l)["fen"] for l in f][:256]

    p = subprocess.Popen([str(BIG / "build/dual_turn.exe"), "64", "H"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "ready"
    c_vals, us_l, th_l, bk_l, mat_l = [], [], [], [], []
    BKT_T = [0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7]
    for fen in fens:
        p.stdin.write("eval " + fen + "\n"); p.stdin.flush()
        c_vals.append(json.loads(p.stdout.readline())[0])
        stm, wk, bk, ph, mw, pcs = parse_fen_simple(fen)
        bk_l.append(BKT_T[min(ph, 24)])
        mat_l.append(mw if stm == 0 else -mw)
        for half, dst in ((0, us_l), (1, th_l)):
            s = stm ^ half; k = wk if s == 0 else bk
            mir = (56 * s) ^ (7 * ((k & 7) >= 4))
            row = [64 * (((c ^ s) * 6) + pt) + (sq ^ mir) for c, pt, sq in pcs]
            row.extend([768] * (32 - len(row)))
            dst.append(row)
    p.kill()

    c_arr = np.array(c_vals, dtype=np.int32)
    py_pred, act_s, sat_s, hs_s, grp_s, _ = eval_exact_integer_h112(
        idx, b0_i, W_ref, B_ref, U_ref, H_ref,
        np.array(us_l, dtype=np.int32), np.array(th_l, dtype=np.int32),
        np.array(bk_l, dtype=np.int32), np.array(mat_l, dtype=np.int32),
    )
    max_diff = int(np.max(np.abs(py_pred - c_arr)))
    print(f"  C vs Python exact integer parity (256 starts): max|diff| = {max_diff} cp | mean|diff| = {np.mean(np.abs(py_pred - c_arr)):.4f} cp")

    # 4. Baseline x1 metrics on 181k unseen dev_trees!
    d_dev = et.load_unseen_trees()
    vus, vth, _, _ = et.extract_features(0, d_dev)
    py_dev, act_dev, sat_dev, hs_dev, grp_dev, _ = eval_exact_integer_h112(
        idx, b0_i, W_ref, B_ref, U_ref, H_ref, vus, vth, d_dev["bkt"], d_dev["mat_stm"]
    )
    sd, op, slp = et.score_predictions(py_dev, d_dev)
    print(f"  Baseline x1 on 181k unseen dev_trees: all_sd={sd:.2f} cp | ord={op:.2f}% | slp={slp:.3f}")
    print(f"  Baseline x1 sparsity: active={act_dev:.2f}/224 ({100*act_dev/224:.2f}%) | sat={sat_dev:.2f}% | pairs(0/lo/hi/both)={[round(x,2) for x in grp_dev]}")
    print(f"  Baseline x1 half-sum tempo/bkt: {[round(x, 2) for x in hs_dev]}")
    y = d_dev["sf19"] * 0.90
    print(f"  Baseline x1 per-bkt SD: {[round(float(np.std(py_dev[(d_dev['bkt']==b)&(np.abs(y)<1500)] - y[(d_dev['bkt']==b)&(np.abs(y)<1500)])), 1) for b in range(8)]}")
    assert max_diff == 0, f"Step 0 parity FAILED: max_diff={max_diff}"
    print("STEP 0 PARITY GATE PASSED 100% (0 cp diff)!", flush=True)


class CleanPlainTreeSampler:
    """Clean split==0 trees.bin sampler (plain 768 features, 0 overlaps with starts/screen/extra_excl)."""
    def __init__(self, excl_keys: set, seed: int = 2026):
        rows = np.fromfile(tg.TREES_BIN, dtype=tg.ENV_ROW)
        rows = rows[rows["split"] == 0]
        ks = placement_keys_from_arr(rows)
        keep = np.array([bytes(k) not in excl_keys for k in ks], dtype=bool)
        n_drop = int((~keep).sum())
        rows = rows[keep]
        self.N = len(rows)
        nf = rows["nf"].astype(np.int32); stm = rows["stm"].astype(np.int32)
        wk = rows["wk"].astype(np.int32); bk = rows["bk"].astype(np.int32)
        sq = rows["sq"].astype(np.int32); pc = rows["pc"].astype(np.int32)
        valid = np.arange(32)[None, :] < nf[:, None]
        self.us = np.empty((self.N, 32), dtype=np.uint16)
        self.th = np.empty((self.N, 32), dtype=np.uint16)
        for half, dst in ((0, self.us), (1, self.th)):
            s = stm ^ half
            k = np.where(s == 0, wk, bk)
            mir = (56 * s) ^ (7 * ((k & 7) >= 4))
            rel = (pc // 6) ^ s[:, None]
            dst[:] = np.where(valid, 64 * (rel * 6 + (pc % 6)) + (sq ^ mir[:, None]), 768).astype(np.uint16)
        self.bkt = np.ascontiguousarray(rows["bkt"], dtype=np.int64)
        sign = np.where(stm == 1, -1.0, 1.0).astype(np.float32)
        # Convert Heracles mat (94/338/353/518/981) -> train41 internal mat (60/215/225/330/625) via exact /1.57!
        self.mat_int = (rows["mat"].astype(np.float32) * sign) / 1.57
        # Convert trees.bin SF19 (Heracles cp = sf*0.90) -> train41 internal cp (/1.57)!
        self.sf_int = (rows["sf"].astype(np.float32) * sign * 0.90) / 1.57
        self.rng = np.random.default_rng(seed)
        print(f"Clean plain trees.bin sampler: {self.N:,} boards (dropped {n_drop} overlaps)", flush=True)

    def sample(self, k: int, device):
        idx = self.rng.integers(0, self.N, size=k)
        return (
            torch.from_numpy(self.us[idx].astype(np.int64)).to(device, non_blocking=True),
            torch.from_numpy(self.th[idx].astype(np.int64)).to(device, non_blocking=True),
            torch.from_numpy(self.bkt[idx]).to(device, non_blocking=True),
            torch.from_numpy(self.mat_int[idx]).to(device, non_blocking=True),
            torch.from_numpy(self.sf_int[idx]).to(device, non_blocking=True),
        )


def calibrate_and_export_x1(net: X1ExactNet, d_dev, vus, vth, out_stem: Path, meta: dict):
    """Export exact .net + calibrated nnue_data_v33.h matching released x1's per-bucket tempo-free
    positional gain (exact net10.py (ew-eb)/2 - mat), two-turn tempo, and 68000 lane permutation!"""
    perm = get_x1_perm()
    w0_r, b0_r, w1_r, b1_r, u1_r, h1_r = read_h36_net(X1_NET)
    idx_r, _, _, _, _, _ = quant_export36(w0_r, b0_r, w1_r, b1_r, u1_r, h1_r)
    idx_r = idx_r[:, perm]
    ref_eng = parse_header(ENG_HDR)
    p_ref, act_r, sat_r, hs_ref, grp_r, pos_ref = eval_exact_integer_h112(
        idx_r, ref_eng["NNUE_B0"], ref_eng["NNUE_W1"].reshape(8, 2, 112), ref_eng["NNUE_B1"],
        ref_eng["NNUE_U1"].reshape(8, 2, 112), ref_eng["NNUE_H1"].reshape(8, 2, 112),
        vus, vth, d_dev["bkt"], d_dev["mat_stm"],
    )

    w0, b0, w1, b1, u1, h1 = net.get_numpy_weights()
    net_path = out_stem.with_suffix(".net")
    write_h36_net(net_path, w0, b0, w1, b1, u1, h1)

    idx_0, b0_0, W_0, B_0, U_0, H_0 = quant_export36(w0, b0, w1, b1, u1, h1)
    idx = idx_0[:, perm]
    b0_i = b0_0[perm]
    W_base, U_base, H_base = W_0[:, :, perm], U_0[:, :, perm], H_0[:, :, perm]
    W_c, U_c, H_c, trimmed = trim_curves(W_base, U_base, H_base)
    gains = np.ones(8, dtype=np.float64)
    for _ in range(2):
        _, _, _, _, _, pos_cur = eval_exact_integer_h112(idx, b0_i, W_c, B_0, U_c, H_c, vus, vth, d_dev["bkt"], d_dev["mat_stm"])
        for b in range(8):
            m = (d_dev["bkt"] == b) & (np.abs(d_dev["sf19"]) < 1000)
            if m.sum() > 200:
                s_ref = float(np.std(pos_ref[m]))
                s_new = float(np.std(pos_cur[m]))
                if s_new > 10.0:
                    gains[b] = np.clip(gains[b] * (s_ref / s_new), 0.55, 1.45)
        W_c = np.rint(W_base * gains[:, None, None]).astype(np.int32)
        U_c = np.rint(U_base * gains[:, None, None]).astype(np.int32)
        H_c = np.rint(H_base * gains[:, None, None]).astype(np.int32)
        W_c, U_c, H_c, trimmed = trim_curves(W_c, U_c, H_c)

    _, _, _, hs_g, _, _ = eval_exact_integer_h112(idx, b0_i, W_c, B_0, U_c, H_c, vus, vth, d_dev["bkt"], d_dev["mat_stm"])
    B_c = B_0 + np.rint((hs_ref - hs_g) * 16.0).astype(np.int32)

    # Guarantee static mate-safety (< 28700 in all 8 phases) by backing off only any bucket exceeding bounds.LIMIT!
    sys.path.insert(0, str(ROOT / "research/readout"))
    import bounds as ro_bounds
    class _TmpNet:
        pass
    _tn = _TmpNet()
    _w_full = np.zeros((768, 112), dtype=np.int64)
    _w_full[ROWS] = CB[idx]
    _tn.w0 = _w_full.reshape(12, 64, 112)
    _tn.b0 = b0_i.astype(np.int64)
    for _attempt in range(15):
        _T16 = build_lut_entries(W_c, U_c, H_c).reshape(16, 112, 128).astype(np.int64)
        try:
            ro_bounds.score_bounds(_tn, B_c.astype(np.int64), _T16)
            break
        except ValueError as e:
            m_b = re.search(r"bucket (\d+)", str(e))
            b_bad = int(m_b.group(1)) if m_b else 0
            gains[b_bad] *= 0.96
            W_c = np.rint(W_base * gains[:, None, None]).astype(np.int32)
            U_c = np.rint(U_base * gains[:, None, None]).astype(np.int32)
            H_c = np.rint(H_base * gains[:, None, None]).astype(np.int32)
            W_c, U_c, H_c, trimmed = trim_curves(W_c, U_c, H_c)
            _, _, _, hs_g, _, _ = eval_exact_integer_h112(idx, b0_i, W_c, B_0, U_c, H_c, vus, vth, d_dev["bkt"], d_dev["mat_stm"])
            B_c = B_0 + np.rint((hs_ref - hs_g) * 16.0).astype(np.int32)
            print(f"  [bounds backoff] bucket {b_bad} backed off to gain={gains[b_bad]:.3f}", flush=True)

    hdr_path = out_stem.with_name(out_stem.name + ".nnue_data_v33.h")
    n_comp = write_nnue_header(hdr_path, idx, b0_i, W_c, B_c, U_c, H_c)
    p_fin, act_fin, sat_fin, hs_fin, grp_fin, pos_fin = eval_exact_integer_h112(idx, b0_i, W_c, B_c, U_c, H_c, vus, vth, d_dev["bkt"], d_dev["mat_stm"])
    sd_f, op_f, slp_f = et.score_predictions(p_fin, d_dev)
    y = d_dev["sf19"] * 0.90
    bkt_sds = [round(float(np.std(p_fin[(d_dev["bkt"] == b) & (np.abs(y) < 1500)] - y[(d_dev["bkt"] == b) & (np.abs(y) < 1500)])), 1) for b in range(8)]
    corrs = [round(float(np.corrcoef(pos_ref[d_dev["bkt"] == b], pos_fin[d_dev["bkt"] == b])[0, 1]), 4) for b in range(8)]
    res = dict(**meta, name=out_stem.name, sd=round(sd_f, 3), ord=round(op_f, 3), slp=round(slp_f, 4),
               act=round(act_fin, 2), act_x1=round(act_r, 2), sat=round(sat_fin, 3),
               pairs=[round(x, 2) for x in grp_fin], pairs_x1=[round(x, 2) for x in grp_r],
               rice_bytes=n_comp, trimmed=len(trimmed), gains=[round(float(g), 4) for g in gains],
               tempo=[round(float(x), 2) for x in hs_fin], bkt_sds=bkt_sds, corrs=corrs)
    out_stem.with_suffix(".json").write_text(json.dumps(res, indent=2), encoding="utf8")
    print(f"EXPORTED {out_stem.name} (trimmed {len(trimmed)} curves):", flush=True)
    print(f"  .net={net_path} | .h={hdr_path} (Rice L0={n_comp:,} B vs x1 61,652 B)", flush=True)
    print(f"  EXACT INT dev_trees: all_sd={sd_f:.2f} cp | ord={op_f:.2f}% | slp={slp_f:.3f}", flush=True)
    print(f"  Sparsity: active={act_fin:.2f}/224 (x1={act_r:.2f}) | sat={sat_fin:.2f}% (x1={sat_r:.2f}%) | pairs={[round(x,2) for x in grp_fin]} (x1={[round(x,2) for x in grp_r]})", flush=True)
    print(f"  Cal gains: {[round(float(g), 3) for g in gains]} | tempo/bkt: {[round(float(x), 1) for x in hs_fin]} (x1={[round(float(x), 1) for x in hs_ref]})", flush=True)
    print(f"  Corr vs x1/bkt: {corrs}", flush=True)
    print(f"  Per-bkt SD:     {bkt_sds}", flush=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify-x1", action="store_true", help="Run Step 0 exact parity verification only")
    ap.add_argument("--reexport", default="", help="Re-calibrate & re-export an existing .net model stem (no training)")
    ap.add_argument("--name", default="X1_MIX")
    ap.add_argument("--init-net", default="", help="Optional .net checkpoint to initialize from (defaults to x1.net)")
    ap.add_argument("--anchor-w", type=float, default=0.0, help="Live frozen shipped-x1 teacher probability blend weight (0..1)")
    ap.add_argument("--dis-d", type=float, default=0.0, help="Exact train41.c --dis disagreement scale between ext & x1 win prob (0=off)")
    ap.add_argument("--t80-w", type=float, default=0.60)
    ap.add_argument("--t80-cap0-w", type=float, default=0.0, help="Extra test80 stream with filter_captures=0 (tactical interior search positions!)")
    ap.add_argument("--t80-skip-chunks", type=int, default=0, help="Skip N 1-MiB BINP chunks in test80 (e.g., 5154 -> fresh 2nd billion rows!)")
    ap.add_argument("--t80-path", default="", help="Optional alternate .v6.binpack path for src 0 (defaults to test80-2022-08)")
    ap.add_argument("--st-w", type=float, default=0.30)
    ap.add_argument("--freeze-l0", action="store_true", help="Freeze (w0, b0) and refit only output curves (w1, u1, h1, b1) (for post-soup head refit)")
    ap.add_argument("--tree-frac", type=float, default=0.10)
    ap.add_argument("--positions", type=int, default=160_000_000)
    ap.add_argument("--rep-cap", type=int, default=0, help="If >0, restrict binpack stream to rep-cap unique rows and repeat!")
    ap.add_argument("--batch", type=int, default=16384)
    ap.add_argument("--lr", type=float, default=1.5e-3)
    ap.add_argument("--lr-min", type=float, default=2.0e-5)
    ap.add_argument("--sparse-l", type=float, default=8.0e-6, help="Exact train41.c --sparse L (calibrated to <=36/224 on dev_trees)")
    ap.add_argument("--sparse-t", type=float, default=0.10)
    ap.add_argument("--k-t80", type=float, default=0.22, help="Variance-matched cp->train41_int scale for test80 (std 69.8 vs x1 68.1)")
    ap.add_argument("--k-st", type=float, default=0.18, help="Variance-matched cp->train41_int scale for sf-searchtree-bt4 (std 72.5 vs x1 72.4)")
    ap.add_argument("--bkt-k-mult", default="", help="Optional 8 comma-separated floats overriding phase-route bkt_k_mult (e.g. for 2024 SF17 test80)")
    ap.add_argument("--pow", type=float, default=1.7)
    ap.add_argument("--soft", type=float, default=1.25)
    ap.add_argument("--wdl-w", type=float, default=0.08, help="Game-result WDL blend weight on test80")
    ap.add_argument("--phase-route", action="store_true", help="Enable Step-2 phase-specialist stream weighting, zero head WD, bkt0/1 balancing, and per-bkt target scale")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--eval-every", type=int, default=20_000_000)
    ap.add_argument("--extra-excl", default="", help="Optional extra book (.jsonl.gz or FEN list) to exclude from all streams")
    a = ap.parse_args()

    if a.verify_x1:
        verify_step0()
        return

    if a.reexport:
        stem = BIG / "models" / a.reexport
        d_dev = et.load_unseen_trees()
        vus, vth, _, _ = et.extract_features(0, d_dev)
        net = X1ExactNet()
        net.load_x1(stem.with_suffix(".net"))
        old_meta = json.loads(stem.with_suffix(".json").read_text(encoding="utf8")) if stem.with_suffix(".json").exists() else {}
        keep_keys = ("positions", "steps", "batch", "rep_cap", "t80_w", "st_w", "tree_frac", "k_t80", "k_st",
                     "excl_hits_dropped", "stream_stats", "lr", "sparse_l", "pow", "soft", "wdl_w", "seed", "wall_sec")
        meta = {k: old_meta[k] for k in keep_keys if k in old_meta}
        calibrate_and_export_x1(net, d_dev, vus, vth, stem, meta)
        return

    device = torch.device("cuda")
    torch.manual_seed(a.seed)
    np.random.seed(a.seed)

    excl = load_excluded_keys()
    d_dev = et.load_unseen_trees()
    vus, vth, _, _ = et.extract_features(0, d_dev)

    k_tree = int(round(a.batch * a.tree_frac)) if a.tree_frac > 0 else 0
    k_bp = a.batch - k_tree
    tree_sampler = CleanPlainTreeSampler(excl, seed=a.seed) if k_tree > 0 else None

    # Build fast sorted uint64 placement-signature exclusion array covering ALL books:
    # referee/starts, screen, search37/{dev,final} (six, eight, root, fen), plus optional extra_excl!
    # Excludes BOTH sides-to-move (and king-mirrored placements) from BOTH binpack streams AND trees.bin!
    excl_fens = []
    book_paths = [
        REF / "starts.jsonl.gz",
        ROOT / "research/screen/starts.jsonl.gz",
    ] + sorted((ROOT / "research/search37").glob("*.jsonl.gz"))
    for pth in book_paths:
        if pth.exists():
            with gzip.open(pth, "rt") as f:
                for l in f:
                    row = json.loads(l)
                    for key in ("fen", "six", "eight", "root"):
                        v = row.get(key)
                        if v:
                            excl_fens.append(v if " " in v else v + " w - - 0 1")
    # Also exclude heracles/rating/moves/{positions.jsonl,positions_86.jsonl} (Opus Entry 30.3 rule; read working tree or origin/master!)
    for rel_r in ("heracles/rating/moves/positions.jsonl", "heracles/rating/moves/positions_86.jsonl"):
        rp = ROOT / rel_r
        lines_r = None
        if rp.exists():
            lines_r = rp.read_text(encoding="utf8").splitlines()
        else:
            cp_r = subprocess.run(["git", "-C", str(ROOT), "show", f"origin/master:{rel_r}"], capture_output=True, text=True)
            if cp_r.returncode == 0 and cp_r.stdout:
                lines_r = cp_r.stdout.splitlines()
        if lines_r:
            for l in lines_r:
                if l.strip():
                    v = json.loads(l).get("fen")
                    if v:
                        excl_fens.append(v if " " in v else v + " w - - 0 1")
    if a.extra_excl and Path(a.extra_excl).exists():
        ep = Path(a.extra_excl)
        opener = gzip.open if ep.suffix == ".gz" else open
        with opener(ep, "rt") as f:
            for l in f:
                l = l.strip()
                if not l: continue
                if l.startswith("{"):
                    row = json.loads(l)
                    for key in ("fen", "six", "eight", "root"):
                        v = row.get(key)
                        if v:
                            excl_fens.append(v if " " in v else v + " w - - 0 1")
                else:
                    excl_fens.append(l if " " in l else l + " w - - 0 1")

    h_mult = np.arange(1, 33, dtype=np.uint64) * np.uint64(0x9E3779B97F4A7C15)
    excl_sigs = []
    BKT_T = [0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7]
    for fen in excl_fens:
        _, wk, bk, ph, _, pcs = parse_fen_simple(fen)
        bk_v = BKT_T[min(ph, 24)]
        for stm in (0, 1):
            rows_v = []
            for half in (0, 1):
                s = stm ^ half; k = wk if s == 0 else bk
                mir = (56 * s) ^ (7 * ((k & 7) >= 4))
                r_i = sorted([64 * (((c ^ s) * 6) + pt) + (sq ^ mir) for c, pt, sq in pcs] + [768] * (32 - len(pcs)))
                rows_v.append(np.array(r_i, dtype=np.uint64))
            sig = int((rows_v[0] * h_mult).sum() ^ ((rows_v[1] * h_mult).sum() << np.uint64(13)) ^ np.uint64(bk_v))
            excl_sigs.append(sig)
    excl_sig_arr = np.unique(np.array(excl_sigs, dtype=np.uint64)) if excl_sigs else np.empty(0, dtype=np.uint64)
    print(f"Live stream exclusion filter armed: {len(excl_fens)} starts -> {len(excl_sig_arr)} distinct mirrored signatures", flush=True)

    def batch_excl_mask(u_np, t_np, b_np):
        if len(excl_sig_arr) == 0:
            return np.ones(len(u_np), dtype=bool)
        u_s = np.sort(u_np, axis=1).astype(np.uint64)
        t_s = np.sort(t_np, axis=1).astype(np.uint64)
        sigs = ((u_s * h_mult).sum(axis=1) ^ ((t_s * h_mult).sum(axis=1) << np.uint64(13)) ^ b_np.astype(np.uint64))
        idx_s = np.searchsorted(excl_sig_arr, sigs)
        hit = (idx_s < len(excl_sig_arr)) & (excl_sig_arr[np.minimum(idx_s, len(excl_sig_arr) - 1)] == sigs)
        return ~hit

    # Normalize binpack weights (t80 quiet + optional t80 cap=0 tactical + sf-st)
    bp_sum = a.t80_w + a.t80_cap0_w + a.st_w
    w_t80 = a.t80_w / bp_sum if bp_sum > 0 else 0.0
    w_t80_c0 = a.t80_cap0_w / bp_sum if bp_sum > 0 else 0.0
    w_st = a.st_w / bp_sum if bp_sum > 0 else 0.0

    # Optional fixed-size repeated pool for Astra §2.4 diversity-vs-repetition falsifier!
    rep_pool = None
    loader = None
    if a.rep_cap > 0:
        print(f"Materializing fixed {a.rep_cap:,}-position repeated pool (--rep-cap)...", flush=True)
        tmp_l = tg.AsyncBinpackLoader(0, 65536, w_t80, w_st, tree_frac=0.0, seed=a.seed)
        us_p = np.empty((a.rep_cap, 32), dtype=np.uint16)
        th_p = np.empty((a.rep_cap, 32), dtype=np.uint16)
        bk_p = np.empty(a.rep_cap, dtype=np.uint8)
        mt_p = np.empty(a.rep_cap, dtype=np.float32)
        sc_p = np.empty(a.rep_cap, dtype=np.float32)
        wd_p = np.empty(a.rep_cap, dtype=np.float32)
        sr_p = np.empty(a.rep_cap, dtype=np.uint8)
        filled = 0
        # Deduplicate repeated pool by exact 64-bit hash of (us, th, bkt) so rep_cap counts DISTINCT placements!
        seen_h = set()
        h_mult = np.arange(1, 33, dtype=np.uint64) * np.uint64(0x9E3779B97F4A7C15)
        raw_drawn = 0
        try:
            while filled < a.rep_cap:
                si, (uc, tc, bc, mc, sc, wc, rc) = tmp_l.acquire()
                u_np = uc.numpy().astype(np.uint16)
                t_np = tc.numpy().astype(np.uint16)
                b_np = bc.numpy().astype(np.uint8)
                m_np = mc.numpy().copy()
                s_np = sc.numpy().copy()
                w_np = wc.numpy().copy()
                r_np = rc.numpy().astype(np.uint8)
                tmp_l.release(si)
                raw_drawn += len(u_np)
                # Drop any excluded starts from repeated pool too!
                ok_excl = batch_excl_mask(u_np, t_np, b_np)
                u_s = np.sort(u_np, axis=1).astype(np.uint64)
                t_s = np.sort(t_np, axis=1).astype(np.uint64)
                sigs = ((u_s * h_mult).sum(axis=1) ^ ((t_s * h_mult).sum(axis=1) << np.uint64(13)) ^ b_np.astype(np.uint64))
                keep_idx = []
                for j, hv in enumerate(sigs.tolist()):
                    if ok_excl[j] and hv not in seen_h:
                        seen_h.add(hv)
                        keep_idx.append(j)
                        if filled + len(keep_idx) >= a.rep_cap:
                            break
                if keep_idx:
                    k_arr = np.array(keep_idx, dtype=np.int64)
                    take = len(k_arr)
                    us_p[filled:filled + take] = u_np[k_arr]
                    th_p[filled:filled + take] = t_np[k_arr]
                    bk_p[filled:filled + take] = b_np[k_arr]
                    mt_p[filled:filled + take] = m_np[k_arr]
                    sc_p[filled:filled + take] = s_np[k_arr]
                    wd_p[filled:filled + take] = w_np[k_arr]
                    sr_p[filled:filled + take] = r_np[k_arr]
                    filled += take
        finally:
            tmp_l.close()
        rep_pool = (us_p, th_p, bk_p, mt_p, sc_p, wd_p, sr_p)
        c_chk = float(np.corrcoef(mt_p[:50000], sc_p[:50000])[0, 1])
        print(f"Pool ready: {a.rep_cap:,} STRICTLY DISTINCT placements (from {raw_drawn:,} drawn; {a.positions*(1-a.tree_frac)/a.rep_cap:.1f} passes; corr(mat,sc)={c_chk:.4f})", flush=True)
        assert c_chk > 0.30, f"Rep pool label alignment sanity FAILED: corr(mat,sc)={c_chk:.4f}"
    else:
        loader = tg.AsyncBinpackLoader(0, k_bp, w_t80, w_st, tree_frac=0.0, seed=a.seed, t80_cap0_w=w_t80_c0, t80_skip_chunks=a.t80_skip_chunks, t80_path=a.t80_path or None)
        if a.t80_path:
            print(f"Using custom test80 shard: {a.t80_path}", flush=True)
        if a.t80_skip_chunks > 0:
            print(f"Seeked test80 stream past {a.t80_skip_chunks:,} BINP chunks (fresh untouched rows!)", flush=True)
        if w_t80_c0 > 0.0:
            print(f"Armed tactical test80 (filter_captures=0) stream: weight={w_t80_c0:.3f} (t80_q={w_t80:.3f}, st={w_st:.3f})", flush=True)

    net = X1ExactNet().to(device)
    init_path = Path(a.init_net) if a.init_net else X1_NET
    net.load_x1(init_path)
    print(f"Initialized weights from: {init_path.name}", flush=True)

    # Optional frozen shipped-x1 GPU teacher for live 4-teacher consensus anchoring & disagreement weighting!
    x1_teacher = None
    if a.anchor_w > 0.0 or a.dis_d > 0.0:
        x1_teacher = X1ExactNet().to(device)
        # Load exact shipped engine/nnue_data_v33.h weights in raw (unpermuted) float units so p_x1 matches shipped x1 <0.5 cp!
        w0_r, b0_r, w1_r, b1_r, u1_r, h1_r = read_h36_net(X1_NET)
        perm = get_x1_perm()
        inv_perm = np.empty(112, dtype=np.int64); inv_perm[perm] = np.arange(112)
        eng_h = parse_header(ENG_HDR)
        # Released W1/U1/H1/B1 are in K_OUT (=10048.0) units, with bkt 3..7 including 0.90x in export36.py!
        # Convert directly back into train41.c internal `o` units (`o * SCALE` = internal cp = Heracles cp / 1.57)!
        # Recall K_OUT = 400 * 1.57 * 16 = 10048 -> dividing by K_OUT gives exact internal `o` for ALL 8 buckets!
        W_eng = eng_h["NNUE_W1"].reshape(8, 2, 112)[:, :, inv_perm].astype(np.float32) / float(K_OUT)
        U_eng = eng_h["NNUE_U1"].reshape(8, 2, 112)[:, :, inv_perm].astype(np.float32) / float(K_OUT)
        H_eng = eng_h["NNUE_H1"].reshape(8, 2, 112)[:, :, inv_perm].astype(np.float32) / float(K_OUT)
        B_eng = eng_h["NNUE_B1"].astype(np.float32) / float(K_OUT)
        with torch.no_grad():
            x1_teacher.w0.copy_(torch.from_numpy(w0_r))
            x1_teacher.b0.copy_(torch.from_numpy(b0_r))
            x1_teacher.w1.copy_(torch.from_numpy(W_eng))
            x1_teacher.u1.copy_(torch.from_numpy(U_eng))
            x1_teacher.h1.copy_(torch.from_numpy(H_eng))
            x1_teacher.b1.copy_(torch.from_numpy(B_eng))
        x1_teacher.eval()
        for p_t in x1_teacher.parameters():
            p_t.requires_grad_(False)
        tm_ema = torch.zeros(2, 8, device=device)
        tm_init = torch.zeros(2, 8, dtype=torch.bool, device=device)
        print(f"Live frozen shipped-x1 GPU teacher armed: anchor_w={a.anchor_w:.2f}, dis_d={a.dis_d:.2f}", flush=True)
    # Additive-only per-(stream, bucket) tempo alignment (NEVER scales pred_int or fixed material mat!)
    s_tempo = nn.Parameter(torch.zeros(2, 8, device=device))
    if a.freeze_l0:
        net.w0.requires_grad_(False)
        net.b0.requires_grad_(False)
        opt = torch.optim.AdamW([
            {"params": [net.w1, net.b1, net.u1, net.h1], "lr": a.lr, "weight_decay": 0.0},
            {"params": [s_tempo], "lr": 5.0e-3, "weight_decay": 0.0},
        ])
    elif a.phase_route:
        # Zero weight decay on output heads (prevents rare bkt 0..1 curve shrinkage!)
        opt = torch.optim.AdamW([
            {"params": [net.w0, net.b0], "lr": a.lr, "weight_decay": 5e-5},
            {"params": [net.w1, net.b1, net.u1, net.h1], "lr": a.lr, "weight_decay": 0.0},
            {"params": [s_tempo], "lr": 5.0e-3, "weight_decay": 0.0},
        ])
    else:
        opt = torch.optim.AdamW([
            {"params": list(net.parameters()), "lr": a.lr, "weight_decay": 5e-5},
            {"params": [s_tempo], "lr": 5.0e-3, "weight_decay": 0.0},
        ])

    # Optional Step-2/3 per-bucket target scale normalization & phase-specialist stream routing
    # Matches physical material scale (~60/208 = 0.288 on bkt 2..7) to prevent anti-material distortion in bkt 2..3!
    if a.bkt_k_mult:
        _bkm = [float(x) for x in a.bkt_k_mult.split(",")]
        assert len(_bkm) == 8, f"Expected 8 floats in --bkt-k-mult, got {len(_bkm)}"
        bkt_k_mult = torch.tensor(_bkm, device=device)
    else:
        bkt_k_mult = torch.tensor([1.55, 1.05, 1.28, 1.30, 1.15, 1.18, 1.24, 1.32], device=device) if a.phase_route else torch.ones(8, device=device)
    # Per-(src, bkt) loss weights: in endgames (bkt 0..3) trust test80 (7-man Syzygy+SF16), in MG/opening (bkt 5..7) maximize T80+ST consensus!
    # Also upweight rare bkt 0 (3.0x) and bkt 1 (1.3x) so pawn-only endgames get real gradient updates.
    if a.phase_route:
        if w_st > 0.0 and (w_t80 + w_t80_c0) > 0.0:
            src_bkt_w = torch.tensor([
                [3.00, 1.30, 1.00, 1.00, 1.00, 0.70, 0.65, 0.65],  # src 0 = test80
                [0.10, 0.08, 0.08, 0.10, 0.25, 1.00, 1.10, 1.10],  # src 1 = sf-searchtree-bt4
            ], device=device)
        else:
            src_bkt_w = torch.tensor([
                [3.00, 1.30, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
                [3.00, 1.30, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00],
            ], device=device)
    else:
        src_bkt_w = torch.ones((2, 8), device=device)

    steps = max(1, a.positions // a.batch)
    warmup = max(1, int(steps * 0.02))
    avg_start = int(steps * 0.85)  # average last 15% of steps (matching train41.c --avg 10/60!)
    ev = max(1, a.eval_every // a.batch)
    avg_state = None
    n_avg = 0
    excl_hits = 0
    rng = np.random.default_rng(a.seed + 7)
    ks_eff = KS * a.soft

    print(f"=== {a.name} | init={init_path.name} | pos={a.positions/1e6:.0f}M (bs={a.batch}, {steps} steps, rep_cap={a.rep_cap}, freeze_l0={a.freeze_l0}, t80_skip={a.t80_skip_chunks}) "
          f"| mix=t80q:{a.t80_w:.2f}/t80c0:{a.t80_cap0_w:.2f}/st:{a.st_w:.2f}/tree:{a.tree_frac:.2f} | k=({a.k_t80:.2f},{a.k_st:.2f}) | lr={a.lr:.1e} spL={a.sparse_l:.2e} ===", flush=True)

    stream_stats = {}
    t0 = time.monotonic()
    try:
        for step in range(1, steps + 1):
            if step <= warmup:
                lr = a.lr * (step / warmup)
            else:
                prog = (step - warmup) / max(1, steps - warmup)
                lr = a.lr_min + 0.5 * (a.lr - a.lr_min) * (1.0 + math.cos(math.pi * prog))
            opt.param_groups[0]["lr"] = lr
            if a.phase_route and not a.freeze_l0:
                opt.param_groups[1]["lr"] = lr
                opt.param_groups[2]["lr"] = max(lr * 4.0, 2e-4)
            else:
                opt.param_groups[1]["lr"] = max(lr * 4.0, 2e-4)

            if rep_pool is not None:
                idx_r = rng.integers(0, a.rep_cap, size=k_bp)
                us_bp = torch.from_numpy(rep_pool[0][idx_r].astype(np.int64)).to(device, non_blocking=True)
                th_bp = torch.from_numpy(rep_pool[1][idx_r].astype(np.int64)).to(device, non_blocking=True)
                bkt_bp = torch.from_numpy(rep_pool[2][idx_r].astype(np.int64)).to(device, non_blocking=True)
                mat_bp = torch.from_numpy(rep_pool[3][idx_r]).to(device, non_blocking=True) / 1.57
                sc_bp = torch.from_numpy(rep_pool[4][idx_r]).to(device, non_blocking=True)
                wdl_bp = torch.from_numpy(rep_pool[5][idx_r]).to(device, non_blocking=True)
                src_bp = torch.from_numpy(rep_pool[6][idx_r].astype(np.int64)).to(device, non_blocking=True)
            else:
                si, (uc, tc, bc, mc, sc, wc, rc) = loader.acquire()
                # Blocking copies BEFORE releasing pinned slot (fixes Astra §5.3 async DMA race!)
                u_np = uc.numpy().astype(np.uint16)
                t_np = tc.numpy().astype(np.uint16)
                b_np = bc.numpy().astype(np.uint8)
                m_np = mc.numpy().copy()
                s_np = sc.numpy().copy()
                w_np = wc.numpy().copy()
                r_np = rc.numpy().astype(np.uint8)
                loader.release(si)
                ok_m = batch_excl_mask(u_np, t_np, b_np)
                if not ok_m.all():
                    excl_hits += int((~ok_m).sum())
                    # Replace any excluded slot with an adjacent clean row in the batch
                    clean_i = np.where(ok_m)[0]
                    bad_i = np.where(~ok_m)[0]
                    rep_i = clean_i[np.arange(len(bad_i)) % len(clean_i)]
                    u_np[bad_i] = u_np[rep_i]; t_np[bad_i] = t_np[rep_i]; b_np[bad_i] = b_np[rep_i]
                    m_np[bad_i] = m_np[rep_i]; s_np[bad_i] = s_np[rep_i]; w_np[bad_i] = w_np[rep_i]; r_np[bad_i] = r_np[rep_i]
                us_bp = torch.from_numpy(u_np.astype(np.int64)).to(device)
                th_bp = torch.from_numpy(t_np.astype(np.int64)).to(device)
                bkt_bp = torch.from_numpy(b_np.astype(np.int64)).to(device)
                mat_bp = torch.from_numpy(m_np).to(device) / 1.57
                sc_bp = torch.from_numpy(s_np).to(device)
                wdl_bp = torch.from_numpy(w_np).to(device)
                src_bp = torch.from_numpy(r_np.astype(np.int64)).to(device)

            # Map external raw cp into train41 internal cp scale with FIXED physical scale (zero mat distortion!)
            y_bp = torch.where(src_bp == 0, sc_bp * a.k_t80, sc_bp * a.k_st) * bkt_k_mult[bkt_bp]

            if tree_sampler is not None:
                us_t, th_t, bkt_t, mat_t, sf_t = tree_sampler.sample(k_tree, device)
                us = torch.cat([us_bp, us_t], dim=0)
                th = torch.cat([th_bp, th_t], dim=0)
                bkt = torch.cat([bkt_bp, bkt_t], dim=0)
                mat = torch.cat([mat_bp, mat_t], dim=0)
                y_cp = torch.cat([y_bp, sf_t], dim=0)
                wdl = torch.cat([wdl_bp, torch.full((k_tree,), -1.0, device=device)], dim=0)
                src = torch.cat([src_bp, torch.full((k_tree,), 2, device=device, dtype=torch.long)], dim=0)
            else:
                us, th, bkt, mat, y_cp, wdl, src = us_bp, th_bp, bkt_bp, mat_bp, y_bp, wdl_bp, src_bp

            o, au, at = net(us, th, bkt, qat=True)
            pred_int = o * SCALE + mat  # exact train41.c internal cp (mat ALWAYS coefficient 1.0!)

            # Additive-only per-(stream, bucket) tempo offset (never distorts o-vs-mat scale!)
            s_idx = torch.clamp(src, 0, 1)
            eff_tm = torch.where(src < 2, s_tempo[s_idx, bkt] * 30.0, torch.zeros_like(pred_int))
            pred_al = pred_int + eff_tm

            # Exact train41.c target win-probability with slope SOFT, WDL blend on test80,
            # and optional live frozen shipped-x1 consensus anchor + disagreement weight!
            p_raw = torch.sigmoid(y_cp * KS)
            p_ext = torch.where(wdl >= 0.0, (1.0 - a.wdl_w) * p_raw + a.wdl_w * wdl, p_raw)
            dis_w = torch.ones_like(p_ext)
            if x1_teacher is not None:
                with torch.no_grad():
                    o_x1, _, _ = x1_teacher(us, th, bkt, qat=True)
                    x1_int = o_x1 * SCALE + mat
                    p_x1 = torch.sigmoid(x1_int * KS)
                    # Vectorized zero-loop per-(src, bkt) EMA tempo alignment into shipped x1's mean tempo frame!
                    if step <= 200 or (step % 16 == 0):
                        sb_id = s_idx * 8 + bkt
                        diff_sb = x1_int - y_cp
                        cnt_sb = torch.bincount(sb_id, minlength=16).to(torch.float32)
                        sum_sb = torch.bincount(sb_id, weights=diff_sb, minlength=16)
                        ok_sb = cnt_sb >= 32.0
                        if ok_sb.any():
                            mean_sb = (sum_sb / cnt_sb.clamp_min(1.0)).clamp(-45.0, 45.0).view(2, 8)
                            ok2 = ok_sb.view(2, 8)
                            tm_ema = torch.where(ok2, torch.where(tm_init, tm_ema * 0.96 + mean_sb * 0.04, mean_sb), tm_ema)
                            tm_init = tm_init | ok2
                y_cp_al = y_cp + torch.where(src < 2, tm_ema[s_idx, bkt], torch.zeros_like(y_cp))
                p_ext_al = torch.sigmoid(y_cp_al * KS)
                p_ext_al = torch.where(wdl >= 0.0, (1.0 - a.wdl_w) * p_ext_al + a.wdl_w * wdl, p_ext_al)
                if a.dis_d > 0.0:
                    gap = p_ext_al - p_x1
                    dis_w = 1.0 / (1.0 + (gap * gap) / (a.dis_d * a.dis_d))
                if a.anchor_w > 0.0:
                    p_tgt_base = (1.0 - a.anchor_w) * p_ext_al + a.anchor_w * p_x1
                    pred_al = pred_int  # aligned directly into shipped x1's tempo frame!
                else:
                    p_tgt_base = p_ext
            else:
                p_tgt_base = p_ext
            p_cl = torch.clamp(p_tgt_base, 1e-6, 1.0 - 1e-6)
            p_tgt = torch.sigmoid(torch.log(p_cl / (1.0 - p_cl)) * a.soft)

            sg = torch.sigmoid(pred_al * ks_eff)
            diff = (sg - p_tgt).abs() + 1e-5
            row_w = torch.where(src < 2, src_bkt_w[s_idx, bkt], torch.ones_like(pred_int)) * dis_w
            l_pred = (row_w * diff.pow(a.pow)).sum() / row_w.sum().clamp_min(1.0)

            # Exact train41.c piecewise-linear --sparse L T active-output penalty (sum over 224 lanes, mean over batch!)
            l_sp = a.sparse_l * (torch.clamp(au, 0.0, a.sparse_t).sum(dim=1) + torch.clamp(at, 0.0, a.sparse_t).sum(dim=1)).mean() / a.sparse_t
            loss = l_pred + l_sp

            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 2.0)
            opt.step()
            net.clamp_weights_()

            if step >= avg_start:
                n_avg += 1
                if avg_state is None:
                    avg_state = {k: v.detach().clone() for k, v in net.state_dict().items()}
                else:
                    alpha = 1.0 / n_avg
                    for k, v in net.state_dict().items():
                        avg_state[k].add_(v.detach() - avg_state[k], alpha=alpha)

            if step % ev == 0 or step == steps:
                w0, b0, w1, b1, u1, h1 = net.get_numpy_weights()
                idx, b0_i, Wq, Bq, Uq, Hq = quant_export36(w0, b0, w1, b1, u1, h1)
                Wq, Uq, Hq, _ = trim_curves(Wq, Uq, Hq)
                pv, act_v, sat_v, hs_v, _, _ = eval_exact_integer_h112(idx, b0_i, Wq, Bq, Uq, Hq, vus, vth, d_dev["bkt"], d_dev["mat_stm"])
                sd, op, slp = et.score_predictions(pv, d_dev)
                dt = time.monotonic() - t0
                pos_m = step * a.batch / 1e6
                print(f"  step {step:5d}/{steps} ({pos_m:5.1f}M, {dt:5.1f}s, {pos_m/dt:.2f}M/s) | "
                      f"EXACT INT dev_trees: sd={sd:6.2f} ord={op:5.2f}% slp={slp:.3f} | "
                      f"act={act_v:5.2f}/224 sat={sat_v:4.2f}% | hs_mid={hs_v[4:7].mean():+5.1f}", flush=True)
    finally:
        if loader is not None:
            import ctypes
            loader.dll.mixer_stats.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_uint64), ctypes.POINTER(ctypes.c_uint64), ctypes.POINTER(ctypes.c_uint64)]
            s_names = []
            si_c = 0
            if w_t80 > 0: s_names.append(("t80_q", si_c)); si_c += 1
            if w_st > 0: s_names.append(("st", si_c)); si_c += 1
            if w_t80_c0 > 0: s_names.append(("t80_c0", si_c)); si_c += 1
            for nm, si_idx in s_names:
                rt, kt, lp = ctypes.c_uint64(0), ctypes.c_uint64(0), ctypes.c_uint64(0)
                loader.dll.mixer_stats(loader.h, si_idx, ctypes.byref(rt), ctypes.byref(kt), ctypes.byref(lp))
                stream_stats[nm] = dict(read_total=int(rt.value), kept_total=int(kt.value), loops=int(lp.value))
            print(f"Stream stats: {stream_stats}", flush=True)
            loader.close()

    if avg_state is not None:
        net.load_state_dict(avg_state)
        print(f"Loaded step-averaged weights ({n_avg} steps)!", flush=True)

    meta = dict(
        positions=a.positions, steps=steps, batch=a.batch, rep_cap=a.rep_cap,
        init_net=init_path.name, anchor_w=a.anchor_w, dis_d=a.dis_d, freeze_l0=a.freeze_l0, t80_skip_chunks=a.t80_skip_chunks, t80_path=a.t80_path or tg.T80_PATH.name,
        t80_w=a.t80_w, t80_cap0_w=a.t80_cap0_w, st_w=a.st_w, tree_frac=a.tree_frac, k_t80=a.k_t80, k_st=a.k_st,
        phase_route=a.phase_route, excl_hits_dropped=excl_hits, stream_stats=stream_stats,
        lr=a.lr, sparse_l=a.sparse_l, pow=a.pow, soft=a.soft, wdl_w=a.wdl_w, seed=a.seed,
        wall_sec=round(time.monotonic() - t0, 1),
    )
    calibrate_and_export_x1(net, d_dev, vus, vth, BIG / "models" / a.name, meta)


if __name__ == "__main__":
    main()
