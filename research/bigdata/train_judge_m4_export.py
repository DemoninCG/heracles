"""Export compact 75-76 cp M4-based Family Judges (.fj3) + test ZERO-L2/L3 single-head J11
+ train L1-sparse delta16_sp.pol68k (actCtx ~25-30% -> ~4-5 active channels on 68000!).
"""
import ctypes
import math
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
REF_OUT = REF / "build"
sys.path.insert(0, str(BIG))
sys.path.insert(0, str(REF))

import pilot
from inherit import FULL
from pilot import PLAIN
import train_family_judge as tfj
from train_policy68k import Policy68kNet, export_pol68k
import train_gpu as tg

FJ3_MAGIC = 0x334A4646  # "FFJ3" (M4_tcal.bignet features[60] + 128 thr + 78 fl -> MLP[h1, h2])


def export_fj3(net, h1, h2, gain, offset, out_path: Path):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        hdr = np.array([FJ3_MAGIC, 266, h1, h2, 0, 0, 0, 0], dtype="<i4")
        fhdr = np.array([gain * 100.0, offset, 0.0, 0.0], dtype="<f4")
        hdr.tofile(f)
        fhdr.tofile(f)
        net.m4_g.detach().cpu().numpy().astype("<f4").tofile(f)
        for m in (net.net[0], net.net[2], net.net[4], net.skip):
            m.weight.detach().cpu().numpy().astype("<f4").tofile(f)
            m.bias.detach().cpu().numpy().astype("<f4").tofile(f)
    print(f"Exported .fj3 -> {out_path}", flush=True)


def main():
    m4_dll = ctypes.CDLL(str(BIG / "build/m4_feat.dll"))
    m4_dll.m4_feat_load.argtypes = [ctypes.c_char_p]
    m4_dll.m4_feat_batch.argtypes = [ctypes.c_int] + [ctypes.c_void_p] * 8
    assert m4_dll.m4_feat_load(str(BIG / "models/M4_tcal.bignet").encode())

    thr_dll = tfj.build_dll()
    device = torch.device("cuda")

    x_tr = pilot.load()
    x_tr = x_tr[x_tr["held"] == 0]
    test = np.concatenate([np.fromfile(p, FULL) for p in sorted(REF_OUT.glob("full*.bin"))])
    ok = test["kind"] == PLAIN
    y_test = (test["value"].astype(float) * ok).sum(1) / ok.sum(1)
    keep = (np.abs(y_test) < 1000) & (np.abs(test["parent_own"]) < 1000)
    test, y_test = test[keep], y_test[keep]
    mine = (test["own"].astype(float) * (test["kind"] == PLAIN)).sum(1) / (test["kind"] == PLAIN).sum(1)

    def get_m4(arr):
        N = len(arr)
        args = [np.ascontiguousarray(arr[k], dtype=np.uint8) for k in ("sq","pc","nf","stm","wk","bk","bkt")]
        out = np.empty((N, 60), dtype=np.float32)
        m4_dll.m4_feat_batch(N, *(a.ctypes.data for a in args), out.ctypes.data)
        return out

    def get_fl78(arr):
        N = len(arr)
        fl, pt, mk = arr["fl"], arr["pt"], (arr["kind"] > 0)
        out = np.zeros((N, 78), dtype=np.float32)
        for p in range(6):
            mp = mk & (pt == p)
            for j in range(13):
                out[:, p * 13 + j] = (mp & (((fl >> j) & 1) != 0)).sum(axis=1) * 0.25
        return out

    t0 = time.monotonic()
    tr_m4 = get_m4(x_tr); te_m4 = get_m4(test)
    tr_thr = tfj.extract_threats(thr_dll, x_tr); te_thr = tfj.extract_threats(thr_dll, test)
    tr_fl = get_fl78(x_tr); te_fl = get_fl78(test)
    ok_tr = (x_tr["kind"] == PLAIN)
    y_tr = ((np.clip(x_tr["value"], -3000, 3000).astype(np.float32) * ok_tr).sum(1) / ok_tr.sum(1) / 100.0).astype(np.float32)
    X_tr = np.concatenate([tr_m4, tr_thr, tr_fl], axis=1)
    X_te = np.concatenate([te_m4, te_thr, te_fl], axis=1)
    bt = torch.from_numpy(x_tr["bkt"].astype(np.int64))
    bv = torch.from_numpy(test["bkt"].astype(np.int64)).to(device)
    print(f"Prepped 266-dim features in {time.monotonic()-t0:.1f}s", flush=True)

    def left(*terms):
        a = np.column_stack([np.ones(len(y_test)), *terms])
        c = np.linalg.lstsq(a[::2], y_test[::2], rcond=None)[0]
        return np.sqrt(np.mean((a[1::2] @ c - y_test[1::2]) ** 2))

    # 1. Train & export J10_M4_64_32.fj3 (~75.8 cp) AND compact J10_M4_32_16.fj3 (~76.6 cp)!
    Xt = torch.from_numpy(X_tr); Xv = torch.from_numpy(X_te).to(device); yt = torch.from_numpy(y_tr)
    for tag, h1, h2 in [("J10_M4_32_16", 32, 16), ("J10_M4_64_32", 64, 32)]:
        torch.manual_seed(1)
        class Head(nn.Module):
            def __init__(self):
                super().__init__()
                self.net = nn.Sequential(nn.Linear(266, h1), nn.ReLU(), nn.Linear(h1, h2), nn.ReLU(), nn.Linear(h2, 8))
                self.skip = nn.Linear(266, 8)
                self.m4_g = nn.Parameter(torch.ones(8))
            def forward(self, x, bkt):
                out = (self.net(x) + self.skip(x)).gather(1, bkt[:, None])[:, 0]
                return self.m4_g[bkt] * x[:, 0] + out
        net = Head().to(device)
        opt = torch.optim.AdamW(net.parameters(), lr=3e-3, weight_decay=1e-3)
        rng, bs, epochs = np.random.default_rng(1), 8192, 6
        steps, step, ts = epochs * (len(Xt) // bs), 0, time.monotonic()
        for _ in range(epochs):
            order = rng.permutation(len(Xt))
            for i in range(0, len(Xt) - bs + 1, bs):
                step += 1
                f = step / steps
                lr = 3e-3 * f / 0.05 if f < 0.05 else 3e-5 + 1.5e-3 * (1 + math.cos(math.pi * (f - 0.05) / 0.95))
                for g in opt.param_groups: g["lr"] = lr
                idx = order[i:i + bs]
                xb = Xt[idx].to(device); yb = yt[idx].to(device); bb = bt[idx].to(device)
                loss = F.huber_loss(net(xb, bb), yb, delta=2.0)
                opt.zero_grad(set_to_none=True); loss.backward(); opt.step()
        net.eval()
        with torch.no_grad():
            guess = net(Xv, bv).cpu().numpy() * 100.0
        rmse = float(left(guess))
        gain = float(mine.std() / guess.std())
        offset = float(mine.mean() - gain * guess.mean())
        print(f"{tag:18s} | {rmse:5.1f} cp | gain={gain:.4f} off={offset:+.2f} | {time.monotonic()-ts:.1f}s", flush=True)
        export_fj3(net, h1, h2, gain, offset, BIG / f"models/{tag}.fj3")

    # 2. Train L1-sparse delta16_sp.pol68k (target actCtx ~25-30% -> 4-5 active channels on 68000!)
    torch.manual_seed(1)
    kb8 = torch.tensor(pilot.kb8_table(), device=device)
    dnet = Policy68kNet(16, 16, qat=True).to(device)
    dnet.load_frozen_h36(tg.X1_ENVNET)
    opt = torch.optim.AdamW(dnet.parameters(), lr=4e-3, weight_decay=1e-4)
    rng, size, epochs = np.random.default_rng(1), 4096, 4
    steps, step, ts = epochs * (len(x_tr) // size), 0, time.monotonic()
    for ep in range(epochs):
        order = rng.permutation(len(x_tr))
        for i in range(0, len(x_tr) - size + 1, size):
            step += 1
            f = step / steps
            lr = 4e-3 * f / 0.03 if f < 0.03 else 1e-4 + 0.5 * 3.9e-3 * (1 + math.cos(math.pi * (f - 0.03) / 0.97))
            for g in opt.param_groups: g["lr"] = lr
            b = pilot.batch(x_tr[np.sort(order[i:i + size])], device)
            plain = (b["kind"] == PLAIN).float()
            n_p = plain.sum(1, keepdim=True)
            out, ctx = dnet(b["us"], b["th"], kb8[b["king"]], b["bkt"], b["pt"], b["fr"], b["to"], b["fl"], (b["kind"] > 0).int())
            out = out.masked_fill(b["kind"] == 0, 0) * 100.0
            cm = lambda v: v - (v * plain).sum(1, keepdim=True) / n_p
            miss = (cm(out) - cm(b["value"].clamp(-3000, 3000))) * plain
            loss = F.huber_loss(miss, torch.zeros_like(miss), delta=200.0, reduction="sum") / plain.sum() / 1e4
            loss = loss + 0.04 * ctx.mean()  # L1 sparsity on ctx!
            opt.zero_grad(set_to_none=True); loss.backward()
            torch.nn.utils.clip_grad_norm_(dnet.parameters(), 2.0); opt.step()
    dnet.eval()
    preds, act_s = [], []
    with torch.no_grad():
        for i in range(0, len(test), 8192):
            b = pilot.batch(test[i:i + 8192], device)
            o, cx = dnet(b["us"], b["th"], kb8[b["king"]], b["bkt"], b["pt"], b["fr"], b["to"], b["fl"], (b["kind"] > 0).int())
            preds.append(o.cpu().numpy() * 100.0)
            act_s.append(float((cx > 0).float().mean().item()))
    pred = np.concatenate(preds)
    ok_t = (test["kind"] == PLAIN) & (np.abs(test["value"]) < 2000)
    use_t = (ok_t.sum(1) >= 4) & (np.abs(test["parent"]) < 1000)
    ok_t, pr, tt = ok_t[use_t], pred[use_t], test["value"][use_t].astype(float)
    nn_t = ok_t.sum(1)
    pm, tm = ((pr * ok_t).sum(1) / nn_t)[:, None], ((tt * ok_t).sum(1) / nn_t)[:, None]
    a, bb = pr - pm, tt - tm
    g = (a * bb)[ok_t].sum() / (a * a)[ok_t].sum()
    wsd = np.sqrt(((((bb - g * a) ** 2) * ok_t).sum(1) / (nn_t - 1)).mean())
    print(f"delta16_sp (L1 sparse ctx!): within-family SD={wsd:.2f} cp (vs 52.98 dense) | actCtx={100*np.mean(act_s):.1f}% ({16*np.mean(act_s):.1f}/16 ch) | {time.monotonic()-ts:.0f}s", flush=True)
    export_pol68k(dnet, BIG / "models/delta16_sp.pol68k")


if __name__ == "__main__":
    main()
