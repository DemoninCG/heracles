"""CUDA PyTorch trainer for Heracles big-data & novel 68000-native evaluator research.

Supports:
  - Fast ring-buffered single-thread C++ binpack prefetcher (test80 + sf-searchtree-000)
  - Optional mixing of SF19-labeled Heracles tree/game .bin stream (split==0 only; disjoint from dev trees!)
  - All feat_modes: plain, kb4p, kb8, kb16, +t1 (864), +t2 (4368), pk
  - All head_types: linear, l2, l2l3, pw_l2l3, bkt_pw_l2l3, dual_pw_l2l3 (incremental H_pos + fresh H_tac!)
  - Instant (~0.2s) GPU evaluation on all 181,252 unseen dev search-tree boards (all_sd, quiet_sd, tact_sd, order%)
  - Automatic export to .pt, env_arch.h .envnet (when compatible), and universal .bignet (big_arch.h).
"""
import argparse
import ctypes
import math
import queue
import threading
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

import eval_trees as et

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"
DLL_PATH = BIG / "build/binpack_loader.dll"
T80_PATH = BIG / "data/test80-2022-08-aug-16tb7p.v6-dd.min.binpack"
ST_PATH = BIG / "data/sf-searchtree-000.v6.binpack"
TREES_BIN = ROOT / "research/rootwise/build/trees.bin"
GAMES_BIN = ROOT / "research/envelope/data/env_data.bin"
X1_ENVNET = ROOT / "research/envelope/models/x1_check.envnet"

FEAT_MAP = {
    "plain": 0,
    "kb4p": 1,
    "kb8": 2,
    "kb16": 3,
    "plain+t1": 4,
    "kb4p+t1": 5,
    "kb8+t1": 6,
    "kb16+t1": 7,
    "plain+t2": 8,
    "kb4p+t2": 9,
    "kb8+t2": 10,
    "kb16+t2": 11,
    "pk": 16,
    "plain+t3": 32,
    "kb4p+t3": 33,
    "kb8+t3": 34,
    "kb16+t3": 35,
}

HEAD_MAP = {
    "linear": 0,
    "l2": 1,
    "l2l3": 2,
    "pw_l2l3": 3,
    "bkt_pw_l2l3": 4,
    "dual_bkt_l2l3": 5,
    "bkt_l2l3": 6,
}

ENV_ROW = np.dtype([
    ("sq", "u1", 32), ("pc", "u1", 32), ("nf", "u1"), ("stm", "u1"),
    ("wk", "u1"), ("bk", "u1"), ("phase", "u1"), ("bkt", "u1"),
    ("src", "u1"), ("split", "u1"), ("mat", "<i2"), ("sf", "<i2"),
    ("h", "<i2"), ("psqt", "<i2"), ("pos", "<i2"), ("pad", "<i2"),
])


def base_pos_dim(feat_mode: int) -> int:
    b = feat_mode & 3
    if feat_mode == 16:
        return 1216
    if b == 0:
        return 768
    if b == 1:
        return 768 + 512
    if b == 2:
        return 768 + 6144
    return 768 + 12288


class STEQuant3(torch.autograd.Function):
    @staticmethod
    def forward(ctx, x):
        return torch.round(x * 7.0) * (1.0 / 7.0)

    @staticmethod
    def backward(ctx, grad_output):
        return grad_output


class BigNet(nn.Module):
    def __init__(self, feat_mode: int, feat_dim: int, H: int, head_type: int,
                 l2_dim: int = 16, l3_dim: int = 16, H_tac: int = 64, qat_l1: bool = False):
        super().__init__()
        self.feat_mode = feat_mode
        self.feat_dim = feat_dim
        self.H = H
        self.head_type = head_type
        self.l2_dim = l2_dim
        self.l3_dim = l3_dim
        self.qat_l1 = qat_l1

        if head_type == 5:
            self.pos_dim = base_pos_dim(feat_mode)
            self.tac_dim = feat_dim - self.pos_dim
            assert self.tac_dim > 0, "dual_pw_l2l3 requires +t1 or +t2 features!"
            self.H_tac = H_tac
            self.H_tot = H + H_tac
            self.emb = nn.EmbeddingBag(self.pos_dim + 1, H, mode="sum", padding_idx=self.pos_dim)
            self.b0 = nn.Parameter(torch.zeros(H))
            self.emb_tac = nn.EmbeddingBag(self.tac_dim + 1, H_tac, mode="sum", padding_idx=self.tac_dim)
            self.b0_tac = nn.Parameter(torch.zeros(H_tac))
        else:
            self.pos_dim = feat_dim
            self.tac_dim = 0
            self.H_tac = 0
            self.H_tot = H
            self.emb = nn.EmbeddingBag(feat_dim + 1, H, mode="sum", padding_idx=feat_dim)
            self.b0 = nn.Parameter(torch.zeros(H))

        # Linear / skip readout on full H_tot
        self.w1 = nn.Parameter(torch.zeros(8, 2, self.H_tot))
        self.u1 = nn.Parameter(torch.zeros(8, 2, self.H_tot))
        self.h1 = nn.Parameter(torch.zeros(8, 2, self.H_tot))
        self.b1 = nn.Parameter(torch.zeros(8))

        if head_type in (1, 2):
            self.w2 = nn.Parameter(torch.empty(2 * H, l2_dim))
            self.b2 = nn.Parameter(torch.zeros(l2_dim))
            if head_type == 1:
                self.w2_out = nn.Parameter(torch.zeros(8, 2 * l2_dim))
            else:
                self.w3 = nn.Parameter(torch.empty(8, 2 * l2_dim, l3_dim))
                self.b3 = nn.Parameter(torch.zeros(8, l3_dim))
                self.w3_out = nn.Parameter(torch.zeros(8, 2 * l3_dim))
        elif head_type == 3:
            assert H % 2 == 0
            self.w2 = nn.Parameter(torch.empty(H, l2_dim))
            self.b2 = nn.Parameter(torch.zeros(l2_dim))
            self.w3 = nn.Parameter(torch.empty(8, 2 * l2_dim, l3_dim))
            self.b3 = nn.Parameter(torch.zeros(8, l3_dim))
            self.w3_out = nn.Parameter(torch.zeros(8, 2 * l3_dim))
        elif head_type == 4:
            assert H % 2 == 0
            self.w2_bkt = nn.Parameter(torch.empty(8, H, l2_dim))
            self.b2_bkt = nn.Parameter(torch.zeros(8, l2_dim))
            self.w3 = nn.Parameter(torch.empty(8, 2 * l2_dim, l3_dim))
            self.b3 = nn.Parameter(torch.zeros(8, l3_dim))
            self.w3_out = nn.Parameter(torch.zeros(8, 2 * l3_dim))
        elif head_type == 5:
            l2_in = 2 * H + 2 * H_tac
            self.w2_bkt = nn.Parameter(torch.empty(8, l2_in, l2_dim))
            self.b2_bkt = nn.Parameter(torch.zeros(8, l2_dim))
            self.w3 = nn.Parameter(torch.empty(8, 2 * l2_dim, l3_dim))
            self.b3 = nn.Parameter(torch.zeros(8, l3_dim))
            self.w3_out = nn.Parameter(torch.zeros(8, 2 * l3_dim))
        elif head_type == 6:
            l2_in = 2 * H
            self.w2_bkt = nn.Parameter(torch.empty(8, l2_in, l2_dim))
            self.b2_bkt = nn.Parameter(torch.zeros(8, l2_dim))
            self.w3 = nn.Parameter(torch.empty(8, 2 * l2_dim, l3_dim))
            self.b3 = nn.Parameter(torch.zeros(8, l3_dim))
            self.w3_out = nn.Parameter(torch.zeros(8, 2 * l3_dim))

        # Per-(stream, bucket) loss-only calibration so test80 (endgame-stretched) and
        # sf-searchtree (BT4 static + tempo) align cleanly with fixed mat_stm!
        self.log_s_scale = nn.Parameter(torch.zeros(2, 8))
        self.s_tempo = nn.Parameter(torch.zeros(2, 8))

        self._init_weights()

    def _init_weights(self):
        with torch.no_grad():
            base_n = min(768, self.pos_dim)
            self.emb.weight.zero_()
            self.emb.weight[:base_n].normal_(0.0, 0.10)
            self.b0.zero_()
            if self.head_type == 5:
                self.emb_tac.weight.zero_()
                self.emb_tac.weight[:self.tac_dim].normal_(0.0, 0.05)
                self.b0_tac.zero_()
            self.log_s_scale.zero_()
            self.s_tempo.zero_()
            s1 = 0.05 / math.sqrt(self.H_tot)
            self.w1.normal_(0.0, s1)
            self.u1.normal_(0.0, s1)
            self.h1.zero_()
            self.b1.zero_()
            if self.head_type in (1, 2):
                nn.init.normal_(self.w2, 0.0, 1.0 / math.sqrt(2 * self.H))
                self.b2.fill_(0.05)
                if self.head_type == 1:
                    self.w2_out.normal_(0.0, 0.02 / math.sqrt(2 * self.l2_dim))
                else:
                    nn.init.normal_(self.w3, 0.0, 1.0 / math.sqrt(2 * self.l2_dim))
                    self.b3.fill_(0.05)
                    self.w3_out.normal_(0.0, 0.02 / math.sqrt(2 * self.l3_dim))
            elif self.head_type == 3:
                nn.init.normal_(self.w2, 0.0, 1.0 / math.sqrt(self.H))
                self.b2.fill_(0.05)
                nn.init.normal_(self.w3, 0.0, 1.0 / math.sqrt(2 * self.l2_dim))
                self.b3.fill_(0.05)
                self.w3_out.normal_(0.0, 0.02 / math.sqrt(2 * self.l3_dim))
            elif self.head_type in (4, 5, 6):
                l2_in = self.w2_bkt.shape[1]
                nn.init.normal_(self.w2_bkt, 0.0, 1.0 / math.sqrt(l2_in))
                self.b2_bkt.fill_(0.05)
                nn.init.normal_(self.w3, 0.0, 1.0 / math.sqrt(2 * self.l2_dim))
                self.b3.fill_(0.05)
                self.w3_out.normal_(0.0, 0.02 / math.sqrt(2 * self.l3_dim))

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
        if self.head_type == 5:
            # Split indices into pos (< pos_dim) and tac ([pos_dim, feat_dim))
            pdim = self.pos_dim
            tdim = self.tac_dim
            u_pos = torch.where(us_idx < pdim, us_idx, pdim)
            t_pos = torch.where(th_idx < pdim, th_idx, pdim)
            u_tac = torch.where((us_idx >= pdim) & (us_idx < self.feat_dim), us_idx - pdim, tdim)
            t_tac = torch.where((th_idx >= pdim) & (th_idx < self.feat_dim), th_idx - pdim, tdim)
            au_p = torch.clamp(self.emb(u_pos) + self.b0, 0.0, 1.0)
            at_p = torch.clamp(self.emb(t_pos) + self.b0, 0.0, 1.0)
            au_t = torch.clamp(self.emb_tac(u_tac) + self.b0_tac, 0.0, 1.0)
            at_t = torch.clamp(self.emb_tac(t_tac) + self.b0_tac, 0.0, 1.0)
            au = torch.cat([au_p, au_t], dim=1)
            at = torch.cat([at_p, at_t], dim=1)
        else:
            au = torch.clamp(self.emb(us_idx) + self.b0, 0.0, 1.0)
            at = torch.clamp(self.emb(th_idx) + self.b0, 0.0, 1.0)

        hu = F.relu(au - 0.5)
        ht = F.relu(at - 0.5)
        w1_b = self.w1[bkt]
        u1_b = self.u1[bkt]
        h1_b = self.h1[bkt]
        o = self.b1[bkt] + (
            w1_b[:, 0] * (au * au) + w1_b[:, 1] * (at * at)
            + u1_b[:, 0] * au + u1_b[:, 1] * at
            + h1_b[:, 0] * (hu * hu) + h1_b[:, 1] * (ht * ht)
        ).sum(dim=1)

        if self.head_type in (1, 2):
            qa = STEQuant3.apply(au) if self.qat_l1 else au
            qt = STEQuant3.apply(at) if self.qat_l1 else at
            x1 = torch.cat([qa, qt], dim=1)
            h2 = torch.clamp(x1 @ self.w2 + self.b2, 0.0, 1.0)
            z2 = torch.cat([h2, h2 * h2], dim=1)
            if self.head_type == 1:
                o = o + (z2 * self.w2_out[bkt]).sum(dim=1)
            else:
                h3 = torch.clamp(torch.bmm(z2.unsqueeze(1), self.w3[bkt]).squeeze(1) + self.b3[bkt], 0.0, 1.0)
                z3 = torch.cat([h3, h3 * h3], dim=1)
                o = o + (z3 * self.w3_out[bkt]).sum(dim=1)
        elif self.head_type in (3, 4):
            half = self.H // 2
            pu = au[:, :half] * au[:, half:]
            pt = at[:, :half] * at[:, half:]
            if self.qat_l1:
                pu = STEQuant3.apply(pu)
                pt = STEQuant3.apply(pt)
            x1 = torch.cat([pu, pt], dim=1)
            if self.head_type == 3:
                h2 = torch.clamp(x1 @ self.w2 + self.b2, 0.0, 1.0)
            else:
                h2 = torch.clamp(torch.bmm(x1.unsqueeze(1), self.w2_bkt[bkt]).squeeze(1) + self.b2_bkt[bkt], 0.0, 1.0)
            z2 = torch.cat([h2, h2 * h2], dim=1)
            h3 = torch.clamp(torch.bmm(z2.unsqueeze(1), self.w3[bkt]).squeeze(1) + self.b3[bkt], 0.0, 1.0)
            z3 = torch.cat([h3, h3 * h3], dim=1)
            o = o + (z3 * self.w3_out[bkt]).sum(dim=1)
        elif self.head_type == 5:
            qa = STEQuant3.apply(au) if self.qat_l1 else au
            qt = STEQuant3.apply(at) if self.qat_l1 else at
            x1 = torch.cat([qa, qt], dim=1)  # [B, 2*(H_pos + H_tac)] full CReLU -> ZERO starvation!
            h2 = torch.clamp(torch.bmm(x1.unsqueeze(1), self.w2_bkt[bkt]).squeeze(1) + self.b2_bkt[bkt], 0.0, 1.0)
            z2 = torch.cat([h2, h2 * h2], dim=1)
            h3 = torch.clamp(torch.bmm(z2.unsqueeze(1), self.w3[bkt]).squeeze(1) + self.b3[bkt], 0.0, 1.0)
            z3 = torch.cat([h3, h3 * h3], dim=1)
            o = o + (z3 * self.w3_out[bkt]).sum(dim=1)
        elif self.head_type == 6:
            qa = STEQuant3.apply(au) if self.qat_l1 else au
            qt = STEQuant3.apply(at) if self.qat_l1 else at
            x1 = torch.cat([qa, qt], dim=1)  # [B, 2*H] full CReLU -> 8-bucket L2 -> L3!
            h2 = torch.clamp(torch.bmm(x1.unsqueeze(1), self.w2_bkt[bkt]).squeeze(1) + self.b2_bkt[bkt], 0.0, 1.0)
            z2 = torch.cat([h2, h2 * h2], dim=1)
            h3 = torch.clamp(torch.bmm(z2.unsqueeze(1), self.w3[bkt]).squeeze(1) + self.b3[bkt], 0.0, 1.0)
            z3 = torch.cat([h3, h3 * h3], dim=1)
            o = o + (z3 * self.w3_out[bkt]).sum(dim=1)

        return mat_stm + o * 400.0, au, at


def export_envnet(model: BigNet, feat_mode: int, out_path: Path):
    if feat_mode not in (0, 1, 2, 4, 5, 6) or model.H > 256 or model.head_type not in (0, 1, 2):
        return False
    if model.head_type >= 1 and (model.l2_dim != 16 or (model.head_type == 2 and model.l3_dim != 16)):
        return False
    H = model.H
    ENV_MAX_H, ENV_NB, ENV_L2, ENV_L3 = 256, 8, 16, 16
    w0 = model.emb.weight[:model.feat_dim].detach().cpu().numpy().astype(np.float32)
    b0 = np.zeros(ENV_MAX_H, dtype=np.float32)
    b0[:H] = model.b0.detach().cpu().numpy()
    w1 = np.zeros((ENV_NB, 2, ENV_MAX_H), dtype=np.float32)
    u1 = np.zeros((ENV_NB, 2, ENV_MAX_H), dtype=np.float32)
    h1 = np.zeros((ENV_NB, 2, ENV_MAX_H), dtype=np.float32)
    w1[:, :, :H] = model.w1.detach().cpu().numpy()
    u1[:, :, :H] = model.u1.detach().cpu().numpy()
    h1[:, :, :H] = model.h1.detach().cpu().numpy()
    b1 = model.b1.detach().cpu().numpy().astype(np.float32)
    w2 = np.zeros((2, ENV_MAX_H, ENV_L2), dtype=np.float32)
    b2 = np.zeros(ENV_L2, dtype=np.float32)
    w2_out = np.zeros((ENV_NB, 2 * ENV_L2), dtype=np.float32)
    w3 = np.zeros((ENV_NB, 2 * ENV_L2, ENV_L3), dtype=np.float32)
    b3 = np.zeros((ENV_NB, ENV_L3), dtype=np.float32)
    w3_out = np.zeros((ENV_NB, 2 * ENV_L3), dtype=np.float32)
    if model.head_type >= 1:
        w2_raw = model.w2.detach().cpu().numpy()
        w2[0, :H, :] = w2_raw[:H, :]
        w2[1, :H, :] = w2_raw[H:, :]
        b2[:] = model.b2.detach().cpu().numpy()
        if model.head_type == 1:
            w2_out[:] = model.w2_out.detach().cpu().numpy()
        else:
            w3[:] = model.w3.detach().cpu().numpy()
            b3[:] = model.b3.detach().cpu().numpy()
            w3_out[:] = model.w3_out.detach().cpu().numpy()
    cal_gain = np.ones(ENV_NB, dtype=np.float32)
    cal_tempo = np.zeros(ENV_NB, dtype=np.float32)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        hdr = np.array([0x454E5631, feat_mode, model.head_type, H, model.feat_dim,
                        int(model.qat_l1), 0, 0], dtype=np.int32)
        hdr.tofile(f)
        for arr in (w0, b0, w1, u1, h1, b1, w2, b2, w2_out, w3, b3, w3_out, cal_gain, cal_tempo):
            arr.astype(np.float32).tofile(f)
    return True


def export_bignet(model: BigNet, feat_mode: int, out_path: Path):
    """Export to universal big_arch.h .bignet format."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        hdr = np.array([
            0x42494731, feat_mode, model.head_type, model.H, model.H_tac,
            model.l2_dim, model.l3_dim, model.pos_dim, model.tac_dim,
            int(model.qat_l1), 0, 0,
        ], dtype=np.int32)
        hdr.tofile(f)
        model.emb.weight[:model.pos_dim].detach().cpu().numpy().astype(np.float32).tofile(f)
        model.b0.detach().cpu().numpy().astype(np.float32).tofile(f)
        if model.head_type == 5:
            model.emb_tac.weight[:model.tac_dim].detach().cpu().numpy().astype(np.float32).tofile(f)
            model.b0_tac.detach().cpu().numpy().astype(np.float32).tofile(f)
        for t in (model.w1, model.u1, model.h1, model.b1):
            t.detach().cpu().numpy().astype(np.float32).tofile(f)
        if model.head_type >= 1:
            if model.head_type >= 4:
                model.w2_bkt.detach().cpu().numpy().astype(np.float32).tofile(f)
                model.b2_bkt.detach().cpu().numpy().astype(np.float32).tofile(f)
            else:
                model.w2.detach().cpu().numpy().astype(np.float32).tofile(f)
                model.b2.detach().cpu().numpy().astype(np.float32).tofile(f)
            if model.head_type == 1:
                model.w2_out.detach().cpu().numpy().astype(np.float32).tofile(f)
            else:
                for t in (model.w3, model.b3, model.w3_out):
                    t.detach().cpu().numpy().astype(np.float32).tofile(f)
        np.ones(8, dtype=np.float32).tofile(f)
        np.zeros(8, dtype=np.float32).tofile(f)


class SF19TreeSampler:
    """In-memory sampler over split==0 rows of trees.bin and/or env_data.bin (disjoint from dev trees!)."""

    def __init__(self, feat_mode: int, seed: int = 123, include_games: bool = False, twic_only: bool = False):
        if twic_only:
            rows = np.fromfile(GAMES_BIN, dtype=ENV_ROW)
            rows = rows[rows["split"] == 0]
        else:
            rows = np.fromfile(TREES_BIN, dtype=ENV_ROW)
            rows = rows[rows["split"] == 0]
            if include_games and GAMES_BIN.exists():
                g = np.fromfile(GAMES_BIN, dtype=ENV_ROW)
                g = g[g["split"] == 0]
                rows = np.concatenate([rows, g])
        self.N = len(rows)
        self.sq = np.ascontiguousarray(rows["sq"], dtype=np.uint8)
        self.pc = np.ascontiguousarray(rows["pc"], dtype=np.uint8)
        self.nf = np.ascontiguousarray(rows["nf"], dtype=np.uint8)
        self.stm = np.ascontiguousarray(rows["stm"], dtype=np.uint8)
        self.wk = np.ascontiguousarray(rows["wk"], dtype=np.uint8)
        self.bk = np.ascontiguousarray(rows["bk"], dtype=np.uint8)
        self.bkt = np.ascontiguousarray(rows["bkt"], dtype=np.int32)
        sign = np.where(self.stm == 1, -1.0, 1.0).astype(np.float32)
        self.mat_stm = rows["mat"].astype(np.float32) * sign
        # sf in trees.bin/env_data.bin is White-POV sf_v/3.5; * 0.75 * sign matches Heracles cp!
        # Wait: in trees.bin (where.py line 55), r["sf"] = sign * int(s) = WHITE-POV! Wait: check!
        # In where.py: `sign = -1 if black else 1; r["sf"] = sign*int(s)` where s is STM-POV from player.exe!
        # So r["sf"] IS White-POV, and r["sf"] * sign recovers STM-POV s (1.0x Heracles cp)!
        self.sf_stm = rows["sf"].astype(np.float32) * sign
        self.src_raw = rows["src"].copy()
        # In env_data.bin (src!=2), sf is 1.33x Heracles cp -> scale 0.75; in trees.bin (src==2), sf is 1.0x -> scale 0.85
        self.sf_scale = np.where(self.src_raw == 2, 0.90, 0.75).astype(np.float32)
        self.sf_stm = self.sf_stm * self.sf_scale
        self.feat_mode = feat_mode
        self.rng = np.random.default_rng(seed)
        self.dll = et.get_dll()

    def fill(self, k: int, us_dst, th_dst, bkt_dst, mat_dst, sc_dst, wdl_dst, src_dst):
        idx = self.rng.integers(0, self.N, size=k)
        sq = np.ascontiguousarray(self.sq[idx])
        pc = np.ascontiguousarray(self.pc[idx])
        nf = np.ascontiguousarray(self.nf[idx])
        stm = np.ascontiguousarray(self.stm[idx])
        wk = np.ascontiguousarray(self.wk[idx])
        bk = np.ascontiguousarray(self.bk[idx])
        self.dll.extract_boards(
            self.feat_mode, k,
            sq.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
            pc.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
            nf.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
            stm.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
            wk.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
            bk.ctypes.data_as(ctypes.POINTER(ctypes.c_uint8)),
            ctypes.cast(us_dst.data_ptr(), ctypes.POINTER(ctypes.c_int32)),
            ctypes.cast(th_dst.data_ptr(), ctypes.POINTER(ctypes.c_int32)),
        )
        bkt_dst.copy_(torch.from_numpy(self.bkt[idx]))
        mat_dst.copy_(torch.from_numpy(self.mat_stm[idx]))
        sc_dst.copy_(torch.from_numpy(self.sf_stm[idx]))
        wdl_dst.fill_(-1.0)
        src_dst.fill_(2)


class AsyncBinpackLoader:
    """Ring-buffered single-thread prefetcher (zero per-batch cudaHostAlloc overhead!)."""

    def __init__(self, feat_mode: int, batch_size: int, t80_w: float, st_w: float,
                 tree_frac: float = 0.0, include_twic: bool = False, twic_only: bool = False,
                 shuffle_cap: int = 262144, seed: int = 42, t80_cap0_w: float = 0.0,
                 t80_skip_chunks: int = 0, t80_path=None):
        self.dll = ctypes.CDLL(str(DLL_PATH))
        self.dll.mixer_create.argtypes = [ctypes.c_size_t, ctypes.c_uint64, ctypes.c_int]
        self.dll.mixer_create.restype = ctypes.c_void_p
        self.dll.mixer_add_stream.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int,
            ctypes.c_float, ctypes.c_float, ctypes.c_int, ctypes.c_int,
        ]
        self.dll.mixer_add_stream_skip.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int,
            ctypes.c_float, ctypes.c_float, ctypes.c_int, ctypes.c_int, ctypes.c_uint64,
        ]
        self.dll.mixer_feat_dim.argtypes = [ctypes.c_void_p]
        self.dll.mixer_feat_dim.restype = ctypes.c_int
        self.dll.mixer_max_f.argtypes = [ctypes.c_void_p]
        self.dll.mixer_max_f.restype = ctypes.c_int
        self.dll.mixer_prefill.argtypes = [ctypes.c_void_p]
        self.dll.mixer_next_batch.argtypes = [
            ctypes.c_void_p, ctypes.c_int,
            ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        self.dll.mixer_next_batch.restype = ctypes.c_int
        self.dll.mixer_destroy.argtypes = [ctypes.c_void_p]

        self.h = self.dll.mixer_create(shuffle_cap, seed, feat_mode)
        t80_p = str(t80_path) if t80_path else str(T80_PATH)
        if t80_w > 0:
            if t80_skip_chunks > 0:
                self.dll.mixer_add_stream_skip(self.h, t80_p.encode(), 0, t80_w, 1.0, 1, 1, int(t80_skip_chunks))
            else:
                self.dll.mixer_add_stream(self.h, t80_p.encode(), 0, t80_w, 1.0, 1, 1)
        if st_w > 0:
            self.dll.mixer_add_stream(self.h, str(ST_PATH).encode(), 1, st_w, 1.0, 0, 0)
        if t80_cap0_w > 0:
            if t80_skip_chunks > 0:
                self.dll.mixer_add_stream_skip(self.h, t80_p.encode(), 0, t80_cap0_w, 1.0, 0, 1, int(t80_skip_chunks))
            else:
                self.dll.mixer_add_stream(self.h, t80_p.encode(), 0, t80_cap0_w, 1.0, 0, 1)
        self.feat_dim = self.dll.mixer_feat_dim(self.h)
        self.max_f = self.dll.mixer_max_f(self.h)
        self.B = batch_size
        self.k_tree = int(round(batch_size * tree_frac))
        self.k_bp = batch_size - self.k_tree
        self.tree_sampler = (
            SF19TreeSampler(feat_mode, seed + 777, include_twic, twic_only) if self.k_tree > 0 else None
        )
        if self.k_bp > 0:
            self.dll.mixer_prefill(self.h)

        # Pre-allocate 3 pinned-memory slots once!
        self.n_slots = 3
        self.slots = []
        for _ in range(self.n_slots):
            self.slots.append((
                torch.empty((batch_size, self.max_f), dtype=torch.int32, pin_memory=True),
                torch.empty((batch_size, self.max_f), dtype=torch.int32, pin_memory=True),
                torch.empty(batch_size, dtype=torch.int32, pin_memory=True),
                torch.empty(batch_size, dtype=torch.float32, pin_memory=True),
                torch.empty(batch_size, dtype=torch.float32, pin_memory=True),
                torch.empty(batch_size, dtype=torch.float32, pin_memory=True),
                torch.empty(batch_size, dtype=torch.uint8, pin_memory=True),
            ))
        self.free_q = queue.Queue()
        self.ready_q = queue.Queue()
        for i in range(self.n_slots):
            self.free_q.put(i)
        self.stop_evt = threading.Event()
        self.err = None
        self.thread = threading.Thread(target=self._worker, daemon=True)
        self.thread.start()

    def _worker(self):
        try:
            while not self.stop_evt.is_set():
                try:
                    si = self.free_q.get(timeout=0.05)
                except queue.Empty:
                    continue
                us, th, bkt, mat, sc, wdl, src = self.slots[si]
                if self.k_bp > 0:
                    self.dll.mixer_next_batch(
                        self.h, self.k_bp,
                        ctypes.c_void_p(us.data_ptr()),
                        ctypes.c_void_p(th.data_ptr()),
                        ctypes.c_void_p(bkt.data_ptr()),
                        ctypes.c_void_p(mat.data_ptr()),
                        ctypes.c_void_p(sc.data_ptr()),
                        ctypes.c_void_p(wdl.data_ptr()),
                        ctypes.c_void_p(src.data_ptr()),
                    )
                if self.k_tree > 0:
                    k0 = self.k_bp
                    self.tree_sampler.fill(
                        self.k_tree,
                        us[k0:], th[k0:], bkt[k0:], mat[k0:], sc[k0:], wdl[k0:], src[k0:],
                    )
                self.ready_q.put(si)
        except Exception as e:
            self.err = e
            self.ready_q.put(-1)

    def acquire(self):
        si = self.ready_q.get()
        if si < 0:
            raise RuntimeError(f"Loader worker failed: {self.err}")
        return si, self.slots[si]

    def release(self, si: int):
        self.free_q.put(si)

    def close(self):
        self.stop_evt.set()
        self.thread.join(timeout=2.0)
        self.dll.mixer_destroy(self.h)


@torch.no_grad()
def evaluate_unseen_trees(model: BigNet, val_tensors, trees_data, device, batch_size=32768):
    model.eval()
    us_all, th_all, bkt_all, mat_all = val_tensors
    N = len(bkt_all)
    preds = np.empty(N, dtype=np.float32)
    act_sum = 0.0
    for i in range(0, N, batch_size):
        j = min(N, i + batch_size)
        u = us_all[i:j].to(device, non_blocking=True)
        t = th_all[i:j].to(device, non_blocking=True)
        b = bkt_all[i:j].to(device, non_blocking=True).long()
        m = mat_all[i:j].to(device, non_blocking=True)
        out, au, at = model(u, t, b, m)
        preds[i:j] = out.cpu().numpy()
        act_sum += float((au > 0).float().sum().item() + (at > 0).float().sum().item())
    model.train()
    sd, order, slope = et.score_predictions(preds, trees_data, "sf19")
    (sd_q, _), (sd_t, _) = et.score_quiet_tactical(preds, trees_data)
    act_pct = 100.0 * act_sum / (N * 2.0 * model.H_tot)
    return sd, sd_q, sd_t, order, slope, act_pct


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--name", required=True)
    p.add_argument("--feat", choices=list(FEAT_MAP.keys()), default="plain")
    p.add_argument("--head", choices=list(HEAD_MAP.keys()), default="linear")
    p.add_argument("--H", type=int, default=112)
    p.add_argument("--H-tac", type=int, default=64)
    p.add_argument("--l2", type=int, default=16)
    p.add_argument("--l3", type=int, default=16)
    p.add_argument("--qat-l1", action="store_true")
    p.add_argument("--warm-x1", action="store_true")
    p.add_argument("--positions", type=int, default=100_000_000)
    p.add_argument("--batch", type=int, default=8192)
    p.add_argument("--lr", type=float, default=3e-3)
    p.add_argument("--lr-min", type=float, default=1e-4)
    p.add_argument("--wd", type=float, default=1e-4)
    p.add_argument("--wd-delta", type=float, default=5e-4)
    p.add_argument("--sparse", type=float, default=0.0)
    p.add_argument("--t80-w", type=float, default=0.50)
    p.add_argument("--st-w", type=float, default=0.50)
    p.add_argument("--tree-frac", type=float, default=0.0)
    p.add_argument("--include-twic", action="store_true")
    p.add_argument("--twic-only", action="store_true")
    p.add_argument("--wdl-lam", type=float, default=0.05)
    p.add_argument("--t80-scale", type=float, default=0.585)
    p.add_argument("--bt4-scale", type=float, default=0.48)
    p.add_argument("--k-main", type=float, default=240.0)
    p.add_argument("--k-wide", type=float, default=700.0)
    p.add_argument("--eval-every", type=int, default=10_000_000)
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()

    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    feat_mode = FEAT_MAP[args.feat]
    head_type = HEAD_MAP[args.head]

    trees_data = et.load_unseen_trees()
    val_us, val_th, feat_dim, _ = et.extract_features(feat_mode, trees_data)
    val_tensors = (
        torch.from_numpy(val_us),
        torch.from_numpy(val_th),
        torch.from_numpy(trees_data["bkt"]),
        torch.from_numpy(trees_data["mat_stm"]),
    )

    model = BigNet(feat_mode, feat_dim, args.H, head_type, args.l2, args.l3, args.H_tac, args.qat_l1).to(device)
    if args.warm_x1:
        model.load_x1_warmstart(X1_ENVNET)

    n_params = sum(p.numel() for p in model.parameters())
    print(f"=== {args.name} | feat={args.feat}({feat_dim}) head={args.head} H={args.H}(tac={model.H_tac}) "
          f"L2={args.l2} L3={args.l3} | params={n_params:,} | t80={args.t80_w} st={args.st_w} tree={args.tree_frac} ===",
          flush=True)

    emb_names = {"emb.weight", "emb_tac.weight"}
    emb_params = [p for n, p in model.named_parameters() if n in emb_names]
    head_params = [p for n, p in model.named_parameters() if n not in emb_names]
    opt = torch.optim.AdamW([
        {"params": emb_params, "weight_decay": 0.0},
        {"params": head_params, "weight_decay": args.wd},
    ], lr=args.lr, betas=(0.9, 0.999), eps=1e-8)

    loader = AsyncBinpackLoader(
        feat_mode, args.batch, args.t80_w, args.st_w,
        tree_frac=args.tree_frac, include_twic=args.include_twic, twic_only=args.twic_only,
        shuffle_cap=262144, seed=args.seed,
    )

    total_steps = max(1, args.positions // args.batch)
    eval_steps = max(1, args.eval_every // args.batch)
    base_n = min(768, model.pos_dim)
    out_dir = BIG / "models"
    out_dir.mkdir(parents=True, exist_ok=True)
    best_sd = 1e9
    best_meta = None

    t0 = time.perf_counter()
    loss_acc = 0.0
    loss_cnt = 0

    try:
        for step in range(1, total_steps + 1):
            prog = step / total_steps
            if prog < 0.02:
                lr = args.lr * (prog / 0.02)
            else:
                c = 0.5 * (1.0 + math.cos(math.pi * (prog - 0.02) / 0.98))
                lr = args.lr_min + (args.lr - args.lr_min) * c
            for pg in opt.param_groups:
                pg["lr"] = lr

            si, (us_c, th_c, bkt_c, mat_c, sc_c, wdl_c, src_c) = loader.acquire()
            # Synchronous H2D copy (~0.2ms) BEFORE releasing pinned slot to worker thread (ZERO race!)
            us = us_c.to(device)
            th = th_c.to(device)
            bkt = bkt_c.to(device).long()
            mat = mat_c.to(device)
            sc = sc_c.to(device)
            wdl = wdl_c.to(device)
            src = src_c.to(device)
            loader.release(si)

            # Linear unified Heracles cp scaling + learnable per-(stream, bucket) loss-only alignment!
            # Stream 2 (SF19) stays anchored at (scale=1.0, tempo=0.0) so mat_stm stays undistorted!
            y_cp = torch.where(src == 0, sc * args.t80_scale,
                               torch.where(src == 1, sc * args.bt4_scale, sc))

            p_sc = torch.sigmoid(y_cp / args.k_main)
            has_wdl = (wdl >= 0.0) & (args.wdl_lam > 0.0)
            p_tgt = torch.where(has_wdl, (1.0 - args.wdl_lam) * p_sc + args.wdl_lam * wdl, p_sc)
            p_wide = torch.sigmoid(y_cp / args.k_wide)

            opt.zero_grad(set_to_none=True)
            pred_cp, au, at = model(us, th, bkt, mat)

            # Apply per-(stream, bucket) scale & tempo ONLY for streams 0 (t80) and 1 (sf-searchtree)
            s_scales = torch.exp(torch.clamp(model.log_s_scale, -0.7, 1.1))  # [2, 8] in [0.5, 3.0]
            s_idx = torch.clamp(src.long(), 0, 1)
            eff_scale = torch.where(src < 2, s_scales[s_idx, bkt], torch.ones_like(pred_cp))
            eff_tempo = torch.where(src < 2, model.s_tempo[s_idx, bkt] * 50.0, torch.zeros_like(pred_cp))
            pred_aligned = pred_cp * eff_scale + eff_tempo

            pred_p = torch.sigmoid(pred_aligned / args.k_main)
            pred_w = torch.sigmoid(pred_aligned / args.k_wide)

            loss = F.mse_loss(pred_p, p_tgt) + 0.15 * F.mse_loss(pred_w, p_wide)
            if args.sparse > 0.0:
                loss = loss + args.sparse * (au.mean() + at.mean())

            loss.backward()
            opt.step()

            with torch.no_grad():
                if args.wd > 0.0:
                    model.emb.weight[:base_n].mul_(1.0 - lr * args.wd)
                if args.wd_delta > 0.0 and model.pos_dim > base_n:
                    model.emb.weight[base_n:model.pos_dim].mul_(1.0 - lr * args.wd_delta)
                model.emb.weight[model.pos_dim].zero_()
                if model.head_type == 5:
                    if args.wd_delta > 0.0:
                        model.emb_tac.weight[:model.tac_dim].mul_(1.0 - lr * args.wd_delta)
                    model.emb_tac.weight[model.tac_dim].zero_()

            loss_acc += float(loss.item())
            loss_cnt += 1

            if step % eval_steps == 0 or step == total_steps:
                dt = time.perf_counter() - t0
                pos_m = (step * args.batch) / 1e6
                rate_m = pos_m / max(dt, 1e-6)
                sd, sd_q, sd_t, order, slope, act = evaluate_unseen_trees(model, val_tensors, trees_data, device)
                star = ""
                if sd < best_sd:
                    best_sd = sd
                    best_meta = (pos_m, sd, sd_q, sd_t, order, slope, act)
                    star = " *"
                    torch.save({
                        "args": vars(args),
                        "feat_mode": feat_mode,
                        "feat_dim": feat_dim,
                        "head_type": head_type,
                        "state_dict": model.state_dict(),
                        "unseen_sd": sd,
                        "unseen_q_sd": sd_q,
                        "unseen_t_sd": sd_t,
                        "unseen_order": order,
                        "unseen_slope": slope,
                        "act_l1_pct": act,
                    }, out_dir / f"{args.name}.pt")
                    export_envnet(model, feat_mode, out_dir / f"{args.name}.envnet")
                    export_bignet(model, feat_mode, out_dir / f"{args.name}.bignet")
                print(f"  step {step:5d} ({pos_m:5.1f}M) | lr={lr:.5f} | loss={loss_acc/loss_cnt:.5f} | "
                      f"all={sd:5.1f} q={sd_q:5.1f} t={sd_t:5.1f} ord={order:5.2f}% sl={slope:.3f} "
                      f"act={act:4.1f}% | {rate_m:.2f}M/s{star}", flush=True)
                loss_acc = 0.0
                loss_cnt = 0
    finally:
        loader.close()

    if best_meta:
        pos_m, sd, sd_q, sd_t, order, slope, act = best_meta
        print(f"BEST {args.name}: all_sd={sd:.2f} (q={sd_q:.1f}, t={sd_t:.1f}) ord={order:.2f}% "
              f"sl={slope:.3f} act={act:.1f}% at {pos_m:.1f}M", flush=True)


if __name__ == "__main__":
    main()
