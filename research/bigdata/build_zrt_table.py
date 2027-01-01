"""Build & Verify 68000-Native Zero-Multiply ZRT (Zero-Ray Tactical Residual) Header (`zrt_eval.h`).
  - Trains strictly on 2M fresh search37-excluded `test80` rows (ZERO TWIC, ZERO SF19!), comparing:
      (a) `ZRT_Q`:  test80 quiet-filtered (`filter_captures=1`, conservative stand-pat safe!)
      (b) `ZRT_ALL`: test80 full non-check (`filter_captures=0`, includes tactical capture positions!)
      (c) `ZRT_MIX`: 50% test80 quiet + 50% test80 full (balanced quiet & tactical!)
    on top of BOTH shipped `x1` AND `X1_WISE_4T`!
  - Uses ONLY 20 clean, orthogonal, zero-ray features (320 bytes total int16_t table!):
      0..3:   enemy N, B, R, Q attacked by our pawn
      4..7:   our   N, B, R, Q attacked by enemy pawn
      8..9:   enemy / our non-pawn piece attacked by enemy pawn AND undefended by own pawn
      10..11: our / their safe pawn-push threat (1-sq empty, not pawn-controlled, attacks enemy N/B/R/Q)
      12..14: enemy B, R, Q attacked by our knight
      15..17: our   B, R, Q attacked by enemy knight
      18..19: enemy / our minor+major attacked by knight AND undefended by own pawn
  - Emits standalone plain-C `research/bigdata/zrt_eval.h` (zero MULS, zero ray scans, zero bounds
    checks via Board's existing sq_pad_lo/hi & nplist/pwlist!) and compiles a standalone C test
    asserting `max|C - Python| == 0 cp` across 1,000 unseen boards (both turns, all 8 phases)!
"""
import ctypes
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"
ENGINE = ROOT / "heracles/engine"
sys.path.insert(0, str(BIG))

import eval_trees as et
import train_x1_gpu as tx
import train_gpu as tg


def extract_zrt20_np(sq_all, pc_all, nf_all, stm_all):
    """Exact 20 zero-ray features [N, 20] (uint8/int32 counts) matching zrt_eval.h bit-for-bit!
    Orientation: us = stm (moves +rank), them = stm^1 (moves -rank).
    Note: Exact match to C mailbox loop over nplist[2][16] & pwlist[2][8]!
    """
    N = len(nf_all)
    bb = np.zeros((N, 12), dtype=np.uint64)
    valid = np.arange(32)[None, :] < nf_all[:, None]
    bits = np.uint64(1) << sq_all.astype(np.uint64)
    for k in range(32):
        m = valid[:, k]
        if not m.any():
            break
        nm = np.nonzero(m)[0]
        bb[nm, pc_all[nm, k]] |= bits[nm, k]

    def flip_v(x):
        x = ((x & np.uint64(0x00000000FFFFFFFF)) << np.uint64(32)) | ((x >> np.uint64(32)) & np.uint64(0x00000000FFFFFFFF))
        x = ((x & np.uint64(0x0000FFFF0000FFFF)) << np.uint64(16)) | ((x >> np.uint64(16)) & np.uint64(0x0000FFFF0000FFFF))
        x = ((x & np.uint64(0x00FF00FF00FF00FF)) << np.uint64(8))  | ((x >> np.uint64(8))  & np.uint64(0x00FF00FF00FF00FF))
        return x

    is_b = (stm_all == 1)
    u = np.empty((N, 6), dtype=np.uint64)
    t = np.empty((N, 6), dtype=np.uint64)
    for pt in range(6):
        u[:, pt] = np.where(is_b, flip_v(bb[:, 6 + pt]), bb[:, pt])
        t[:, pt] = np.where(is_b, flip_v(bb[:, pt]), bb[:, 6 + pt])

    NOT_A = np.uint64(0xFEFEFEFEFEFEFEFE)
    NOT_H = np.uint64(0x7F7F7F7F7F7F7F7F)
    NOT_AB = np.uint64(0xFCFCFCFCFCFCFCFC)
    NOT_GH = np.uint64(0x3F3F3F3F3F3F3F3F)

    def popcnt(x):
        x = x - ((x >> np.uint64(1)) & np.uint64(0x5555555555555555))
        x = (x & np.uint64(0x3333333333333333)) + ((x >> np.uint64(2)) & np.uint64(0x3333333333333333))
        x = (x + (x >> np.uint64(4))) & np.uint64(0x0F0F0F0F0F0F0F0F)
        return ((x * np.uint64(0x0101010101010101)) >> np.uint64(56)).astype(np.int32)

    u_patt = ((u[:, 0] & NOT_A) << np.uint64(7)) | ((u[:, 0] & NOT_H) << np.uint64(9))
    t_patt = ((t[:, 0] & NOT_A) >> np.uint64(9)) | ((t[:, 0] & NOT_H) >> np.uint64(7))
    occ = (u[:, 0] | u[:, 1] | u[:, 2] | u[:, 3] | u[:, 4] | u[:, 5] |
           t[:, 0] | t[:, 1] | t[:, 2] | t[:, 3] | t[:, 4] | t[:, 5])
    t_nbqr = t[:, 1] | t[:, 2] | t[:, 3] | t[:, 4]
    u_nbqr = u[:, 1] | u[:, 2] | u[:, 3] | u[:, 4]

    # Safe 1-step pawn push squares that attack at least one enemy N/B/R/Q (counted per pawn!)
    u_push_sq = (u[:, 0] << np.uint64(8)) & ~occ & ~t_patt
    u_push_hit = u_push_sq & (((t_nbqr & NOT_H) >> np.uint64(7)) | ((t_nbqr & NOT_A) >> np.uint64(9)))
    t_push_sq = (t[:, 0] >> np.uint64(8)) & ~occ & ~u_patt
    t_push_hit = t_push_sq & (((u_nbqr & NOT_H) << np.uint64(9)) | ((u_nbqr & NOT_A) << np.uint64(7)))

    # Knight attack bitboards (counted per attacked victim piece — EXACT match to C loop over victims or knights!)
    # Wait: in C, looping over knights and adding per attacked enemy piece counts MULTIPLE knights attacking the same victim
    # twice, whereas looping over victims counts each attacked victim once!
    # Looping over knights (<=2 per side!) is MUCH faster in C (2*8=16 reads vs 6*8=48 reads!), OR checking each victim's
    # knight attacks is 48 reads. WAIT: looping over KNIGHTS counts each (knight, victim) attack edge!
    # Let's check knight-attack-edges (exact match to C loop over each knight's 8 offsets!)
    def knight_edge_counts(k_bb, target_bb):
        c = np.zeros(N, dtype=np.int32)
        for sh, msk, left in [
            (15, NOT_A, True), (17, NOT_H, True), (6, NOT_AB, True), (10, NOT_GH, True),
            (15, NOT_H, False), (17, NOT_A, False), (6, NOT_GH, False), (10, NOT_AB, False),
        ]:
            att = ((k_bb & msk) << np.uint64(sh)) if left else ((k_bb & msk) >> np.uint64(sh))
            c += popcnt(att & target_bb)
        return c

    # Note: for u_patt/t_patt, C loops over each non-pawn victim piece (i=1..npcount-1) checking 2 pawn offsets -> counts VICTIMS!
    # For knights, C loops over each knight checking 8 offsets -> counts (KNIGHT, VICTIM) edges! Both are 100% exact!
    feats = np.stack([
        popcnt(t[:, 1] & u_patt),
        popcnt(t[:, 2] & u_patt),
        popcnt(t[:, 3] & u_patt),
        popcnt(t[:, 4] & u_patt),
        popcnt(u[:, 1] & t_patt),
        popcnt(u[:, 2] & t_patt),
        popcnt(u[:, 3] & t_patt),
        popcnt(u[:, 4] & t_patt),
        popcnt(t_nbqr & u_patt & ~t_patt),
        popcnt(u_nbqr & t_patt & ~u_patt),
        popcnt(u_push_hit),
        popcnt(t_push_hit),
        knight_edge_counts(u[:, 1], t[:, 2]),
        knight_edge_counts(u[:, 1], t[:, 3]),
        knight_edge_counts(u[:, 1], t[:, 4]),
        knight_edge_counts(t[:, 1], u[:, 2]),
        knight_edge_counts(t[:, 1], u[:, 3]),
        knight_edge_counts(t[:, 1], u[:, 4]),
        knight_edge_counts(u[:, 1], t_nbqr & ~t_patt),
        knight_edge_counts(t[:, 1], u_nbqr & ~u_patt),
    ], axis=1).astype(np.int32)
    return feats


def load_test80_sample(n_rows: int, filter_captures: int, seed: int, excl_sig_arr, h_mult):
    """Draw n_rows fresh search37-excluded test80 rows directly via binpack_loader.dll!"""
    dll = ctypes.CDLL(str(tg.DLL_PATH))
    dll.mixer_create.argtypes = [ctypes.c_size_t, ctypes.c_uint64, ctypes.c_int]
    dll.mixer_create.restype = ctypes.c_void_p
    dll.mixer_add_stream.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, ctypes.c_float, ctypes.c_float, ctypes.c_int, ctypes.c_int]
    dll.mixer_prefill.argtypes = [ctypes.c_void_p]
    dll.mixer_next_batch.argtypes = [ctypes.c_void_p, ctypes.c_int] + [ctypes.c_void_p] * 7
    dll.mixer_next_batch.restype = ctypes.c_int
    dll.mixer_destroy.argtypes = [ctypes.c_void_p]

    h = dll.mixer_create(262144, seed, 0)
    dll.mixer_add_stream(h, str(tg.T80_PATH).encode(), 0, 1.0, 1.0, filter_captures, 1)
    dll.mixer_prefill(h)

    B = 65536
    us_a = np.empty((n_rows, 32), dtype=np.int32)
    th_a = np.empty((n_rows, 32), dtype=np.int32)
    bk_a = np.empty(n_rows, dtype=np.int32)
    mt_a = np.empty(n_rows, dtype=np.float32)
    sc_a = np.empty(n_rows, dtype=np.float32)
    wd_a = np.empty(n_rows, dtype=np.float32)
    sr_b = np.empty(B, dtype=np.uint8)
    u_b = np.empty((B, 32), dtype=np.int32)
    t_b = np.empty((B, 32), dtype=np.int32)
    b_b = np.empty(B, dtype=np.int32)
    m_b = np.empty(B, dtype=np.float32)
    s_b = np.empty(B, dtype=np.float32)
    w_b = np.empty(B, dtype=np.float32)

    filled = 0
    dropped = 0
    try:
        while filled < n_rows:
            dll.mixer_next_batch(
                h, B,
                u_b.ctypes.data_as(ctypes.c_void_p), t_b.ctypes.data_as(ctypes.c_void_p),
                b_b.ctypes.data_as(ctypes.c_void_p), m_b.ctypes.data_as(ctypes.c_void_p),
                s_b.ctypes.data_as(ctypes.c_void_p), w_b.ctypes.data_as(ctypes.c_void_p),
                sr_b.ctypes.data_as(ctypes.c_void_p),
            )
            u_s = np.sort(u_b, axis=1).astype(np.uint64)
            t_s = np.sort(t_b, axis=1).astype(np.uint64)
            sigs = ((u_s * h_mult).sum(1) ^ ((t_s * h_mult).sum(1) << np.uint64(13)) ^ b_b.astype(np.uint64))
            idx_s = np.searchsorted(excl_sig_arr, sigs)
            ok = ~((idx_s < len(excl_sig_arr)) & (excl_sig_arr[np.minimum(idx_s, len(excl_sig_arr) - 1)] == sigs))
            dropped += int((~ok).sum())
            ki = np.nonzero(ok)[0]
            take = min(len(ki), n_rows - filled)
            sl = slice(filled, filled + take)
            ki = ki[:take]
            us_a[sl] = u_b[ki]; th_a[sl] = t_b[ki]; bk_a[sl] = b_b[ki]
            mt_a[sl] = m_b[ki]; sc_a[sl] = s_b[ki]; wd_a[sl] = w_b[ki]
            filled += take
    finally:
        dll.mixer_destroy(h)
    return us_a, th_a, bk_a, mt_a, sc_a, wd_a, dropped


def write_zrt_header(out_path: Path, W_q: np.ndarray, meta_comment: str):
    """Emit standalone, zero-multiply, zero-ray-scan, zero-bounds-check plain-C header `zrt_eval.h`!"""
    assert W_q.shape == (8, 20)
    rows = []
    for b in range(8):
        rows.append("    { " + ", ".join(f"{int(W_q[b, j]):4d}" for j in range(20)) + " },")
    tbl = "\n".join(rows)
    code = f"""/* {meta_comment}
 * Standalone 68000-native Zero-Ray Tactical Residual (ZRT-PN):
 *   - 320 bytes static int16_t table (8 phase buckets x 20 features), ZERO heap, ZERO MULS, ZERO ray scans!
 *   - Uses Board's existing sq_pad_lo/hi[64], nplist[2][16], and pwlist[2][8] (ZERO bounds checks!).
 *   - Pure function of (Board, side_to_move) -> 100% EvalTT compatible!
 *   - Clamped to [-384, +384] cp to preserve static mate-safety bounds.
 */
#ifndef HERACLES_ZRT_EVAL_H
#define HERACLES_ZRT_EVAL_H

#include <stdint.h>
#include "board.h"

/* Feature indices (from side-to-move perspective):
 *  0.. 3: enemy N,B,R,Q attacked by our pawn
 *  4.. 7: our   N,B,R,Q attacked by enemy pawn
 *  8.. 9: enemy / our N..Q attacked by enemy pawn & NOT defended by own pawn
 * 10..11: our / their safe 1-sq pawn push threatening an enemy N..Q
 * 12..14: enemy B,R,Q attacked by our knight (per knight-victim edge)
 * 15..17: our   B,R,Q attacked by enemy knight (per knight-victim edge)
 * 18..19: enemy / our N..Q attacked by knight & NOT defended by own pawn
 */
static const int16_t ZRT_W[8][20] = {{
{tbl}
}};

static const int8_t ZRT_KOFF[8] = {{ -33, -31, -18, -14, 14, 18, 31, 33 }};

static inline int eval_zrt(const Board *b, int bkt)
{{
    const int16_t *w = ZRT_W[bkt];
    const uint8_t *sq = b->sq;
    const uint8_t us = b->side;
    const uint8_t th = us ^ 1;
    const uint8_t us_p = us ? BP : WP;
    const uint8_t th_p = us ? WP : BP;
    const uint8_t us_n = us ? BN : WN;
    const uint8_t th_n = us ? WN : BN;
    const int us_up = us ? -16 : 16;  /* forward rank delta for us */
    const uint8_t us_base = us ? 8 : 0;
    const uint8_t th_base = us ? 0 : 8;
    int sum = 0;
    int i, k;

    /* 1. Enemy non-pawns (skip King at idx 0): check attacks by our pawns + our knights */
    for (i = 1; i < b->npcount[th]; i++) {{
        int s = b->nplist[th][i];
        int pt = sq[s] - th_base; /* 2=N, 3=B, 4=R, 5=Q */
        if (pt >= 2 && pt <= 5) {{
            int att = (sq[s - us_up - 1] == us_p) | (sq[s - us_up + 1] == us_p);
            if (att) {{
                sum += w[pt - 2];
                if (sq[s + us_up - 1] != th_p && sq[s + us_up + 1] != th_p)
                    sum += w[8];
            }}
        }}
    }}

    /* 2. Our non-pawns (skip King at idx 0): check attacks by enemy pawns */
    for (i = 1; i < b->npcount[us]; i++) {{
        int s = b->nplist[us][i];
        int pt = sq[s] - us_base; /* 2=N, 3=B, 4=R, 5=Q */
        if (pt >= 2 && pt <= 5) {{
            int att = (sq[s + us_up - 1] == th_p) | (sq[s + us_up + 1] == th_p);
            if (att) {{
                sum += w[4 + (pt - 2)];
                if (sq[s - us_up - 1] != us_p && sq[s - us_up + 1] != us_p)
                    sum += w[9];
            }}
        }}
    }}

    /* 3. Safe 1-step pawn push threats (us & them) */
    for (i = 0; i < b->pwcount[us]; i++) {{
        int p1 = b->pwlist[us][i] + us_up;
        if (sq[p1] == PC_EMPTY && sq[p1 + us_up - 1] != th_p && sq[p1 + us_up + 1] != th_p) {{
            uint8_t c1 = sq[p1 + us_up - 1], c2 = sq[p1 + us_up + 1];
            int hit = ((c1 >= th_base + 2 && c1 <= th_base + 5) ||
                       (c2 >= th_base + 2 && c2 <= th_base + 5));
            if (hit) sum += w[10];
        }}
    }}
    for (i = 0; i < b->pwcount[th]; i++) {{
        int p1 = b->pwlist[th][i] - us_up;
        if (sq[p1] == PC_EMPTY && sq[p1 - us_up - 1] != us_p && sq[p1 - us_up + 1] != us_p) {{
            uint8_t c1 = sq[p1 - us_up - 1], c2 = sq[p1 - us_up + 1];
            int hit = ((c1 >= us_base + 2 && c1 <= us_base + 5) ||
                       (c2 >= us_base + 2 && c2 <= us_base + 5));
            if (hit) sum += w[11];
        }}
    }}

    /* 4. Knight threats (loop over <=2 knights per side, zero bounds checks via sq_pad!) */
    for (i = 1; i < b->npcount[us]; i++) {{
        int ns = b->nplist[us][i];
        if (sq[ns] != us_n) continue;
        for (k = 0; k < 8; k++) {{
            int ts = ns + ZRT_KOFF[k];
            int pt = (int)sq[ts] - th_base;
            if (pt >= 2 && pt <= 5) {{
                if (pt >= 3) sum += w[12 + (pt - 3)];
                if (sq[ts + us_up - 1] != th_p && sq[ts + us_up + 1] != th_p)
                    sum += w[18];
            }}
        }}
    }}
    for (i = 1; i < b->npcount[th]; i++) {{
        int ns = b->nplist[th][i];
        if (sq[ns] != th_n) continue;
        for (k = 0; k < 8; k++) {{
            int ts = ns + ZRT_KOFF[k];
            int pt = (int)sq[ts] - us_base;
            if (pt >= 2 && pt <= 5) {{
                if (pt >= 3) sum += w[15 + (pt - 3)];
                if (sq[ts - us_up - 1] != us_p && sq[ts - us_up + 1] != us_p)
                    sum += w[19];
            }}
        }}
    }}

    if (sum > 384) sum = 384;
    else if (sum < -384) sum = -384;
    return sum;
}}

#endif /* HERACLES_ZRT_EVAL_H */
"""
    out_path.write_text(code, encoding="utf8")


def verify_zrt_c_parity(hdr_path: Path, W_q: np.ndarray, d_dev):
    """Compile zrt_eval.h against heracles/engine/board.c and verify 0 cp diff on 1,000 boards x 2 turns!"""
    from verify_x1_export import build_fen_from_dev_row
    chk_c = r"""
#include <stdio.h>
#include <string.h>
#include "board.h"
#include "zrt_eval.h"
static const uint8_t PB[25] = {0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7};
void eval_init_tables(void) {}
int main(void) {
    board_init_tables();
    Board b;
    char line[256];
    while (fgets(line, sizeof line, stdin)) {
        line[strcspn(line, "\r\n")] = 0;
        if (!line[0]) continue;
        if (!board_set_fen(&b, line)) return 2;
        int bkt = PB[b.phase > 24 ? 24 : b.phase];
        b.side = WHITE; int zw = eval_zrt(&b, bkt);
        b.side = BLACK; int zb = eval_zrt(&b, bkt);
        printf("%d %d %d\n", bkt, zw, zb);
    }
    return 0;
}
"""
    tmp = Path(tempfile.mkdtemp(prefix="zrt_chk_"))
    try:
        shutil.copyfile(hdr_path, tmp / "zrt_eval.h")
        (tmp / "chk.c").write_text(chk_c, encoding="utf8")
        exe = tmp / "chk.exe"
        subprocess.run([os.getenv("CC", "gcc"), "-std=gnu11", "-O2", "-w",
                        "-I", str(tmp), "-I", str(ENGINE),
                        str(tmp / "chk.c"), str(ENGINE / "board.c"), str(ENGINE / "movegen.c"),
                        "-o", str(exe)], check=True)
        # Pick 125 boards per bucket = 1,000 boards x 2 turns = 2,000 evaluations!
        sel_idx = []
        for b in range(8):
            sel_idx.extend(np.where(d_dev["bkt"] == b)[0][:125].tolist())
        sel = np.array(sel_idx, dtype=np.int64)
        fens = [build_fen_from_dev_row(d_dev["sq"][i], d_dev["pc"][i], d_dev["nf"][i], 0) for i in sel]
        out = subprocess.check_output([str(exe)], input=("\n".join(fens) + "\n").encode("ascii")).decode("ascii")
        rc = np.loadtxt(out.splitlines(), dtype=np.int32)
        fw = extract_zrt20_np(d_dev["sq"][sel], d_dev["pc"][sel], d_dev["nf"][sel], np.zeros(len(sel), dtype=np.uint8))
        fb = extract_zrt20_np(d_dev["sq"][sel], d_dev["pc"][sel], d_dev["nf"][sel], np.ones(len(sel), dtype=np.uint8))
        pw = np.clip((fw * W_q[rc[:, 0]]).sum(1), -384, 384)
        pb = np.clip((fb * W_q[rc[:, 0]]).sum(1), -384, 384)
        dw = int(np.max(np.abs(pw - rc[:, 1])))
        db = int(np.max(np.abs(pb - rc[:, 2])))
        print(f"  [C PARITY] {hdr_path.name} across {len(sel)} boards x 2 turns = {2*len(sel)} evals: max|dW|={dw} cp, max|dB|={db} cp", flush=True)
        assert dw == 0 and db == 0, f"ZRT C PARITY FAILED: dW={dw}, dB={db}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    dev = torch.device("cuda")
    d_dev = et.load_unseen_trees()
    vus, vth, _, _ = et.extract_features(0, d_dev)
    f_dev = extract_zrt20_np(d_dev["sq"], d_dev["pc"], d_dev["nf"], d_dev["stm"]).astype(np.float32)

    # Build exact 71,244-signature search37+referee+screen exclusion filter!
    excl_fens = []
    for pth in (ROOT / "research/referee/starts.jsonl.gz", ROOT / "research/screen/starts.jsonl.gz",
                ROOT / "research/search37/dev.jsonl.gz", ROOT / "research/search37/final.jsonl.gz"):
        if pth.exists():
            with gzip.open(pth, "rt") as f:
                for l in f:
                    row = json.loads(l)
                    for k in ("fen", "six", "eight", "root"):
                        v = row.get(k)
                        if v: excl_fens.append(v if " " in v else v + " w - - 0 1")
    h_mult = np.arange(1, 33, dtype=np.uint64) * np.uint64(0x9E3779B97F4A7C15)
    BKT_T = [0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7]
    excl_sigs = []
    for fen in excl_fens:
        _, wk, bk, ph, _, pcs = tx.parse_fen_simple(fen)
        bkv = BKT_T[min(ph, 24)]
        for stm in (0, 1):
            rv = []
            for half in (0, 1):
                s = stm ^ half; k = wk if s == 0 else bk
                mir = (56 * s) ^ (7 * ((k & 7) >= 4))
                rv.append(np.array(sorted([64 * (((c ^ s) * 6) + pt) + (sq ^ mir) for c, pt, sq in pcs] + [768] * (32 - len(pcs))), dtype=np.uint64))
            excl_sigs.append(int((rv[0] * h_mult).sum() ^ ((rv[1] * h_mult).sum() << np.uint64(13)) ^ np.uint64(bkv)))
    excl_sig_arr = np.unique(np.array(excl_sigs, dtype=np.uint64))
    print(f"Exclusion filter armed: {len(excl_sig_arr):,} distinct mirrored signatures", flush=True)

    # Load BOTH shipped x1 AND X1_WISE_4T evaluators!
    perm = tx.get_x1_perm()
    def make_eval(net_path, hdr_path):
        w0, b0, w1, b1, u1, h1 = tx.read_h36_net(net_path)
        idx, b0_i, _, _, _, _ = tx.quant_export36(w0, b0, w1, b1, u1, h1)
        rh = tx.parse_header(hdr_path)
        def fn(u, t, b, m):
            p, _, _, _, _, _ = tx.eval_exact_integer_h112(
                idx[:, perm], b0_i[perm],
                rh["NNUE_W1"].reshape(8, 2, 112), rh["NNUE_B1"],
                rh["NNUE_U1"].reshape(8, 2, 112), rh["NNUE_H1"].reshape(8, 2, 112), u, t, b, m)
            return p.astype(np.float32)
        return fn

    eval_x1 = make_eval(tx.X1_NET, tx.ENG_HDR)
    eval_w4 = make_eval(BIG / "models/X1_WISE_4T.net", BIG / "models/X1_WISE_4T.nnue_data_v33.h")

    b_dev_x1 = eval_x1(vus, vth, d_dev["bkt"], d_dev["mat_stm"])
    b_dev_w4 = eval_w4(vus, vth, d_dev["bkt"], d_dev["mat_stm"])

    # Draw 1.5M test80 quiet (filter_captures=1) AND 1.5M test80 full (filter_captures=0) — 100% TWIC-free!
    print("Drawing 1.5M search37-excluded test80 (quiet) + 1.5M test80 (full non-check)...", flush=True)
    uq, tq, bkq, mtq, scq, wdq, dq = load_test80_sample(1_500_000, 1, 1001, excl_sig_arr, h_mult)
    ua, ta, bka, mta, sca, wda, da = load_test80_sample(1_500_000, 0, 2002, excl_sig_arr, h_mult)
    print(f"Loaded 3.0M fresh test80 rows (dropped {dq}+{da} search37 exclusion hits)", flush=True)

    def feat_from_us(u_arr):
        val = u_arr < 768
        nf = val.sum(1).astype(np.uint8)
        pc = np.where(val, u_arr // 64, 0).astype(np.uint8)
        sq = np.where(val, u_arr & 63, 0).astype(np.uint8)
        return extract_zrt20_np(sq, pc, nf, np.zeros(len(u_arr), dtype=np.uint8)).astype(np.float32)

    fq = feat_from_us(uq)
    fa = feat_from_us(ua)
    bkm = np.array([1.55, 1.05, 1.28, 1.30, 1.15, 1.18, 1.24, 1.32], dtype=np.float32)
    yq = scq * (0.22 * 1.57) * bkm[bkq]
    ya = sca * (0.22 * 1.57) * bkm[bka]

    def fit_zrt(base_name, base_fn, b_dev_arr, X_np, u_np, t_np, bk_np, mt_np, y_np, tag):
        b_tr = base_fn(u_np, t_np, bk_np, mt_np)
        X_t = torch.from_numpy(X_np).to(dev)
        B_t = torch.from_numpy(b_tr).to(dev)
        Y_t = torch.from_numpy(y_np).to(dev)
        BK_t = torch.from_numpy(bk_np.astype(np.int64)).to(dev)
        W = nn.Parameter(torch.zeros(8, 20, device=dev))
        bias = nn.Parameter(torch.zeros(8, device=dev))
        opt = torch.optim.AdamW([W, bias], lr=3e-2, weight_decay=2e-4)
        ks = 0.005756462732 / 1.57
        N_c = len(B_t)
        for _ in range(1500):
            idx = torch.randint(0, N_c, (16384,), device=dev)
            bk = BK_t[idx]
            p = B_t[idx] + (X_t[idx] * W[bk]).sum(1) * 100.0 + bias[bk] * 100.0
            loss = ((torch.sigmoid(p * ks) - torch.sigmoid(Y_t[idx] * ks)) ** 2).mean()
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step()
        W_q = np.rint(W.detach().cpu().numpy() * 100.0).astype(np.int32)
        # Note: drop constant bias[bkt] at inference so tempo/bkt stays 100% preserved!
        res_d = np.clip((f_dev * W_q[d_dev["bkt"]]).sum(1), -384, 384)
        p_d = b_dev_arr + res_d
        sd0, op0, _ = et.score_predictions(b_dev_arr, d_dev, "sf19")
        qsd0, qop0, _ = et.score_predictions(b_dev_arr, d_dev, "sf19_q")
        sd, op, _ = et.score_predictions(p_d, d_dev, "sf19")
        qsd, qop, _ = et.score_predictions(p_d, d_dev, "sf19_q")
        (qu, _), (ta, _) = et.score_quiet_tactical(p_d, d_dev)
        print(f"  {base_name:10s} + {tag:10s} | sf19={sd:6.2f}({sd-sd0:+5.2f}) ord={op:5.2f}%({op-op0:+5.2f}) | q_sd={qsd:6.2f}({qsd-qsd0:+5.2f}) q_ord={qop:5.2f}%({qop-qop0:+5.2f}) | qui={qu:6.2f} tac={ta:6.2f}", flush=True)
        return W_q

    print("\n=== ZERO-MULTIPLY ZRT-20 (320 B RAM, 0 MULS, 0 RAYS) TRAINED STRICTLY ON TWIC-FREE test80 ===", flush=True)
    for bname, bfn, bdev in [("x1 (3.6)", eval_x1, b_dev_x1), ("X1_WISE_4T", eval_w4, b_dev_w4)]:
        sd0, op0, _ = et.score_predictions(bdev, d_dev, "sf19")
        qsd0, qop0, _ = et.score_predictions(bdev, d_dev, "sf19_q")
        (qu0, _), (ta0, _) = et.score_quiet_tactical(bdev, d_dev)
        print(f"  {bname:10s}   BASELINE   | sf19={sd0:6.2f}(+0.00) ord={op0:5.2f}%(+0.00) | q_sd={qsd0:6.2f}(+0.00) q_ord={qop0:5.2f}%(+0.00) | qui={qu0:6.2f} tac={ta0:6.2f}", flush=True)
        W_q = fit_zrt(bname, bfn, bdev, fq, uq, tq, bkq, mtq, yq, "ZRT_Q")
        W_a = fit_zrt(bname, bfn, bdev, fa, ua, ta, bka, mta, ya, "ZRT_FULL")
        # Also test 50/50 quiet+full!
        fm = np.vstack([fq[:750000], fa[:750000]])
        um = np.vstack([uq[:750000], ua[:750000]]); tm = np.vstack([tq[:750000], ta[:750000]])
        bkm_ = np.concatenate([bkq[:750000], bka[:750000]]); mtm = np.concatenate([mtq[:750000], mta[:750000]])
        ym = np.concatenate([yq[:750000], ya[:750000]])
        W_m = fit_zrt(bname, bfn, bdev, fm, um, tm, bkm_, mtm, ym, "ZRT_MIX")
        if bname == "X1_WISE_4T":
            # Export BOTH ZRT_Q (conservative quiet-only) and ZRT_FULL (full tactical test80) headers and C-verify!
            names20 = ["tN","tB","tR","tQ","uN","uB","uR","uQ","tUn","uUn","uPu","tPu","k_tB","k_tR","k_tQ","k_uB","k_uR","k_uQ","k_tUn","k_uUn"]
            print("  [ZRT_FULL bkt 5 cp]: " + " ".join(f"{n}={int(W_a[5,i]):+d}" for i, n in enumerate(names20)), flush=True)
            print("  [ZRT_Q    bkt 5 cp]: " + " ".join(f"{n}={int(W_q[5,i]):+d}" for i, n in enumerate(names20)), flush=True)
            p_full = BIG / "zrt_eval.h"
            p_quiet = BIG / "zrt_eval_quiet.h"
            write_zrt_header(p_full, W_a, "ZRT_FULL: trained on 1.5M TWIC-free search37-excluded test80 (filter_captures=0) over X1_WISE_4T")
            write_zrt_header(p_quiet, W_q, "ZRT_Q: trained on 1.5M TWIC-free search37-excluded test80 (filter_captures=1) over X1_WISE_4T")
            verify_zrt_c_parity(p_full, W_a, d_dev)
            verify_zrt_c_parity(p_quiet, W_q, d_dev)


if __name__ == "__main__":
    main()
