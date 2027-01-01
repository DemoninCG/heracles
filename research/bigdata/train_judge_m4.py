"""Step 2C: Test Pretrained M4_V3_SF60 (KB8+T3, 120M pos) and G3_Hybrid_KB8_GNN_R3 (60M pos)
as frozen backbones for the Family Judge (with 128 O(1) board threats + 78 move flags)!

Extracts M4's exact [val, l2_act(32), l3_act(24)] (57 floats) and G3's exact [val, l2_act, l3_act]
via fast C++ OpenMP over all 2.17M train + 214k test families (~20s!), then trains compact
nonlinear Family Judges on GPU in ~30s each!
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

M4_FEAT_CPP = r"""
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <omp.h>
#include "big_arch.h"
#include "big_features.h"

static BigNetC g_m4;

extern "C" __declspec(dllexport) int m4_feat_load(const char *path) {
    return g_m4.load(path) ? 1 : 0;
}

/* Extracts 60 compact features from M4_V3_SF60:
 *   [0]     : calibrated M4 score / 100
 *   [1]     : linear skip score / 100
 *   [2..33] : L2 activations (32 floats, clamped 0..1)
 *   [34..57]: L3 activations (24 floats, clamped 0..1)
 *   [58..59]: bkt/7, mat_stm/100
 */
extern "C" __declspec(dllexport) void m4_feat_batch(
    int N,
    const uint8_t *sq_all, const uint8_t *pc_all, const uint8_t *nf_all,
    const uint8_t *stm_all, const uint8_t *wk_all, const uint8_t *bk_all, const uint8_t *bkt_all,
    float *out_all /* [N, 60] */
) {
    static const int W[6] = {100, 320, 330, 500, 900, 0};
    const int H = g_m4.H, Ht = g_m4.H_tac, Htot = H + Ht, l2 = g_m4.l2_dim, l3 = g_m4.l3_dim;
    #pragma omp parallel for schedule(static)
    for (int idx = 0; idx < N; ++idx) {
        const uint8_t *sq = sq_all + (size_t)idx * 32;
        const uint8_t *pc = pc_all + (size_t)idx * 32;
        int nf = nf_all[idx], side = stm_all[idx], wk = wk_all[idx], bk = bk_all[idx], bkt = bkt_all[idx];
        int mat_w = 0;
        for (int j = 0; j < nf; ++j) mat_w += (pc[j] < 6 ? 1 : -1) * W[pc[j] % 6];
        float mat_stm = (float)(side ? -mat_w : mat_w);

        uint8_t att[2][64];
        env_attack_maps(sq, pc, nf, att);
        int32_t us[160], th[160];
        int nu = big_extract_view(g_m4.feat_mode, side, sq, pc, nf, wk, bk, att, us, 160);
        int nt = big_extract_view(g_m4.feat_mode, side ^ 1, sq, pc, nf, wk, bk, att, th, 160);

        float au[256], at[256];
        memcpy(au, g_m4.b0.data(), (size_t)H * sizeof(float));
        memcpy(at, g_m4.b0.data(), (size_t)H * sizeof(float));
        memcpy(au + H, g_m4.b0_tac.data(), (size_t)Ht * sizeof(float));
        memcpy(at + H, g_m4.b0_tac.data(), (size_t)Ht * sizeof(float));

        for (int i = 0; i < nu; ++i) {
            int f = us[i];
            if (f < g_m4.feat_dim) {
                const float *r = g_m4.w0.data() + (size_t)f * H;
                for (int j = 0; j < H; ++j) au[j] += r[j];
            } else {
                const float *r = g_m4.w0_tac.data() + (size_t)(f - g_m4.feat_dim) * Ht;
                for (int j = 0; j < Ht; ++j) au[H + j] += r[j];
            }
        }
        for (int i = 0; i < nt; ++i) {
            int f = th[i];
            if (f < g_m4.feat_dim) {
                const float *r = g_m4.w0.data() + (size_t)f * H;
                for (int j = 0; j < H; ++j) at[j] += r[j];
            } else {
                const float *r = g_m4.w0_tac.data() + (size_t)(f - g_m4.feat_dim) * Ht;
                for (int j = 0; j < Ht; ++j) at[H + j] += r[j];
            }
        }
        for (int j = 0; j < Htot; ++j) {
            au[j] = g_m4.qat_l1 ? big_q3(au[j]) : (au[j] < 0 ? 0 : (au[j] > 1 ? 1 : au[j]));
            at[j] = g_m4.qat_l1 ? big_q3(at[j]) : (at[j] < 0 ? 0 : (at[j] > 1 ? 1 : at[j]));
        }
        /* Linear skip */
        const size_t ob = (size_t)bkt * 2 * Htot;
        float lin = g_m4.b1[bkt];
        for (int j = 0; j < Htot; ++j) {
            float xu = au[j], xt = at[j];
            float hu = xu > 0.5f ? xu - 0.5f : 0.0f, ht = xt > 0.5f ? xt - 0.5f : 0.0f;
            lin += xu * xu * g_m4.w1[ob + j] + xu * g_m4.u1[ob + j] + hu * hu * g_m4.h1[ob + j];
            lin += xt * xt * g_m4.w1[ob + Htot + j] + xt * g_m4.u1[ob + Htot + j] + ht * ht * g_m4.h1[ob + Htot + j];
        }
        /* L2 (8-bucket) */
        int l2_in = 2 * Htot;
        float h2[64];
        const float *w2b = g_m4.w2.data() + (size_t)bkt * l2_in * l2;
        const float *b2b = g_m4.b2.data() + (size_t)bkt * l2;
        for (int k = 0; k < l2; ++k) h2[k] = b2b[k];
        for (int j = 0; j < Htot; ++j) {
            float x = au[j]; if (x == 0.0f) continue;
            const float *r = w2b + (size_t)j * l2;
            for (int k = 0; k < l2; ++k) h2[k] += x * r[k];
        }
        for (int j = 0; j < Htot; ++j) {
            float x = at[j]; if (x == 0.0f) continue;
            const float *r = w2b + (size_t)(Htot + j) * l2;
            for (int k = 0; k < l2; ++k) h2[k] += x * r[k];
        }
        for (int k = 0; k < l2; ++k) h2[k] = h2[k] < 0 ? 0 : (h2[k] > 1 ? 1 : h2[k]);
        /* L3 (8-bucket) */
        float h3[64];
        const float *w3b = g_m4.w3.data() + (size_t)bkt * (2 * l2) * l3;
        const float *b3b = g_m4.b3.data() + (size_t)bkt * l3;
        for (int k = 0; k < l3; ++k) h3[k] = b3b[k];
        for (int j = 0; j < l2; ++j) {
            float x1 = h2[j], x2 = x1 * x1;
            const float *r1 = w3b + (size_t)j * l3;
            const float *r2 = w3b + (size_t)(l2 + j) * l3;
            for (int k = 0; k < l3; ++k) h3[k] += x1 * r1[k] + x2 * r2[k];
        }
        for (int k = 0; k < l3; ++k) h3[k] = h3[k] < 0 ? 0 : (h3[k] > 1 ? 1 : h3[k]);
        const float *w3o = g_m4.w3_out.data() + (size_t)bkt * 2 * l3;
        float nl = 0.0f;
        for (int k = 0; k < l3; ++k) nl += h3[k] * w3o[k] + h3[k] * h3[k] * w3o[l3 + k];
        float raw_cp = (lin + nl) * BIG_SCALE;
        float cal_cp = g_m4.cal_gain[bkt] * raw_cp + g_m4.cal_tempo[bkt];

        float *o = out_all + (size_t)idx * 60;
        o[0] = cal_cp * 0.01f;
        o[1] = lin * 4.0f;
        for (int k = 0; k < 32; ++k) o[2 + k] = (k < l2) ? h2[k] : 0.0f;
        for (int k = 0; k < 24; ++k) o[34 + k] = (k < l3) ? h3[k] : 0.0f;
        o[58] = bkt / 7.0f;
        o[59] = mat_stm * 0.01f;
    }
}
"""


def main():
    cpp = BIG / "build/m4_feat.cpp"
    dll_p = BIG / "build/m4_feat.dll"
    cpp.write_text(M4_FEAT_CPP, encoding="utf8")
    subprocess.run([
        "g++", "-std=c++20", "-O3", "-march=native", "-ffast-math", "-fopenmp", "-shared",
        "-I", str(BIG), "-I", str(ROOT / "research/envelope"),
        str(cpp), "-o", str(dll_p),
    ], check=True)
    m4_dll = ctypes.CDLL(str(dll_p))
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
    own = test["parent_own"].astype(float)
    sf_p = test["parent"].astype(float)

    t0 = time.monotonic()
    def get_m4(arr):
        N = len(arr)
        args = [np.ascontiguousarray(arr[k], dtype=np.uint8) for k in ("sq","pc","nf","stm","wk","bk","bkt")]
        out = np.empty((N, 60), dtype=np.float32)
        m4_dll.m4_feat_batch(N, *(a.ctypes.data for a in args), out.ctypes.data)
        return out

    tr_m4 = get_m4(x_tr)
    te_m4 = get_m4(test)
    tr_thr = tfj.extract_threats(thr_dll, x_tr)
    te_thr = tfj.extract_threats(thr_dll, test)
    print(f"Extracted M4(60) + O(1) threats(128) on 2.38M families in {time.monotonic()-t0:.1f}s!", flush=True)

    # Precompute 78 move-flag counts on CPU in numpy (fast!)
    def get_fl78(arr):
        N = len(arr)
        fl = arr["fl"]     # [N, 48] u2
        pt = arr["pt"]     # [N, 48] u1
        mk = (arr["kind"] > 0)
        out = np.zeros((N, 78), dtype=np.float32)
        for p in range(6):
            mp = mk & (pt == p)
            for j in range(13):
                out[:, p * 13 + j] = (mp & (((fl >> j) & 1) != 0)).sum(axis=1) * 0.25
        return out

    tr_fl = get_fl78(x_tr)
    te_fl = get_fl78(test)
    # Target y for train
    ok_tr = (x_tr["kind"] == PLAIN)
    y_tr = ((np.clip(x_tr["value"], -3000, 3000).astype(np.float32) * ok_tr).sum(1) / ok_tr.sum(1) / 100.0).astype(np.float32)

    X_tr = np.concatenate([tr_m4, tr_thr, tr_fl], axis=1)   # 60 + 128 + 78 = 266 dims!
    X_te = np.concatenate([te_m4, te_thr, te_fl], axis=1)
    bkt_tr = torch.from_numpy(x_tr["bkt"].astype(np.int64))
    bkt_te = torch.from_numpy(test["bkt"].astype(np.int64))

    def left(*terms):
        a = np.column_stack([np.ones(len(y_test)), *terms])
        c = np.linalg.lstsq(a[::2], y_test[::2], rcond=None)[0]
        return np.sqrt(np.mean((a[1::2] @ c - y_test[1::2]) ** 2))

    # Train compact 68k-feasible MLP on M4(60) + O(1) threats(128) + flags(78)!
    for label, cols, h1, h2 in [
        ("J10a: M4_scalar(1) + 128 thr + 78 fl (tiny!)", [0] + list(range(58, 266)), 64, 32),
        ("J10b: M4_full(60)  + 128 thr + 78 fl (64->32)", list(range(266)), 64, 32),
        ("J10c: M4_full(60)  + 128 thr + 78 fl (128->64)", list(range(266)), 128, 64),
    ]:
        torch.manual_seed(1)
        D = len(cols)
        Xt = torch.from_numpy(X_tr[:, cols])
        Xv = torch.from_numpy(X_te[:, cols]).to(device)
        yt = torch.from_numpy(y_tr)
        bt = bkt_tr
        bv = bkt_te.to(device)

        class Head(nn.Module):
            def __init__(self):
                super().__init__()
                self.net = nn.Sequential(nn.Linear(D, h1), nn.ReLU(), nn.Linear(h1, h2), nn.ReLU(), nn.Linear(h2, 8))
                self.skip = nn.Linear(D, 8)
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
        print(f"{label:48s} | {left(guess):5.1f} cp | +H3.6_p: {left(guess, own):5.1f} cp | +SF_p: {left(guess, sf_p):5.1f} cp | {time.monotonic()-ts:4.1f}s", flush=True)


if __name__ == "__main__":
    main()
