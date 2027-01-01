"""Train & export exact 32->16 and 16->8 versions of J5_PreF7_Frz_Thr (.fj2) with 3-bit QAT
so our 1.231x (32->16) and 1.142x (16->8) real-68k clock budgets match the exact deployed head!
"""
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
import train_family_judge_v2 as tfj2
import train_gpu as tg


def main():
    thr_dll = tfj.build_dll()
    device = torch.device("cuda")
    kb8_tbl = torch.tensor(pilot.kb8_table(), device=device)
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
    f7_sd = torch.load(BIG / "models/F7_3bit_Rich2D_8lv_H96.pt", map_location="cpu", weights_only=False)
    f7_sd = f7_sd.get("state_dict", f7_sd)

    def make_batch(arr, idx):
        b = pilot.batch(arr[idx], device)
        b["stm"] = torch.tensor(arr["stm"][idx], device=device, dtype=torch.long)
        b["wk"] = torch.tensor(arr["wk"][idx], device=device, dtype=torch.long)
        b["bk"] = torch.tensor(arr["bk"][idx], device=device, dtype=torch.long)
        return b

    def level_y(b):
        plain = (b["kind"] == PLAIN).float()
        return (b["value"].clamp(-3000, 3000) * plain).sum(1) / plain.sum(1) / 100.0

    def left(*terms):
        a = np.column_stack([np.ones(len(y_test)), *terms])
        c = np.linalg.lstsq(a[::2], y_test[::2], rcond=None)[0]
        return np.sqrt(np.mean((a[1::2] @ c - y_test[1::2]) ** 2))

    class J5Lean(nn.Module):
        def __init__(self, one, two):
            super().__init__()
            self.use_h36 = False; self.kb8_h = 96; self.tsq_h = 0
            self.use_flags = True; self.use_threats = True
            self.one, self.two = one, two
            self.kb_emb = nn.Embedding(6913, 96, padding_idx=6912)
            self.kb_b = nn.Parameter(f7_sd["b0"].clone().float())
            with torch.no_grad():
                self.kb_emb.weight.copy_(f7_sd["emb.weight"].float())
                self.kb_emb.weight[6912].zero_()
            self.kb_emb.weight.requires_grad_(False)
            self.kb_b.requires_grad_(False)
            D = 192 + 78 + 128
            self.net = nn.Sequential(nn.Linear(D, one), nn.ReLU(), nn.Linear(one, two), nn.ReLU(), nn.Linear(two, 8))
            self.skip = nn.Linear(D, 8)
            self.scale = nn.Parameter(torch.tensor(1.0))

        def forward(self, b, thr):
            ku = kb8_tbl[b["king"]][:, None]
            ek_sq = torch.where(b["stm"] == 0, b["bk"], b["wk"])
            ek_flip = torch.where(b["stm"] == 0, 56, 0) ^ torch.where((ek_sq & 7) >= 4, 7, 0)
            kt = kb8_tbl[(ek_sq ^ ek_flip).long()][:, None]
            views = []
            for i, kb in ((b["us"], ku), (b["th"], kt)):
                valid = i < 768
                ib = torch.where(valid, i, torch.full_like(i, 6912))
                ik = torch.where(valid, 768 + kb * 768 + i, torch.full_like(i, 6912))
                v = ((self.kb_emb(ib) + self.kb_emb(ik)).sum(1) + self.kb_b).clamp(0, 1)
                views.append(tg.STEQuant3.apply(v))
            bits = ((b["fl"][..., None] >> torch.arange(13, device=device)) & 1).float() * (b["kind"] > 0)[..., None]
            fl78 = torch.einsum("bmf,bmp->bpf", bits, F.one_hot(b["pt"], 6).float()).flatten(1) / 4.0
            x = torch.cat([*views, fl78, thr], 1)
            piece = b["us"] // 64
            side = torch.where(piece < 6, 1.0, -1.0) * (b["us"] < 768)
            material = (worth[piece.clamp(max=11) % 6] * side).sum(1) / 100.0
            out = (self.net(x) + self.skip(x)).gather(1, b["bkt"][:, None])[:, 0]
            return self.scale * material + out

    for name, one, two in [("J5_PreF7_32_16", 32, 16), ("J5_PreF7_16_8", 16, 8)]:
        torch.manual_seed(1)
        net = J5Lean(one, two).to(device)
        opt = torch.optim.AdamW([v for v in net.parameters() if v.requires_grad], lr=3e-3, weight_decay=1e-3)
        rng, bs, epochs = np.random.default_rng(1), 4096, 5
        steps, step, ts = epochs * (len(x_tr) // bs), 0, time.monotonic()
        for _ in range(epochs):
            order = rng.permutation(len(x_tr))
            for i in range(0, len(x_tr) - bs + 1, bs):
                step += 1
                f = step / steps
                lr = 3e-3 * f / 0.05 if f < 0.05 else 3e-5 + 1.5e-3 * (1 + math.cos(math.pi * (f - 0.05) / 0.95))
                for g in opt.param_groups: g["lr"] = lr
                idx = np.sort(order[i:i + bs])
                b = make_batch(x_tr, idx)
                loss = F.huber_loss(net(b, torch.from_numpy(tr_thr[idx]).to(device)), level_y(b), delta=2.0)
                opt.zero_grad(set_to_none=True); loss.backward(); opt.step()
        net.eval()
        preds = []
        with torch.no_grad():
            for i in range(0, len(test), 8192):
                idx = np.arange(i, min(i + 8192, len(test)))
                preds.append(net(make_batch(test, idx), torch.from_numpy(te_thr[idx]).to(device)).cpu().numpy() * 100.0)
        guess = np.concatenate(preds)
        rmse = float(left(guess))
        gain = float(mine.std() / guess.std())
        offset = float(mine.mean() - gain * guess.mean())
        print(f"{name:18s} | {rmse:5.1f} cp | {time.monotonic()-ts:.0f}s", flush=True)
        tfj2.export_fj2(net, gain, offset, BIG / f"models/{name}.fj2")


if __name__ == "__main__":
    main()
