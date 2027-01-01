"""Train & export 100% Native Heracles 3.6 Direct-Accumulator Family Judges (.fj2):
  - NO ctx[16] bottleneck (reads Heracles 3.6's FULL 224-dim already-maintained accumulator!)
  - NO h36_sc parent scalar skip (uses clean material skip like judge-frozen32f & J5_PreF7!)
  - EXACT global (gain, offset) calibration (zero bucket-boundary cliffs!)
  - ZERO F7, ZERO KB8, ZERO extra make_move accumulator updates!

Models exported:
  1. J1_H36_16_8.fj2      (H3.6 224 + 78 fl + 128 thr -> 16->8, ~42.5k clk/fam)
  2. J1_H36_32_16.fj2     (H3.6 224 + 78 fl + 128 thr -> 32->16, ~50.0k clk/fam)
  3. J1_H36_T3_16_8.fj2   (H3.6 224 + M4 T3 96 + 78 fl + 128 thr -> 16->8, ~48.9k clk/fam)
  4. J1_H36_T3_32_16.fj2  (H3.6 224 + M4 T3 96 + 78 fl + 128 thr -> 32->16, ~56.4k clk/fam)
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
from train_policy68k import Policy68kNet
import train_family_judge as tfj
import train_gpu as tg

FJ2_MAGIC = 0x324A4646  # "FFJ2"


def export_fj2(net, use_t3, one, two, gain, offset, out_path: Path):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        hdr = np.array([FJ2_MAGIC, 1, 0, 1, 1, one, two, -96 if use_t3 else 0], dtype="<i4")
        fhdr = np.array([gain * 100.0, offset, float(net.scale.item()), 0.0], dtype="<f4")
        hdr.tofile(f)
        fhdr.tofile(f)
        net.w.detach().cpu().numpy().astype("<f4").tofile(f)
        net.b.detach().cpu().numpy().astype("<f4").tofile(f)
        for t in [
            net.net[0].weight, net.net[0].bias,
            net.net[2].weight, net.net[2].bias,
            net.net[4].weight, net.net[4].bias,
            net.skip.weight, net.skip.bias,
        ]:
            t.detach().cpu().numpy().astype("<f4").tofile(f)
    print(f"Exported -> {out_path.name} ({out_path.stat().st_size:,} bytes f32)", flush=True)


def main():
    thr_dll = tfj.build_dll()
    t3_dll = ctypes.CDLL(str(BIG / "build/t3_feat.dll"))
    t3_dll.t3_load.argtypes = [ctypes.c_char_p]
    t3_dll.t3_batch.argtypes = [ctypes.c_int] + [ctypes.c_void_p] * 7
    assert t3_dll.t3_load(str(BIG / "models/M4_tcal.bignet").encode())

    device = torch.device("cuda")
    worth = torch.tensor([100, 320, 330, 500, 900, 0], device=device).float()

    x_tr = pilot.load(); x_tr = x_tr[x_tr["held"] == 0]
    test = np.concatenate([np.fromfile(p, FULL) for p in sorted(REF_OUT.glob("full*.bin"))])
    ok = test["kind"] == PLAIN
    y_test = (test["value"].astype(float) * ok).sum(1) / ok.sum(1)
    keep = (np.abs(y_test) < 1000) & (np.abs(test["parent_own"]) < 1000)
    test, y_test = test[keep], y_test[keep]
    mine = (test["own"].astype(float) * (test["kind"] == PLAIN)).sum(1) / (test["kind"] == PLAIN).sum(1)

    tr_thr = tfj.extract_threats(thr_dll, x_tr)
    te_thr = tfj.extract_threats(thr_dll, test)

    def get_t3(arr):
        N = len(arr)
        args = [np.ascontiguousarray(arr[k], dtype=np.uint8) for k in ("sq", "pc", "nf", "stm", "wk", "bk")]
        out = np.empty((N, 96), dtype=np.float32)
        t3_dll.t3_batch(N, *(a.ctypes.data for a in args), out.ctypes.data)
        return out

    tr_t3 = get_t3(x_tr); te_t3 = get_t3(test)

    old = Policy68kNet(16, 16)
    old.load_frozen_h36(tg.X1_ENVNET)
    h36_w0 = old.h36_w0.clone().to(device)
    h36_b0 = old.h36_b0.clone().to(device)

    def left(*terms):
        a = np.column_stack([np.ones(len(y_test)), *terms])
        c = np.linalg.lstsq(a[::2], y_test[::2], rcond=None)[0]
        return np.sqrt(np.mean((a[1::2] @ c - y_test[1::2]) ** 2))

    class DirectH36Judge(nn.Module):
        def __init__(self, use_t3, one, two):
            super().__init__()
            self.use_t3 = use_t3
            self.register_buffer("w", h36_w0.clone())
            self.register_buffer("b", h36_b0.clone())
            size = 224 + (96 if use_t3 else 0) + 78 + 128
            self.net = nn.Sequential(nn.Linear(size, one), nn.ReLU(), nn.Linear(one, two), nn.ReLU(), nn.Linear(two, 8))
            self.skip = nn.Linear(size, 8)
            self.scale = nn.Parameter(torch.tensor(1.0))
            self.register_buffer("shifts", torch.arange(13, dtype=torch.int32))

        def forward(self, b, thr, t3):
            there = (b["us"] < 768)[..., None]
            au = ((self.w[b["us"]] * there).sum(1) + self.b).clamp(0, 1)
            at = ((self.w[b["th"]] * there).sum(1) + self.b).clamp(0, 1)
            bits = ((b["fl"][..., None] >> self.shifts) & 1).float() * (b["kind"] > 0)[..., None]
            fl78 = torch.einsum("bmf,bmp->bpf", bits, F.one_hot(b["pt"], 6).float()).flatten(1) / 4.0
            parts = [au, at] + ([t3] if self.use_t3 else []) + [fl78, thr]
            x = torch.cat(parts, 1)
            piece = b["us"] // 64
            side = torch.where(piece < 6, 1.0, -1.0) * (b["us"] < 768)
            material = (worth[piece.clamp(max=11) % 6] * side).sum(1) / 100.0
            out = (self.net(x) + self.skip(x)).gather(1, b["bkt"][:, None])[:, 0]
            return self.scale * material + out

    for name, use_t3, one, two in [
        ("J1_H36_16_8",    False, 16,  8),
        ("J1_H36_32_16",   False, 32, 16),
        ("J1_H36_T3_16_8", True,  16,  8),
        ("J1_H36_T3_32_16",True,  32, 16),
    ]:
        torch.manual_seed(1)
        net = DirectH36Judge(use_t3, one, two).to(device)
        opt = torch.optim.AdamW(net.parameters(), lr=3e-3, weight_decay=1e-3)
        rng, bs, epochs = np.random.default_rng(1), 4096, 4
        steps, step, ts = epochs * (len(x_tr) // bs), 0, time.monotonic()
        for _ in range(epochs):
            order = rng.permutation(len(x_tr))
            for i in range(0, len(x_tr) - bs + 1, bs):
                step += 1
                f = step / steps
                lr = 3e-3 * f / 0.05 if f < 0.05 else 3e-5 + 1.5e-3 * (1 + math.cos(math.pi * (f - 0.05) / 0.95))
                for g in opt.param_groups: g["lr"] = lr
                idx = np.sort(order[i:i + bs])
                b = pilot.batch(x_tr[idx], device)
                plain = (b["kind"] == PLAIN).float()
                y = (b["value"].clamp(-3000, 3000) * plain).sum(1) / plain.sum(1) / 100.0
                loss = F.huber_loss(net(b, torch.from_numpy(tr_thr[idx]).to(device), torch.from_numpy(tr_t3[idx]).to(device)), y, delta=2.0)
                opt.zero_grad(set_to_none=True); loss.backward(); opt.step()
        net.eval()
        preds = []
        with torch.no_grad():
            for i in range(0, len(test), 8192):
                idx = np.arange(i, min(i + 8192, len(test)))
                b = pilot.batch(test[idx], device)
                preds.append(net(b, torch.from_numpy(te_thr[idx]).to(device), torch.from_numpy(te_t3[idx]).to(device)).cpu().numpy() * 100.0)
        guess = np.concatenate(preds)
        rmse = float(left(guess))
        gain = float(mine.std() / guess.std())
        offset = float(mine.mean() - gain * guess.mean())
        print(f"{name:18s} | Judge={rmse:5.1f} cp | gain={gain:.4f} off={offset:+6.2f} | {time.monotonic()-ts:.0f}s", flush=True)
        export_fj2(net, use_t3, one, two, gain, offset, BIG / f"models/{name}.fj2")


if __name__ == "__main__":
    main()
