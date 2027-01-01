"""Train & export 100% Native Heracles 3.6 Joint Shared-ctx Family Pricers:
  - Joint_K16_H36.jfam    (ZERO F7, ZERO M4 T3! Uses ONLY H3.6's already-maintained H=112 acc
                           + H3.6's already-computed parent eval + 128 O(1) threats -> ~38 KiB floppy!)
  - Joint_K16_H36_T3.jfam (ZERO F7! Adds M4 T3 16.3%-sparse threat acc -> ~71 KiB floppy!)

Calibrates per-bucket (g[bkt], o[bkt]) directly to Heracles 3.6's child scale (mine)
folded into the 8 bucket output weights (zero runtime cost!).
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

import check_scales as cs
import pilot
from inherit import FULL
from pilot import PLAIN
import train_family_judge as tfj
import train_gpu as tg

JFAM_MAGIC = 0x4D41464A  # "JFAM"


def export_jfam_h36(net, g_bkt, o_bkt, out_path: Path):
    """Export with hdr[6]=1 (H3.6 H=112 accumulator mode) and per-bucket calibration folded in."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    j_f7g = net.j_f7g.detach().cpu().numpy().astype("<f4").copy()
    jw3 = net.j_net[4].weight.detach().cpu().numpy().astype("<f4").copy()
    jb3 = net.j_net[4].bias.detach().cpu().numpy().astype("<f4").copy()
    jws = net.j_skip.weight.detach().cpu().numpy().astype("<f4").copy()
    jbs = net.j_skip.bias.detach().cpu().numpy().astype("<f4").copy()

    for b in range(8):
        sc = float(g_bkt[b])
        j_f7g[b] *= sc
        jw3[b] *= sc
        jb3[b] *= sc
        jws[b] *= sc
        jbs[b] = jbs[b] * sc + float(o_bkt[b]) / 100.0

    with open(out_path, "wb") as f:
        # hdr[6] = 1 -> use_h36_acc (224 lanes from H3.6 b->acc + nnue_eval_board parent scalar!)
        hdr = np.array([JFAM_MAGIC, net.K, net.R, int(net.use_t3), 24, 16, 1, 0], dtype="<i4")
        fhdr = np.array([100.0, 0.0, 0.0, 0.0], dtype="<f4")
        hdr.tofile(f)
        fhdr.tofile(f)
        for t in [
            net.w_ctx.weight, net.w_ctx.bias, net.b_ctx_bkt,
            net.u_from, net.b_from, net.v_to, net.b_to,
            net.f_from, net.f_to, net.kb8_to,
            net.w_fl_ctx, net.b_fl_bkt, net.fl_h1, net.fl_b1, net.fl_h2,
        ]:
            t.detach().cpu().numpy().astype("<f4").tofile(f)
        j_f7g.tofile(f)
        for t in [
            net.j_net[0].weight, net.j_net[0].bias,
            net.j_net[2].weight, net.j_net[2].bias,
        ]:
            t.detach().cpu().numpy().astype("<f4").tofile(f)
        jw3.tofile(f)
        jb3.tofile(f)
        jws.tofile(f)
        jbs.tofile(f)
    print(f"Exported H3.6-native .jfam -> {out_path} ({out_path.stat().st_size:,} bytes f32)", flush=True)


def main():
    thr_dll = tfj.build_dll()
    t3_dll = ctypes.CDLL(str(BIG / "build/t3_feat.dll"))
    t3_dll.t3_load.argtypes = [ctypes.c_char_p]
    t3_dll.t3_batch.argtypes = [ctypes.c_int] + [ctypes.c_void_p] * 7
    assert t3_dll.t3_load(str(BIG / "models/M4_tcal.bignet").encode())

    device = torch.device("cuda")
    kb8_tbl = torch.tensor(pilot.kb8_table(), device=device)

    # Load exact Heracles 3.6 weights (x1_check.envnet, matches shipped H3.6 at corr=0.999!)
    cal_x1 = ROOT / "research/envelope/models/x1_check_cal.envnet"
    w0_np, b0_np, w1_np, u1_np, h1_np, b1_np, cg_np, ct_np = cs.load_envnet_h112(cal_x1 if cal_x1.exists() else tg.X1_ENVNET)
    h36_w0 = torch.tensor(w0_np, device=device, dtype=torch.float32)  # [769, 112]
    h36_b0 = torch.tensor(b0_np, device=device, dtype=torch.float32)  # [112]
    h36_w1 = torch.tensor(w1_np, device=device, dtype=torch.float32)  # [8, 2, 112]
    h36_u1 = torch.tensor(u1_np, device=device, dtype=torch.float32)
    h36_h1 = torch.tensor(h1_np, device=device, dtype=torch.float32)
    h36_b1 = torch.tensor(b1_np, device=device, dtype=torch.float32)  # [8]
    h36_cg = torch.tensor(cg_np, device=device, dtype=torch.float32)
    h36_ct = torch.tensor(ct_np, device=device, dtype=torch.float32)
    her_mat = torch.tensor([94.0, 338.0, 353.0, 518.0, 981.0, 0.0], device=device)

    @torch.no_grad()
    def h36_acc_and_score(b):
        au = (h36_w0[b["us"]].sum(1) + h36_b0).clamp(0.0, 1.0)
        at = (h36_w0[b["th"]].sum(1) + h36_b0).clamp(0.0, 1.0)
        hu = (au - 0.5).clamp(min=0.0)
        ht = (at - 0.5).clamp(min=0.0)
        bkt = b["bkt"]
        o = h36_b1[bkt] + (
            h36_w1[bkt, 0] * au * au + h36_w1[bkt, 1] * at * at
            + h36_u1[bkt, 0] * au + h36_u1[bkt, 1] * at
            + h36_h1[bkt, 0] * hu * hu + h36_h1[bkt, 1] * ht * ht
        ).sum(1)
        piece = b["us"] // 64
        side = torch.where(piece < 6, 1.0, -1.0) * (b["us"] < 768)
        mat_stm = (her_mat[piece.clamp(max=11) % 6] * side).sum(1)
        sc = (mat_stm + (o * 400.0) * h36_cg[bkt] + h36_ct[bkt]) * 0.01
        return au, at, sc

    x_tr = pilot.load(); x_tr = x_tr[x_tr["held"] == 0]
    test = np.concatenate([np.fromfile(p, FULL) for p in sorted(REF_OUT.glob("full*.bin"))])
    ok = test["kind"] == PLAIN
    y_test = (test["value"].astype(float) * ok).sum(1) / ok.sum(1)
    keep = (np.abs(y_test) < 1000) & (np.abs(test["parent_own"]) < 1000)
    test, y_test = test[keep], y_test[keep]
    mine = (test["own"].astype(float) * (test["kind"] == PLAIN)).sum(1) / (test["kind"] == PLAIN).sum(1)

    # Sanity-check exact H3.6 GPU scalar parity against test["parent_own"]!
    with torch.no_grad():
        b0_chk = pilot.batch(test[:10000], device)
        _, _, sc0 = h36_acc_and_score(b0_chk)
        sc0_np = sc0.cpu().numpy() * 100.0
        po0 = test["parent_own"][:10000].astype(np.float32)
        corr0 = float(np.corrcoef(sc0_np, po0)[0, 1])
        mae0 = float(np.mean(np.abs(sc0_np - po0)))
        print(f"H3.6 GPU scalar vs shipped parent_own (10k): corr={corr0:.5f}, MAE={mae0:.2f} cp", flush=True)
        assert corr0 > 0.995, f"H3.6 mismatch! corr={corr0}"

    tr_thr = tfj.extract_threats(thr_dll, x_tr)
    te_thr = tfj.extract_threats(thr_dll, test)

    def get_t3(arr):
        N = len(arr)
        args = [np.ascontiguousarray(arr[k], dtype=np.uint8) for k in ("sq", "pc", "nf", "stm", "wk", "bk")]
        out = np.empty((N, 96), dtype=np.float32)
        t3_dll.t3_batch(N, *(a.ctypes.data for a in args), out.ctypes.data)
        return out

    tr_t3 = get_t3(x_tr); te_t3 = get_t3(test)

    def left(*terms):
        a = np.column_stack([np.ones(len(y_test)), *terms])
        c = np.linalg.lstsq(a[::2], y_test[::2], rcond=None)[0]
        return np.sqrt(np.mean((a[1::2] @ c - y_test[1::2]) ** 2))

    class JointH36Net(nn.Module):
        def __init__(self, K=16, R=16, use_t3=False):
            super().__init__()
            self.K, self.R, self.use_t3 = K, R, use_t3
            in_ctx = 224 + (96 if use_t3 else 0) + 128
            self.w_ctx = nn.Linear(in_ctx, K)
            self.b_ctx_bkt = nn.Parameter(torch.zeros(8, K))
            self.u_from = nn.Parameter(torch.randn(384, K) * (0.25 / math.sqrt(K)))
            self.b_from = nn.Parameter(torch.zeros(384))
            self.v_to = nn.Parameter(torch.randn(384, K) * (0.25 / math.sqrt(K)))
            self.b_to = nn.Parameter(torch.zeros(384))
            self.f_from = nn.Parameter(torch.randn(384, R) * (0.35 / math.sqrt(R)))
            self.f_to = nn.Parameter(torch.randn(384, R) * (0.35 / math.sqrt(R)))
            self.kb8_to = nn.Parameter(torch.zeros(8 * 384))
            self.w_fl_ctx = nn.Parameter(torch.randn(6, 13, K) * (0.25 / math.sqrt(K)))
            self.b_fl_bkt = nn.Parameter(torch.zeros(8, 6, 13))
            self.fl_h1 = nn.Parameter(torch.randn(6, 13, 16) * (0.5 / math.sqrt(13)))
            self.fl_b1 = nn.Parameter(torch.zeros(6, 16))
            self.fl_h2 = nn.Parameter(torch.randn(6, 16) * 0.2)
            self.register_buffer("fl_shifts", torch.arange(13, dtype=torch.int32))
            j_in = K + 1 + 128 + 78
            self.j_net = nn.Sequential(nn.Linear(j_in, 24), nn.ReLU(), nn.Linear(24, 16), nn.ReLU(), nn.Linear(16, 8))
            self.j_skip = nn.Linear(j_in, 8)
            self.j_f7g = nn.Parameter(torch.ones(8))

        def forward(self, b, thr, t3):
            au, at, h36s = h36_acc_and_score(b)
            au_q = tg.STEQuant3.apply(au)
            at_q = tg.STEQuant3.apply(at)
            ctx_in = torch.cat([au_q, at_q] + ([t3] if self.use_t3 else []) + [thr], 1)
            ctx = tg.STEQuant3.apply((self.w_ctx(ctx_in) + self.b_ctx_bkt[b["bkt"]]).clamp(0, 1))

            pt, fr, to, fl, bkt = b["pt"], b["fr"], b["to"], b["fl"], b["bkt"]
            pfr = pt * 64 + fr; pto = pt * 64 + to
            s_ctx = ((self.u_from[pfr] + self.v_to[pto]) * ctx.unsqueeze(1)).sum(-1) + self.b_from[pfr] + self.b_to[pto]
            s_geo = (self.f_from[pfr] * self.f_to[pto]).sum(-1)
            s_kb = self.kb8_to[kb8_tbl[b["king"]].unsqueeze(1) * 384 + pto]
            fl_bits = ((fl.unsqueeze(-1) >> self.fl_shifts) & 1).float()
            ctx_fl = torch.einsum("bk,pfk->bpf", ctx, self.w_fl_ctx) + self.b_fl_bkt[bkt]
            B_sz, M_sz = pt.shape
            bi = torch.arange(B_sz, device=device).unsqueeze(1).expand(B_sz, M_sz)
            s_fl = (fl_bits * ctx_fl[bi, pt]).sum(-1)
            h_fl = torch.clamp(torch.einsum("bmf,bmfh->bmh", fl_bits, self.fl_h1[pt]) + self.fl_b1[pt], 0, 1)
            s_fl2 = (h_fl * self.fl_h2[pt]).sum(-1)
            deltas = s_ctx + s_geo + s_kb + s_fl + s_fl2

            fl78 = torch.einsum("bmf,bmp->bpf", fl_bits * (b["kind"] > 0)[..., None], F.one_hot(pt, 6).float()).flatten(1) / 4.0
            jx = torch.cat([ctx, h36s.unsqueeze(1), thr, fl78], 1)
            lvl = self.j_f7g[bkt] * h36s + (self.j_net(jx) + self.j_skip(jx)).gather(1, bkt[:, None])[:, 0]
            return lvl, deltas, ctx

    for name, K, use_t3, l1w in [
        ("Joint_K16_H36",    16, False, 0.03),
        ("Joint_K16_H36_T3", 16, True,  0.03),
    ]:
        torch.manual_seed(1)
        net = JointH36Net(K=K, R=16, use_t3=use_t3).to(device)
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
                b = pilot.batch(x_tr[idx], device)
                plain = (b["kind"] == PLAIN).float()
                n_p = plain.sum(1, keepdim=True)
                v_cl = b["value"].clamp(-3000, 3000)
                y_lvl = (v_cl * plain).sum(1) / plain.sum(1) / 100.0
                lvl, dlt, ctx = net(b, torch.from_numpy(tr_thr[idx]).to(device), torch.from_numpy(tr_t3[idx]).to(device))
                loss_lvl = F.huber_loss(lvl, y_lvl, delta=2.0)
                cm = lambda v: v - (v * plain).sum(1, keepdim=True) / n_p
                miss = (cm(dlt.masked_fill(b["kind"] == 0, 0) * 100.0) - cm(v_cl)) * plain
                loss_dlt = F.huber_loss(miss, torch.zeros_like(miss), delta=200.0, reduction="sum") / plain.sum() / 1e4
                loss = loss_lvl + 1.5 * loss_dlt + l1w * ctx.mean()
                opt.zero_grad(set_to_none=True); loss.backward()
                torch.nn.utils.clip_grad_norm_(net.parameters(), 2.0); opt.step()

        net.eval()
        lvls, acts, d_errs = [], [], []
        with torch.no_grad():
            for i in range(0, len(test), 8192):
                idx = np.arange(i, min(i + 8192, len(test)))
                b = pilot.batch(test[idx], device)
                l, dlt, cx = net(b, torch.from_numpy(te_thr[idx]).to(device), torch.from_numpy(te_t3[idx]).to(device))
                lvls.append(l.cpu().numpy() * 100.0)
                acts.append(float((cx > 0).float().mean().item()))
                plain = (b["kind"] == PLAIN).float()
                n_p = plain.sum(1, keepdim=True)
                cm = lambda v: v - (v * plain).sum(1, keepdim=True) / n_p
                err = (cm(dlt.masked_fill(b["kind"] == 0, 0) * 100.0) - cm(b["value"]))[b["kind"] == PLAIN]
                d_errs.append(err.cpu().numpy())
        guess = np.concatenate(lvls)
        dsd = float(np.sqrt(np.mean(np.concatenate(d_errs) ** 2)))
        rmse = float(left(guess))

        # Per-bucket calibration (on even rows of test, matching level.py's mine convention)
        g_bkt = np.ones(8, dtype=np.float64)
        o_bkt = np.zeros(8, dtype=np.float64)
        for bk in range(8):
            mb = (test["bkt"] == bk)
            g_bkt[bk] = float(mine[mb].std() / guess[mb].std())
            o_bkt[bk] = float(mine[mb].mean() - g_bkt[bk] * guess[mb].mean())
        print(f"{name:18s} | Judge={rmse:5.1f} cp | DeltaSD={dsd:5.2f} cp | actCtx={100*np.mean(acts):4.1f}% | {time.monotonic()-ts:.0f}s", flush=True)
        print("  per-bkt gain:", np.round(g_bkt, 3), "off:", np.round(o_bkt, 1), flush=True)
        export_jfam_h36(net, g_bkt, o_bkt, BIG / f"models/{name}.jfam")


if __name__ == "__main__":
    main()
