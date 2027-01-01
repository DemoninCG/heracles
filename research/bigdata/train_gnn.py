"""Novel 68000-Native Architecture: Multi-Round Chess Piece-Attack Graph Neural Network (PieceGNN).

Updates a compact per-piece state vector h_i in [0, 1]^D (D=16..32, fitting in 68000 SWAR-32
registers) over R=2..3 rounds of sparse message passing along 8 visibility/ edge relations:
  0: attacks enemy        1: threatens enemy (rev)
  2: defends friendly     3: defense load (rev -> overloaded defender!)
  4: friendly X-ray       5: enemy X-ray (pin/skewer!)
  6: pin/screen blocker   7: king-ring attack/defense coordination

Trained on test80 + sf-searchtree-000 + TWIC/trees on CUDA (GTX 1660 Ti) and graded live on
all 181,252 unseen dev search-tree boards (boards.txt.gz).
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

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"
GDLL_PATH = BIG / "build/graph_loader.dll"
T80_PATH = BIG / "data/test80-2022-08-aug-16tb7p.v6-dd.min.binpack"
ST_PATH = BIG / "data/sf-searchtree-000.v6.binpack"


def get_gdll():
    dll = ctypes.CDLL(str(GDLL_PATH))
    dll.gmix_create.argtypes = [ctypes.c_size_t, ctypes.c_uint64]
    dll.gmix_create.restype = ctypes.c_void_p
    dll.gmix_add_stream.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int,
        ctypes.c_float, ctypes.c_int, ctypes.c_int,
    ]
    dll.gmix_prefill.argtypes = [ctypes.c_void_p]
    dll.gmix_next_batch.argtypes = [
        ctypes.c_void_p, ctypes.c_int,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p,
    ]
    dll.gmix_next_batch.restype = ctypes.c_int
    dll.gmix_destroy.argtypes = [ctypes.c_void_p]
    dll.extract_graphs.argtypes = [
        ctypes.c_int,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p,
    ]
    return dll


def unpack_adj_gpu(adj_u32: torch.Tensor, bit_shifts: torch.Tensor) -> torch.Tensor:
    """Unpack [B, 8, 32] uint32 bitmasks -> [B, 8, 32, 32] float32 adjacency on GPU!"""
    # adj_u32 stored as int32 tensor on CUDA: bit u of adj[b, r, v] is edge u -> v
    bits = (adj_u32.unsqueeze(-1) >> bit_shifts) & 1
    return bits.to(torch.float32)


class PieceGNN(nn.Module):
    def __init__(self, D: int = 24, rounds: int = 3, l2: int = 32, l3: int = 16, qat: bool = False):
        super().__init__()
        self.D = D
        self.rounds = rounds
        self.l2 = l2
        self.l3 = l3
        self.qat = qat

        # Factorized Round-0 piece embeddings (plain 768 + kb8 6144 deltas + 256 local visibility flags)
        self.emb_plain = nn.Embedding(769, D, padding_idx=768)
        self.emb_kb8 = nn.Embedding(6145, D, padding_idx=6144)
        self.emb_flags = nn.Embedding(256, D)
        self.b0 = nn.Parameter(torch.zeros(D))

        # R rounds of 8-relation sparse message passing + self-update
        self.w_rel = nn.Parameter(torch.empty(rounds, 8, D, D))
        self.w_self = nn.Parameter(torch.empty(rounds, D, D))
        self.b_mp = nn.Parameter(torch.zeros(rounds, D))
        # Layer-scale / per-round residual gate (or simple CReLU residual matching 68k!)

        # Per-piece contextual value readout (8 buckets x (D linear + D squared))
        self.w_pc = nn.Parameter(torch.zeros(8, D))
        self.u_pc = nn.Parameter(torch.zeros(8, D))
        self.b_out = nn.Parameter(torch.zeros(8))

        # Global pooled MLP: [sum_own, max_own, sum_en, max_en] = 4*D -> 8-bkt L2 -> 8-bkt L3 -> 1
        self.w2 = nn.Parameter(torch.empty(8, 4 * D, l2))
        self.b2 = nn.Parameter(torch.zeros(8, l2))
        self.w3 = nn.Parameter(torch.empty(8, 2 * l2, l3))
        self.b3 = nn.Parameter(torch.zeros(8, l3))
        self.w3_out = nn.Parameter(torch.zeros(8, 2 * l3))

        # Per-(stream, bucket) loss-only scale/tempo alignment
        self.log_s_scale = nn.Parameter(torch.zeros(2, 8))
        self.s_tempo = nn.Parameter(torch.zeros(2, 8))

        self.register_buffer("bit_shifts", torch.arange(32, dtype=torch.int32))
        self._init_weights()

    def _init_weights(self):
        with torch.no_grad():
            self.emb_plain.weight.normal_(0.0, 0.25)
            self.emb_plain.weight[768].zero_()
            self.emb_kb8.weight.zero_()
            self.emb_flags.weight.normal_(0.0, 0.15)
            self.b0.fill_(0.25)
            nn.init.normal_(self.w_rel, 0.0, 0.35 / math.sqrt(self.D))
            nn.init.normal_(self.w_self, 0.0, 0.5 / math.sqrt(self.D))
            self.b_mp.fill_(0.05)
            s_pc = 0.04 / math.sqrt(self.D)
            self.w_pc.normal_(0.0, s_pc)
            self.u_pc.normal_(0.0, s_pc)
            self.b_out.zero_()
            nn.init.normal_(self.w2, 0.0, 1.0 / math.sqrt(4 * self.D))
            self.b2.fill_(0.05)
            nn.init.normal_(self.w3, 0.0, 1.0 / math.sqrt(2 * self.l2))
            self.b3.fill_(0.05)
            self.w3_out.normal_(0.0, 0.02 / math.sqrt(2 * self.l3))
            self.log_s_scale.zero_()
            self.s_tempo.zero_()

    def forward(self, tok, plain, flags, mask, adj_u32, bkt, mat_stm):
        # Round 0: [B, 32, D]
        m = mask.unsqueeze(-1)  # [B, 32, 1]
        h = (self.emb_plain(plain) + self.emb_kb8(tok) + self.emb_flags(flags) + self.b0)
        h = torch.clamp(h, 0.0, 1.0) * m

        # Unpack sparse bitmask adjacency once: [B, 8, 32, 32]
        adj = unpack_adj_gpu(adj_u32, self.bit_shifts)

        # R rounds of 8-relation message passing!
        for t in range(self.rounds):
            hq = tg.STEQuant3.apply(h) if self.qat else h
            # Pre-project per-relation messages: [B, 32, D] x [8, D, D] -> [B, 8, 32, D]
            msg = torch.einsum("bud,rdk->bruk", hq, self.w_rel[t])
            # Sparse edge aggregation: [B, 8, 32, 32] @ [B, 8, 32, D] -> [B, 32, D]
            agg = torch.einsum("brvu,bruk->bvk", adj, msg)
            h_self = torch.matmul(hq, self.w_self[t])
            h = torch.clamp(h + agg + h_self + self.b_mp[t], 0.0, 1.0) * m

        # Readout 1: Per-piece contextual value sum
        w_pc_b = self.w_pc[bkt].unsqueeze(1)  # [B, 1, D]
        u_pc_b = self.u_pc[bkt].unsqueeze(1)
        o = self.b_out[bkt] + ((w_pc_b * (h * h) + u_pc_b * h) * m).sum(dim=(1, 2))

        # Readout 2: Own vs Enemy sum + max pool -> 8-bucket L2 -> L3
        is_own = ((flags & 1) == 1).to(torch.float32).unsqueeze(-1) * m
        is_en = ((flags & 1) == 0).to(torch.float32).unsqueeze(-1) * m
        h_own = h * is_own
        h_en = h * is_en
        sum_own = h_own.sum(dim=1) * 0.125  # scale ~[0, 2]
        sum_en = h_en.sum(dim=1) * 0.125
        max_own = h_own.max(dim=1).values
        max_en = h_en.max(dim=1).values
        g = torch.cat([sum_own, max_own, sum_en, max_en], dim=1)  # [B, 4*D]

        h2 = torch.clamp(torch.bmm(g.unsqueeze(1), self.w2[bkt]).squeeze(1) + self.b2[bkt], 0.0, 1.0)
        z2 = torch.cat([h2, h2 * h2], dim=1)
        h3 = torch.clamp(torch.bmm(z2.unsqueeze(1), self.w3[bkt]).squeeze(1) + self.b3[bkt], 0.0, 1.0)
        z3 = torch.cat([h3, h3 * h3], dim=1)
        o = o + (z3 * self.w3_out[bkt]).sum(dim=1)

        return mat_stm + o * 400.0, h


class SF19GraphSampler:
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

    def fill(self, k, tok, plain, flags, mask, adj, bkt, mat, sc, wdl, src):
        idx = self.rng.integers(0, self.N, size=k)
        sq = np.ascontiguousarray(self.sq[idx])
        pc = np.ascontiguousarray(self.pc[idx])
        nf = np.ascontiguousarray(self.nf[idx])
        stm = np.ascontiguousarray(self.stm[idx])
        wk = np.ascontiguousarray(self.wk[idx])
        bk = np.ascontiguousarray(self.bk[idx])
        self.dll.extract_graphs(
            k, sq.ctypes.data, pc.ctypes.data, nf.ctypes.data,
            stm.ctypes.data, wk.ctypes.data, bk.ctypes.data,
            ctypes.c_void_p(tok.data_ptr()), ctypes.c_void_p(plain.data_ptr()),
            ctypes.c_void_p(flags.data_ptr()), ctypes.c_void_p(mask.data_ptr()),
            ctypes.c_void_p(adj.data_ptr()),
        )
        bkt.copy_(torch.from_numpy(self.bkt[idx]))
        mat.copy_(torch.from_numpy(self.mat_stm[idx]))
        sc.copy_(torch.from_numpy(self.sf_stm[idx]))
        wdl.fill_(-1.0)
        src.fill_(2)


class AsyncGraphLoader:
    def __init__(self, B, t80_w, st_w, tree_frac, include_twic, twic_only, seed=42):
        self.dll = get_gdll()
        self.h = self.dll.gmix_create(262144, seed)
        if t80_w > 0:
            self.dll.gmix_add_stream(self.h, str(T80_PATH).encode(), 0, t80_w, 1, 1)
        if st_w > 0:
            self.dll.gmix_add_stream(self.h, str(ST_PATH).encode(), 1, st_w, 0, 0)
        self.k_tree = int(round(B * tree_frac))
        self.k_bp = B - self.k_tree
        self.tree_s = SF19GraphSampler(self.dll, seed + 777, include_twic, twic_only) if self.k_tree > 0 else None
        if self.k_bp > 0:
            self.dll.gmix_prefill(self.h)

        self.slots = []
        for _ in range(3):
            self.slots.append((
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
                tok, plain, flags, mask, adj, bkt, mat, sc, wdl, src = self.slots[si]
                if self.k_bp > 0:
                    self.dll.gmix_next_batch(
                        self.h, self.k_bp,
                        ctypes.c_void_p(tok.data_ptr()), ctypes.c_void_p(plain.data_ptr()),
                        ctypes.c_void_p(flags.data_ptr()), ctypes.c_void_p(mask.data_ptr()),
                        ctypes.c_void_p(adj.data_ptr()), ctypes.c_void_p(bkt.data_ptr()),
                        ctypes.c_void_p(mat.data_ptr()), ctypes.c_void_p(sc.data_ptr()),
                        ctypes.c_void_p(wdl.data_ptr()), ctypes.c_void_p(src.data_ptr()),
                    )
                if self.k_tree > 0:
                    k0 = self.k_bp
                    self.tree_s.fill(
                        self.k_tree, tok[k0:], plain[k0:], flags[k0:], mask[k0:], adj[k0:],
                        bkt[k0:], mat[k0:], sc[k0:], wdl[k0:], src[k0:],
                    )
                self.ready_q.put(si)
        except Exception as e:
            self.err = e
            self.ready_q.put(-1)

    def acquire(self):
        si = self.ready_q.get()
        if si < 0:
            raise RuntimeError(f"Graph loader failed: {self.err}")
        return si, self.slots[si]

    def release(self, si):
        self.free_q.put(si)

    def close(self):
        self.stop_evt.set()
        self.thread.join(timeout=2.0)
        self.dll.gmix_destroy(self.h)


@torch.no_grad()
def eval_val(model, val_pack, trees_data, device, bs=4096):
    model.eval()
    tok, plain, flags, mask, adj, bkt, mat = val_pack
    N = len(bkt)
    preds = np.empty(N, dtype=np.float32)
    act_num = 0.0
    act_den = 0.0
    for i in range(0, N, bs):
        j = min(N, i + bs)
        m_gpu = mask[i:j].to(device).to(torch.float32)
        out, h = model(
            tok[i:j].to(device).long(), plain[i:j].to(device).long(),
            flags[i:j].to(device).long(), m_gpu,
            adj[i:j].to(device), bkt[i:j].to(device).long(), mat[i:j].to(device),
        )
        preds[i:j] = out.cpu().numpy()
        act_num += float((h > 0).float().sum().item())
        act_den += float(m_gpu.sum().item() * model.D)
    model.train()
    sd, ord_, sl = et.score_predictions(preds, trees_data, "sf19")
    (sd_q, _), (sd_t, _) = et.score_quiet_tactical(preds, trees_data)
    return sd, sd_q, sd_t, ord_, sl, 100.0 * act_num / max(act_den, 1.0)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--name", default="G1_PieceGNN_D24_R3")
    p.add_argument("--D", type=int, default=24)
    p.add_argument("--rounds", type=int, default=3)
    p.add_argument("--l2", type=int, default=32)
    p.add_argument("--l3", type=int, default=16)
    p.add_argument("--qat", action="store_true")
    p.add_argument("--positions", type=int, default=80_000_000)
    p.add_argument("--batch", type=int, default=4096)
    p.add_argument("--lr", type=float, default=3e-3)
    p.add_argument("--lr-min", type=float, default=1e-4)
    p.add_argument("--t80-w", type=float, default=0.5)
    p.add_argument("--st-w", type=float, default=0.5)
    p.add_argument("--tree-frac", type=float, default=0.30)
    p.add_argument("--include-twic", action="store_true")
    p.add_argument("--twic-only", action="store_true")
    p.add_argument("--eval-every", type=int, default=10_000_000)
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()

    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    device = torch.device("cuda")
    dll = get_gdll()

    # Pre-extract unseen dev search-tree graphs once (~0.8s)
    d = et.load_unseen_trees()
    N = len(d["nf"])
    v_tok = np.empty((N, 32), dtype=np.int32)
    v_plain = np.empty((N, 32), dtype=np.int32)
    v_flags = np.empty((N, 32), dtype=np.uint8)
    v_mask = np.empty((N, 32), dtype=np.uint8)
    v_adj = np.empty((N, 8, 32), dtype=np.int32)
    sq = np.ascontiguousarray(d["sq"], dtype=np.uint8)
    pc = np.ascontiguousarray(d["pc"], dtype=np.uint8)
    nf = np.ascontiguousarray(d["nf"], dtype=np.uint8)
    stm = np.ascontiguousarray(d["stm"], dtype=np.uint8)
    wk = np.ascontiguousarray(d["wk"], dtype=np.uint8)
    bk = np.ascontiguousarray(d["bk"], dtype=np.uint8)
    dll.extract_graphs(
        N, sq.ctypes.data, pc.ctypes.data, nf.ctypes.data,
        stm.ctypes.data, wk.ctypes.data, bk.ctypes.data,
        v_tok.ctypes.data, v_plain.ctypes.data, v_flags.ctypes.data,
        v_mask.ctypes.data, v_adj.ctypes.data,
    )
    # Report exact mean directed edges per board for 68000 cost audit!
    edge_cnts = [np.unpackbits(v_adj[:, r].view(np.uint8), axis=1).sum(axis=1).mean() for r in range(8)]
    print(f"Unseen tree graphs extracted (N={N}): mean edges/board by rel[0..7]="
          f"{[round(x,1) for x in edge_cnts]} (total={sum(edge_cnts):.1f})", flush=True)

    val_pack = (
        torch.from_numpy(v_tok), torch.from_numpy(v_plain), torch.from_numpy(v_flags),
        torch.from_numpy(v_mask), torch.from_numpy(v_adj),
        torch.from_numpy(d["bkt"]), torch.from_numpy(d["mat_stm"]),
    )

    model = PieceGNN(args.D, args.rounds, args.l2, args.l3, args.qat).to(device)
    n_params = sum(p.numel() for p in model.parameters())
    print(f"=== {args.name} | D={args.D} R={args.rounds} L2={args.l2} L3={args.l3} qat={args.qat} "
          f"| params={n_params:,} ===", flush=True)

    opt = torch.optim.AdamW([
        {"params": [model.emb_kb8.weight], "weight_decay": 4e-4},
        {"params": [p for n, p in model.named_parameters() if n != "emb_kb8.weight"], "weight_decay": 1e-4},
    ], lr=args.lr)

    loader = AsyncGraphLoader(args.batch, args.t80_w, args.st_w, args.tree_frac,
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

            si, (tok_c, pl_c, fl_c, mk_c, adj_c, bkt_c, mat_c, sc_c, wdl_c, src_c) = loader.acquire()
            tok = tok_c.to(device).long()
            plain = pl_c.to(device).long()
            flags = fl_c.to(device).long()
            mask = mk_c.to(device).to(torch.float32)
            adj = adj_c.to(device)
            bkt = bkt_c.to(device).long()
            mat = mat_c.to(device)
            sc = sc_c.to(device)
            wdl = wdl_c.to(device)
            src = src_c.to(device)
            loader.release(si)

            y_cp = torch.where(src == 0, sc * 0.585, torch.where(src == 1, sc * 0.48, sc))
            p_sc = torch.sigmoid(y_cp / 240.0)
            has_wdl = (wdl >= 0.0)
            p_tgt = torch.where(has_wdl, 0.95 * p_sc + 0.05 * wdl, p_sc)
            p_wide = torch.sigmoid(y_cp / 700.0)

            opt.zero_grad(set_to_none=True)
            pred_cp, _ = model(tok, plain, flags, mask, adj, bkt, mat)
            s_scales = torch.exp(torch.clamp(model.log_s_scale, -0.7, 1.1))
            s_idx = torch.clamp(src.long(), 0, 1)
            eff_scale = torch.where(src < 2, s_scales[s_idx, bkt], torch.ones_like(pred_cp))
            eff_tempo = torch.where(src < 2, model.s_tempo[s_idx, bkt] * 50.0, torch.zeros_like(pred_cp))
            pred_al = pred_cp * eff_scale + eff_tempo

            loss = F.mse_loss(torch.sigmoid(pred_al / 240.0), p_tgt) + 0.15 * F.mse_loss(torch.sigmoid(pred_al / 700.0), p_wide)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            opt.step()
            with torch.no_grad():
                model.emb_plain.weight[768].zero_()
                model.emb_kb8.weight[6144].zero_()

            l_acc += float(loss.item())
            l_cnt += 1

            if step % eval_steps == 0 or step == total_steps:
                dt = time.perf_counter() - t0
                pos_m = (step * args.batch) / 1e6
                sd, sd_q, sd_t, ord_, sl, act = eval_val(model, val_pack, d, device)
                star = ""
                if sd < best_sd:
                    best_sd = sd
                    star = " *"
                    torch.save({"args": vars(args), "state_dict": model.state_dict(),
                                "unseen_sd": sd, "unseen_q_sd": sd_q, "unseen_t_sd": sd_t,
                                "unseen_order": ord_}, out_dir / f"{args.name}.pt")
                print(f"  step {step:5d} ({pos_m:5.1f}M) | lr={lr:.5f} | loss={l_acc/l_cnt:.5f} | "
                      f"all={sd:5.1f} q={sd_q:5.1f} t={sd_t:5.1f} ord={ord_:5.2f}% sl={sl:.3f} "
                      f"act={act:4.1f}% | {pos_m/max(dt,1e-6):.2f}M/s{star}", flush=True)
                l_acc, l_cnt = 0.0, 0
    finally:
        loader.close()
    print(f"BEST {args.name}: all_sd={best_sd:.2f}", flush=True)


if __name__ == "__main__":
    main()
