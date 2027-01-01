"""Timebox 3 (Frontier 3): 64-Square Spatial & Rank+File+Diagonal Line-Factorized Board Network
(S1_ChessAxialNet) — testing whether giving EMPTY squares, pawn chains, outposts, knight forks,
and full-board sliding rays first-class 64-square spatial representations breaks our 88 cp plateau!

Compact enough (~380k params -> ~240 KiB on floppy) for the Mac Plus envelope (targeted at rare
depth>=2/3 evaluation or distilled/sparsified into 68000!).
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
BDLL_PATH = BIG / "build/board_loader.dll"
T80_PATH = BIG / "data/test80-2022-08-aug-16tb7p.v6-dd.min.binpack"
ST_PATH = BIG / "data/sf-searchtree-000.v6.binpack"


def get_bdll():
    dll = ctypes.CDLL(str(BDLL_PATH))
    dll.bmix_create.argtypes = [ctypes.c_size_t, ctypes.c_uint64]
    dll.bmix_create.restype = ctypes.c_void_p
    dll.bmix_add_stream.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_float, ctypes.c_int, ctypes.c_int]
    dll.bmix_prefill.argtypes = [ctypes.c_void_p]
    dll.bmix_next_batch.argtypes = [ctypes.c_void_p, ctypes.c_int] + [ctypes.c_void_p] * 8
    dll.bmix_next_batch.restype = ctypes.c_int
    dll.bmix_destroy.argtypes = [ctypes.c_void_p]
    dll.extract_board_grid.argtypes = [ctypes.c_int] + [ctypes.c_void_p] * 9
    return dll


class ChessAxialBlock(nn.Module):
    """One 64-square Chess-Geometry block:
      1. 5x5 depthwise conv (all 8 knight jumps + king ring + 2-step rays)
      2. 3x3 grouped conv (local tactical clusters)
      3. Rank (8) + File (8) + Diagonal (15) + Anti-Diagonal (15) line-pool broadcast!
      4. Channel FFN (C -> 2C -> C) with residual connections.
    """
    def __init__(self, C: int):
        super().__init__()
        self.norm1 = nn.LayerNorm(C)
        self.dw5 = nn.Conv2d(C, C, kernel_size=5, padding=2, groups=C)
        self.conv3 = nn.Conv2d(C, C, kernel_size=3, padding=1, groups=4)
        self.rank_proj = nn.Linear(2 * C, C, bias=False)
        self.file_proj = nn.Linear(2 * C, C, bias=False)
        self.diag_proj = nn.Linear(C, C, bias=False)
        self.anti_proj = nn.Linear(C, C, bias=False)
        self.mix_out = nn.Linear(C, C)

        self.norm2 = nn.LayerNorm(C)
        self.ffn1 = nn.Linear(C, 2 * C)
        self.ffn2 = nn.Linear(2 * C, C)

    def forward(self, x, diag_m, anti_m):
        # x: [B, 64, C]; diag_m / anti_m: [15, 64] normalized indicator matrices
        B, S, C = x.shape
        h = self.norm1(x)
        h2d = h.transpose(1, 2).reshape(B, C, 8, 8)

        # 1. Local 5x5 (knights + king + levers) + 3x3 clusters
        loc = (self.dw5(h2d) + self.conv3(h2d)).reshape(B, C, 64).transpose(1, 2)

        # 2. Rank & File global mean+max broadcast
        h_rf = h.reshape(B, 8, 8, C)
        r_stat = torch.cat([h_rf.mean(dim=2), h_rf.max(dim=2).values], dim=-1)  # [B, 8, 2C]
        f_stat = torch.cat([h_rf.mean(dim=1), h_rf.max(dim=1).values], dim=-1)  # [B, 8, 2C]
        r_bc = self.rank_proj(r_stat).unsqueeze(2).expand(B, 8, 8, C).reshape(B, 64, C)
        f_bc = self.file_proj(f_stat).unsqueeze(1).expand(B, 8, 8, C).reshape(B, 64, C)

        # 3. Diagonal & Anti-Diagonal global line broadcast (exact bishop/queen diagonals!)
        d_pool = torch.einsum("ls,bsc->blc", diag_m, h)         # [B, 15, C]
        d_bc = torch.einsum("ls,blc->bsc", (diag_m > 0).float(), self.diag_proj(d_pool))
        a_pool = torch.einsum("ls,bsc->blc", anti_m, h)         # [B, 15, C]
        a_bc = torch.einsum("ls,blc->bsc", (anti_m > 0).float(), self.anti_proj(a_pool))

        x = x + self.mix_out(F.gelu(loc + r_bc + f_bc + d_bc + a_bc))
        x = x + self.ffn2(F.gelu(self.ffn1(self.norm2(x))))
        return x


class ChessAxialNet(nn.Module):
    def __init__(self, C: int = 64, blocks: int = 4):
        super().__init__()
        self.C = C
        self.blocks_n = blocks
        # 64-square input embeddings (empty + 12 pieces x 64 squares) + factorized KB8 + 14-bit attack map
        self.emb_psq = nn.Embedding(13 * 64, C)
        self.emb_kb8 = nn.Embedding(8 * 12 * 64 + 1, 16, padding_idx=8 * 12 * 64)
        self.kb8_up = nn.Linear(16, C, bias=False)
        self.att_proj = nn.Linear(14, C, bias=False)
        self.in_bias = nn.Parameter(torch.zeros(64, C))

        self.blocks = nn.ModuleList([ChessAxialBlock(C) for _ in range(blocks)])
        self.out_norm = nn.LayerNorm(C)

        # 4-head spatial attention pool + mean + max -> 8-bucket phase-specialized MLP head
        self.att_logits = nn.Linear(C, 4)
        self.head_fc1 = nn.Linear(6 * C, 64)
        self.bkt_w2 = nn.Parameter(torch.empty(8, 64, 32))
        self.bkt_b2 = nn.Parameter(torch.zeros(8, 32))
        self.bkt_out = nn.Parameter(torch.zeros(8, 32))
        self.bkt_bias = nn.Parameter(torch.zeros(8))

        self.log_s_scale = nn.Parameter(torch.zeros(2, 8))
        self.s_tempo = nn.Parameter(torch.zeros(2, 8))

        # Precompute static 15x64 diagonal & anti-diagonal line-average matrices + bit shifts
        diag_m = torch.zeros(15, 64)
        anti_m = torch.zeros(15, 64)
        for s in range(64):
            r, f = s >> 3, s & 7
            diag_m[r - f + 7, s] = 1.0
            anti_m[r + f, s] = 1.0
        diag_m = diag_m / diag_m.sum(dim=1, keepdim=True)
        anti_m = anti_m / anti_m.sum(dim=1, keepdim=True)
        self.register_buffer("diag_m", diag_m)
        self.register_buffer("anti_m", anti_m)
        self.register_buffer("sq_idx", torch.arange(64, dtype=torch.long))
        self.register_buffer("att_shifts", torch.arange(14, dtype=torch.int32))
        self._init_weights()

    def _init_weights(self):
        with torch.no_grad():
            nn.init.normal_(self.emb_psq.weight, 0.0, 0.10)
            self.emb_kb8.weight.zero_()
            nn.init.normal_(self.bkt_w2, 0.0, 1.0 / math.sqrt(64))
            nn.init.normal_(self.bkt_out, 0.0, 0.02)

    def forward(self, pc_g, att_g, kb8, bkt, mat_stm):
        # pc_g: [B, 64] long (0..12), att_g: [B, 64] int32 (14 bits), kb8: [B] long (0..7)
        B = pc_g.shape[0]
        psq_tok = pc_g * 64 + self.sq_idx.unsqueeze(0)
        x = self.emb_psq(psq_tok) + self.in_bias.unsqueeze(0)

        # KB8 factorized piece-square delta for occupied squares (empty -> padding idx)
        kb_tok = torch.where(
            pc_g > 0,
            kb8.unsqueeze(1) * 768 + (pc_g - 1) * 64 + self.sq_idx.unsqueeze(0),
            torch.full_like(pc_g, 8 * 12 * 64),
        )
        x = x + self.kb8_up(self.emb_kb8(kb_tok))

        # Unpack 14 attack/king-ring bits per square -> [B, 64, 14]
        att_bits = ((att_g.unsqueeze(-1) >> self.att_shifts) & 1).float()
        x = x + self.att_proj(att_bits)

        for blk in self.blocks:
            x = blk(x, self.diag_m, self.anti_m)
        x = self.out_norm(x)

        # 4-head spatial attention pool + mean + max
        w = torch.softmax(self.att_logits(x), dim=1)           # [B, 64, 4]
        att_pool = torch.einsum("bsh,bsc->bhc", w, x).reshape(B, 4 * self.C)
        feat = torch.cat([att_pool, x.mean(dim=1), x.max(dim=1).values], dim=1)  # [B, 6C]
        h1 = F.gelu(self.head_fc1(feat))
        h2 = F.gelu(torch.bmm(h1.unsqueeze(1), self.bkt_w2[bkt]).squeeze(1) + self.bkt_b2[bkt])
        o = self.bkt_bias[bkt] + (h2 * self.bkt_out[bkt]).sum(dim=1)
        return mat_stm + o * 400.0


class SF19BoardSampler:
    def __init__(self, dll, seed=321, include_games=True):
        self.dll = dll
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

    def fill(self, k, pc_g, att_g, kb8, bkt, mat, sc, wdl, src):
        idx = self.rng.integers(0, self.N, size=k)
        sq = np.ascontiguousarray(self.sq[idx]); pc = np.ascontiguousarray(self.pc[idx])
        nf = np.ascontiguousarray(self.nf[idx]); stm = np.ascontiguousarray(self.stm[idx])
        wk = np.ascontiguousarray(self.wk[idx]); bk = np.ascontiguousarray(self.bk[idx])
        self.dll.extract_board_grid(
            k, sq.ctypes.data, pc.ctypes.data, nf.ctypes.data, stm.ctypes.data, wk.ctypes.data, bk.ctypes.data,
            ctypes.c_void_p(pc_g.data_ptr()), ctypes.c_void_p(att_g.data_ptr()), ctypes.c_void_p(kb8.data_ptr()),
        )
        bkt.copy_(torch.from_numpy(self.bkt[idx]))
        mat.copy_(torch.from_numpy(self.mat_stm[idx]))
        sc.copy_(torch.from_numpy(self.sf_stm[idx]))
        wdl.fill_(-1.0); src.fill_(2)


class AsyncBoardLoader:
    def __init__(self, B, t80_w, st_w, tree_frac, seed=42):
        self.dll = get_bdll()
        self.h = self.dll.bmix_create(262144, seed)
        if t80_w > 0:
            self.dll.bmix_add_stream(self.h, str(T80_PATH).encode(), 0, t80_w, 1, 1)
        if st_w > 0:
            self.dll.bmix_add_stream(self.h, str(ST_PATH).encode(), 1, st_w, 0, 0)
        self.k_tree = int(round(B * tree_frac))
        self.k_bp = B - self.k_tree
        self.tree_s = SF19BoardSampler(self.dll, seed + 777, True) if self.k_tree > 0 else None
        if self.k_bp > 0:
            self.dll.bmix_prefill(self.h)

        self.slots = []
        for _ in range(3):
            self.slots.append((
                torch.empty((B, 64), dtype=torch.uint8, pin_memory=True),
                torch.empty((B, 64), dtype=torch.uint16, pin_memory=True),
                torch.empty(B, dtype=torch.uint8, pin_memory=True),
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
        self.stop_ev = threading.Event()
        self.thr = threading.Thread(target=self._run, daemon=True)
        self.thr.start()

    def _run(self):
        while not self.stop_ev.is_set():
            try:
                si = self.free_q.get(timeout=0.1)
            except queue.Empty:
                continue
            s = self.slots[si]
            if self.k_bp > 0:
                self.dll.bmix_next_batch(self.h, self.k_bp, *(ctypes.c_void_p(t.data_ptr()) for t in s))
            if self.k_tree > 0:
                k0 = self.k_bp
                self.tree_s.fill(self.k_tree, *(t[k0:] for t in s))
            self.ready_q.put(si)

    def acquire(self):
        si = self.ready_q.get()
        return si, self.slots[si]

    def release(self, si):
        self.free_q.put(si)

    def close(self):
        self.stop_ev.set()
        self.thr.join(timeout=2.0)
        self.dll.bmix_destroy(self.h)


@torch.no_grad()
def eval_val(model, vp, d, device):
    model.eval()
    pc_g, att_g, kb8, bkt, mat = vp
    N = len(bkt)
    preds = np.empty(N, np.float32)
    for i in range(0, N, 2048):
        j = min(N, i + 2048)
        out = model(
            pc_g[i:j].to(device).long(),
            att_g[i:j].to(device).int(),
            kb8[i:j].to(device).long(),
            bkt[i:j].to(device).long(),
            mat[i:j].to(device),
        )
        preds[i:j] = out.cpu().numpy()
    model.train()
    sd, ord_, sl = et.score_predictions(preds, d, "sf19")
    (q, _), (t, _) = et.score_quiet_tactical(preds, d)
    return sd, q, t, ord_, sl


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--name", default="S1_ChessAxialNet_C64_B4")
    p.add_argument("--C", type=int, default=64)
    p.add_argument("--blocks", type=int, default=4)
    p.add_argument("--positions", type=int, default=60_000_000)
    p.add_argument("--batch", type=int, default=2048)
    p.add_argument("--lr", type=float, default=2.0e-3)
    p.add_argument("--lr-min", type=float, default=5e-5)
    p.add_argument("--tree-frac", type=float, default=0.50)
    p.add_argument("--eval-every", type=int, default=10_000_000)
    args = p.parse_args()

    device = torch.device("cuda")
    dll = get_bdll()
    d = et.load_unseen_trees()
    N = len(d["nf"])
    vpc = np.empty((N, 64), np.uint8); vatt = np.empty((N, 64), np.uint16); vkb = np.empty(N, np.uint8)
    dll.extract_board_grid(
        N, np.ascontiguousarray(d["sq"]).ctypes.data, np.ascontiguousarray(d["pc"]).ctypes.data,
        np.ascontiguousarray(d["nf"]).ctypes.data, np.ascontiguousarray(d["stm"]).ctypes.data,
        np.ascontiguousarray(d["wk"]).ctypes.data, np.ascontiguousarray(d["bk"]).ctypes.data,
        vpc.ctypes.data, vatt.ctypes.data, vkb.ctypes.data,
    )
    vp = (torch.from_numpy(vpc), torch.from_numpy(vatt), torch.from_numpy(vkb),
          torch.from_numpy(d["bkt"]), torch.from_numpy(d["mat_stm"]))

    model = ChessAxialNet(args.C, args.blocks).to(device)
    n_params = sum(p.numel() for p in model.parameters())
    print(f"=== {args.name} | 64-sq ChessAxialNet C={args.C} B={args.blocks} | params={n_params:,} | tree={args.tree_frac} ===", flush=True)

    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    scaler = torch.amp.GradScaler("cuda")
    loader = AsyncBoardLoader(args.batch, 0.5, 0.5, args.tree_frac, seed=42)
    steps = max(1, args.positions // args.batch)
    ev = max(1, args.eval_every // args.batch)
    best_sd = 1e9
    t0 = time.perf_counter()
    l_acc, l_cnt = 0.0, 0

    try:
        for step in range(1, steps + 1):
            prog = step / steps
            lr = args.lr * (prog / 0.03) if prog < 0.03 else args.lr_min + 0.5 * (args.lr - args.lr_min) * (1 + math.cos(math.pi * (prog - 0.03) / 0.97))
            for pg in opt.param_groups:
                pg["lr"] = lr
            si, s = loader.acquire()
            pc_g = s[0].to(device).long(); att_g = s[1].to(device).int(); kb8 = s[2].to(device).long()
            bkt = s[3].to(device).long(); mat = s[4].to(device); sc = s[5].to(device)
            wdl = s[6].to(device); src = s[7].to(device)
            loader.release(si)

            y_cp = torch.where(src == 0, sc * 0.585, torch.where(src == 1, sc * 0.48, sc))
            p_sc = torch.sigmoid(y_cp / 240.0)
            p_tgt = torch.where(wdl >= 0.0, 0.95 * p_sc + 0.05 * wdl, p_sc)
            p_wide = torch.sigmoid(y_cp / 700.0)

            opt.zero_grad(set_to_none=True)
            with torch.amp.autocast("cuda", dtype=torch.float16):
                pred_cp = model(pc_g, att_g, kb8, bkt, mat)
                s_scales = torch.exp(torch.clamp(model.log_s_scale, -0.7, 1.1))
                s_idx = torch.clamp(src.long(), 0, 1)
                eff_scale = torch.where(src < 2, s_scales[s_idx, bkt], torch.ones_like(pred_cp))
                eff_tempo = torch.where(src < 2, model.s_tempo[s_idx, bkt] * 50.0, torch.zeros_like(pred_cp))
                pred_al = pred_cp * eff_scale + eff_tempo
                loss = F.mse_loss(torch.sigmoid(pred_al / 240.0), p_tgt) + 0.15 * F.mse_loss(torch.sigmoid(pred_al / 700.0), p_wide)

            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            scaler.step(opt)
            scaler.update()
            with torch.no_grad():
                model.emb_kb8.weight[8 * 12 * 64].zero_()

            l_acc += float(loss.item()); l_cnt += 1
            if step % ev == 0 or step == steps:
                dt = time.perf_counter() - t0
                pos_m = (step * args.batch) / 1e6
                sd, q, t, ord_, sl = eval_val(model, vp, d, device)
                star = ""
                if sd < best_sd:
                    best_sd = sd; star = " *"
                    torch.save({"args": vars(args), "state_dict": model.state_dict(), "unseen_sd": sd}, BIG / f"models/{args.name}.pt")
                print(f"  step {step:5d} ({pos_m:5.1f}M) | lr={lr:.5f} | loss={l_acc/l_cnt:.5f} | "
                      f"all={sd:5.1f} q={q:5.1f} t={t:5.1f} ord={ord_:5.2f}% sl={sl:.3f} | {pos_m/max(dt,1e-6):.2f}M/s{star}", flush=True)
                l_acc, l_cnt = 0.0, 0
    finally:
        loader.close()
    print(f"BEST {args.name}: all_sd={best_sd:.2f}", flush=True)


if __name__ == "__main__":
    main()
