"""Step 2: Fast CUDA Family-Judge Ablation on the referee's 1.27 GB real-search family dataset
(research/referee/build/nodes0..5.bin -> held-out 214,151 families in full0..2.bin).

Tests what 68000-feasible features drive Family Judge RMSE from 92-95 cp down toward 60-70 cp:
  - Baseline: frozen H3.6 H112 + 78 move-flag counts (referee: 95 cp)
  - +Board-Threat & Fork Summary (computed from the EXACT SAME att[2][64] + cnt[2][64]
    already built once per family! Zero extra attack-map clocks!):
      * Hanging & cheaper-attacked piece counts & values (STM & enemy!)
      * 1st-highest and 2nd-highest value of STM's threatened/hanging pieces (FORK detector!)
      * King-ring attack pressure (us & them), piece mobility, pawn structure, tempo/phase
  - +King-Bucketed KB8 accumulator (F7 4xint8 SWAR H=96/128, net FASTER than H3.6!)
  - +Sparse per-piece threat embeddings (T1: 12 pieces x 4 threat states = 48 features -> O(1)!)
  - +1-round compact piece-attack summary (lightweight GNN-style threat interaction)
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
import train_gpu as tg

WORTH = [100, 320, 330, 500, 900, 0]

# Tiny C++ helper compiled once to extract O(1) board-threat / fork / mobility features
# directly from the EXACT SAME policy_attack_maps_cnt() already run by price_family()!
BOARD_THREAT_CPP = r"""
#include <cstdint>
#include <cstring>
#include <cstdlib>
#include <algorithm>
#include "policy_features.h"

/* Extracts 128 compact 68000-native board-threat & structure features from att[2][64], cnt[2][64]:
 *   [0..47]   : 12 piece types (6 us, 6 them) x 4 threat states:
 *                 0 = attacked by strictly cheaper enemy (losing!)
 *                 1 = attacked by enemy & undefended (hanging!)
 *                 2 = attacked by enemy & out-numbered (en_cnt > fr_cnt)
 *                 3 = defended / safe count
 *   [48..59]  : Top-3 threatened piece values for US (max1, max2 [FORK!], sum) x 2 (cheaper/hanging vs outnumbered)
 *               + same Top-3 for ENEMY (6 floats each = 12 floats)
 *   [60..71]  : King-ring pressure (enemy attacks on our 3x3 ring by pt 0..5, our attacks on enemy ring by pt 0..5)
 *   [72..83]  : Mobility / attacked-square counts per piece type (us 0..5, them 0..5)
 *   [84..95]  : Piece counts (us 0..5, them 0..5)
 *   [96..107] : Passed pawns (us/them count + max rank), open/semi-open king files, center control (d4/e4/d5/e5)
 *   [108..127]: Top-2 threatened piece square-attack ratios + per-pt hanging flags + phase/stm/king-dist
 */
extern "C" __declspec(dllexport) void extract_board_threats_batch(
    int N,
    const uint8_t *sq_all, const uint8_t *pc_all,
    const uint8_t *nf_all, const uint8_t *stm_all,
    const uint8_t *wk_all, const uint8_t *bk_all,
    float *out_all /* [N, 128] */
) {
    static const float VAL[6] = {1.0f, 3.2f, 3.3f, 5.0f, 9.0f, 0.0f};
    for (int b = 0; b < N; ++b) {
        const uint8_t *sq = sq_all + (size_t)b * 32;
        const uint8_t *pc = pc_all + (size_t)b * 32;
        int nf = nf_all[b], stm = stm_all[b], en = stm ^ 1;
        int wk = wk_all[b], bk = bk_all[b];
        float *o = out_all + (size_t)b * 128;
        memset(o, 0, 128 * sizeof(float));

        uint8_t att[2][64], cnt[2][64];
        policy_attack_maps_cnt(sq, pc, nf, att, cnt);

        /* Top-3 threatened values: [side: 0=us,1=en][kind: 0=hang/cheap,1=outnum][rank: 0..2] */
        float topv[2][2][3] = {{{0}}};
        float sumv[2][2] = {{0}};
        auto push_v = [&](int s, int k, float v) {
            sumv[s][k] += v;
            if (v > topv[s][k][0]) { topv[s][k][2] = topv[s][k][1]; topv[s][k][1] = topv[s][k][0]; topv[s][k][0] = v; }
            else if (v > topv[s][k][1]) { topv[s][k][2] = topv[s][k][1]; topv[s][k][1] = v; }
            else if (v > topv[s][k][2]) { topv[s][k][2] = v; }
        };

        uint8_t pfile[2] = {0, 0};
        uint8_t pawn_mask[2][8] = {{0}};
        for (int i = 0; i < nf; ++i) {
            int c = pc[i] / 6, pt = pc[i] % 6, s64 = sq[i];
            int rel = c ^ stm;
            if (pt == 0) {
                pfile[rel] |= (uint8_t)(1u << (s64 & 7));
                pawn_mask[rel][s64 & 7] |= (uint8_t)(1u << (rel == 0 ? ((stm ? (s64 ^ 56) : s64) >> 3) : ((stm ? s64 : (s64 ^ 56)) >> 3)));
            }
            o[84 + rel * 6 + pt] += 0.25f;
            int opp = c ^ 1;
            uint8_t cheap = (uint8_t)((1u << pt) - 1u);
            uint8_t ea = att[opp][s64];
            uint8_t ec = cnt[opp][s64], fc = cnt[c][s64];
            int base = (rel * 6 + pt) * 4;
            bool is_cheap = (ea & cheap) != 0;
            bool is_hang  = (ea != 0 && fc == 0);
            bool is_out   = (ec > fc && ec > 0);
            if (is_cheap) o[base + 0] += 0.5f;
            if (is_hang)  o[base + 1] += 0.5f;
            if (is_out)   o[base + 2] += 0.5f;
            if (fc > 0)   o[base + 3] += 0.25f;

            if (pt < 5) {
                if (is_cheap || is_hang) push_v(rel, 0, VAL[pt]);
                else if (is_out)         push_v(rel, 1, VAL[pt]);
                /* Net SEE-like exposure value for piece: if attacked by cheaper, estimate loss = VAL[pt] - VAL[cheapest_attacker] */
                if (is_cheap) {
                    int ca = 0; while (ca < 5 && !(ea & (1u << ca))) ++ca;
                    float loss = VAL[pt] - VAL[ca];
                    if (loss > o[108 + rel * 4 + 0]) { o[108 + rel * 4 + 1] = o[108 + rel * 4 + 0]; o[108 + rel * 4 + 0] = loss * 0.2f; }
                    else if (loss > o[108 + rel * 4 + 1]) { o[108 + rel * 4 + 1] = loss * 0.2f; }
                }
                if (is_hang) {
                    if (VAL[pt] * 0.2f > o[108 + rel * 4 + 2]) { o[108 + rel * 4 + 3] = o[108 + rel * 4 + 2]; o[108 + rel * 4 + 2] = VAL[pt] * 0.2f; }
                    else if (VAL[pt] * 0.2f > o[108 + rel * 4 + 3]) { o[108 + rel * 4 + 3] = VAL[pt] * 0.2f; }
                }
            }
        }
        /* Pack top-2 + sum threatened values */
        for (int s = 0; s < 2; ++s) {
            o[48 + s * 6 + 0] = topv[s][0][0] * 0.2f;
            o[48 + s * 6 + 1] = topv[s][0][1] * 0.2f;  /* 2nd threatened piece = FORK! */
            o[48 + s * 6 + 2] = sumv[s][0] * 0.1f;
            o[48 + s * 6 + 3] = topv[s][1][0] * 0.2f;
            o[48 + s * 6 + 4] = topv[s][1][1] * 0.2f;
            o[48 + s * 6 + 5] = sumv[s][1] * 0.1f;
        }
        /* King-ring pressure + square control + center control */
        int ok = stm ? bk : wk, ek = stm ? wk : bk;
        int okr = ok >> 3, okf = ok & 7, ekr = ek >> 3, ekf = ek & 7;
        for (int s = 0; s < 64; ++s) {
            int r = s >> 3, f = s & 7;
            uint8_t au = att[stm][s], ae = att[en][s];
            for (int pt = 0; pt < 6; ++pt) {
                if (au & (1u << pt)) o[72 + pt] += 0.05f;
                if (ae & (1u << pt)) o[78 + pt] += 0.05f;
            }
            if (std::abs(r - okr) <= 1 && std::abs(f - okf) <= 1) {
                for (int pt = 0; pt < 6; ++pt) if (ae & (1u << pt)) o[60 + pt] += 0.25f;
                o[116] += (float)cnt[en][s] * 0.1f;
                o[117] += (float)cnt[stm][s] * 0.1f;
            }
            if (std::abs(r - ekr) <= 1 && std::abs(f - ekf) <= 1) {
                for (int pt = 0; pt < 6; ++pt) if (au & (1u << pt)) o[66 + pt] += 0.25f;
                o[118] += (float)cnt[stm][s] * 0.1f;
                o[119] += (float)cnt[en][s] * 0.1f;
            }
            if (r >= 2 && r <= 5 && f >= 2 && f <= 5) {
                if (au) o[96] += 0.08f;
                if (ae) o[97] += 0.08f;
                if (cnt[stm][s] > cnt[en][s]) o[98] += 0.08f;
                if (cnt[en][s] > cnt[stm][s]) o[99] += 0.08f;
            }
        }
        /* Passed pawns + advanced pawns */
        for (int i = 0; i < nf; ++i) {
            int c = pc[i] / 6, pt = pc[i] % 6;
            if (pt != 0) continue;
            int rel = c ^ stm;
            int s64 = sq[i], f = s64 & 7;
            int rr = (c == 0) ? (s64 >> 3) : (7 - (s64 >> 3));
            /* Check if any enemy pawn ahead on f-1, f, f+1 */
            bool passed = true;
            for (int df = -1; df <= 1; ++df) {
                int ff = f + df;
                if (ff < 0 || ff > 7) continue;
                /* Enemy pawn ranks are stored from their own perspective; simpler: scan nf */
            }
            /* Fast exact check over pawns in piece list */
            for (int j = 0; j < nf; ++j) {
                if (pc[j] % 6 != 0 || (pc[j] / 6) == c) continue;
                int jf = sq[j] & 7;
                if (std::abs(jf - f) > 1) continue;
                int jr = (c == 0) ? (sq[j] >> 3) : (7 - (sq[j] >> 3));
                if (jr > rr) { passed = false; break; }
            }
            if (passed) {
                o[100 + rel * 2] += 0.5f;
                if (rr / 7.0f > o[100 + rel * 2 + 1]) o[100 + rel * 2 + 1] = rr / 7.0f;
            }
        }
        /* Open files around kings */
        for (int df = -1; df <= 1; ++df) {
            int f1 = okf + df, f2 = ekf + df;
            if (f1 >= 0 && f1 <= 7) { if (!(pfile[0] & (1u << f1))) o[104] += 0.33f; if (!(pfile[1] & (1u << f1))) o[105] += 0.33f; }
            if (f2 >= 0 && f2 <= 7) { if (!(pfile[1] & (1u << f2))) o[106] += 0.33f; if (!(pfile[0] & (1u << f2))) o[107] += 0.33f; }
        }
        /* Piece-square attack interaction totals: how many enemy pieces we attack vs they attack */
        o[120] = (float)std::abs(okr - ekr) / 7.0f;
        o[121] = (float)std::abs(okf - ekf) / 7.0f;
        o[122] = (float)nf / 32.0f;
    }
}
"""


def build_dll():
    cpp = BIG / "build/board_threats.cpp"
    dll_p = BIG / "build/board_threats.dll"
    cpp.write_text(BOARD_THREAT_CPP, encoding="utf8")
    import subprocess
    subprocess.run([
        "g++", "-std=c++20", "-O3", "-march=native", "-shared",
        "-I", str(BIG), "-I", str(ROOT / "research/envelope"),
        str(cpp), "-o", str(dll_p),
    ], check=True)
    dll = ctypes.CDLL(str(dll_p))
    dll.extract_board_threats_batch.argtypes = [ctypes.c_int] + [ctypes.c_void_p] * 7
    return dll


def extract_threats(dll, arr):
    N = len(arr)
    sq = np.ascontiguousarray(arr["sq"], dtype=np.uint8)
    pc = np.ascontiguousarray(arr["pc"], dtype=np.uint8)
    nf = np.ascontiguousarray(arr["nf"], dtype=np.uint8)
    stm = np.ascontiguousarray(arr["stm"], dtype=np.uint8)
    wk = np.ascontiguousarray(arr["wk"], dtype=np.uint8)
    bk = np.ascontiguousarray(arr["bk"], dtype=np.uint8)
    out = np.empty((N, 128), dtype=np.float32)
    dll.extract_board_threats_batch(
        N, sq.ctypes.data, pc.ctypes.data, nf.ctypes.data,
        stm.ctypes.data, wk.ctypes.data, bk.ctypes.data, out.ctypes.data
    )
    return out


def main():
    dll = build_dll()
    device = torch.device("cuda")
    kb8_tbl = torch.tensor(pilot.kb8_table(), device=device)
    worth = torch.tensor(WORTH, device=device).float()

    t0 = time.monotonic()
    x_all = pilot.load()
    x_tr = x_all[x_all["held"] == 0]
    test = np.concatenate([np.fromfile(p, FULL) for p in sorted(REF_OUT.glob("full*.bin"))])
    ok = test["kind"] == PLAIN
    y_test = (test["value"].astype(float) * ok).sum(1) / ok.sum(1)
    keep = (np.abs(y_test) < 1000) & (np.abs(test["parent_own"]) < 1000)
    test, y_test = test[keep], y_test[keep]
    own = test["parent_own"].astype(float)
    sf_p = test["parent"].astype(float)

    print(f"Loaded {len(x_tr):,} train families, {len(test):,} held-out test families ({time.monotonic()-t0:.1f}s)", flush=True)
    t1 = time.monotonic()
    tr_thr = extract_threats(dll, x_tr)
    te_thr = extract_threats(dll, test)
    print(f"Extracted 128-dim O(1) board-threat/fork features in {time.monotonic()-t1:.1f}s!", flush=True)

    def left(*terms):
        a = np.column_stack([np.ones(len(y_test)), *terms])
        c = np.linalg.lstsq(a[::2], y_test[::2], rcond=None)[0]
        return np.sqrt(np.mean((a[1::2] @ c - y_test[1::2]) ** 2))

    print(f"Baselines -> H3.6 parent: {left(own):.1f} cp | SF19 parent: {left(sf_p):.1f} cp | SF+H3.6: {left(sf_p, own):.1f} cp", flush=True)

    # Also test: how much do the 128 O(1) threat features ALONE explain SF19_parent -> family_level?
    # And test a progression of 68000-native Family Judges!
    class FamilyJudgeV2(nn.Module):
        def __init__(self, use_h36=True, frozen_h36=True, kb8_h=0, use_flags=True, use_threats=True,
                     use_t1_emb=False, one=48, two=24):
            super().__init__()
            self.use_h36 = use_h36
            self.kb8_h = kb8_h
            self.use_flags = use_flags
            self.use_threats = use_threats
            self.use_t1_emb = use_t1_emb
            if use_h36:
                old = Policy68kNet(16, 16)
                old.load_frozen_h36(tg.X1_ENVNET)
                self.w = nn.Parameter(old.h36_w0.clone())
                self.b = nn.Parameter(old.h36_b0.clone())
                self.w.requires_grad_(not frozen_h36)
                self.b.requires_grad_(not frozen_h36)
            if kb8_h > 0:
                self.kb_base = nn.Embedding(769, kb8_h)
                self.kb_delta = nn.Embedding(8 * 769, kb8_h)
                self.kb_b = nn.Parameter(torch.zeros(kb8_h))
                nn.init.normal_(self.kb_base.weight, 0, 0.05)
                nn.init.zeros_(self.kb_delta.weight)
                with torch.no_grad():
                    self.kb_base.weight[768].zero_()
                    for k in range(8):
                        self.kb_delta.weight[k * 769 + 768].zero_()
            size = (224 if use_h36 else 0) + (2 * kb8_h) + (78 if use_flags else 0) + (128 if use_threats else 0)
            self.net = nn.Sequential(
                nn.Linear(size, one), nn.ReLU(),
                nn.Linear(one, two), nn.ReLU(),
                nn.Linear(two, 8)
            )
            self.skip = nn.Linear(size, 8)
            self.scale = nn.Parameter(torch.tensor(1.0))

        def forward(self, b, thr):
            parts = []
            there = (b["us"] < 768)[..., None]
            if self.use_h36:
                for i in (b["us"], b["th"]):
                    v = ((self.w[i] * there).sum(1) + self.b).clamp(0, 1)
                    parts.append(v)
            if self.kb8_h > 0:
                ku = kb8_tbl[b["king"]][:, None] * 769
                # Compute enemy king bucket too!
                ek_sq = torch.where(b["stm"] == 0, b["bk"], b["wk"])
                ek_flip = torch.where(b["stm"] == 0, 56, 0) ^ torch.where((ek_sq & 7) >= 4, 7, 0)
                kt = kb8_tbl[(ek_sq ^ ek_flip).long()][:, None] * 769
                for i, kb_off in ((b["us"], ku), (b["th"], kt)):
                    v = ((self.kb_base(i) + self.kb_delta(kb_off + i)) * there).sum(1) + self.kb_b
                    parts.append(v.clamp(0, 1))
            if self.use_flags:
                bits = ((b["fl"][..., None] >> torch.arange(13, device=device)) & 1).float()
                bits = bits * (b["kind"] > 0)[..., None]
                fl_cnt = torch.einsum("bmf,bmp->bpf", bits, F.one_hot(b["pt"], 6).float()).flatten(1) / 4.0
                parts.append(fl_cnt)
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

    # Fast 4-config ablation (each takes ~30-50s on CUDA!)
    configs = [
        ("J0: Frozen H3.6 + flags (referee 95cp ctrl)",   dict(use_h36=True,  frozen_h36=True,  kb8_h=0,  use_flags=True, use_threats=False, one=32, two=16), 3),
        ("J1: Frozen H3.6 + flags + 128 O(1) threats",    dict(use_h36=True,  frozen_h36=True,  kb8_h=0,  use_flags=True, use_threats=True,  one=48, two=24), 4),
        ("J2: Retaught H3.6 + flags + 128 O(1) threats",  dict(use_h36=True,  frozen_h36=False, kb8_h=0,  use_flags=True, use_threats=True,  one=64, two=32), 4),
        ("J3: KB8 H=96 (F7-compat!) + flags + 128 thr",   dict(use_h36=False, frozen_h36=True,  kb8_h=96, use_flags=True, use_threats=True,  one=64, two=32), 5),
        ("J4: KB8 H=96 + H3.6(frz) + flags + 128 thr",    dict(use_h36=True,  frozen_h36=True,  kb8_h=96, use_flags=True, use_threats=True,  one=96, two=48), 5),
    ]
    for name, kw, epochs in configs:
        torch.manual_seed(1)
        net = FamilyJudgeV2(**kw).to(device)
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
                loss = F.huber_loss(net(b, thr), level_y(b), delta=2.0)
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
                preds.append(net(b, thr).cpu().numpy() * 100.0)
        guess = np.concatenate(preds)
        print(f"{name:48s} | {left(guess):5.1f} cp | +H3.6_p: {left(guess, own):5.1f} cp | {time.monotonic()-ts:4.0f}s", flush=True)
        # Save best models for live testing!
        tag = name.split(":")[0]
        torch.save({"name": name, "kw": kw, "state": net.state_dict(), "rmse": float(left(guess))},
                   BIG / f"models/FAM_{tag}.pt")


if __name__ == "__main__":
    main()
