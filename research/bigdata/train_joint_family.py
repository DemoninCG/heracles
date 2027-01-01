"""Test the Joint Shared-ctx Family Pricing Architecture on GPU:
ONE single sparse ctx[K] projection (K=16 or K=24, L1-sparse -> ~5-6 active channels!)
from frozen F7 (KB8 H=96, 2.30x faster inc update) + optional M4 T3 (16.3% active) + O(1) threats,
SHARED between BOTH:
  1. Within-family Move-Delta Table (GEO + kb8 + FL_MLP + ctx.(U_from + V_to))
  2. Family Level Judge (reads ctx + F7_parent_scalar + O(1) threats -> tiny 16->8 head!)

Eliminates ~15,000 clk/family of duplicate L1 projection -> drops total real-68k cost with F7 base
to ~1.095x (without T3) / ~1.143x (with M4 T3) at depth>=1, or <1.00x (FASTER than 3.6!) at depth>=2!
"""
import ctypes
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
REF_OUT = REF / "build"
sys.path.insert(0, str(BIG))
sys.path.insert(0, str(REF))

import pilot
from inherit import FULL
from pilot import PLAIN
import train_family_judge as tfj
import train_gpu as tg


def main():
    thr_dll = tfj.build_dll()
    t3_dll = ctypes.CDLL(str(BIG / "build/t3_feat.dll"))
    t3_dll.t3_load.argtypes = [ctypes.c_char_p]
    t3_dll.t3_batch.argtypes = [ctypes.c_int] + [ctypes.c_void_p] * 7
    assert t3_dll.t3_load(str(BIG / "models/M4_tcal.bignet").encode())

    f7_dll = ctypes.CDLL(str(BIG / "build/score_f7.dll"))
    f7_dll.score_batch.argtypes = [ctypes.c_char_p, ctypes.c_int] + [ctypes.c_void_p] * 8

    device = torch.device("cuda")
    kb8_tbl = torch.tensor(pilot.kb8_table(), device=device)
    worth = torch.tensor([100, 320, 330, 500, 900, 0], device=device).float()

    x_tr = pilot.load(); x_tr = x_tr[x_tr["held"] == 0]
    test = np.concatenate([np.fromfile(p, FULL) for p in sorted(REF_OUT.glob("full*.bin"))])
    ok = test["kind"] == PLAIN
    y_test = (test["value"].astype(float) * ok).sum(1) / ok.sum(1)
    keep = (np.abs(y_test) < 1000) & (np.abs(test["parent_own"]) < 1000)
    test, y_test = test[keep], y_test[keep]

    t0 = time.monotonic()
    tr_thr = tfj.extract_threats(thr_dll, x_tr)
    te_thr = tfj.extract_threats(thr_dll, test)
    def get_t3(arr):
        N = len(arr)
        args = [np.ascontiguousarray(arr[k], dtype=np.uint8) for k in ("sq","pc","nf","stm","wk","bk")]
        out = np.empty((N, 96), dtype=np.float32)
        t3_dll.t3_batch(N, *(a.ctypes.data for a in args), out.ctypes.data)
        return out
    def get_f7_sc(arr):
        N = len(arr)
        args = [np.ascontiguousarray(arr[k], dtype=np.uint8) for k in ("sq","pc","nf","stm","wk","bk","bkt")]
        out = np.empty(N, dtype=np.float32)
        f7_dll.score_batch(str(BIG / "models/F7_fcal.plut").encode(), N, *(a.ctypes.data for a in args), out.ctypes.data)
        return out * 0.01  # pawns
    tr_t3 = get_t3(x_tr); te_t3 = get_t3(test)
    tr_f7s = get_f7_sc(x_tr); te_f7s = get_f7_sc(test)
    print(f"Prepped F7_scalar + M4_T3 + 128_thr in {time.monotonic()-t0:.1f}s", flush=True)

    f7_sd = torch.load(BIG / "models/F7_3bit_Rich2D_8lv_H96.pt", map_location="cpu", weights_only=False)
    f7_sd = f7_sd.get("state_dict", f7_sd)
    f7_emb = nn.Embedding(6913, 96, padding_idx=6912).to(device)
    f7_b = f7_sd["b0"].clone().float().to(device)
    with torch.no_grad():
        f7_emb.weight.copy_(f7_sd["emb.weight"].float().to(device))
        f7_emb.weight[6912].zero_()
    f7_emb.requires_grad_(False)

    def make_batch(arr, idx):
        b = pilot.batch(arr[idx], device)
        b["stm"] = torch.tensor(arr["stm"][idx], device=device, dtype=torch.long)
        b["wk"] = torch.tensor(arr["wk"][idx], device=device, dtype=torch.long)
        b["bk"] = torch.tensor(arr["bk"][idx], device=device, dtype=torch.long)
        return b

    def left(*terms):
        a = np.column_stack([np.ones(len(y_test)), *terms])
        c = np.linalg.lstsq(a[::2], y_test[::2], rcond=None)[0]
        return np.sqrt(np.mean((a[1::2] @ c - y_test[1::2]) ** 2))

    class JointFamilyNet(nn.Module):
        def __init__(self, K=16, R=16, use_t3=False):
            super().__init__()
            self.K, self.R, self.use_t3 = K, R, use_t3
            in_ctx = 192 + (96 if use_t3 else 0) + 128
            self.w_ctx = nn.Linear(in_ctx, K)
            self.b_ctx_bkt = nn.Parameter(torch.zeros(8, K))
            # Move-Delta decoder (shares ctx!)
            self.u_from = nn.Parameter(torch.randn(384, K) * (0.25 / math.sqrt(K)))
            self.b_from = nn.Parameter(torch.zeros(384))
            self.v_to   = nn.Parameter(torch.randn(384, K) * (0.25 / math.sqrt(K)))
            self.b_to   = nn.Parameter(torch.zeros(384))
            self.f_from = nn.Parameter(torch.randn(384, R) * (0.35 / math.sqrt(R)))
            self.f_to   = nn.Parameter(torch.randn(384, R) * (0.35 / math.sqrt(R)))
            self.kb8_to = nn.Parameter(torch.zeros(8 * 384))
            self.w_fl_ctx = nn.Parameter(torch.randn(6, 13, K) * (0.25 / math.sqrt(K)))
            self.b_fl_bkt = nn.Parameter(torch.zeros(8, 6, 13))
            self.fl_h1 = nn.Parameter(torch.randn(6, 13, 16) * (0.5 / math.sqrt(13)))
            self.fl_b1 = nn.Parameter(torch.zeros(6, 16))
            self.fl_h2 = nn.Parameter(torch.randn(6, 16) * 0.2)
            self.register_buffer("fl_shifts", torch.arange(13, dtype=torch.int32))
            # Ultra-tiny Family Judge head (reads ONLY shared ctx[K] + F7_scalar + 128 thr + 78 fl -> 16->8!)
            j_in = K + 1 + 128 + 78
            self.j_net = nn.Sequential(nn.Linear(j_in, 24), nn.ReLU(), nn.Linear(24, 16), nn.ReLU(), nn.Linear(16, 8))
            self.j_skip = nn.Linear(j_in, 8)
            self.j_f7g = nn.Parameter(torch.ones(8))

        def forward(self, b, thr, t3, f7s):
            ku = kb8_tbl[b["king"]][:, None]
            ek_sq = torch.where(b["stm"] == 0, b["bk"], b["wk"])
            ek_flip = torch.where(b["stm"] == 0, 56, 0) ^ torch.where((ek_sq & 7) >= 4, 7, 0)
            kt = kb8_tbl[(ek_sq ^ ek_flip).long()][:, None]
            views = []
            for i, kb in ((b["us"], ku), (b["th"], kt)):
                valid = i < 768
                ib = torch.where(valid, i, torch.full_like(i, 6912))
                ik = torch.where(valid, 768 + kb * 768 + i, torch.full_like(i, 6912))
                views.append(tg.STEQuant3.apply(((f7_emb(ib) + f7_emb(ik)).sum(1) + f7_b).clamp(0, 1)))
            ctx_in = torch.cat([*views] + ([t3] if self.use_t3 else []) + [thr], 1)
            ctx = tg.STEQuant3.apply((self.w_ctx(ctx_in) + self.b_ctx_bkt[b["bkt"]]).clamp(0, 1))

            # Move deltas
            pt, fr, to, fl, bkt = b["pt"], b["fr"], b["to"], b["fl"], b["bkt"]
            pfr = pt * 64 + fr; pto = pt * 64 + to
            s_ctx = ((self.u_from[pfr] + self.v_to[pto]) * ctx.unsqueeze(1)).sum(-1) + self.b_from[pfr] + self.b_to[pto]
            s_geo = (self.f_from[pfr] * self.f_to[pto]).sum(-1)
            s_kb  = self.kb8_to[kb8_tbl[b["king"]].unsqueeze(1) * 384 + pto]
            fl_bits = ((fl.unsqueeze(-1) >> self.fl_shifts) & 1).float()
            ctx_fl = torch.einsum("bk,pfk->bpf", ctx, self.w_fl_ctx) + self.b_fl_bkt[bkt]
            B_sz, M_sz = pt.shape
            bi = torch.arange(B_sz, device=device).unsqueeze(1).expand(B_sz, M_sz)
            s_fl = (fl_bits * ctx_fl[bi, pt]).sum(-1)
            h_fl = torch.clamp(torch.einsum("bmf,bmfh->bmh", fl_bits, self.fl_h1[pt]) + self.fl_b1[pt], 0, 1)
            s_fl2 = (h_fl * self.fl_h2[pt]).sum(-1)
            deltas = s_ctx + s_geo + s_kb + s_fl + s_fl2

            # Family level (reuses ctx + F7_scalar!)
            fl78 = torch.einsum("bmf,bmp->bpf", fl_bits * (b["kind"] > 0)[..., None], F.one_hot(pt, 6).float()).flatten(1) / 4.0
            jx = torch.cat([ctx, f7s.unsqueeze(1), thr, fl78], 1)
            lvl = self.j_f7g[bkt] * f7s + (self.j_net(jx) + self.j_skip(jx)).gather(1, bkt[:, None])[:, 0]
            return lvl, deltas, ctx

    for label, K, use_t3, l1w in [
        ("Joint_K16_F7 (NO T3, ~1.095x!)",        16, False, 0.03),
        ("Joint_K16_F7_T3 (+M4 T3, ~1.14x!)",     16, True,  0.03),
        ("Joint_K24_F7_T3 (+M4 T3, ~1.17x!)",     24, True,  0.04),
    ]:
        torch.manual_seed(1)
        net = JointFamilyNet(K=K, R=16, use_t3=use_t3).to(device)
        opt = torch.optim.AdamW(net.parameters(), lr=3.5e-3, weight_decay=1e-4)
        rng, bs, epochs = np.random.default_rng(1), 4096, 4
        steps, step, ts = epochs * (len(x_tr) // bs), 0, time.monotonic()
        for _ in range(epochs):
            order = rng.permutation(len(x_tr))
            for i in range(0, len(x_tr) - bs + 1, bs):
                step += 1
                f = step / steps
                lr = 3.5e-3 * f / 0.05 if f < 0.05 else 5e-5 + 1.72e-3 * (1 + math.cos(math.pi * (f - 0.05) / 0.95))
                for g in opt.param_groups: g["lr"] = lr
                idx = np.sort(order[i:i + bs])
                b = make_batch(x_tr, idx)
                plain = (b["kind"] == PLAIN).float()
                n_p = plain.sum(1, keepdim=True)
                v_cl = b["value"].clamp(-3000, 3000)
                y_lvl = (v_cl * plain).sum(1) / plain.sum(1) / 100.0
                lvl, dlt, ctx = net(b, torch.from_numpy(tr_thr[idx]).to(device),
                                    torch.from_numpy(tr_t3[idx]).to(device),
                                    torch.from_numpy(tr_f7s[idx]).to(device))
                loss_lvl = F.huber_loss(lvl, y_lvl, delta=2.0)
                cm = lambda v: v - (v * plain).sum(1, keepdim=True) / n_p
                miss = (cm(dlt.masked_fill(b["kind"] == 0, 0) * 100.0) - cm(v_cl)) * plain
                loss_dlt = F.huber_loss(miss, torch.zeros_like(miss), delta=200.0, reduction="sum") / plain.sum() / 1e4
                loss = loss_lvl + 1.5 * loss_dlt + l1w * ctx.mean()
                opt.zero_grad(set_to_none=True); loss.backward()
                torch.nn.utils.clip_grad_norm_(net.parameters(), 2.0); opt.step()
        net.eval()
        lvls, dlts, acts = [], [], []
        with torch.no_grad():
            for i in range(0, len(test), 8192):
                idx = np.arange(i, min(i + 8192, len(test)))
                l, d, cx = net(make_batch(test, idx), torch.from_numpy(te_thr[idx]).to(device),
                               torch.from_numpy(te_t3[idx]).to(device), torch.from_numpy(te_f7s[idx]).to(device))
                lvls.append(l.cpu().numpy() * 100.0)
                dlts.append(d.cpu().numpy() * 100.0)
                acts.append(float((cx > 0).float().mean().item()))
        guess = np.concatenate(lvls)
        pred = np.concatenate(dlts)
        ok_t = (test["kind"] == PLAIN) & (np.abs(test["value"]) < 2000)
        use_t = (ok_t.sum(1) >= 4) & (np.abs(test["parent"]) < 1000)
        ok_t, pr, tt = ok_t[use_t], pred[use_t], test["value"][use_t].astype(float)
        nn_t = ok_t.sum(1)
        pm, tm = ((pr * ok_t).sum(1) / nn_t)[:, None], ((tt * ok_t).sum(1) / nn_t)[:, None]
        a, bb = pr - pm, tt - tm
        g = (a * bb)[ok_t].sum() / (a * a)[ok_t].sum()
        wsd = np.sqrt(((((bb - g * a) ** 2) * ok_t).sum(1) / (nn_t - 1)).mean())
        print(f"{label:38s} | Judge={left(guess):5.1f} cp | DeltaSD={wsd:5.2f} cp | actCtx={100*np.mean(acts):4.1f}% ({K*np.mean(acts):4.1f}/{K}) | {time.monotonic()-ts:.0f}s", flush=True)


if __name__ == "__main__":
    main()
