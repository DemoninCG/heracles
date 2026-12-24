#!/usr/bin/env python3
"""Export any Heracles 3.5 `pk_shallow` HV35 model (H=112, pk_H=64, pk_L2=0) to exact
host-and-68000 bit-identical C headers:
  1. `nnue_data_v33.h`: Main H112 trunk using exact W2 Rice encoding (`rice.h`),
     256-level quantile codebook, and §11 warm-board tempo calibration (`NNUE_B1[0..7]`)
     measured on the COMBINED integer (H112 + int8@64 PK) evaluator!
  2. `pk_data_v35.h`: Compact `int8 @ QA=64` Pawn-King residual weights (`192 x pk_H`
     weights, `pk_H` biases, `8 x 2 x pk_H` `int16` readout weights scaled to cp*256)
     plus exact 68000-identical biased SWAR-16 accumulation + `16K x 8 B` STM-shared
     `(pk_hash, bkt)` cache!

Also reports:
  - Exact P4 `x8` lane safety count (`|b0| + top32(per_sq max |w0|) <= 4095`) and
    optionally permutes the 112 hidden neurons to match Astra's exact `p4_eight[112]`
    slot mask (zero edits needed in `m68k_hot.S` when >= 75 lanes are safe!).
  - Exact raw DEFLATE size of both the Rice main trunk and the PK payload.
"""
import gzip
import json
import struct
from pathlib import Path
import sys
import zlib

import chess
import numpy as np

LAB = Path("/home/corban/heracles/heracles")
R3_GAMES = LAB / "review/measurement/v34/evidence/R3.jsonl.gz"

# Astra's exact P4 x8-safe slot mask on W112_s2-loop (75 ones, 37 zeros)
ASTRA_P4_EIGHT = [
    1,1,1,0,1,0,1,1,1,0,1,1,1,0,1,0,1,0,0,1,1,0,0,1,1,0,1,1,1,0,1,0,
    1,1,1,0,1,0,0,0,1,0,1,0,1,0,1,0,1,1,0,1,0,1,1,0,1,0,1,1,1,0,1,0,
    1,1,1,1,1,1,1,1,1,0,1,0,1,0,1,1,1,1,0,1,1,0,1,1,1,1,1,1,1,0,1,1,
    0,1,1,0,1,1,1,0,1,0,1,1,1,1,1,0,
]

PHASE_W = {chess.KNIGHT: 1, chess.BISHOP: 1, chess.ROOK: 2, chess.QUEEN: 4}
PHASE_TO_BKT = [0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7]  # matches engine/nnue.c!
TRAIN_PHASE_TO_BKT = [0,0,0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,7,7,7,7]


def read_v35(path: Path) -> dict:
    raw = Path(path).read_bytes()
    hdr = struct.unpack_from("<11i", raw, 0)
    magic, arch, H, n_kb, kb_mode, rf_delta, L2, l2_bkt, l2_skip, pk_H, pk_L2 = hdr
    assert magic == 0x35335648, f"Bad HV35 magic: {hex(magic)}"
    assert arch == 2 and H == 112 and n_kb == 1 and pk_L2 == 0, hdr
    off = 44
    def take(n):
        nonlocal off
        arr = np.frombuffer(raw, dtype="<f4", count=n, offset=off).copy()
        off += n * 4
        return arr
    w0 = take(768 * H).reshape(768, H)
    b0 = take(H)
    w1 = take(8 * 2 * H).reshape(8, 2, H)
    b1 = take(8)
    pk_w0 = take(192 * pk_H).reshape(192, pk_H)
    pk_b0 = take(pk_H)
    pk_w1 = take(8 * 2 * pk_H).reshape(8, 2, pk_H)
    assert off == len(raw), (off, len(raw))
    return dict(H=H, pk_H=pk_H, w0=w0, b0=b0, w1=w1, b1=b1,
                pk_w0=pk_w0, pk_b0=pk_b0, pk_w1=pk_w1)


def build_codebook(w0_128: np.ndarray, n_levels: int = 256) -> np.ndarray:
    """Build sorted unique int16 codebook (<=256 entries) minimizing MSE on 736*H weights."""
    rows = [i for i in range(768) if (i // 64) % 6 or 8 <= (i % 64) < 56]
    vals = np.rint(w0_128[rows]).astype(np.int64).ravel()
    lo, hi = int(vals.min()), int(vals.max())
    # Keep dense 1-step resolution near 0 where 90%+ of weights live, coarser in tails!
    # Start from quantile centroids + 1D Lloyd-Max refinement, rounded to unique int16s.
    qs = np.linspace(0.0, 1.0, n_levels)
    cb = np.quantile(vals, qs)
    # 8 Lloyd-Max iterations on a 1D histogram (exact & instant!)
    hist_v, hist_c = np.unique(vals, return_counts=True)
    hist_v_f = hist_v.astype(np.float64)
    hist_c_f = hist_c.astype(np.float64)
    for _ in range(12):
        idx = np.clip(np.searchsorted(cb, hist_v_f), 0, len(cb) - 1)
        prev = np.clip(idx - 1, 0, len(cb) - 1)
        take_prev = (idx > 0) & (np.abs(hist_v_f - cb[prev]) < np.abs(hist_v_f - cb[idx]))
        assign = np.where(take_prev, prev, idx)
        wsum = np.bincount(assign, weights=hist_v_f * hist_c_f, minlength=len(cb))
        csum = np.bincount(assign, weights=hist_c_f, minlength=len(cb))
        nz = csum > 0
        cb[nz] = wsum[nz] / csum[nz]
        cb = np.sort(cb)
    # Round to sorted unique integers, filling any collapsed slots from extreme/gap values
    u = sorted(set(int(round(x)) for x in cb))
    u = sorted(set(u) | {0, lo, hi})
    while len(u) < n_levels:
        # Insert midpoint of largest gap
        gaps = [(u[i+1] - u[i], i) for i in range(len(u) - 1)]
        g, i = max(gaps)
        if g <= 1:
            break
        u.insert(i + 1, (u[i] + u[i+1]) // 2)
    while len(u) > n_levels:
        # Remove interior entry with smallest combined gap
        best_i = min(range(1, len(u) - 1), key=lambda i: (u[i+1] - u[i-1]))
        u.pop(best_i)
    return np.array(u, dtype=np.int16)


def nearest_idx(vals_128: np.ndarray, cb: np.ndarray) -> np.ndarray:
    t = vals_128.astype(np.float64)
    cbf = cb.astype(np.float64)
    i = np.clip(np.searchsorted(cbf, t, side="left"), 0, len(cb) - 1)
    lo = np.clip(i - 1, 0, None)
    take = (i > 0) & (np.abs(t - cbf[lo]) < np.abs(t - cbf[i]))
    return np.where(take, lo, i).astype(np.uint8)


def rice_encode(idx_768_H: np.ndarray) -> bytes:
    """Exact encoder matching `engine/rice.h` (`rice_unpack()`)."""
    H = idx_768_H.shape[1]
    bits = []
    def put(val: int, n: int):
        for b in range(n - 1, -1, -1):
            bits.append((val >> b) & 1)

    for i in range(12):
        pt = i % 6 + 1
        start = 8 if pt == 1 else 0
        end = 64 - start
        for j in range(H):
            plane = idx_768_H[i * 64 : (i + 1) * 64, j].astype(np.int32)
            # Candidate centers: median and mean of active squares
            act = plane[start:end]
            cand_centers = sorted(set([
                int(np.median(act)),
                int(round(float(act.mean()))),
                int(act[0]),
            ]))
            best_bits = None
            best_cfg = None
            for mode in range(4):
                centers = cand_centers if mode in (0, 2) else [int(act[0]), int(np.median(act))]
                for center in centers:
                    # Compute zigzag residuals
                    zzs = []
                    for s in range(start, end):
                        above = int(plane[s - 8]) if s >= start + 8 else center
                        left = int(plane[s - 1]) if (s & 7) else center
                        if mode == 0: pred = center
                        elif mode == 1: pred = above
                        elif mode == 2: pred = (above + left + 2 * center) >> 2
                        else: pred = (above + left) >> 1
                        diff = (int(plane[s]) - pred) & 0xFF
                        if diff >= 128: diff -= 256
                        zz = (diff << 1) if diff >= 0 else ((-diff << 1) - 1)
                        zzs.append(zz)
                    for k in range(8):
                        cost = sum((z >> k) + 1 + k for z in zzs)
                        if best_bits is None or cost < best_bits:
                            best_bits = cost
                            best_cfg = (center, mode, k, zzs)
            center, mode, k, zzs = best_cfg
            put(center, 8)
            put(mode, 2)
            put(k, 3)
            for z in zzs:
                q = z >> k
                for _ in range(q):
                    bits.append(0)
                bits.append(1)
                if k:
                    put(z & ((1 << k) - 1), k)

    # Pack MSB-first into bytes
    pad = (-len(bits)) & 7
    bits.extend([0] * pad)
    out = bytearray(len(bits) // 8)
    for bi in range(0, len(bits), 8):
        v = 0
        for k in range(8):
            v = (v << 1) | bits[bi + k]
        out[bi >> 3] = v
    return bytes(out)


def rice_decode_verify(comp: bytes, H: int) -> np.ndarray:
    """Exact Python mirror of `engine/rice.h` to guarantee 100% lossless roundtrip."""
    pos = 0
    mask = 128
    def get(n):
        nonlocal pos, mask
        v = 0
        for _ in range(n):
            v = (v << 1) | (1 if (comp[pos] & mask) else 0)
            mask >>= 1
            if mask == 0:
                mask = 128
                pos += 1
        return v
    out = np.zeros((768, H), dtype=np.uint8)
    for i in range(12):
        pt = i % 6 + 1
        start = 8 if pt == 1 else 0
        plane = [0] * 64
        for j in range(H):
            center = get(8)
            mode = get(2)
            k = get(3)
            for s in range(start, 64 - start):
                above = plane[s - 8] if s >= start + 8 else center
                left = plane[s - 1] if (s & 7) else center
                if mode == 0: pred = center
                elif mode == 1: pred = above
                elif mode == 2: pred = (above + left + 2 * center) >> 2
                else: pred = (above + left) >> 1
                q = 0
                while not get(1):
                    q += 1
                z = (q << k) | get(k)
                ix = (pred + ((z >> 1) ^ (-(z & 1)))) & 0xFF
                plane[s] = ix
                out[i * 64 + s, j] = ix
    return out


def compute_lane_bounds(w_q: np.ndarray, qb0: np.ndarray) -> np.ndarray:
    """Exact Astra P4 `ranges.py` worst-case legal-board bound per lane (QA=128 units).
    Safe for x8 scaling iff max(pos_bound, neg_bound) * 8 <= 32767 (i.e. <= 4095)."""
    H = w_q.shape[1]
    w12 = w_q.reshape(12, 64, H).astype(np.int64)
    # Zero invalid pawn ranks 0 and 7
    w12[0, :8, :] = 0; w12[0, 56:, :] = 0
    w12[6, :8, :] = 0; w12[6, 56:, :] = 0
    pos_sq = np.maximum(0, w12).max(axis=0)  # (64, H)
    neg_sq = np.maximum(0, -w12).max(axis=0) # (64, H)
    pos_max = qb0.astype(np.int64) + np.sort(pos_sq, axis=0)[-32:].sum(axis=0)
    neg_max = -qb0.astype(np.int64) + np.sort(neg_sq, axis=0)[-32:].sum(axis=0)
    return np.maximum(np.abs(pos_max), np.abs(neg_max))


def load_warm_r3(per_bkt: int = 300):
    """Exact balanced warm R3 boards (300 per phase bucket) matching eval_v35_uci.py."""
    by_bkt = {b: [] for b in range(8)}
    seen = set()
    with gzip.open(R3_GAMES, "rt") as f:
        _ = f.readline()
        for line in f:
            row = json.loads(line)
            for g in row["games"]:
                b = chess.Board(row["fen"])
                for idx, t in enumerate(g["turns"][:g["plies"]]):
                    if idx >= 4 and (idx % 2 == 0) and not b.is_check() and b.ep_square is None:
                        ph = min(24, sum(PHASE_W.get(p.piece_type, 0) for p in b.piece_map().values()))
                        bkt = PHASE_TO_BKT[ph]
                        if len(by_bkt[bkt]) < per_bkt:
                            k = b.board_fen()
                            if k not in seen:
                                seen.add(k)
                                by_bkt[bkt].append(b.copy())
                    b.push_uci(t[3])
            if all(len(v) >= per_bkt for v in by_bkt.values()):
                break
    boards = []
    for bkt in range(8):
        boards.extend(by_bkt[bkt])
    return boards


def eval_exact_int_on_board(b: chess.Board, w0_q: np.ndarray, b0_q: np.ndarray,
                            w1_q: np.ndarray, b1_q: np.ndarray,
                            pk_w0_q: np.ndarray, pk_b0_q: np.ndarray, pk_w1_q: np.ndarray,
                            stm_override: int) -> int:
    """Exact integer evaluation matching C/68000 bit-for-bit (excluding endgame scaling)."""
    H = b0_q.shape[0]
    wk = b.king(chess.WHITE); bk = b.king(chess.BLACK)
    w_xor = 7 if (wk & 7) >= 4 else 0
    b_xor = 56 ^ (7 if (bk & 7) >= 4 else 0)
    acc_w = b0_q.astype(np.int32).copy()
    acc_b = b0_q.astype(np.int32).copy()
    ph = 0
    mat_w = 0
    MAT = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330, chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}
    PT_OFF = {chess.PAWN: 0, chess.KNIGHT: 1, chess.BISHOP: 2, chess.ROOK: 3, chess.QUEEN: 4, chess.KING: 5}
    pk_w = [((wk ^ w_xor) >> 3) * 4 + ((wk ^ w_xor) & 3), 32 + (bk ^ w_xor)]
    pk_b = [((bk ^ b_xor) >> 3) * 4 + ((bk ^ b_xor) & 3), 32 + (wk ^ b_xor)]
    for sq, pc in b.piece_map().items():
        pt = PT_OFF[pc.piece_type]
        c = 0 if pc.color == chess.WHITE else 1
        ph += PHASE_W.get(pc.piece_type, 0)
        mat_w += MAT[pc.piece_type] if c == 0 else -MAT[pc.piece_type]
        acc_w += w0_q[(c * 6 + pt) * 64 + (sq ^ w_xor)]
        acc_b += w0_q[((1 - c) * 6 + pt) * 64 + (sq ^ b_xor)]
        if pc.piece_type == chess.PAWN:
            pk_w.append((96 if c == 0 else 144) + (sq ^ w_xor) - 8)
            pk_b.append((144 if c == 0 else 96) + (sq ^ b_xor) - 8)
    if ph > 24: ph = 24
    bkt = PHASE_TO_BKT[ph]
    # Main H112 readout (exact nnue.c formula: clamp to [0..127], round(w1*q^2 / 16384), +b1, >>4)
    au, at = (acc_w, acc_b) if stm_override == 0 else (acc_b, acc_w)
    qu = np.clip(au, 0, 127).astype(np.int64)
    qt = np.clip(at, 0, 127).astype(np.int64)
    w1b = w1_q[bkt].astype(np.int64)
    nu = w1b[0] * (qu * qu)
    nt = w1b[1] * (qt * qt)
    lu = np.where(nu >= 0, (nu + 8192) >> 14, -((-nu + 8192) >> 14))
    lt = np.where(nt >= 0, (nt + 8192) >> 14, -((-nt + 8192) >> 14))
    main_sum_16 = int(lu.sum() + lt.sum() + int(b1_q[bkt]))

    # PK int8@64 readout in exact 1/16 cp units (added BEFORE >> 4, zero double rounding!)
    sc_lut = np.array([(x * x + 8) >> 4 for x in range(65)], dtype=np.int32)
    pau = np.clip(pk_b0_q.astype(np.int32) + pk_w0_q[pk_w].astype(np.int32).sum(axis=0), 0, 64)
    pat = np.clip(pk_b0_q.astype(np.int32) + pk_w0_q[pk_b].astype(np.int32).sum(axis=0), 0, 64)
    if stm_override == 1:
        pau, pat = pat, pau
    pk_sum = int(np.dot(pk_w1_q[bkt, 0].astype(np.int32), sc_lut[pau]) +
                 np.dot(pk_w1_q[bkt, 1].astype(np.int32), sc_lut[pat]))
    pk_16 = (pk_sum + 128) >> 8
    tot_cp = (main_sum_16 + pk_16) >> 4
    mat_stm = mat_w if stm_override == 0 else -mat_w
    return mat_stm + tot_cp


def format_array(name: str, ctype: str, vals, per_line: int = 16, hex_fmt: bool = False) -> str:
    lines = [f"static const {ctype} {name}[{len(vals)}] = {{"]
    for i in range(0, len(vals), per_line):
        chunk = vals[i : i + per_line]
        if hex_fmt:
            s = ", ".join(f"0x{int(v) & 0xFF:02X}" for v in chunk)
        else:
            s = ", ".join(f"{int(v):6d}" for v in chunk)
        lines.append(f"    {s},")
    lines.append("};")
    return "\n".join(lines)


def export_pk_shallow(model_path: Path, out_dir: Path, target_T: float = 12.0,
                      match_astra_p4: bool = True) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    m = read_v35(model_path)
    H, pk_H = m["H"], m["pk_H"]
    w0, b0, w1, b1 = m["w0"], m["b0"], m["w1"], m["b1"]
    pk_w0, pk_b0, pk_w1 = m["pk_w0"], m["pk_b0"], m["pk_w1"]

    # 1. Quantize main H112 trunk with exact 3.4 SCALE=1.57 + k90t8 bucket gain!
    def bkt_gain(b: int) -> float:
        return (0.90 if b >= 3 else 1.00) * 400.0 * 1.57 * 16.0

    cb = build_codebook(w0 * 128.0, 256)
    idx = nearest_idx(w0 * 128.0, cb)
    w0_q = cb[idx]
    qb0 = np.clip(np.rint(b0 * 128.0), -30000, 30000).astype(np.int16)
    qw1 = np.zeros((8, 2, H), dtype=np.int16)
    qb1 = np.zeros(8, dtype=np.int16)
    pk_w1_q = np.zeros((8, 2, pk_H), dtype=np.int16)
    for b in range(8):
        g = bkt_gain(b)
        qw1[b] = np.clip(np.rint(w1[b] * g), -30000, 30000).astype(np.int16)
        qb1[b] = int(np.clip(round(float(b1[b]) * g - (128.0 if b >= 3 else 0.0)), -30000, 30000))
        pk_w1_q[b] = np.clip(np.rint(pk_w1[b] * g), -30000, 30000).astype(np.int16)

    # Check Astra P4 x8-scale safety & permute neurons so Astra's exact p4_eight[112] holds!
    bounds = compute_lane_bounds(w0_q, qb0)
    if int(bounds.max()) > 8191:
        # Soft-pull extreme codebook indices by 1 step only on overflowing lanes (preserves >=99.99% of weights)
        for j in range(H):
            while int(compute_lane_bounds(w0_q[:, j:j+1], qb0[j:j+1])[0]) > 8191:
                col = np.abs(w0_q[:, j])
                mx = int(col.max())
                hit = np.where(col == mx)[0]
                for r in hit:
                    if w0_q[r, j] > 0 and idx[r, j] > 0:
                        idx[r, j] -= 1
                    elif w0_q[r, j] < 0 and idx[r, j] < len(cb) - 1:
                        idx[r, j] += 1
                    w0_q[r, j] = cb[idx[r, j]]
        bounds = compute_lane_bounds(w0_q, qb0)
    safe_lanes = [j for j in range(H) if bounds[j] <= 4095]
    n_safe = len(safe_lanes)
    n_need = sum(ASTRA_P4_EIGHT)
    perm_applied = False
    if match_astra_p4 and n_safe >= n_need:
        # Sort safest lanes first; assign first 75 to p4_eight==1 slots, remaining 37 to p4_eight==0 slots!
        order = sorted(range(H), key=lambda j: int(bounds[j]))
        safe_pool = order[:n_need]
        other_pool = order[n_need:]
        perm = [0] * H
        si = oi = 0
        for slot in range(H):
            if ASTRA_P4_EIGHT[slot]:
                perm[slot] = safe_pool[si]; si += 1
            else:
                perm[slot] = other_pool[oi]; oi += 1
        idx = idx[:, perm]
        w0_q = w0_q[:, perm]
        qb0 = qb0[perm]
        qw1 = qw1[:, :, perm]
        bounds = bounds[perm]
        for slot in range(H):
            if ASTRA_P4_EIGHT[slot]:
                assert bounds[slot] <= 4095
        perm_applied = True
    assert int(bounds.max()) <= 8191, f"Lane bound {bounds.max()} > 8191!"

    # 2. Quantize PK L0 to exact 68000 int8@64!
    pk_w0_q = np.clip(np.rint(pk_w0 * 64.0), -128, 127).astype(np.int8)
    pk_b0_q = np.clip(np.rint(pk_b0 * 64.0), -32768, 32767).astype(np.int16)

    # 3. Calibrate NNUE_B1[0..7] on warm R3 boards using EXACT combined integer evaluator!
    boards = load_warm_r3(300)
    raw_T = {bkt: [] for bkt in range(8)}
    for b in boards:
        ph = min(24, sum(PHASE_W.get(p.piece_type, 0) for p in b.piece_map().values()))
        bkt = PHASE_TO_BKT[ph]
        ew = eval_exact_int_on_board(b, w0_q, qb0, qw1, qb1, pk_w0_q, pk_b0_q, pk_w1_q, 0)
        eb = eval_exact_int_on_board(b, w0_q, qb0, qw1, qb1, pk_w0_q, pk_b0_q, pk_w1_q, 1)
        raw_T[bkt].append(0.5 * (ew + eb))
    raw_means = [float(np.mean(raw_T[bkt])) if raw_T[bkt] else target_T for bkt in range(8)]
    cal_qb1 = qb1.copy()
    for bkt in range(8):
        delta_cp = target_T - raw_means[bkt]
        cal_qb1[bkt] = int(round(int(qb1[bkt]) + delta_cp * 16.0))
    # Verify post-calibration tempo across all 8 buckets!
    post_T = {bkt: [] for bkt in range(8)}
    for b in boards[::4]:
        ph = min(24, sum(PHASE_W.get(p.piece_type, 0) for p in b.piece_map().values()))
        bkt = PHASE_TO_BKT[ph]
        ew = eval_exact_int_on_board(b, w0_q, qb0, qw1, cal_qb1, pk_w0_q, pk_b0_q, pk_w1_q, 0)
        eb = eval_exact_int_on_board(b, w0_q, qb0, qw1, cal_qb1, pk_w0_q, pk_b0_q, pk_w1_q, 1)
        post_T[bkt].append(0.5 * (ew + eb))
    post_means = [round(float(np.mean(post_T[bkt])), 2) if post_T[bkt] else 0.0 for bkt in range(8)]

    # 4. Rice-encode main H112 L0 and verify lossless roundtrip!
    comp_l0 = rice_encode(idx)
    dec_idx = rice_decode_verify(comp_l0, H)
    for i in range(12):
        pt = i % 6 + 1
        start = 8 if pt == 1 else 0
        assert np.array_equal(dec_idx[i*64+start : i*64+64-start], idx[i*64+start : i*64+64-start]), f"Rice mismatch piece {i}"

    # 5. Write `nnue_data_v33.h` (exact drop-in format for Astra W112_s2-loop!)
    hdr_main = [
        f"/* Auto-generated Heracles 3.5 H112+PK35 main trunk ({model_path.name}, T={target_T:+.1f} cp) */",
        "#ifndef HERACLES_NNUE_DATA_H",
        "#define HERACLES_NNUE_DATA_H",
        "",
        "#include <stdint.h>",
        '#include "nnue_config.h"',
        "",
        format_array("NNUE_L0_COMP", "uint8_t", comp_l0, per_line=16, hex_fmt=True),
        "",
        format_array("NNUE_CODEBOOK", "int16_t", cb, per_line=12),
        "",
        format_array("NNUE_B0", "int16_t", qb0, per_line=12),
        "",
        format_array("NNUE_W1", "int16_t", qw1.reshape(-1), per_line=12),
        "",
        format_array("NNUE_B1", "int16_t", cal_qb1, per_line=8),
        "",
        "#endif /* HERACLES_NNUE_DATA_H */",
        "",
    ]
    (out_dir / "nnue_data_v33.h").write_text("\n".join(hdr_main))

    # 6. Write `pk_data_v35.h` (compact int8@64 weights + exact biased SWAR-16 + 16K STM-shared cache!)
    hdr_pk = [
        f"/* Auto-generated Heracles 3.5 §22 Cached Pawn-King Residual ({model_path.name}, pk_H={pk_H}) */",
        "#ifndef HERACLES_PK_DATA_V35_H",
        "#define HERACLES_PK_DATA_V35_H",
        "",
        "#include <stdint.h>",
        "",
        f"#define PK_H {pk_H}",
        f"#define PK_H2 {pk_H // 2}",
        "#define PK_CACHE_SIZE 16384u",
        "#define PK_CACHE_MASK (PK_CACHE_SIZE - 1u)",
        "",
        format_array("PK_W0_I8", "int8_t", pk_w0_q.reshape(-1), per_line=16),
        "",
        format_array("PK_B0_I16", "int16_t", pk_b0_q, per_line=12),
        "",
        format_array("PK_W1_I16", "int16_t", pk_w1_q.reshape(-1), per_line=12),
        "",
        "#endif /* HERACLES_PK_DATA_V35_H */",
        "",
    ]
    (out_dir / "pk_data_v35.h").write_text("\n".join(hdr_pk))

    def defl_sz(b: bytes) -> int:
        c = zlib.compressobj(9, zlib.DEFLATED, -15)
        return len(c.compress(b) + c.flush())

    pk_raw = pk_w0_q.tobytes() + pk_b0_q.astype(">i2").tobytes() + pk_w1_q.astype(">i2").tobytes()
    meta = dict(
        model=model_path.name,
        H=H, pk_H=pk_H, target_T=target_T,
        n_safe_p4=n_safe, p4_perm_applied=perm_applied,
        max_lane_bound=int(bounds.max()),
        l0_rice_bytes=len(comp_l0),
        pk_raw_bytes=len(pk_raw),
        pk_deflate_bytes=defl_sz(pk_raw),
        raw_mean_T=[round(x, 1) for x in raw_means],
        post_mean_T=post_means,
        b1_raw=[int(x) for x in qb1],
        b1_cal=[int(x) for x in cal_qb1],
    )
    (out_dir / "export_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    return meta


if __name__ == "__main__":
    mp = Path(sys.argv[1])
    od = Path(sys.argv[2])
    tt = float(sys.argv[3]) if len(sys.argv) > 3 else 12.0
    meta = export_pk_shallow(mp, od, target_T=tt)
    print(json.dumps(meta, indent=2))
