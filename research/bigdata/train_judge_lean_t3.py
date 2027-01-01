"""Test ultra-lean ZERO-L2/L3 Single-Head Family Judges (cutting 17,400 clk/family off J10!):
  - J5_16_8:     Frozen F7 (KB8 H=96) + 128 thr + 78 fl -> tiny 16->8 head (only 7,528 clk -> 1.142x total with F7!)
  - J11_T3_16_8: Frozen F7 (KB8 H=96) + Frozen M4 T3 (H_tac=48, 5,431 clk!) + 128 thr + 78 fl -> 16->8 head (1.190x!)
  - J11_T3_32_16:Same with 32->16 head!
  - J11_T3_Lin:  Linear/8-bucket skip ONLY on F7 + M4 T3 + 128 thr + 78 fl (ONLY ~3,500 clk head -> ~1.13x!)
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

T3_CPP = r"""
#include <cmath>
#include <cstdint>
#include <cstring>
#include <omp.h>
#include "big_arch.h"
#include "big_features.h"

static BigNetC g_m4;
extern "C" __declspec(dllexport) int t3_load(const char *path) { return g_m4.load(path) ? 1 : 0; }
extern "C" __declspec(dllexport) void t3_batch(
    int N,
    const uint8_t *sq_all, const uint8_t *pc_all, const uint8_t *nf_all,
    const uint8_t *stm_all, const uint8_t *wk_all, const uint8_t *bk_all,
    float *out_all /* [N, 96]: au_tac(48) + at_tac(48) */
) {
    const int Ht = g_m4.H_tac;
    #pragma omp parallel for schedule(static)
    for (int idx = 0; idx < N; ++idx) {
        const uint8_t *sq = sq_all + (size_t)idx * 32;
        const uint8_t *pc = pc_all + (size_t)idx * 32;
        int nf = nf_all[idx], side = stm_all[idx], wk = wk_all[idx], bk = bk_all[idx];
        uint8_t att[2][64];
        env_attack_maps(sq, pc, nf, att);
        int32_t us[160], th[160];
        int nu = big_extract_view(g_m4.feat_mode, side, sq, pc, nf, wk, bk, att, us, 160);
        int nt = big_extract_view(g_m4.feat_mode, side ^ 1, sq, pc, nf, wk, bk, att, th, 160);
        float *au = out_all + (size_t)idx * 96;
        float *at = au + 48;
        memcpy(au, g_m4.b0_tac.data(), (size_t)Ht * sizeof(float));
        memcpy(at, g_m4.b0_tac.data(), (size_t)Ht * sizeof(float));
        for (int i = 0; i < nu; ++i) if (us[i] >= g_m4.feat_dim) {
            const float *r = g_m4.w0_tac.data() + (size_t)(us[i] - g_m4.feat_dim) * Ht;
            for (int j = 0; j < Ht; ++j) au[j] += r[j];
        }
        for (int i = 0; i < nt; ++i) if (th[i] >= g_m4.feat_dim) {
            const float *r = g_m4.w0_tac.data() + (size_t)(th[i] - g_m4.feat_dim) * Ht;
            for (int j = 0; j < Ht; ++j) at[j] += r[j];
        }
        for (int j = 0; j < Ht; ++j) {
            au[j] = big_q3(au[j]);
            at[j] = big_q3(at[j]);
        }
    }
}
"""


def main():
    cpp = BIG / "build/t3_feat.cpp"
    dll_p = BIG / "build/t3_feat.dll"
    cpp.write_text(T3_CPP, encoding="utf8")
    subprocess.run([
        "g++", "-std=c++20", "-O3", "-march=native", "-ffast-math", "-fopenmp", "-shared",
        "-I", str(BIG), "-I", str(ROOT / "research/envelope"),
        str(cpp), "-o", str(dll_p),
    ], check=True)
    t3_dll = ctypes.CDLL(str(dll_p))
    t3_dll.t3_load.argtypes = [ctypes.c_char_p]
    t3_dll.t3_batch.argtypes = [ctypes.c_int] + [ctypes.c_void_p] * 7
    assert t3_dll.t3_load(str(BIG / "models/M4_tcal.bignet").encode())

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

    t0 = time.monotonic()
    def get_t3(arr):
        N = len(arr)
        args = [np.ascontiguousarray(arr[k], dtype=np.uint8) for k in ("sq","pc","nf","stm","wk","bk")]
        out = np.empty((N, 96), dtype=np.float32)
        t3_dll.t3_batch(N, *(a.ctypes.data for a in args), out.ctypes.data)
        return out

    tr_t3 = get_t3(x_tr); te_t3 = get_t3(test)
    tr_thr = tfj.extract_threats(thr_dll, x_tr); te_thr = tfj.extract_threats(thr_dll, test)
    print(f"Extracted M4 T3(96) + O(1) threats(128) in {time.monotonic()-t0:.1f}s | T3 sparsity={(te_t3>0).mean()*100:.1f}%", flush=True)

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

    def level_y(b):
        plain = (b["kind"] == PLAIN).float()
        return (b["value"].clamp(-3000, 3000) * plain).sum(1) / plain.sum(1) / 100.0

    def left(*terms):
        a = np.column_stack([np.ones(len(y_test)), *terms])
        c = np.linalg.lstsq(a[::2], y_test[::2], rcond=None)[0]
        return np.sqrt(np.mean((a[1::2] @ c - y_test[1::2]) ** 2))

    class LeanJudge(nn.Module):
        def __init__(self, use_t3, one, two):
            super().__init__()
            self.use_t3 = use_t3
            self.one = one
            D = 192 + (96 if use_t3 else 0) + 78 + 128
            self.net = nn.Sequential(nn.Linear(D, one), nn.ReLU(), nn.Linear(one, two), nn.ReLU(), nn.Linear(two, 8)) if one > 0 else None
            self.skip = nn.Linear(D, 8)
            self.scale = nn.Parameter(torch.tensor(1.0))

        def forward(self, b, thr, t3):
            ku = kb8_tbl[b["king"]][:, None]
            ek_sq = torch.where(b["stm"] == 0, b["bk"], b["wk"])
            ek_flip = torch.where(b["stm"] == 0, 56, 0) ^ torch.where((ek_sq & 7) >= 4, 7, 0)
            kt = kb8_tbl[(ek_sq ^ ek_flip).long()][:, None]
            views = []
            for i, kb in ((b["us"], ku), (b["th"], kt)):
                valid = i < 768
                ib = torch.where(valid, i, torch.full_like(i, 6912))
                ik = torch.where(valid, 768 + kb * 768 + i, torch.full_like(i, 6912))
                views.append(((f7_emb(ib) + f7_emb(ik)).sum(1) + f7_b).clamp(0, 1))
            bits = ((b["fl"][..., None] >> torch.arange(13, device=device)) & 1).float() * (b["kind"] > 0)[..., None]
            fl78 = torch.einsum("bmf,bmp->bpf", bits, F.one_hot(b["pt"], 6).float()).flatten(1) / 4.0
            parts = [*views] + ([t3] if self.use_t3 else []) + [fl78, thr]
            x = torch.cat(parts, 1)
            piece = b["us"] // 64
            side = torch.where(piece < 6, 1.0, -1.0) * (b["us"] < 768)
            material = (worth[piece.clamp(max=11) % 6] * side).sum(1) / 100.0
            out = self.skip(x) if self.net is None else (self.net(x) + self.skip(x))
            return self.scale * material + out.gather(1, b["bkt"][:, None])[:, 0]

    for label, use_t3, one, two in [
        ("J5_16_8 (F7+thr+fl -> 16->8, ~1.14x!)",          False, 16, 8),
        ("J11_Lin (F7+M4T3+thr+fl -> LINEAR, ~1.13x!)",    True,   0, 0),
        ("J11_16_8 (F7+M4T3+thr+fl -> 16->8, ~1.19x!)",    True,  16, 8),
        ("J11_32_16 (F7+M4T3+thr+fl -> 32->16, ~1.25x!)",  True,  32, 16),
    ]:
        torch.manual_seed(1)
        net = LeanJudge(use_t3, one, two).to(device)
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
                b = make_batch(x_tr, idx)
                thr = torch.from_numpy(tr_thr[idx]).to(device)
                t3 = torch.from_numpy(tr_t3[idx]).to(device)
                loss = F.huber_loss(net(b, thr, t3), level_y(b), delta=2.0)
                opt.zero_grad(set_to_none=True); loss.backward(); opt.step()
        net.eval()
        preds = []
        with torch.no_grad():
            for i in range(0, len(test), 8192):
                idx = np.arange(i, min(i + 8192, len(test)))
                b = make_batch(test, idx)
                preds.append(net(b, torch.from_numpy(te_thr[idx]).to(device), torch.from_numpy(te_t3[idx]).to(device)).cpu().numpy() * 100.0)
        guess = np.concatenate(preds)
        print(f"{label:48s} | {left(guess):5.1f} cp | {time.monotonic()-ts:4.0f}s", flush=True)


if __name__ == "__main__":
    main()
