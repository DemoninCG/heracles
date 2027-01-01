"""Timebox 1B (Frontier 1): Train a ~35 KiB, +4.2%-clock 68000-Native Quiet-Move Policy Network
(P1_Policy68k) that REUSES Heracles 3.6's OWN ALREADY-MAINTAINED H112 accumulator (ZERO extra
incremental updates!) + fast 13-bit O(1) move flags!

Runs ONLY at depth>=2 quiet-move generation (~3.8% of nodes -> ~350 clocks/count = 1.04x!).
Trains on tens of millions of Stockfish deep-search quiet best-moves directly from test80 & sf-searchtree-000!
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

import train_gpu as tg

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"
PDLL_PATH = BIG / "build/policy_loader.dll"
T80_PATH = BIG / "data/test80-2022-08-aug-16tb7p.v6-dd.min.binpack"
ST_PATH = BIG / "data/sf-searchtree-000.v6.binpack"
MAX_QM = 48
POL_MAGIC = 0x504F4C31  # "POL1"


def get_pdll():
    dll = ctypes.CDLL(str(PDLL_PATH))
    dll.pmix_create.argtypes = [ctypes.c_size_t, ctypes.c_uint64]
    dll.pmix_create.restype = ctypes.c_void_p
    dll.pmix_add_stream.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_float, ctypes.c_int]
    dll.pmix_prefill.argtypes = [ctypes.c_void_p]
    dll.pmix_next_batch.argtypes = [ctypes.c_void_p, ctypes.c_int] + [ctypes.c_void_p] * 10
    dll.pmix_next_batch.restype = ctypes.c_int
    dll.pmix_destroy.argtypes = [ctypes.c_void_p]
    return dll


class Policy68kNet(nn.Module):
    """Ultra-compact 68000-native factorized quiet-move policy (~55k params -> ~38 KiB on floppy!):
      1. Board context ctx[K] from FROZEN Heracles 3.6 H112 accumulator [au(112), at(112)] (ZERO extra L0 work!)
      2. Factorized per-move scorer:
         score(pt, fr, to, fl) =
             ctx . U_from[pt, fr] + b_from[pt, fr]
           + ctx . V_to[pt, to]   + b_to[pt, to]
           + F_from[pt, fr] . F_to[pt, to]          (rank-R move geometry!)
           + kb8_to[kb8, pt, to]
           + (ctx . W_fl[pt, :] + b_fl[bkt, pt, :]) on 13 tactical move flags
           + mlp_fl(pt, 13 flags)                   (2-layer tiny interaction of escape/safe/threat!)
    """
    def __init__(self, K: int = 32, R: int = 16, qat: bool = True):
        super().__init__()
        self.K = K
        self.R = R
        self.qat = qat

        # Frozen Heracles 3.6 H112 accumulator weights (loaded from x1_check.envnet!)
        self.register_buffer("h36_w0", torch.zeros(769, 112))
        self.register_buffer("h36_b0", torch.zeros(112))

        # Board context projection [224 -> K] + phase-bucket bias
        self.w_ctx = nn.Parameter(torch.empty(224, K))
        self.b_ctx = nn.Parameter(torch.zeros(8, K))

        # From / To board-conditioned embeddings + biases
        self.u_from = nn.Parameter(torch.empty(6 * 64, K))
        self.b_from = nn.Parameter(torch.zeros(6 * 64))
        self.v_to = nn.Parameter(torch.empty(6 * 64, K))
        self.b_to = nn.Parameter(torch.zeros(6 * 64))

        # Rank-R factorized From-To move geometry per piece type
        self.f_from = nn.Parameter(torch.empty(6 * 64, R))
        self.f_to = nn.Parameter(torch.empty(6 * 64, R))

        # King-bucket destination prior
        self.kb8_to = nn.Parameter(torch.zeros(8 * 6 * 64))

        # Tactical 13-bit move flags: board-conditioned + phase-conditioned + 2-layer interaction
        self.w_fl_ctx = nn.Parameter(torch.empty(6, 13, K))
        self.b_fl_bkt = nn.Parameter(torch.zeros(8, 6, 13))
        self.fl_h1 = nn.Parameter(torch.empty(6, 13, 16))
        self.fl_b1 = nn.Parameter(torch.zeros(6, 16))
        self.fl_h2 = nn.Parameter(torch.zeros(6, 16))

        self.register_buffer("fl_shifts", torch.arange(13, dtype=torch.int32))
        self._init_weights()

    def _init_weights(self):
        with torch.no_grad():
            nn.init.normal_(self.w_ctx, 0.0, 1.0 / math.sqrt(224))
            nn.init.normal_(self.u_from, 0.0, 0.25 / math.sqrt(self.K))
            nn.init.normal_(self.v_to, 0.0, 0.25 / math.sqrt(self.K))
            nn.init.normal_(self.f_from, 0.0, 0.35 / math.sqrt(self.R))
            nn.init.normal_(self.f_to, 0.0, 0.35 / math.sqrt(self.R))
            nn.init.normal_(self.w_fl_ctx, 0.0, 0.25 / math.sqrt(self.K))
            nn.init.normal_(self.fl_h1, 0.0, 0.5 / math.sqrt(13))
            nn.init.normal_(self.fl_h2, 0.0, 0.2)

    def load_frozen_h36(self, path: Path):
        with open(path, "rb") as f:
            hdr = np.fromfile(f, dtype=np.int32, count=8)
            _, _, _, H0, in0, _, _, _ = hdr
            assert H0 == 112 and in0 == 768
            w0 = np.fromfile(f, dtype=np.float32, count=in0 * H0).reshape(in0, H0)
            b0 = np.fromfile(f, dtype=np.float32, count=256)[:H0]
        with torch.no_grad():
            self.h36_w0[:768].copy_(torch.from_numpy(w0))
            self.h36_w0[768].zero_()
            self.h36_b0.copy_(torch.from_numpy(b0))

    def forward(self, us_idx, th_idx, kb8, bkt, mv_pt, mv_fr, mv_to, mv_fl, mv_mk):
        # 1. Exact frozen Heracles 3.6 H112 accumulator (ZERO extra L0 work on 68000!)
        au = torch.clamp(F.embedding(us_idx, self.h36_w0).sum(dim=1) + self.h36_b0, 0.0, 1.0)
        at = torch.clamp(F.embedding(th_idx, self.h36_w0).sum(dim=1) + self.h36_b0, 0.0, 1.0)
        acc = torch.cat([au, at], dim=1)  # [B, 224]
        if self.qat:
            acc = tg.STEQuant3.apply(acc)
        ctx = torch.clamp(acc @ self.w_ctx + self.b_ctx[bkt], 0.0, 1.0)  # [B, K]
        if self.qat:
            ctx = tg.STEQuant3.apply(ctx)

        # 2. Factorized per-move scoring across all M=48 slots
        pfr = mv_pt * 64 + mv_fr  # [B, M]
        pto = mv_pt * 64 + mv_to  # [B, M]

        # Board-conditioned from + to scores
        uf = self.u_from[pfr]  # [B, M, K]
        vt = self.v_to[pto]    # [B, M, K]
        s_ctx = ((uf + vt) * ctx.unsqueeze(1)).sum(dim=-1) + self.b_from[pfr] + self.b_to[pto]

        # Rank-R From-To move geometry prior
        s_geo = (self.f_from[pfr] * self.f_to[pto]).sum(dim=-1)

        # King-bucket destination prior
        s_kb = self.kb8_to[kb8.unsqueeze(1) * 384 + pto]

        # 13 tactical move flags
        fl_bits = ((mv_fl.unsqueeze(-1) >> self.fl_shifts) & 1).float()  # [B, M, 13]
        # Board-conditioned flag weights: w_fl_ctx[mv_pt] -> [B, M, 13, K] dot ctx -> [B, M, 13]
        # Efficiently compute ctx_fl[B, 6, 13] = einsum("bk,pfk->bpf", ctx, w_fl_ctx) ONCE per board!
        ctx_fl = torch.einsum("bk,pfk->bpf", ctx, self.w_fl_ctx) + self.b_fl_bkt[bkt]  # [B, 6, 13]
        B_sz, M_sz = mv_pt.shape
        b_idx = torch.arange(B_sz, device=mv_pt.device).unsqueeze(1).expand(B_sz, M_sz)
        w_m = ctx_fl[b_idx, mv_pt]  # [B, M, 13]
        s_fl = (fl_bits * w_m).sum(dim=-1)

        # Tiny nonlinear flag interaction per piece type (escape + safe + threat + check!)
        h_fl = torch.clamp(torch.einsum("bmf,bmfh->bmh", fl_bits, self.fl_h1[mv_pt]) + self.fl_b1[mv_pt], 0.0, 1.0)
        s_fl2 = (h_fl * self.fl_h2[mv_pt]).sum(dim=-1)

        logits = s_ctx + s_geo + s_kb + s_fl + s_fl2
        logits = logits.masked_fill(mv_mk == 0, -1e9)
        return logits, ctx


class AsyncPolicyLoader:
    def __init__(self, B, seed=42, skip=0, cap=262144):
        self.dll = get_pdll()
        self.h = self.dll.pmix_create(cap, seed)
        # 100% pure test80 Stockfish game best-moves (sf-searchtree e.move is 92.5% dummy pawn chains!)
        self.dll.pmix_add_stream(self.h, str(T80_PATH).encode(), 1.0, skip)
        self.dll.pmix_prefill(self.h)
        self.B = B
        self.slots = []
        for _ in range(3):
            self.slots.append((
                torch.empty((B, 32), dtype=torch.int32, pin_memory=True),
                torch.empty((B, 32), dtype=torch.int32, pin_memory=True),
                torch.empty(B, dtype=torch.uint8, pin_memory=True),
                torch.empty(B, dtype=torch.uint8, pin_memory=True),
                torch.empty((B, MAX_QM), dtype=torch.uint8, pin_memory=True),
                torch.empty((B, MAX_QM), dtype=torch.uint8, pin_memory=True),
                torch.empty((B, MAX_QM), dtype=torch.uint8, pin_memory=True),
                torch.empty((B, MAX_QM), dtype=torch.uint16, pin_memory=True),
                torch.empty((B, MAX_QM), dtype=torch.uint8, pin_memory=True),
                torch.empty(B, dtype=torch.int32, pin_memory=True),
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
            self.dll.pmix_next_batch(self.h, self.B, *(ctypes.c_void_p(t.data_ptr()) for t in s))
            self.ready_q.put(si)

    def acquire(self):
        si = self.ready_q.get()
        return si, self.slots[si]

    def release(self, si):
        self.free_q.put(si)

    def close(self):
        self.stop_ev.set()
        self.thr.join(timeout=2.0)
        self.dll.pmix_destroy(self.h)


def export_pol68k(model: Policy68kNet, out_path: Path):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "wb") as f:
        hdr = np.array([POL_MAGIC, model.K, model.R, int(model.qat), 0, 0, 0, 0], dtype=np.int32)
        hdr.tofile(f)
        for t in [
            model.w_ctx, model.b_ctx,
            model.u_from, model.b_from, model.v_to, model.b_to,
            model.f_from, model.f_to, model.kb8_to,
            model.w_fl_ctx, model.b_fl_bkt, model.fl_h1, model.fl_b1, model.fl_h2,
        ]:
            t.detach().cpu().numpy().astype(np.float32).tofile(f)
    print(f"Exported .pol68k -> {out_path}", flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--name", default="P1_Policy68k_K32_R16")
    p.add_argument("--K", type=int, default=32)
    p.add_argument("--R", type=int, default=16)
    p.add_argument("--positions", type=int, default=40_000_000)
    p.add_argument("--batch", type=int, default=4096)
    p.add_argument("--lr", type=float, default=4.0e-3)
    p.add_argument("--lr-min", type=float, default=1.0e-4)
    p.add_argument("--eval-every", type=int, default=8_000_000)
    args = p.parse_args()

    device = torch.device("cuda")
    model = Policy68kNet(args.K, args.R, qat=True).to(device)
    model.load_frozen_h36(tg.X1_ENVNET)
    n_params = sum(p.numel() for p in model.parameters())
    print(f"=== {args.name} | K={args.K} R={args.R} QAT=3bit | params={n_params:,} (~{n_params*0.65/1024:.0f} KiB floppy!) ===", flush=True)

    # Grab a fixed 32,768-position unseen test80 validation set (skip=0; train skips past val!)
    val_loader = AsyncPolicyLoader(4096, seed=99999, skip=0, cap=65536)
    val_batches = []
    for _ in range(8):
        si, s = val_loader.acquire()
        val_batches.append(tuple(t.clone() for t in s))
        val_loader.release(si)
    val_loader.close()

    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    loader = AsyncPolicyLoader(args.batch, seed=42, skip=400000, cap=262144)
    steps = max(1, args.positions // args.batch)
    ev = max(1, args.eval_every // args.batch)
    best_top1 = 0.0
    t0 = time.perf_counter()

    try:
        for step in range(1, steps + 1):
            prog = step / steps
            lr = args.lr * (prog / 0.03) if prog < 0.03 else args.lr_min + 0.5 * (args.lr - args.lr_min) * (1 + math.cos(math.pi * (prog - 0.03) / 0.97))
            for pg in opt.param_groups:
                pg["lr"] = lr
            si, s = loader.acquire()
            us = s[0].to(device).long(); th = s[1].to(device).long()
            kb8 = s[2].to(device).long(); bkt = s[3].to(device).long()
            pt = s[4].to(device).long(); fr = s[5].to(device).long(); to = s[6].to(device).long()
            fl = s[7].to(device).int(); mk = s[8].to(device); tgt = s[9].to(device).long()
            loader.release(si)

            opt.zero_grad(set_to_none=True)
            logits, _ = model(us, th, kb8, bkt, pt, fr, to, fl, mk)
            loss = F.cross_entropy(logits, tgt)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            opt.step()

            if step % ev == 0 or step == steps:
                model.eval()
                c1 = c3 = c5 = tot = 0; vloss = 0.0; act_ctx = 0.0
                with torch.no_grad():
                    for vb in val_batches:
                        us_v = vb[0].to(device).long(); th_v = vb[1].to(device).long()
                        kb_v = vb[2].to(device).long(); bk_v = vb[3].to(device).long()
                        pt_v = vb[4].to(device).long(); fr_v = vb[5].to(device).long(); to_v = vb[6].to(device).long()
                        fl_v = vb[7].to(device).int(); mk_v = vb[8].to(device); tg_v = vb[9].to(device).long()
                        lg, cx = model(us_v, th_v, kb_v, bk_v, pt_v, fr_v, to_v, fl_v, mk_v)
                        vloss += float(F.cross_entropy(lg, tg_v).item()) * len(tg_v)
                        act_ctx += float((cx > 0).float().mean().item()) * len(tg_v)
                        top5 = lg.topk(5, dim=1).indices
                        c1 += int((top5[:, 0] == tg_v).sum().item())
                        c3 += int((top5[:, :3] == tg_v.unsqueeze(1)).any(dim=1).sum().item())
                        c5 += int((top5 == tg_v.unsqueeze(1)).any(dim=1).sum().item())
                        tot += len(tg_v)
                model.train()
                t1, t3, t5 = 100.0 * c1 / tot, 100.0 * c3 / tot, 100.0 * c5 / tot
                pos_m = step * args.batch / 1e6
                star = ""
                if t1 > best_top1:
                    best_top1 = t1; star = " *"
                    torch.save({"args": vars(args), "state_dict": model.state_dict(), "top1": t1, "top3": t3}, BIG / f"models/{args.name}.pt")
                    export_pol68k(model, BIG / f"models/{args.name}.pol68k")
                print(f"  step {step:5d} ({pos_m:5.1f}M) | ce={vloss/tot:.4f} | top1={t1:5.2f}% top3={t3:5.2f}% top5={t5:5.2f}% "
                      f"actCtx={100*act_ctx/tot:4.1f}% | {pos_m/(time.perf_counter()-t0):.2f}M/s{star}", flush=True)
    finally:
        loader.close()
    print(f"BEST {args.name}: top1={best_top1:.2f}%", flush=True)


if __name__ == "__main__":
    main()
