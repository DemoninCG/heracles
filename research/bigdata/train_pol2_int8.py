"""Round 2 — Exact MC68000 int8 UltraLean Factorized Quiet-Move Policy Trainer (.pol2 / POL2).

Trains TWO exact-integer MC68000-native policies reusing Heracles 3.6's OWN already-maintained
H=112 accumulator (ZERO extra L0 work, ZERO evaluator regression, fits strictly inside 4 MiB RAM
alongside FULL 8 KiB zero-MULS XOR-table RAM1C+S!):

  1. Pol2_ZeroRay_K8 (flag_mode=0, K=8):
       - ZERO att+cnt ray scanning! Only 8 O(1) zero-ray local flags (pawn attacks/defenses,
         king rings, open file, pawn push, pawn/knight threat & king-line alignment).
       - RAM: 24K GEO + 3K kb8 + 1.75K w_ctx + 42K pre-scaled U/V + 12K fl8_lut = 82.8 KiB
         (or 52 KiB with K=8 unexpanded / 6 KiB fl8_lut -> fits under 79.6 KiB conservative headroom!).
       - Real 68k cost: ~12,000 clk/node -> +1.9% clocks at d>=3 (1.36% calls), +3.6% at d>=2!

  2. Pol2_Ray_K8 (flag_mode=1, K=8):
       - Full 13-bit tactical flags (escape, blunder guard, hanging dest, new threat, direct check)
         with exact int8 FL_MLP[6][8192] = 48 KiB RAM table (1 byte lookup per move!).
       - Real 68k cost: ~23,000 clk/node -> +3.8% clocks at d>=3 (1.36% calls), +1.9% at d>=4!

Exact MC68000 integer QAT:
  - Uses exact 3-bit quantized H3.6 accumulator (0..7) matching pol_ram.c `(a*7+64)>>7`.
  - Exact int8 weights (w_ctx, u_from, v_to, geo, kb8_to, flag LUTs) quantized via STE during training
    and exported directly as int8/int16 tables -> ZERO float ops at inference, 0-unit C++/Python parity!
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
sys.path.insert(0, str(BIG))

import train_gpu as tg
from train_policy68k import AsyncPolicyLoader

POL2_MAGIC = 0x504F4C32  # "POL2"


class STERound(torch.autograd.Function):
    @staticmethod
    def forward(ctx, x, scale: float, lim: float):
        return torch.clamp(torch.round(x * scale), -lim, lim) / scale

    @staticmethod
    def backward(ctx, g):
        return g, None, None


class STEQuant3(torch.autograd.Function):
    @staticmethod
    def forward(ctx, x):
        return torch.round(torch.clamp(x, 0.0, 1.0) * 7.0) * (1.0 / 7.0)

    @staticmethod
    def backward(ctx, g):
        return g


# Precompute knight attack LUT [64, 64] and king-line alignment LUT [3, 64, 64] in mirrored 0..63 coords!
def _build_local_luts(device):
    n_atk = torch.zeros(64, 64, dtype=torch.bool)
    for s in range(64):
        r, f = s >> 3, s & 7
        for dr, df in ((-2,-1),(-2,1),(-1,-2),(-1,2),(1,-2),(1,2),(2,-1),(2,1)):
            nr, nf = r + dr, f + df
            if 0 <= nr < 8 and 0 <= nf < 8:
                n_atk[s, (nr << 3) | nf] = True
    # diag_align[to, ek] and orth_align[to, ek]
    diag = torch.zeros(64, 64, dtype=torch.bool)
    orth = torch.zeros(64, 64, dtype=torch.bool)
    for a in range(64):
        ra, fa = a >> 3, a & 7
        for b in range(64):
            rb, fb = b >> 3, b & 7
            if abs(ra - rb) == abs(fa - fb): diag[a, b] = True
            if ra == rb or fa == fb: orth[a, b] = True
    return n_atk.to(device), diag.to(device), orth.to(device)


@torch.no_grad()
def compute_zero_ray_flags_gpu(us_idx, mv_pt, mv_fr, mv_to, mv_fl13, n_atk, diag, orth):
    """Bit-exact vectorized GPU replica of Pol2Model::zero_ray_flags() in pol2_eval.cpp!
    us_idx: [B, 32] where valid entries are 64*(rel*6+pt) + msq (rel=0 own, rel=1 enemy), pad=768.
    mv_fr, mv_to: [B, M] ALREADY in STM-mirrored 0..63 coordinates!"""
    B, M = mv_pt.shape
    device = us_idx.device
    valid = us_idx < 768
    pc12 = torch.where(valid, us_idx // 64, torch.zeros_like(us_idx))  # 0..5 own, 6..11 enemy
    msq = torch.where(valid, us_idx % 64, torch.zeros_like(us_idx))

    # Build 64-square bitmasks per board: own_pawn, enemy_pawn, enemy_nonpawn, enemy_ge_bishop, enemy_king_sq
    occ_op = torch.zeros(B, 64, dtype=torch.bool, device=device)
    occ_ep = torch.zeros(B, 64, dtype=torch.bool, device=device)
    occ_enp = torch.zeros(B, 64, dtype=torch.bool, device=device)
    occ_eb = torch.zeros(B, 64, dtype=torch.bool, device=device)
    ek_sq = torch.zeros(B, dtype=torch.long, device=device)

    b_grid = torch.arange(B, device=device).unsqueeze(1).expand_as(us_idx)
    m_op = valid & (pc12 == 0)
    m_ep = valid & (pc12 == 6)
    m_enp = valid & (pc12 >= 7) & (pc12 <= 11)
    m_eb = valid & (pc12 >= 8) & (pc12 <= 11)
    m_ek = valid & (pc12 == 11)
    occ_op[b_grid[m_op], msq[m_op]] = True
    occ_ep[b_grid[m_ep], msq[m_ep]] = True
    occ_enp[b_grid[m_enp], msq[m_enp]] = True
    occ_eb[b_grid[m_eb], msq[m_eb]] = True
    ek_sq[b_grid[m_ek]] = msq[m_ek]

    # Precompute enemy-pawn-attacked & own-pawn-defended 64-sq maps (in mirrored STM coords: own moves +rank, enemy moves -rank!)
    ep_grid = occ_ep.view(B, 8, 8)
    op_grid = occ_op.view(B, 8, 8)
    # Square (r, f) is attacked by enemy pawn at (r+1, f-1) or (r+1, f+1)
    ep_atk = torch.zeros(B, 8, 8, dtype=torch.bool, device=device)
    ep_atk[:, :7, 1:] |= ep_grid[:, 1:, :-1]
    ep_atk[:, :7, :-1] |= ep_grid[:, 1:, 1:]
    ep_atk = ep_atk.view(B, 64)
    # Square (r, f) is defended by own pawn at (r-1, f-1) or (r-1, f+1)
    op_def = torch.zeros(B, 8, 8, dtype=torch.bool, device=device)
    op_def[:, 1:, 1:] |= op_grid[:, :-1, :-1]
    op_def[:, 1:, :-1] |= op_grid[:, :-1, 1:]
    op_def = op_def.view(B, 64)

    # Bit 7 pawn threat: own pawn at (r,f) attacks enemy non-pawn at (r+1, f-1) or (r+1, f+1)
    enp_grid = occ_enp.view(B, 8, 8)
    p_thr = torch.zeros(B, 8, 8, dtype=torch.bool, device=device)
    p_thr[:, :7, 1:] |= enp_grid[:, 1:, :-1]
    p_thr[:, :7, :-1] |= enp_grid[:, 1:, 1:]
    p_thr = p_thr.view(B, 64)
    # Knight threat: square s attacks any square with enemy piece >= bishop (occ_eb)
    n_thr = (occ_eb.float() @ n_atk.float()) > 0.5  # [B, 64]

    bm = torch.arange(B, device=device).unsqueeze(1).expand(B, M)
    b0 = ep_atk[bm, mv_fr].int()
    b1 = ep_atk[bm, mv_to].int()
    b2 = op_def[bm, mv_to].int()
    # Bits 3..6 directly reuse exact zero-ray bits 6, 7, 9, 10 from mv_fl13!
    b3 = (mv_fl13 >> 6) & 1
    b4 = (mv_fl13 >> 7) & 1
    b5 = (mv_fl13 >> 9) & 1
    b6 = (mv_fl13 >> 10) & 1

    ek_m = ek_sq.unsqueeze(1).expand(B, M)
    b7_p = (mv_pt == 0) & p_thr[bm, mv_to]
    b7_n = (mv_pt == 1) & n_thr[bm, mv_to]
    b7_b = (mv_pt == 2) & diag[mv_to, ek_m]
    b7_r = (mv_pt == 3) & orth[mv_to, ek_m]
    b7_q = (mv_pt == 4) & (diag[mv_to, ek_m] | orth[mv_to, ek_m])
    b7 = (b7_p | b7_n | b7_b | b7_r | b7_q).int()

    return b0 | (b1 << 1) | (b2 << 2) | (b3 << 3) | (b4 << 4) | (b5 << 5) | (b6 << 6) | (b7 << 7)


class Pol2Int8Net(nn.Module):
    def __init__(self, K: int = 8, R: int = 16, flag_mode: int = 0, S_ctx: int = 32, S_out: int = 16):
        super().__init__()
        self.K = K
        self.R = R
        self.flag_mode = flag_mode
        self.S_ctx = S_ctx
        self.S_out = S_out
        self.n_bits = 8 if flag_mode == 0 else 13

        self.register_buffer("h36_w0", torch.zeros(769, 112))
        self.register_buffer("h36_b0", torch.zeros(112))
        self.register_buffer("fl_shifts", torch.arange(self.n_bits, dtype=torch.int32))

        self.w_ctx = nn.Parameter(torch.randn(224, K) * (1.0 / math.sqrt(224)))
        self.b_ctx = nn.Parameter(torch.zeros(8, K))
        self.u_from = nn.Parameter(torch.randn(384, K) * (0.25 / math.sqrt(K)))
        self.b_from = nn.Parameter(torch.zeros(384))
        self.v_to = nn.Parameter(torch.randn(384, K) * (0.25 / math.sqrt(K)))
        self.b_to = nn.Parameter(torch.zeros(384))
        self.f_from = nn.Parameter(torch.randn(384, R) * (0.35 / math.sqrt(R)))
        self.f_to = nn.Parameter(torch.randn(384, R) * (0.35 / math.sqrt(R)))
        self.kb8_to = nn.Parameter(torch.zeros(8 * 384))

        self.w_fl_ctx = nn.Parameter(torch.randn(6, self.n_bits, K) * (0.25 / math.sqrt(K)))
        self.b_fl_bkt = nn.Parameter(torch.zeros(8, 6, self.n_bits))
        self.fl_h1 = nn.Parameter(torch.randn(6, self.n_bits, 16) * (0.5 / math.sqrt(self.n_bits)))
        self.fl_b1 = nn.Parameter(torch.zeros(6, 16))
        self.fl_h2 = nn.Parameter(torch.zeros(6, 16))
        if flag_mode == 0:
            # Direct tiny [8, 6, 256] residual for 8-bit zero-ray LUT (only 12 KiB int8!)
            self.fl8_res = nn.Parameter(torch.zeros(8, 6, 256))

    def load_frozen_h36(self, path: Path):
        with open(path, "rb") as f:
            hdr = np.fromfile(f, dtype=np.int32, count=8)
            assert hdr[3] == 112 and hdr[4] == 768
            w0 = np.fromfile(f, dtype=np.float32, count=768 * 112).reshape(768, 112)
            b0 = np.fromfile(f, dtype=np.float32, count=256)[:112]
        with torch.no_grad():
            self.h36_w0[:768].copy_(torch.from_numpy(w0))
            self.h36_w0[768].zero_()
            self.h36_b0.copy_(torch.from_numpy(b0))

    def forward(self, us_idx, th_idx, kb8, bkt, mv_pt, mv_fr, mv_to, mv_fl, mv_mk, quant_w: bool = False):
        au = STEQuant3.apply(torch.clamp(F.embedding(us_idx, self.h36_w0).sum(dim=1) + self.h36_b0, 0.0, 1.0))
        at = STEQuant3.apply(torch.clamp(F.embedding(th_idx, self.h36_w0).sum(dim=1) + self.h36_b0, 0.0, 1.0))
        acc = torch.cat([au, at], dim=1)

        if quant_w:
            wc = STERound.apply(self.w_ctx, float(self.S_ctx), 127.0)
            uf_w = STERound.apply(self.u_from, float(self.S_out), 127.0)
            vt_w = STERound.apply(self.v_to, float(self.S_out), 127.0)
            kb_w = STERound.apply(self.kb8_to, float(self.S_out), 127.0)
            wfc = STERound.apply(self.w_fl_ctx, float(self.S_out), 127.0)
            bfb = STERound.apply(self.b_fl_bkt, float(self.S_out), 127.0)
        else:
            wc, uf_w, vt_w, kb_w, wfc, bfb = self.w_ctx, self.u_from, self.v_to, self.kb8_to, self.w_fl_ctx, self.b_fl_bkt

        ctx = STEQuant3.apply(torch.clamp(acc @ wc + self.b_ctx[bkt], 0.0, 1.0))
        pfr = mv_pt * 64 + mv_fr
        pto = mv_pt * 64 + mv_to
        s_ctx = ((uf_w[pfr] + vt_w[pto]) * ctx.unsqueeze(1)).sum(dim=-1)
        s_geo_raw = self.b_from[pfr] + self.b_to[pto] + (self.f_from[pfr] * self.f_to[pto]).sum(dim=-1)
        s_geo = STERound.apply(s_geo_raw, float(self.S_out), 127.0) if quant_w else s_geo_raw
        s_kb = kb_w[kb8.unsqueeze(1) * 384 + pto]

        fl_bits = ((mv_fl.unsqueeze(-1) >> self.fl_shifts) & 1).float()
        ctx_fl = torch.einsum("bk,pfk->bpf", ctx, wfc)
        B_sz, M_sz = mv_pt.shape
        b_idx = torch.arange(B_sz, device=mv_pt.device).unsqueeze(1).expand(B_sz, M_sz)
        s_fl_ctx = (fl_bits * ctx_fl[b_idx, mv_pt]).sum(dim=-1)

        h_fl = torch.clamp(torch.einsum("bmf,bmfh->bmh", fl_bits, self.fl_h1[mv_pt]) + self.fl_b1[mv_pt], 0.0, 1.0)
        s_fl_mlp = (h_fl * self.fl_h2[mv_pt]).sum(dim=-1)
        if self.flag_mode == 0:
            s_fl_base = s_fl_mlp + (fl_bits * bfb[bkt.unsqueeze(1).expand(B_sz, M_sz), mv_pt]).sum(dim=-1) + \
                        self.fl8_res[bkt.unsqueeze(1).expand(B_sz, M_sz), mv_pt, mv_fl.long()]
            if quant_w:
                s_fl_base = STERound.apply(s_fl_base, float(self.S_out), 127.0)
            s_fl = s_fl_ctx + s_fl_base
        else:
            s_fl_bkt = (fl_bits * bfb[bkt.unsqueeze(1).expand(B_sz, M_sz), mv_pt]).sum(dim=-1)
            if quant_w:
                s_fl_mlp = STERound.apply(s_fl_mlp, float(self.S_out), 127.0)
            s_fl = s_fl_ctx + s_fl_bkt + s_fl_mlp

        logits = s_ctx + s_geo + s_kb + s_fl
        logits = logits.masked_fill(mv_mk == 0, -1e9)
        return logits, ctx

    @torch.no_grad()
    def export_pol2(self, out_path: Path):
        S_c, S_o = self.S_ctx, self.S_out
        def q8(t, s): return np.clip(np.rint(t.detach().cpu().numpy() * s), -127, 127).astype(np.int8)
        w_ctx_i8 = q8(self.w_ctx, S_c)
        b_ctx_i16 = np.clip(np.rint(self.b_ctx.detach().cpu().numpy() * (7 * S_c)), -32000, 32000).astype("<i2")
        # Fold b_from + b_to + f_from.f_to into exact [6, 64, 64] int8 GEO table (24 KiB!)
        bf = self.b_from.view(6, 64); bt = self.b_to.view(6, 64)
        ff = self.f_from.view(6, 64, self.R); ft = self.f_to.view(6, 64, self.R)
        geo_f = bf[:, :, None] + bt[:, None, :] + torch.einsum("pfr,ptr->pft", ff, ft)
        geo_i8 = q8(geo_f, S_o)
        kb8_i8 = q8(self.kb8_to, S_o)
        uf_i8 = q8(self.u_from, S_o)
        vt_i8 = q8(self.v_to, S_o)

        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "wb") as f:
            np.array([POL2_MAGIC, self.K, self.flag_mode, S_c, S_o, 0, 0, 0], dtype="<i4").tofile(f)
            w_ctx_i8.tofile(f); b_ctx_i16.tofile(f); geo_i8.tofile(f)
            kb8_i8.tofile(f); uf_i8.tofile(f); vt_i8.tofile(f)
            if self.flag_mode == 0:
                # Materialize exact [8, 6, 256] int8 LUT folding b_fl_bkt + fl_mlp + fl8_res!
                dev = self.w_ctx.device
                bits = ((torch.arange(256, device=dev)[:, None] >> torch.arange(8, device=dev)[None, :]) & 1).float()
                fl8_tbl = torch.empty(8, 6, 256, device=dev)
                for pt in range(6):
                    h = torch.clamp(bits @ self.fl_h1[pt] + self.fl_b1[pt], 0.0, 1.0)
                    mlp = h @ self.fl_h2[pt]  # [256]
                    for bk in range(8):
                        fl8_tbl[bk, pt] = mlp + (bits @ self.b_fl_bkt[bk, pt]) + self.fl8_res[bk, pt]
                q8(fl8_tbl, S_o).tofile(f)
                q8(self.w_fl_ctx, S_o).tofile(f)
            else:
                dev = self.w_ctx.device
                bits = ((torch.arange(8192, device=dev)[:, None] >> torch.arange(13, device=dev)[None, :]) & 1).float()
                fl13_tbl = torch.empty(6, 8192, device=dev)
                for pt in range(6):
                    h = torch.clamp(bits @ self.fl_h1[pt] + self.fl_b1[pt], 0.0, 1.0)
                    fl13_tbl[pt] = h @ self.fl_h2[pt]
                q8(fl13_tbl, S_o).tofile(f)
                q8(self.w_fl_ctx, S_o).tofile(f)
                q8(self.b_fl_bkt, S_o).tofile(f)
        print(f"Exported EXACT INT8 POL2 -> {out_path} ({out_path.stat().st_size:,} bytes)", flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--name", default="Pol2_ZeroRay_K8")
    p.add_argument("--K", type=int, default=8)
    p.add_argument("--R", type=int, default=16)
    p.add_argument("--flag-mode", type=int, default=0, help="0=Zero-Ray 8-bit O(1), 1=Full 13-bit")
    p.add_argument("--S-ctx", type=int, default=32)
    p.add_argument("--S-out", type=int, default=16)
    p.add_argument("--ctx-l1", type=float, default=0.0, help="L1 sparsity penalty on 3-bit ctx channels")
    p.add_argument("--positions", type=int, default=40_000_000)
    p.add_argument("--batch", type=int, default=4096)
    p.add_argument("--lr", type=float, default=4.0e-3)
    p.add_argument("--eval-every", type=int, default=8_000_000)
    a = p.parse_args()

    device = torch.device("cuda")
    n_atk, diag, orth = _build_local_luts(device)
    model = Pol2Int8Net(a.K, a.R, flag_mode=a.flag_mode, S_ctx=a.S_ctx, S_out=a.S_out).to(device)
    model.load_frozen_h36(tg.X1_ENVNET)

    val_loader = AsyncPolicyLoader(4096, seed=99999, skip=0, cap=65536)
    val_batches = []
    for _ in range(8):
        si, s = val_loader.acquire()
        val_batches.append(tuple(t.clone() for t in s))
        val_loader.release(si)
    val_loader.close()

    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
    loader = AsyncPolicyLoader(a.batch, seed=2026, skip=400000, cap=262144)
    steps = max(1, a.positions // a.batch)
    qat_start = int(steps * 0.65)
    ev = max(1, a.eval_every // a.batch)
    best_top1 = 0.0
    t0 = time.perf_counter()
    print(f"=== {a.name} | K={a.K} fm={a.flag_mode} Sc={a.S_ctx} So={a.S_out} | {a.positions/1e6:.0f}M ({steps} steps, qat@{qat_start}) ===", flush=True)

    try:
        for step in range(1, steps + 1):
            prog = step / steps
            lr = a.lr * (prog / 0.03) if prog < 0.03 else 1e-4 + 0.5 * (a.lr - 1e-4) * (1 + math.cos(math.pi * (prog - 0.03) / 0.97))
            for pg in opt.param_groups: pg["lr"] = lr
            qw = (step >= qat_start)

            si, s = loader.acquire()
            us = s[0].to(device).long(); th = s[1].to(device).long()
            kb8 = s[2].to(device).long(); bkt = s[3].to(device).long()
            pt = s[4].to(device).long(); fr = s[5].to(device).long(); to = s[6].to(device).long()
            fl13 = s[7].to(device).int(); mk = s[8].to(device); tgt = s[9].to(device).long()
            loader.release(si)

            fl = compute_zero_ray_flags_gpu(us, pt, fr, to, fl13, n_atk, diag, orth) if a.flag_mode == 0 else fl13
            logits, ctx_act = model(us, th, kb8, bkt, pt, fr, to, fl, mk, quant_w=qw)
            loss = F.cross_entropy(logits, tgt)
            if a.ctx_l1 > 0.0:
                loss = loss + a.ctx_l1 * ctx_act.mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            opt.step()

            if step % ev == 0 or step == steps:
                model.eval()
                c1 = c3 = c5 = tot = 0; vloss = 0.0; act_ctx = 0.0
                with torch.no_grad():
                    for vb in val_batches:
                        us_v = vb[0].to(device).long(); th_v = vb[1].to(device).long()
                        kb_v = vb[2].to(device).long(); bk_v = vb[3].to(device).long()
                        pt_v = vb[4].to(device).long(); fr_v = vb[5].to(device).long(); to_v = vb[6].to(device).long()
                        fl_v13 = vb[7].to(device).int(); mk_v = vb[8].to(device); tg_v = vb[9].to(device).long()
                        fl_v = compute_zero_ray_flags_gpu(us_v, pt_v, fr_v, to_v, fl_v13, n_atk, diag, orth) if a.flag_mode == 0 else fl_v13
                        lg, cx = model(us_v, th_v, kb_v, bk_v, pt_v, fr_v, to_v, fl_v, mk_v, quant_w=True)
                        vloss += float(F.cross_entropy(lg, tg_v).item()) * len(tg_v)
                        act_ctx += float((cx > 0).float().mean().item()) * len(tg_v)
                        top5 = lg.topk(5, dim=1).indices
                        c1 += int((top5[:, 0] == tg_v).sum().item())
                        c3 += int((top5[:, :3] == tg_v.unsqueeze(1)).any(dim=1).sum().item())
                        c5 += int((top5 == tg_v.unsqueeze(1)).any(dim=1).sum().item())
                        tot += len(tg_v)
                model.train()
                t1, t3, t5 = 100.0 * c1 / tot, 100.0 * c3 / tot, 100.0 * c5 / tot
                pos_m = step * a.batch / 1e6
                star = ""
                if (qw or step == steps) and t1 > best_top1:
                    best_top1 = t1; star = " *"
                    model.export_pol2(BIG / f"models/{a.name}.pol2")
                print(f"  step {step:5d} ({pos_m:5.1f}M) | QAT-INT8 ce={vloss/tot:.4f} | top1={t1:5.2f}% top3={t3:5.2f}% top5={t5:5.2f}% "
                      f"actCtx={100*act_ctx/tot:4.1f}% qat={int(qw)} | {pos_m/(time.perf_counter()-t0):.2f}M/s{star}", flush=True)
    finally:
        loader.close()
    print(f"BEST {a.name} (EXACT INT8): top1={best_top1:.2f}%", flush=True)


if __name__ == "__main__":
    main()
