"""Step 2B: Push Family Judge RMSE into the 70s cp using 68000-native pretrained KB8 + T_sq!

Key findings from Round 1 (train_family_judge.py):
  - H3.6 parent: 122.6 cp | SF19 parent: 89.5 cp | SF19+H3.6: 80.6 cp
  - J0 (frozen H3.6 + flags):             94.7 cp
  - J1 (frozen H3.6 + flags + 128 thr):   86.7 cp  (-8.0 cp, ZERO extra acc/att work!)
  - J2 (retaught H3.6 + flags + 128 thr): 83.3 cp  (-11.4 cp, beats SF19 parent by 6.2 cp!)
  - J3 (KB8 H=96 from scratch):           99.3 cp  (underfit on 2.1M — needs pretrained KB8!)

Round 2 tests:
  - Diagnostic ceiling: SF19 parent + 128 O(1) threats (how low can ANY parent-only judge go?)
  - J5: PRETRAINED F7 (KB8 H=96, 80M pos, frozen!) + flags + 128 thr
  - J6: PRETRAINED F7 (KB8 H=96, fine-tuned!) + flags + 128 thr
  - J7: Frozen H3.6 H112 + T_sq (per-piece [12 x 64 x 4 threat states] -> H_t=32!) + flags + 128 thr
  - J8: PRETRAINED F7 (KB8 H=96, fine-tuned) + T_sq (H_t=32) + flags + 128 thr
  - J9: Retaught H3.6 H112 + T_sq (H_t=32) + flags + 128 thr + 3-bit QAT (directly exportable!)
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
from train_policy68k import Policy68kNet
import train_gpu as tg
import train_family_judge as tfj

WORTH = [100, 320, 330, 500, 900, 0]
FJ2_MAGIC = 0x324A4646  # "FFJ2"

TSQ_CPP = r"""
#include <cstdint>
#include <cstring>
#include "policy_features.h"

/* Extracts per-piece threat-state indices T_sq[32] in [0..3071] (3072 = pad) for both perspectives:
 *   state 0: safe (not attacked by enemy)
 *   state 1: defended & attacked (en_att && fr_def && !(en_att & cheap))
 *   state 2: attacked by strictly cheaper enemy (losing!)
 *   state 3: hanging (en_att && !fr_def)
 * index = ((rel_c * 6 + pt) * 64 + (sq ^ flip)) * 4 + state  in [0..3071]
 */
extern "C" __declspec(dllexport) void extract_tsq_batch(
    int N,
    const uint8_t *sq_all, const uint8_t *pc_all,
    const uint8_t *nf_all, const uint8_t *stm_all,
    const uint8_t *wk_all, const uint8_t *bk_all,
    int32_t *out_us /* [N, 32] */
) {
    for (int b = 0; b < N; ++b) {
        const uint8_t *sq = sq_all + (size_t)b * 32;
        const uint8_t *pc = pc_all + (size_t)b * 32;
        int nf = nf_all[b], stm = stm_all[b];
        int wk = wk_all[b], bk = bk_all[b];
        int32_t *o = out_us + (size_t)b * 32;
        for (int i = 0; i < 32; ++i) o[i] = 3072;

        uint8_t att[2][64], cnt[2][64];
        policy_attack_maps_cnt(sq, pc, nf, att, cnt);

        int own = stm ? bk : wk;
        int fu = (stm ? 56 : 0) ^ ((own & 7) >= 4 ? 7 : 0);
        for (int i = 0; i < nf; ++i) {
            int c = pc[i] / 6, pt = pc[i] % 6, s64 = sq[i];
            int rel = c ^ stm, opp = c ^ 1;
            uint8_t ea = att[opp][s64];
            uint8_t cheap = (uint8_t)((1u << pt) - 1u);
            int st = 0;
            if (ea) {
                if (cnt[c][s64] == 0) st = 3;
                else if (ea & cheap)  st = 2;
                else                  st = 1;
            }
            o[i] = ((rel * 6 + pt) * 64 + (s64 ^ fu)) * 4 + st;
        }
    }
}
"""


def build_tsq_dll():
    cpp = BIG / "build/extract_tsq.cpp"
    dll_p = BIG / "build/extract_tsq.dll"
    cpp.write_text(TSQ_CPP, encoding="utf8")
    subprocess.run([
        "g++", "-std=c++20", "-O3", "-march=native", "-shared",
        "-I", str(BIG), "-I", str(ROOT / "research/envelope"),
        str(cpp), "-o", str(dll_p),
    ], check=True)
    dll = ctypes.CDLL(str(dll_p))
    dll.extract_tsq_batch.argtypes = [ctypes.c_int] + [ctypes.c_void_p] * 7
    return dll


def extract_tsq(dll, arr):
    N = len(arr)
    args = [np.ascontiguousarray(arr[k], dtype=np.uint8) for k in ("sq", "pc", "nf", "stm", "wk", "bk")]
    out = np.empty((N, 32), dtype=np.int32)
    dll.extract_tsq_batch(N, *(a.ctypes.data for a in args), out.ctypes.data)
    return out


def export_fj2(net, gain, offset, out_path: Path):
    """Export J1/J2/J5/J6 compatible .fj2 binary (when tsq_h == 0)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        hdr = np.array([
            FJ2_MAGIC, int(net.use_h36), int(net.kb8_h), int(net.use_flags), int(net.use_threats),
            net.one, net.two, int(net.tsq_h),
        ], dtype="<i4")
        fhdr = np.array([gain * 100.0, offset, float(net.scale.item()), 0.0], dtype="<f4")
        hdr.tofile(f)
        fhdr.tofile(f)
        if net.use_h36:
            net.w.detach().cpu().numpy().astype("<f4").tofile(f)
            net.b.detach().cpu().numpy().astype("<f4").tofile(f)
        if net.kb8_h > 0:
            # Convert 6913 layout -> base[769, H] + delta[8*769, H]
            ew = net.kb_emb.weight.detach().cpu().numpy().astype("<f4")  # [6913, H]
            H = net.kb8_h
            base = np.zeros((769, H), dtype="<f4"); base[:768] = ew[:768]
            delta = np.zeros((8, 769, H), dtype="<f4")
            for k in range(8):
                delta[k, :768] = ew[768 + k * 768 : 768 + (k + 1) * 768]
            base.tofile(f)
            delta.reshape(-1, H).tofile(f)
            net.kb_b.detach().cpu().numpy().astype("<f4").tofile(f)
        if net.tsq_h > 0:
            net.tsq_emb.weight.detach().cpu().numpy().astype("<f4").tofile(f)
            net.tsq_b.detach().cpu().numpy().astype("<f4").tofile(f)
        for m in (net.net[0], net.net[2], net.net[4], net.skip):
            m.weight.detach().cpu().numpy().astype("<f4").tofile(f)
            m.bias.detach().cpu().numpy().astype("<f4").tofile(f)
    print(f"   Exported .fj2 -> {out_path}", flush=True)


def main():
    thr_dll = tfj.build_dll()
    tsq_dll = build_tsq_dll()
    device = torch.device("cuda")
    kb8_tbl = torch.tensor(pilot.kb8_table(), device=device)
    worth = torch.tensor(WORTH, device=device).float()

    x_tr = pilot.load()
    x_tr = x_tr[x_tr["held"] == 0]
    test = np.concatenate([np.fromfile(p, FULL) for p in sorted(REF_OUT.glob("full*.bin"))])
    ok = test["kind"] == PLAIN
    y_test = (test["value"].astype(float) * ok).sum(1) / ok.sum(1)
    keep = (np.abs(y_test) < 1000) & (np.abs(test["parent_own"]) < 1000)
    test, y_test = test[keep], y_test[keep]
    own = test["parent_own"].astype(float)
    sf_p = test["parent"].astype(float)
    mine = (test["own"].astype(float) * (test["kind"] == PLAIN)).sum(1) / (test["kind"] == PLAIN).sum(1)

    tr_thr = tfj.extract_threats(thr_dll, x_tr)
    te_thr = tfj.extract_threats(thr_dll, test)
    tr_tsq = extract_tsq(tsq_dll, x_tr)
    te_tsq = extract_tsq(tsq_dll, test)

    def left(*terms):
        a = np.column_stack([np.ones(len(y_test)), *terms])
        c = np.linalg.lstsq(a[::2], y_test[::2], rcond=None)[0]
        return np.sqrt(np.mean((a[1::2] @ c - y_test[1::2]) ** 2))

    # Theoretical ceiling of SF19 parent + our 128 O(1) threats (linear)!
    print(f"CEILING CHECK -> SF19 parent: {left(sf_p):.1f} cp | SF19 + 128 O(1) thr (lin): {left(sf_p, te_thr):.1f} cp", flush=True)

    # Load pretrained F7 (KB8 H=96) and B1 (KB8 H=128) weights!
    f7_sd = torch.load(BIG / "models/F7_3bit_Rich2D_8lv_H96.pt", map_location="cpu", weights_only=False)
    f7_sd = f7_sd.get("state_dict", f7_sd)

    class JudgeV2B(nn.Module):
        def __init__(self, use_h36=True, frozen_h36=True, pre_f7=False, frozen_f7=True,
                     tsq_h=0, use_flags=True, use_threats=True, one=64, two=32):
            super().__init__()
            self.use_h36 = use_h36
            self.kb8_h = 96 if pre_f7 else 0
            self.tsq_h = tsq_h
            self.use_flags = use_flags
            self.use_threats = use_threats
            self.one, self.two = one, two
            if use_h36:
                old = Policy68kNet(16, 16)
                old.load_frozen_h36(tg.X1_ENVNET)
                self.w = nn.Parameter(old.h36_w0.clone())
                self.b = nn.Parameter(old.h36_b0.clone())
                self.w.requires_grad_(not frozen_h36)
                self.b.requires_grad_(not frozen_h36)
            if pre_f7:
                self.kb_emb = nn.Embedding(6913, 96, padding_idx=6912)
                self.kb_b = nn.Parameter(f7_sd["b0"].clone().float())
                with torch.no_grad():
                    self.kb_emb.weight.copy_(f7_sd["emb.weight"].float())
                    self.kb_emb.weight[6912].zero_()
                self.kb_emb.weight.requires_grad_(not frozen_f7)
                self.kb_b.requires_grad_(not frozen_f7)
            if tsq_h > 0:
                self.tsq_emb = nn.Embedding(3073, tsq_h, padding_idx=3072)
                self.tsq_b = nn.Parameter(torch.zeros(tsq_h))
                nn.init.normal_(self.tsq_emb.weight, 0, 0.05)
                with torch.no_grad():
                    self.tsq_emb.weight[3072].zero_()
            size = (224 if use_h36 else 0) + (2 * self.kb8_h) + tsq_h + (78 if use_flags else 0) + (128 if use_threats else 0)
            self.net = nn.Sequential(nn.Linear(size, one), nn.ReLU(), nn.Linear(one, two), nn.ReLU(), nn.Linear(two, 8))
            self.skip = nn.Linear(size, 8)
            self.scale = nn.Parameter(torch.tensor(1.0))

        def forward(self, b, thr, tsq):
            parts = []
            there = (b["us"] < 768)[..., None]
            if self.use_h36:
                for i in (b["us"], b["th"]):
                    parts.append(((self.w[i] * there).sum(1) + self.b).clamp(0, 1))
            if self.kb8_h > 0:
                ku = kb8_tbl[b["king"]][:, None]
                ek_sq = torch.where(b["stm"] == 0, b["bk"], b["wk"])
                ek_flip = torch.where(b["stm"] == 0, 56, 0) ^ torch.where((ek_sq & 7) >= 4, 7, 0)
                kt = kb8_tbl[(ek_sq ^ ek_flip).long()][:, None]
                for i, kb in ((b["us"], ku), (b["th"], kt)):
                    valid = i < 768
                    i_base = torch.where(valid, i, torch.full_like(i, 6912))
                    i_kb = torch.where(valid, 768 + kb * 768 + i, torch.full_like(i, 6912))
                    v = (self.kb_emb(i_base) + self.kb_emb(i_kb)).sum(1) + self.kb_b
                    parts.append(v.clamp(0, 1))
            if self.tsq_h > 0:
                parts.append((self.tsq_emb(tsq).sum(1) + self.tsq_b).clamp(0, 1))
            if self.use_flags:
                bits = ((b["fl"][..., None] >> torch.arange(13, device=device)) & 1).float()
                bits = bits * (b["kind"] > 0)[..., None]
                parts.append(torch.einsum("bmf,bmp->bpf", bits, F.one_hot(b["pt"], 6).float()).flatten(1) / 4.0)
            if self.use_threats:
                parts.append(thr)
            x = torch.cat(parts, 1)
            piece = b["us"] // 64
            side = torch.where(piece < 6, 1.0, -1.0) * (b["us"] < 768)
            material = (worth[piece.clamp(max=11) % 6] * side).sum(1) / 100.0
            out = (self.net(x) + self.skip(x)).gather(1, b["bkt"][:, None])[:, 0]
            return self.scale * material + out

    def make_batch(arr, idx):
        b = pilot.batch(arr[idx], device)
        b["stm"] = torch.tensor(arr["stm"][idx], device=device, dtype=torch.long)
        b["wk"] = torch.tensor(arr["wk"][idx], device=device, dtype=torch.long)
        b["bk"] = torch.tensor(arr["bk"][idx], device=device, dtype=torch.long)
        return b

    def level_y(b):
        plain = (b["kind"] == PLAIN).float()
        return (b["value"].clamp(-3000, 3000) * plain).sum(1) / plain.sum(1) / 100.0

    configs = [
        ("J5_PreF7_Frz_Thr", dict(use_h36=False, pre_f7=True, frozen_f7=True,  tsq_h=0,  one=64, two=32), 4),
        ("J6_PreF7_FT_Thr",  dict(use_h36=False, pre_f7=True, frozen_f7=False, tsq_h=0,  one=64, two=32), 4),
        ("J7_H36_Tsq32_Thr", dict(use_h36=True,  frozen_h36=True, pre_f7=False, tsq_h=32, one=64, two=32), 5),
        ("J8_PreF7_Tsq32",   dict(use_h36=False, pre_f7=True, frozen_f7=False, tsq_h=32, one=64, two=32), 5),
        ("J9_H36FT_Tsq32",   dict(use_h36=True,  frozen_h36=False, pre_f7=False, tsq_h=32, one=64, two=32), 5),
    ]
    for name, kw, epochs in configs:
        torch.manual_seed(1)
        net = JudgeV2B(**kw).to(device)
        opt = torch.optim.AdamW([v for v in net.parameters() if v.requires_grad], lr=2.5e-3, weight_decay=1e-3)
        rng, size, ts = np.random.default_rng(1), 4096, time.monotonic()
        steps, step = epochs * (len(x_tr) // size), 0
        for _ in range(epochs):
            order = rng.permutation(len(x_tr))
            for i in range(0, len(x_tr) - size + 1, size):
                step += 1
                f = step / steps
                lr = 2.5e-3 * f / 0.05 if f < 0.05 else 2e-5 + 1.24e-3 * (1 + math.cos(math.pi * (f - 0.05) / 0.95))
                for g in opt.param_groups:
                    g["lr"] = lr
                idx = np.sort(order[i:i + size])
                b = make_batch(x_tr, idx)
                thr = torch.from_numpy(tr_thr[idx]).to(device)
                tsq = torch.from_numpy(tr_tsq[idx]).to(device).long()
                loss = F.huber_loss(net(b, thr, tsq), level_y(b), delta=2.0)
                opt.zero_grad(set_to_none=True)
                loss.backward()
                opt.step()
        net.eval()
        preds = []
        with torch.no_grad():
            for i in range(0, len(test), 8192):
                idx = np.arange(i, min(i + 8192, len(test)))
                b = make_batch(test, idx)
                thr = torch.from_numpy(te_thr[idx]).to(device)
                tsq = torch.from_numpy(te_tsq[idx]).to(device).long()
                preds.append(net(b, thr, tsq).cpu().numpy() * 100.0)
        guess = np.concatenate(preds)
        rmse = float(left(guess))
        print(f"{name:22s} | {rmse:5.1f} cp | +H3.6_p: {left(guess, own):5.1f} cp | +SF_p: {left(guess, sf_p):5.1f} cp | {time.monotonic()-ts:4.0f}s", flush=True)
        gain = float(mine.std() / guess.std())
        offset = float(mine.mean() - gain * guess.mean())
        torch.save({"name": name, "kw": kw, "state": net.state_dict(), "rmse": rmse, "gain": gain, "offset": offset},
                   BIG / f"models/{name}.pt")
        export_fj2(net, gain, offset, BIG / f"models/{name}.fj2")


if __name__ == "__main__":
    main()
