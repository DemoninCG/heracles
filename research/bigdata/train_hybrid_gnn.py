"""Flagship Novel 68000-Native Architecture: HybridKB8GNN
  - Stream 1: Incremental Dual-Perspective KB8 -> H_pos=128 Positional Accumulator (warm-started from x1.net!)
  - Stream 2: 2-Round 8-Relation Piece-Attack Graph Neural Network (D=20, R=2 on 77.7-edge visibility/ graph!)
  - Joint Head: 8-Bucket Phase-Specialized L2(32) -> L3(16) + Per-Piece Dynamic Value + Linear Skip,
                with 3-bit QAT baked in!

Fits in ~650 KiB floppy / ~1.95 MiB RAM; modeled 68000 cost: ~1.44x MAIN-ONLY / ~1.24x MAING-GATED.
"""
import argparse
import ctypes
import math
import queue
import threading
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

import eval_trees as et
import train_gpu as tg
import train_gnn as gn

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"
HDLL_PATH = BIG / "build/hybrid_loader.dll"
T80_PATH = BIG / "data/test80-2022-08-aug-16tb7p.v6-dd.min.binpack"
ST_PATH = BIG / "data/sf-searchtree-000.v6.binpack"


def get_hdll():
    dll = ctypes.CDLL(str(HDLL_PATH))
    dll.hmix_create.argtypes = [ctypes.c_size_t, ctypes.c_uint64]
    dll.hmix_create.restype = ctypes.c_void_p
    dll.hmix_add_stream.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int,
        ctypes.c_float, ctypes.c_int, ctypes.c_int,
    ]
    dll.hmix_prefill.argtypes = [ctypes.c_void_p]
    dll.hmix_next_batch.argtypes = [ctypes.c_void_p, ctypes.c_int] + [ctypes.c_void_p] * 12
    dll.hmix_next_batch.restype = ctypes.c_int
    dll.hmix_destroy.argtypes = [ctypes.c_void_p]
    dll.extract_hybrid.argtypes = [ctypes.c_int] + [ctypes.c_void_p] * 13
    return dll


class HybridKB8GNN(nn.Module):
    def __init__(self, H_pos: int = 128, D: int = 20, rounds: int = 2,
                 l2: int = 32, l3: int = 16, qat: bool = True):
        super().__init__()
        self.H_pos = H_pos
        self.D = D
        self.rounds = rounds
        self.l2 = l2
        self.l3 = l3
        self.qat = qat

        # Stream 1: Dual-perspective incremental KB8 -> H_pos
        self.pos_plain = nn.EmbeddingBag(769, H_pos, mode="sum", padding_idx=768)
        self.pos_kb8 = nn.EmbeddingBag(6145, H_pos, mode="sum", padding_idx=6144)
        self.b0_pos = nn.Parameter(torch.zeros(H_pos))
        # Exact 3-basis skip readout on positional accumulator
        self.w1 = nn.Parameter(torch.zeros(8, 2, H_pos))
        self.u1 = nn.Parameter(torch.zeros(8, 2, H_pos))
        self.h1 = nn.Parameter(torch.zeros(8, 2, H_pos))
        self.b1 = nn.Parameter(torch.zeros(8))

        # Stream 2: R-round 8-relation Piece-Attack Graph Neural Network
        self.g_plain = nn.Embedding(769, D, padding_idx=768)
        self.g_kb8 = nn.Embedding(6145, D, padding_idx=6144)
        self.g_flags = nn.Embedding(256, D)
        self.gb0 = nn.Parameter(torch.zeros(D))
        self.w_rel = nn.Parameter(torch.empty(rounds, 8, D, D))
        self.w_self = nn.Parameter(torch.empty(rounds, D, D))
        self.b_mp = nn.Parameter(torch.zeros(rounds, D))
        self.w_pc = nn.Parameter(torch.zeros(8, D))
        self.u_pc = nn.Parameter(torch.zeros(8, D))

        # Joint 8-bucket Fusion Head: [q3(au_p), q3(at_p), sum_own, max_own, sum_en, max_en]
        l2_in = 2 * H_pos + 4 * D
        self.w2 = nn.Parameter(torch.empty(8, l2_in, l2))
        self.b2 = nn.Parameter(torch.zeros(8, l2))
        self.w3 = nn.Parameter(torch.empty(8, 2 * l2, l3))
        self.b3 = nn.Parameter(torch.zeros(8, l3))
        self.w3_out = nn.Parameter(torch.zeros(8, 2 * l3))

        self.log_s_scale = nn.Parameter(torch.zeros(2, 8))
        self.s_tempo = nn.Parameter(torch.zeros(2, 8))
        self.register_buffer("bit_shifts", torch.arange(32, dtype=torch.int32))
        self._init_weights()

    def _init_weights(self):
        with torch.no_grad():
            self.pos_plain.weight.normal_(0.0, 0.10)
            self.pos_plain.weight[768].zero_()
            self.pos_kb8.weight.zero_()
            self.b0_pos.zero_()
            s1 = 0.05 / math.sqrt(self.H_pos)
            self.w1.normal_(0.0, s1)
            self.u1.normal_(0.0, s1)
            self.h1.zero_()
            self.b1.zero_()

            self.g_plain.weight.normal_(0.0, 0.25)
            self.g_plain.weight[768].zero_()
            self.g_kb8.weight.zero_()
            self.g_flags.weight.normal_(0.0, 0.15)
            self.gb0.fill_(0.20)
            nn.init.normal_(self.w_rel, 0.0, 0.35 / math.sqrt(self.D))
            nn.init.normal_(self.w_self, 0.0, 0.50 / math.sqrt(self.D))
            self.b_mp.fill_(0.05)
            self.w_pc.normal_(0.0, 0.02 / math.sqrt(self.D))
            self.u_pc.normal_(0.0, 0.02 / math.sqrt(self.D))

            nn.init.normal_(self.w2, 0.0, 1.0 / math.sqrt(2 * self.H_pos + 4 * self.D))
            self.b2.fill_(0.05)
            nn.init.normal_(self.w3, 0.0, 1.0 / math.sqrt(2 * self.l2))
            self.b3.fill_(0.05)
            self.w3_out.normal_(0.0, 0.02 / math.sqrt(2 * self.l3))
            self.log_s_scale.zero_()
            self.s_tempo.zero_()

    def load_x1_warmstart(self, path: Path):
        with open(path, "rb") as f:
            hdr = np.fromfile(f, dtype=np.int32, count=8)
            _, _, _, H0, in0, _, _, _ = hdr
            assert H0 == 112 and in0 == 768
            w0 = np.fromfile(f, dtype=np.float32, count=in0 * H0).reshape(in0, H0)
            b0 = np.fromfile(f, dtype=np.float32, count=256)[:H0]
            w1 = np.fromfile(f, dtype=np.float32, count=8 * 2 * 256).reshape(8, 2, 256)[:, :, :H0]
            u1 = np.fromfile(f, dtype=np.float32, count=8 * 2 * 256).reshape(8, 2, 256)[:, :, :H0]
            h1 = np.fromfile(f, dtype=np.float32, count=8 * 2 * 256).reshape(8, 2, 256)[:, :, :H0]
            b1 = np.fromfile(f, dtype=np.float32, count=8)
        k = min(H0, self.H_pos)
        with torch.no_grad():
            self.pos_plain.weight[:768, :k].copy_(torch.from_numpy(w0[:, :k]))
            self.b0_pos[:k].copy_(torch.from_numpy(b0[:k]))
            self.w1[:, :, :k].copy_(torch.from_numpy(w1[:, :, :k]))
            self.u1[:, :, :k].copy_(torch.from_numpy(u1[:, :, :k]))
            self.h1[:, :, :k].copy_(torch.from_numpy(h1[:, :, :k]))
            self.b1.copy_(torch.from_numpy(b1))

    def forward(self, utok, upl, ttok, tpl, flags, mask, adj_u32, bkt, mat_stm):
        # 1. Dual-perspective KB8 positional stream
        au = torch.clamp(self.pos_plain(upl) + self.pos_kb8(utok) + self.b0_pos, 0.0, 1.0)
        at = torch.clamp(self.pos_plain(tpl) + self.pos_kb8(ttok) + self.b0_pos, 0.0, 1.0)
        hu = F.relu(au - 0.5)
        ht = F.relu(at - 0.5)
        w1_b, u1_b, h1_b = self.w1[bkt], self.u1[bkt], self.h1[bkt]
        o = self.b1[bkt] + (
            w1_b[:, 0] * (au * au) + w1_b[:, 1] * (at * at)
            + u1_b[:, 0] * au + u1_b[:, 1] * at
            + h1_b[:, 0] * (hu * hu) + h1_b[:, 1] * (ht * ht)
        ).sum(dim=1)

        # 2. R-round 8-relation Piece-Attack GNN stream
        m = mask.unsqueeze(-1)
        h = torch.clamp(self.g_plain(upl) + self.g_kb8(utok) + self.g_flags(flags) + self.gb0, 0.0, 1.0) * m
        adj = gn.unpack_adj_gpu(adj_u32, self.bit_shifts)
        for t in range(self.rounds):
            hq = tg.STEQuant3.apply(h) if self.qat else h
            msg = torch.einsum("bud,rdk->bruk", hq, self.w_rel[t])
            agg = torch.einsum("brvu,bruk->bvk", adj, msg)
            h = torch.clamp(h + agg + torch.matmul(hq, self.w_self[t]) + self.b_mp[t], 0.0, 1.0) * m

        # Per-piece contextual dynamic value
        o = o + ((self.w_pc[bkt].unsqueeze(1) * (h * h) + self.u_pc[bkt].unsqueeze(1) * h) * m).sum(dim=(1, 2))

        # 3. Joint 8-bucket Fusion Head
        is_own = ((flags & 1) == 1).to(torch.float32).unsqueeze(-1) * m
        is_en = ((flags & 1) == 0).to(torch.float32).unsqueeze(-1) * m
        h_own, h_en = h * is_own, h * is_en
        g_pool = torch.cat([
            h_own.sum(dim=1) * 0.125, h_own.max(dim=1).values,
            h_en.sum(dim=1) * 0.125, h_en.max(dim=1).values,
        ], dim=1)
        qa = tg.STEQuant3.apply(au) if self.qat else au
        qt = tg.STEQuant3.apply(at) if self.qat else at
        x_joint = torch.cat([qa, qt, g_pool], dim=1)
        h2 = torch.clamp(torch.bmm(x_joint.unsqueeze(1), self.w2[bkt]).squeeze(1) + self.b2[bkt], 0.0, 1.0)
        z2 = torch.cat([h2, h2 * h2], dim=1)
        h3 = torch.clamp(torch.bmm(z2.unsqueeze(1), self.w3[bkt]).squeeze(1) + self.b3[bkt], 0.0, 1.0)
        z3 = torch.cat([h3, h3 * h3], dim=1)
        o = o + (z3 * self.w3_out[bkt]).sum(dim=1)

        return mat_stm + o * 400.0, au, at, h


class SF19HybridSampler:
    def __init__(self, dll, seed=321, include_games=True, twic_only=False):
        self.dll = dll
        if twic_only:
            rows = np.fromfile(tg.GAMES_BIN, dtype=tg.ENV_ROW)
            rows = rows[rows["split"] == 0]
        else:
            rows = np.fromfile(tg.TREES_BIN, dtype=tg.ENV_ROW)
            rows = rows[rows["split"] == 0]
            if include_games and tg.GAMES_BIN.exists():
                g = np.fromfile(tg.GAMES_BIN, dtype=tg.ENV_ROW)
                g = g[g["split"] == 0]
                rows = np.concatenate([rows, g])
        self.N = len(rows)
        self.sq = np.ascontiguousarray(rows["sq"], dtype=np.uint8)
        self.pc = np.ascontiguousarray(rows["pc"], dtype=np.uint8)
        self.nf = np.ascontiguousarray(rows["nf"], dtype=np.uint8)
        self.stm = np.ascontiguousarray(rows["stm"], dtype=np.uint8)
        self.wk = np.ascontiguousarray(rows["wk"], dtype=np.uint8)
        self.bk = np.ascontiguousarray(rows["bk"], dtype=np.uint8)
        self.bkt = np.ascontiguousarray(rows["bkt"], dtype=np.int32)
        sign = np.where(self.stm == 1, -1.0, 1.0).astype(np.float32)
        self.mat_stm = rows["mat"].astype(np.float32) * sign
        sf_scale = np.where(rows["src"] == 2, 0.90, 0.75).astype(np.float32)
        self.sf_stm = rows["sf"].astype(np.float32) * sign * sf_scale
        self.rng = np.random.default_rng(seed)

    def fill(self, k, ut, up, tt, tp, fl, mk, adj, bkt, mat, sc, wdl, src):
        idx = self.rng.integers(0, self.N, size=k)
        sq = np.ascontiguousarray(self.sq[idx]); pc = np.ascontiguousarray(self.pc[idx])
        nf = np.ascontiguousarray(self.nf[idx]); stm = np.ascontiguousarray(self.stm[idx])
        wk = np.ascontiguousarray(self.wk[idx]); bk = np.ascontiguousarray(self.bk[idx])
        self.dll.extract_hybrid(
            k, sq.ctypes.data, pc.ctypes.data, nf.ctypes.data, stm.ctypes.data, wk.ctypes.data, bk.ctypes.data,
            ctypes.c_void_p(ut.data_ptr()), ctypes.c_void_p(up.data_ptr()),
            ctypes.c_void_p(tt.data_ptr()), ctypes.c_void_p(tp.data_ptr()),
            ctypes.c_void_p(fl.data_ptr()), ctypes.c_void_p(mk.data_ptr()), ctypes.c_void_p(adj.data_ptr()),
        )
        bkt.copy_(torch.from_numpy(self.bkt[idx]))
        mat.copy_(torch.from_numpy(self.mat_stm[idx]))
        sc.copy_(torch.from_numpy(self.sf_stm[idx]))
        wdl.fill_(-1.0); src.fill_(2)


class AsyncHybridLoader:
    def __init__(self, B, t80_w, st_w, tree_frac, include_twic, twic_only, seed=42):
        self.dll = get_hdll()
        self.h = self.dll.hmix_create(262144, seed)
        if t80_w > 0:
            self.dll.hmix_add_stream(self.h, str(T80_PATH).encode(), 0, t80_w, 1, 1)
        if st_w > 0:
            self.dll.hmix_add_stream(self.h, str(ST_PATH).encode(), 1, st_w, 0, 0)
        self.k_tree = int(round(B * tree_frac))
        self.k_bp = B - self.k_tree
        self.tree_s = SF19HybridSampler(self.dll, seed + 777, include_twic, twic_only) if self.k_tree > 0 else None
        if self.k_bp > 0:
            self.dll.hmix_prefill(self.h)

        self.slots = []
        for _ in range(3):
            self.slots.append((
                torch.empty((B, 32), dtype=torch.int32, pin_memory=True),
                torch.empty((B, 32), dtype=torch.int32, pin_memory=True),
                torch.empty((B, 32), dtype=torch.int32, pin_memory=True),
                torch.empty((B, 32), dtype=torch.int32, pin_memory=True),
                torch.empty((B, 32), dtype=torch.uint8, pin_memory=True),
                torch.empty((B, 32), dtype=torch.uint8, pin_memory=True),
                torch.empty((B, 8, 32), dtype=torch.int32, pin_memory=True),
                torch.empty(B, dtype=torch.int32, pin_memory=True),
                torch.empty(B, dtype=torch.float32, pin_memory=True),
                torch.empty(B, dtype=torch.float32, pin_memory=True),
                torch.empty(B, dtype=torch.float32, pin_memory=True),
                torch.empty(B, dtype=torch.uint8, pin_memory=True),
            ))
        self.free_q = queue.Queue()
        self.ready_q = queue.Queue()
        for i in range(3):
            self.free_q.put(i)
        self.stop_evt = threading.Event()
        self.err = None
        self.thread = threading.Thread(target=self._worker, daemon=True)
        self.thread.start()

    def _worker(self):
        try:
            while not self.stop_evt.is_set():
                try:
                    si = self.free_q.get(timeout=0.05)
                except queue.Empty:
                    continue
                s = self.slots[si]
                if self.k_bp > 0:
                    self.dll.hmix_next_batch(self.h, self.k_bp, *[ctypes.c_void_p(t.data_ptr()) for t in s])
                if self.k_tree > 0:
                    k0 = self.k_bp
                    self.tree_s.fill(self.k_tree, *[t[k0:] for t in s])
                self.ready_q.put(si)
        except Exception as e:
            self.err = e
            self.ready_q.put(-1)

    def acquire(self):
        si = self.ready_q.get()
        if si < 0:
            raise RuntimeError(f"Hybrid loader failed: {self.err}")
        return si, self.slots[si]

    def release(self, si):
        self.free_q.put(si)

    def close(self):
        self.stop_evt.set()
        self.thread.join(timeout=2.0)
        self.dll.hmix_destroy(self.h)


@torch.no_grad()
def eval_val(model, vp, d, device, bs=4096):
    model.eval()
    ut, up, tt, tp, fl, mk, adj, bkt, mat = vp
    N = len(bkt)
    preds = np.empty(N, dtype=np.float32)
    act_p, act_g, den_g = 0.0, 0.0, 0.0
    for i in range(0, N, bs):
        j = min(N, i + bs)
        m_gpu = mk[i:j].to(device).float()
        out, au, at, h = model(
            ut[i:j].to(device).long(), up[i:j].to(device).long(),
            tt[i:j].to(device).long(), tp[i:j].to(device).long(),
            fl[i:j].to(device).long(), m_gpu, adj[i:j].to(device),
            bkt[i:j].to(device).long(), mat[i:j].to(device),
        )
        preds[i:j] = out.cpu().numpy()
        act_p += float((au > 0).float().sum().item() + (at > 0).float().sum().item())
        act_g += float((h > 0).float().sum().item())
        den_g += float(m_gpu.sum().item() * model.D)
    model.train()
    sd, ord_, sl = et.score_predictions(preds, d, "sf19")
    (sd_q, _), (sd_t, _) = et.score_quiet_tactical(preds, d)
    return sd, sd_q, sd_t, ord_, sl, 100.0 * act_p / (N * 2.0 * model.H_pos), 100.0 * act_g / max(den_g, 1.0)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--name", default="G2_Hybrid_KB8_GNN")
    p.add_argument("--H-pos", type=int, default=128)
    p.add_argument("--D", type=int, default=20)
    p.add_argument("--rounds", type=int, default=2)
    p.add_argument("--l2", type=int, default=32)
    p.add_argument("--l3", type=int, default=16)
    p.add_argument("--qat", action="store_true")
    p.add_argument("--positions", type=int, default=100_000_000)
    p.add_argument("--batch", type=int, default=4096)
    p.add_argument("--lr", type=float, default=2.5e-3)
    p.add_argument("--lr-min", type=float, default=5e-5)
    p.add_argument("--t80-w", type=float, default=0.5)
    p.add_argument("--st-w", type=float, default=0.5)
    p.add_argument("--tree-frac", type=float, default=0.50)
    p.add_argument("--include-twic", action="store_true")
    p.add_argument("--twic-only", action="store_true")
    p.add_argument("--g-l1", type=float, default=0.0, help="L1 sparsity penalty on GNN piece activations h")
    p.add_argument("--p-l1", type=float, default=0.0, help="L1 sparsity penalty on positional activations au/at")
    p.add_argument("--eval-every", type=int, default=10_000_000)
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()

    torch.manual_seed(args.seed); np.random.seed(args.seed)
    device = torch.device("cuda")
    dll = get_hdll()
    d = et.load_unseen_trees()
    N = len(d["nf"])
    ut = np.empty((N, 32), np.int32); up = np.empty((N, 32), np.int32)
    tt = np.empty((N, 32), np.int32); tp = np.empty((N, 32), np.int32)
    fl = np.empty((N, 32), np.uint8); mk = np.empty((N, 32), np.uint8)
    adj = np.empty((N, 8, 32), np.int32)
    dll.extract_hybrid(
        N, np.ascontiguousarray(d["sq"]).ctypes.data, np.ascontiguousarray(d["pc"]).ctypes.data,
        np.ascontiguousarray(d["nf"]).ctypes.data, np.ascontiguousarray(d["stm"]).ctypes.data,
        np.ascontiguousarray(d["wk"]).ctypes.data, np.ascontiguousarray(d["bk"]).ctypes.data,
        ut.ctypes.data, up.ctypes.data, tt.ctypes.data, tp.ctypes.data, fl.ctypes.data, mk.ctypes.data, adj.ctypes.data,
    )
    vp = (torch.from_numpy(ut), torch.from_numpy(up), torch.from_numpy(tt), torch.from_numpy(tp),
          torch.from_numpy(fl), torch.from_numpy(mk), torch.from_numpy(adj),
          torch.from_numpy(d["bkt"]), torch.from_numpy(d["mat_stm"]))

    model = HybridKB8GNN(args.H_pos, args.D, args.rounds, args.l2, args.l3, args.qat).to(device)
    model.load_x1_warmstart(tg.X1_ENVNET)
    n_params = sum(p.numel() for p in model.parameters())
    print(f"=== {args.name} | H_pos={args.H_pos} D={args.D} R={args.rounds} L2={args.l2} L3={args.l3} "
          f"qat={args.qat} | params={n_params:,} | tree={args.tree_frac} ===", flush=True)

    delta_names = {"pos_kb8.weight", "g_kb8.weight"}
    opt = torch.optim.AdamW([
        {"params": [p for n, p in model.named_parameters() if n in delta_names], "weight_decay": 4e-4},
        {"params": [p for n, p in model.named_parameters() if n not in delta_names], "weight_decay": 1e-4},
    ], lr=args.lr)

    loader = AsyncHybridLoader(args.batch, args.t80_w, args.st_w, args.tree_frac,
                               args.include_twic, args.twic_only, args.seed)
    total_steps = max(1, args.positions // args.batch)
    eval_steps = max(1, args.eval_every // args.batch)
    out_dir = BIG / "models"
    out_dir.mkdir(parents=True, exist_ok=True)
    best_sd = 1e9
    t0 = time.perf_counter()
    l_acc, l_cnt = 0.0, 0

    try:
        for step in range(1, total_steps + 1):
            prog = step / total_steps
            lr = args.lr * (prog / 0.02) if prog < 0.02 else args.lr_min + 0.5 * (args.lr - args.lr_min) * (1 + math.cos(math.pi * (prog - 0.02) / 0.98))
            for pg in opt.param_groups:
                pg["lr"] = lr

            si, s = loader.acquire()
            ut_g = s[0].to(device).long(); up_g = s[1].to(device).long()
            tt_g = s[2].to(device).long(); tp_g = s[3].to(device).long()
            fl_g = s[4].to(device).long(); mk_g = s[5].to(device).float()
            adj_g = s[6].to(device); bkt_g = s[7].to(device).long()
            mat_g = s[8].to(device); sc_g = s[9].to(device)
            wdl_g = s[10].to(device); src_g = s[11].to(device)
            loader.release(si)

            y_cp = torch.where(src_g == 0, sc_g * 0.585, torch.where(src_g == 1, sc_g * 0.48, sc_g))
            p_sc = torch.sigmoid(y_cp / 240.0)
            p_tgt = torch.where(wdl_g >= 0.0, 0.95 * p_sc + 0.05 * wdl_g, p_sc)
            p_wide = torch.sigmoid(y_cp / 700.0)

            opt.zero_grad(set_to_none=True)
            pred_cp, au_g, at_g, h_g = model(ut_g, up_g, tt_g, tp_g, fl_g, mk_g, adj_g, bkt_g, mat_g)
            s_scales = torch.exp(torch.clamp(model.log_s_scale, -0.7, 1.1))
            s_idx = torch.clamp(src_g.long(), 0, 1)
            eff_scale = torch.where(src_g < 2, s_scales[s_idx, bkt_g], torch.ones_like(pred_cp))
            eff_tempo = torch.where(src_g < 2, model.s_tempo[s_idx, bkt_g] * 50.0, torch.zeros_like(pred_cp))
            pred_al = pred_cp * eff_scale + eff_tempo

            loss = F.mse_loss(torch.sigmoid(pred_al / 240.0), p_tgt) + 0.15 * F.mse_loss(torch.sigmoid(pred_al / 700.0), p_wide)
            if args.g_l1 > 0.0:
                loss = loss + args.g_l1 * (h_g.sum() / (mk_g.sum() * args.D + 1e-6))
            if args.p_l1 > 0.0:
                loss = loss + args.p_l1 * 0.5 * (au_g.mean() + at_g.mean())
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            opt.step()
            with torch.no_grad():
                model.pos_plain.weight[768].zero_(); model.pos_kb8.weight[6144].zero_()
                model.g_plain.weight[768].zero_(); model.g_kb8.weight[6144].zero_()

            l_acc += float(loss.item()); l_cnt += 1
            if step % eval_steps == 0 or step == total_steps:
                dt = time.perf_counter() - t0
                pos_m = (step * args.batch) / 1e6
                sd, sd_q, sd_t, ord_, sl, ap, ag = eval_val(model, vp, d, device)
                star = ""
                if sd < best_sd:
                    best_sd = sd; star = " *"
                    torch.save({"args": vars(args), "state_dict": model.state_dict(),
                                "unseen_sd": sd, "unseen_q_sd": sd_q, "unseen_t_sd": sd_t,
                                "unseen_order": ord_}, out_dir / f"{args.name}.pt")
                print(f"  step {step:5d} ({pos_m:5.1f}M) | lr={lr:.5f} | loss={l_acc/l_cnt:.5f} | "
                      f"all={sd:5.1f} q={sd_q:5.1f} t={sd_t:5.1f} ord={ord_:5.2f}% sl={sl:.3f} "
                      f"actP={ap:4.1f}% actG={ag:4.1f}% | {pos_m/max(dt,1e-6):.2f}M/s{star}", flush=True)
                l_acc, l_cnt = 0.0, 0
    finally:
        loader.close()
    print(f"BEST {args.name}: all_sd={best_sd:.2f}", flush=True)


if __name__ == "__main__":
    main()
