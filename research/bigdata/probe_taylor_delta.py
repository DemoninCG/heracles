"""Timebox 2A (Frontier 2): Quantify Per-Piece & First-Order Taylor Delta Compilation
across 1-ply, 2-ply, and 3-ply descendant positions from real unseen dev positions!

Compares exact teacher (G3_Hybrid_KB8_GNN_R3, 88 cp) on child C against:
  1. Baseline H3.6(C) alone (zero rare eval)
  2. Scalar inheritance:  H3.6(C) + gain * (G3(P) - H3.6(P))           [current MAIN:2/3]
  3. Per-piece G3 delta:  scalar + O(1) correction when C captures/moves a piece using G3's v_pc[sq]
  4. 1st-order Taylor dPSQT: G3(P) + sum_{changed pieces} (dG3/d_piece_sq)  [exact autograd Jacobian at P!]
  5. Hybrid H3.6 + Taylor residual: H3.6(C) + (G3(P)-H3.6(P)) + d(G3-H3.6)/d_piece_sq

Runs in ~60s on CPU/GPU and tells us mathematically whether Frontier 2 (rare depth>=2/3 compilation)
can recover most of depth>=1 accuracy at <5-10% speed cost!
"""
import gzip
from pathlib import Path
import random
import chess
import numpy as np
import torch

import eval_trees as et
import train_gpu as tg
import train_hybrid_gnn as thg
from check_scales import load_envnet_h112, eval_h112

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"

PT_MAP = {chess.PAWN: 0, chess.KNIGHT: 1, chess.BISHOP: 2, chess.ROOK: 3, chess.QUEEN: 4, chess.KING: 5}
MAT_VAL = [100, 320, 330, 500, 900, 0]
PHASE_W = [0, 1, 1, 2, 4, 0]
BUCKET = [0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7]


def board_to_arrays(b: chess.Board):
    sq = np.zeros(32, np.uint8)
    pc = np.zeros(32, np.uint8)
    nf = 0; wk = 0; bk = 0; mat_w = 0; phase = 0
    for s, piece in b.piece_map().items():
        c = 0 if piece.color == chess.WHITE else 1
        pt = PT_MAP[piece.piece_type]
        sq[nf] = s
        pc[nf] = c * 6 + pt
        if pt == 5:
            if c == 0: wk = s
            else: bk = s
        mat_w += MAT_VAL[pt] if c == 0 else -MAT_VAL[pt]
        phase += PHASE_W[pt]
        nf += 1
    stm = 0 if b.turn == chess.WHITE else 1
    bkt = BUCKET[min(phase, 24)]
    mat_stm = float(mat_w if stm == 0 else -mat_w)
    return sq, pc, nf, stm, wk, bk, bkt, mat_stm


def batch_eval_h36(boards, hnet):
    N = len(boards)
    sq = np.zeros((N, 32), np.uint8); pc = np.zeros((N, 32), np.uint8)
    nf = np.zeros(N, np.uint8); stm = np.zeros(N, np.uint8)
    wk = np.zeros(N, np.uint8); bk = np.zeros(N, np.uint8)
    bkt = np.zeros(N, np.int32); mat_stm = np.zeros(N, np.float32)
    for i, b in enumerate(boards):
        sq[i], pc[i], nf[i], stm[i], wk[i], bk[i], bkt[i], mat_stm[i] = board_to_arrays(b)
    d = {"sq": sq, "pc": pc, "nf": nf, "stm": stm, "wk": wk, "bk": bk}
    u, t, _, _ = et.extract_features(0, d)
    return eval_h112(hnet, u, t, bkt, mat_stm)


@torch.no_grad()
def batch_eval_g3(boards, model, dll, device):
    """Return G3 eval (STM cp) AND per-piece contextual value map [N, 64] (White-POV cp)."""
    N = len(boards)
    sq = np.zeros((N, 32), np.uint8); pc = np.zeros((N, 32), np.uint8)
    nf = np.zeros(N, np.uint8); stm = np.zeros(N, np.uint8)
    wk = np.zeros(N, np.uint8); bk = np.zeros(N, np.uint8)
    bkt = np.zeros(N, np.int32); mat_stm = np.zeros(N, np.float32)
    for i, b in enumerate(boards):
        sq[i], pc[i], nf[i], stm[i], wk[i], bk[i], bkt[i], mat_stm[i] = board_to_arrays(b)
    ut = np.empty((N, 32), np.int32); up = np.empty((N, 32), np.int32)
    tt = np.empty((N, 32), np.int32); tp = np.empty((N, 32), np.int32)
    fl = np.empty((N, 32), np.uint8); mk = np.empty((N, 32), np.uint8)
    adj = np.empty((N, 8, 32), np.int32)
    dll.extract_hybrid(
        N, sq.ctypes.data, pc.ctypes.data, nf.ctypes.data, stm.ctypes.data, wk.ctypes.data, bk.ctypes.data,
        ut.ctypes.data, up.ctypes.data, tt.ctypes.data, tp.ctypes.data, fl.ctypes.data, mk.ctypes.data, adj.ctypes.data,
    )
    preds = np.empty(N, np.float32)
    pc_val = np.zeros((N, 64), np.float32)
    for i in range(0, N, 2048):
        j = min(N, i + 2048)
        b_t = torch.from_numpy(bkt[i:j]).to(device).long()
        mk_t = torch.from_numpy(mk[i:j]).to(device).float()
        out, _, _, h = model(
            torch.from_numpy(ut[i:j]).to(device).long(),
            torch.from_numpy(up[i:j]).to(device).long(),
            torch.from_numpy(tt[i:j]).to(device).long(),
            torch.from_numpy(tp[i:j]).to(device).long(),
            torch.from_numpy(fl[i:j]).to(device).long(),
            mk_t,
            torch.from_numpy(adj[i:j]).to(device),
            b_t,
            torch.from_numpy(mat_stm[i:j]).to(device),
        )
        preds[i:j] = out.cpu().numpy()
        # Per-piece GNN contextual readout contribution (STM cp -> convert to White POV!)
        pv = ((model.w_pc[b_t].unsqueeze(1) * (h * h) + model.u_pc[b_t].unsqueeze(1) * h) * mk_t.unsqueeze(-1)).sum(dim=-1) * 400.0
        pv_np = pv.cpu().numpy()
        for k in range(j - i):
            sign = 1.0 if stm[i + k] == 0 else -1.0
            for p_idx in range(nf[i + k]):
                pc_val[i + k, sq[i + k, p_idx]] = sign * pv_np[k, p_idx]
    return preds, pc_val, stm


def compute_taylor_psqt(board: chess.Board, model, dll, device):
    """Exact 1st-order Taylor local delta table d(G3_white)/d(piece_presence[c, pt, sq]) via 1 backward pass!
    Note: Since G3 takes discrete KB8+plain embeddings, the exact linear sensitivity of G3 to adding/removing
    piece (c, pt) on square s is the dot product of dG3/d(pos_acc_u, pos_acc_t) with that feature's embedding!
    (Plus GNN per-piece removal sensitivity dG3/dh_i . h_i for existing pieces!)
    Returns:
      psqt_delta[12, 64] (White-POV cp change when adding piece pc on square sq)
      exist_gnn[64]      (White-POV cp GNN contribution of existing piece on square sq via h_i . dG3/dh_i)
    """
    sq, pc, nf, stm, wk, bk, bkt, mat_stm = board_to_arrays(board)
    sq1 = sq[None]; pc1 = pc[None]; nf1 = np.array([nf], np.uint8)
    stm1 = np.array([stm], np.uint8); wk1 = np.array([wk], np.uint8); bk1 = np.array([bk], np.uint8)
    ut = np.empty((1, 32), np.int32); up = np.empty((1, 32), np.int32)
    tt = np.empty((1, 32), np.int32); tp = np.empty((1, 32), np.int32)
    fl = np.empty((1, 32), np.uint8); mk = np.empty((1, 32), np.uint8)
    adj = np.empty((1, 8, 32), np.int32)
    dll.extract_hybrid(
        1, sq1.ctypes.data, pc1.ctypes.data, nf1.ctypes.data, stm1.ctypes.data, wk1.ctypes.data, bk1.ctypes.data,
        ut.ctypes.data, up.ctypes.data, tt.ctypes.data, tp.ctypes.data, fl.ctypes.data, mk.ctypes.data, adj.ctypes.data,
    )
    ut_t = torch.from_numpy(ut).to(device).long()
    up_t = torch.from_numpy(up).to(device).long()
    tt_t = torch.from_numpy(tt).to(device).long()
    tp_t = torch.from_numpy(tp).to(device).long()
    fl_t = torch.from_numpy(fl).to(device).long()
    mk_t = torch.from_numpy(mk).to(device).float()
    adj_t = torch.from_numpy(adj).to(device)
    bkt_t = torch.tensor([bkt], device=device, dtype=torch.long)

    # Differentiate G3 w.r.t. pre-clamp positional accumulators (raw_u, raw_t) AND initial GNN node embeddings h0!
    raw_u = (model.pos_plain(up_t) + model.pos_kb8(ut_t) + model.b0_pos).detach().requires_grad_(True)
    raw_t = (model.pos_plain(tp_t) + model.pos_kb8(tt_t) + model.b0_pos).detach().requires_grad_(True)
    m_exp = mk_t.unsqueeze(-1)
    h0 = (model.g_plain(up_t) + model.g_kb8(ut_t) + model.g_flags(fl_t) + model.gb0).detach().requires_grad_(True)

    au = torch.clamp(raw_u, 0.0, 1.0)
    at = torch.clamp(raw_t, 0.0, 1.0)
    hu = torch.relu(au - 0.5); ht = torch.relu(at - 0.5)
    w1_b, u1_b, h1_b = model.w1[bkt_t], model.u1[bkt_t], model.h1[bkt_t]
    o = model.b1[bkt_t] + (
        w1_b[:, 0] * (au * au) + w1_b[:, 1] * (at * at)
        + u1_b[:, 0] * au + u1_b[:, 1] * at
        + h1_b[:, 0] * (hu * hu) + h1_b[:, 1] * (ht * ht)
    ).sum(dim=1)

    h = torch.clamp(h0, 0.0, 1.0) * m_exp
    adj_u = thg.gn.unpack_adj_gpu(adj_t, model.bit_shifts)
    for t_r in range(model.rounds):
        hq = tg.STEQuant3.apply(h) if model.qat else h
        msg = torch.einsum("bud,rdk->bruk", hq, model.w_rel[t_r])
        agg = torch.einsum("brvu,bruk->bvk", adj_u, msg)
        h = torch.clamp(h + agg + torch.matmul(hq, model.w_self[t_r]) + model.b_mp[t_r], 0.0, 1.0) * m_exp

    o = o + ((model.w_pc[bkt_t].unsqueeze(1) * (h * h) + model.u_pc[bkt_t].unsqueeze(1) * h) * m_exp).sum(dim=(1, 2))
    is_own = ((fl_t & 1) == 1).float().unsqueeze(-1) * m_exp
    is_en = ((fl_t & 1) == 0).float().unsqueeze(-1) * m_exp
    h_own, h_en = h * is_own, h * is_en
    g_pool = torch.cat([h_own.sum(1) * 0.125, h_own.max(1).values, h_en.sum(1) * 0.125, h_en.max(1).values], dim=1)
    qa = tg.STEQuant3.apply(au) if model.qat else au
    qt = tg.STEQuant3.apply(at) if model.qat else at
    x_joint = torch.cat([qa, qt, g_pool], dim=1)
    h2 = torch.clamp(torch.bmm(x_joint.unsqueeze(1), model.w2[bkt_t]).squeeze(1) + model.b2[bkt_t], 0.0, 1.0)
    z2 = torch.cat([h2, h2 * h2], dim=1)
    h3 = torch.clamp(torch.bmm(z2.unsqueeze(1), model.w3[bkt_t]).squeeze(1) + model.b3[bkt_t], 0.0, 1.0)
    z3 = torch.cat([h3, h3 * h3], dim=1)
    o = o + (z3 * model.w3_out[bkt_t]).sum(dim=1)
    val_stm = o[0] * 400.0
    val_stm.backward()

    sign = 1.0 if stm == 0 else -1.0
    gu = (raw_u.grad[0] * sign).detach()  # [H_pos]
    gt = (raw_t.grad[0] * sign).detach()  # [H_pos]
    gh0 = (h0.grad[0] * sign).detach()    # [32, D]

    # Compile local PSQT[12, 64] = exact directional derivative of G3 positional stream for all 768 (pc, sq)!
    def env_kb8(mksq):
        f = mksq & 7; r = mksq >> 3
        if r == 0: return 0 if f <= 1 else (1 if f == 2 else 2)
        if r == 1: return 3 if f <= 1 else 4
        if r <= 3: return 5 if f <= 1 else 6
        return 7

    ksq_u = wk if stm == 0 else bk
    ksq_t = bk if stm == 0 else wk
    flip_u = (56 if stm == 1 else 0) ^ (7 if (ksq_u & 7) >= 4 else 0)
    flip_t = (56 if stm == 0 else 0) ^ (7 if (ksq_t & 7) >= 4 else 0)
    kbu = env_kb8(ksq_u ^ flip_u)
    kbt = env_kb8(ksq_t ^ flip_t)

    # Pre-dot all 768 plain+kb8 rows with gu and gt in 2 matmuls!
    w_u = model.pos_plain.weight[:768] + model.pos_kb8.weight[kbu * 768:(kbu + 1) * 768]
    w_t = model.pos_plain.weight[:768] + model.pos_kb8.weight[kbt * 768:(kbt + 1) * 768]
    dot_u = (w_u @ gu).detach().cpu().numpy()  # [768]
    dot_t = (w_t @ gt).detach().cpu().numpy()  # [768]

    psqt = np.zeros((12, 64), np.float32)
    for c in range(2):
        for pt in range(6):
            pc_id = c * 6 + pt
            ru = c ^ stm
            rt = ru ^ 1
            for s in range(64):
                fu = (ru * 6 + pt) * 64 + (s ^ flip_u)
                ft = (rt * 6 + pt) * 64 + (s ^ flip_t)
                psqt[pc_id, s] = dot_u[fu] + dot_t[ft]

    # GNN per-piece removal sensitivity: dot(h0[i], gh0[i]) for each occupied square
    gnn_sens = np.zeros(64, np.float32)
    h0_np = h0[0].detach().cpu().numpy()
    gh0_np = gh0.cpu().numpy()
    for i in range(nf):
        gnn_sens[sq[i]] = float(np.dot(h0_np[i], gh0_np[i]))
    return psqt, gnn_sens


def main():
    device = torch.device("cpu")  # Keep GPU 100% free for G5!
    ck = torch.load(BIG / "models/G3_Hybrid_KB8_GNN_R3.pt", weights_only=False, map_location="cpu")
    a = ck["args"]
    model = thg.HybridKB8GNN(a["H_pos"], a["D"], a["rounds"], a["l2"], a["l3"], a["qat"]).to(device)
    model.load_state_dict(ck["state_dict"], strict=False)
    model.eval()
    dll = thg.get_hdll()
    cal_x1 = ROOT / "research/envelope/models/x1_check_cal.envnet"
    hnet = load_envnet_h112(cal_x1 if cal_x1.exists() else tg.X1_ENVNET)

    # Sample 150 distinct non-check middlegame/endgame root positions from unseen screen book
    with gzip.open(ROOT / "research/live/matches/screen.jsonl.gz", "rt") as f:
        import json
        fens = [json.loads(line)["fen"] for line in f]
    rng = random.Random(42)
    rng.shuffle(fens)
    roots = []
    for fen in fens:
        b = chess.Board(fen)
        if not b.is_check() and len(list(b.legal_moves)) >= 10:
            # Play 6 random legal plies into a real tactical middlegame position!
            for _ in range(6):
                ms = list(b.legal_moves)
                if not ms or b.is_game_over(): break
                b.push(rng.choice(ms))
            if not b.is_check() and not b.is_game_over():
                roots.append(b.copy())
        if len(roots) >= 120:
            break

    print(f"Timebox 2A: Testing 1st-order Taylor & Per-Piece Delta Compilation on {len(roots)} positions (plies 1..3)...", flush=True)

    # For each root P, sample:
    #   ply 1: up to 10 legal moves (mix of captures & quiets)
    #   ply 2: up to 10 random 2-ply paths
    #   ply 3: up to 10 random 3-ply paths
    # Evaluate exact G3(P), H3.6(P), Taylor PSQT(P), per-piece GNN value(P), and exact G3(C), H3.6(C)!
    by_ply = {1: [], 2: [], 3: []}
    by_type = {"quiet1": [], "cap1": []}

    all_parents = roots
    g3_p, pv_p, stm_p = batch_eval_g3(all_parents, model, dll, device)
    h36_p = batch_eval_h36(all_parents, hnet)
    # Convert to White POV (so sign flips across plies don't confuse residual arithmetic!)
    g3_p_w = np.where(stm_p == 0, g3_p, -g3_p)
    h36_p_w = np.where(stm_p == 0, h36_p, -h36_p)
    # Strip mean tempo difference (tempo_w ~ half of stm offset) -> focus on within-parent move delta!

    for idx, P in enumerate(all_parents):
        psqt, gnn_sens = compute_taylor_psqt(P, model, dll, device)
        mat_p_w = sum(MAT_VAL[PT_MAP[p.piece_type]] * (1 if p.color == chess.WHITE else -1) for p in P.piece_map().values())
        # Collect descendants at ply 1, 2, 3
        desc = []  # (ply, is_cap1, child_board, moved_deltas_taylor, gnn_cap_delta, mat_delta)
        moves1 = list(P.legal_moves)
        caps1 = [m for m in moves1 if P.is_capture(m)]
        qu1 = [m for m in moves1 if not P.is_capture(m)]
        sample1 = caps1[:5] + rng.sample(qu1, min(6, len(qu1)))

        def board_diff_taylor(B0: chess.Board, B1: chess.Board):
            pm0 = B0.piece_map(); pm1 = B1.piece_map()
            d_tay = 0.0; d_pv = 0.0; d_gs = 0.0; d_mat = 0.0
            for s in set(pm0.keys()) | set(pm1.keys()):
                p0 = pm0.get(s); p1 = pm1.get(s)
                if p0 == p1: continue
                if p0 is not None:
                    c0 = 0 if p0.color == chess.WHITE else 1
                    pt0 = PT_MAP[p0.piece_type]
                    d_tay -= psqt[c0 * 6 + pt0, s]
                    d_mat -= MAT_VAL[pt0] if c0 == 0 else -MAT_VAL[pt0]
                    # Was this piece captured or moved?
                    d_pv -= pv_p[idx, s]
                    d_gs -= gnn_sens[s]
                if p1 is not None:
                    c1 = 0 if p1.color == chess.WHITE else 1
                    pt1 = PT_MAP[p1.piece_type]
                    d_tay += psqt[c1 * 6 + pt1, s]
                    d_mat += MAT_VAL[pt1] if c1 == 0 else -MAT_VAL[pt1]
            return d_tay, d_pv, d_gs, d_mat

        for m1 in sample1:
            b1 = P.copy(); b1.push(m1)
            if b1.is_check() or b1.is_game_over(): continue
            desc.append((1, P.is_capture(m1), b1, *board_diff_taylor(P, b1)))
            # Ply 2
            ms2 = list(b1.legal_moves)
            if ms2:
                m2 = rng.choice(ms2)
                b2 = b1.copy(); b2.push(m2)
                if not b2.is_check() and not b2.is_game_over():
                    desc.append((2, False, b2, *board_diff_taylor(P, b2)))
                    ms3 = list(b2.legal_moves)
                    if ms3:
                        m3 = rng.choice(ms3)
                        b3 = b2.copy(); b3.push(m3)
                        if not b3.is_check() and not b3.is_game_over():
                            desc.append((3, False, b3, *board_diff_taylor(P, b3)))

        if not desc:
            continue
        c_boards = [x[2] for x in desc]
        g3_c, _, stm_c = batch_eval_g3(c_boards, model, dll, device)
        h36_c = batch_eval_h36(c_boards, hnet)
        g3_c_w = np.where(stm_c == 0, g3_c, -g3_c)
        h36_c_w = np.where(stm_c == 0, h36_c, -h36_c)

        # Tempo strip on G3 vs H3.6 so even/odd plies are cleanly comparable
        # Note: White-POV tempo flips sign on odd plies! Measure residual error centered per-ply-parity!
        resid_p = g3_p_w[idx] - h36_p_w[idx]
        for k, (ply, is_cap, cb, d_tay, d_pv, d_gs, d_mat) in enumerate(desc):
            true_c = g3_c_w[k]
            h_c = h36_c_w[k]
            # 1. H3.6 alone
            e_h = h_c - true_c
            # 2. Scalar inheritance (gain=1.0 and gain=0.5)
            e_sc10 = (h_c + resid_p) - true_c
            e_sc05 = (h_c + 0.5 * resid_p) - true_c
            # 3. Pure Taylor PSQT (NO H3.6 eval of child at all!! O(1) 30 clocks!)
            e_tay_only = (g3_p_w[idx] + d_mat + d_tay) - true_c
            # 4. Taylor PSQT + GNN per-piece removal sensitivity (NO H3.6!)
            e_tay_gnn = (g3_p_w[idx] + d_mat + d_tay + 0.5 * d_pv) - true_c
            # 5. Scalar H3.6 + G3 per-piece contextual delta (v_pc)
            e_h_pv = (h_c + 0.5 * resid_p + 0.5 * d_pv) - true_c
            # 6. Scalar H3.6 + Taylor residual correction
            e_h_tay = (h_c + 0.5 * resid_p + 0.35 * (d_tay + d_mat - (h_c - h36_p_w[idx]))) - true_c
            row = (e_h, e_sc05, e_sc10, e_tay_only, e_tay_gnn, e_h_pv, e_h_tay, true_c, g3_p_w[idx], h_c, resid_p, d_tay + d_mat, d_pv, d_gs)
            by_ply[ply].append(row)
            if ply == 1:
                by_type["cap1" if is_cap else "quiet1"].append(row)

    def report(label, rows):
        arr = np.asarray(rows, np.float64)
        # Center each error column to strip constant STM tempo offset (odd vs even ply)
        sds = [float(np.std(arr[:, j])) for j in range(7)]
        # Also fit optimal linear OLS combo of [h_c, resid_p, d_tay_mat, d_pv, d_gs] -> true_c!
        y = arr[:, 7]
        X_sc = np.column_stack([np.ones(len(y)), arr[:, 9], arr[:, 10]])
        b_sc, *_ = np.linalg.lstsq(X_sc, y, rcond=None)
        sd_opt_sc = float(np.std(y - X_sc @ b_sc))

        X_all = np.column_stack([np.ones(len(y)), arr[:, 9], arr[:, 10], arr[:, 11], arr[:, 12], arr[:, 13]])
        b_all, *_ = np.linalg.lstsq(X_all, y, rcond=None)
        sd_opt_all = float(np.std(y - X_all @ b_all))

        X_no_h = np.column_stack([np.ones(len(y)), arr[:, 8], arr[:, 11], arr[:, 12], arr[:, 13]])
        b_nh, *_ = np.linalg.lstsq(X_no_h, y, rcond=None)
        sd_opt_nh = float(np.std(y - X_no_h @ b_nh))

        print(f"{label:12s} (N={len(y):4d}) | H3.6={sds[0]:5.1f} | sc0.5={sds[1]:5.1f} | opt_scalar={sd_opt_sc:5.1f} | "
              f"opt_scalar+Taylor+GNN={sd_opt_all:5.1f} (gain {sd_opt_sc-sd_opt_all:+4.1f} cp) | "
              f"NO_H36(G3(P)+Taylor)={sd_opt_nh:5.1f}")

    print("\nResidual SD (cp, tempo-centered) predicting exact G3(child) from parent P:")
    print("-" * 125)
    for ply in (1, 2, 3):
        report(f"Ply {ply}", by_ply[ply])
    for k in ("quiet1", "cap1"):
        report(f"Ply1 {k}", by_type[k])


if __name__ == "__main__":
    main()
