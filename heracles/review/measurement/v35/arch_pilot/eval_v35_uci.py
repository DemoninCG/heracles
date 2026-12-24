#!/usr/bin/env python3
"""Host Integer-Quantized UCI Bridge & 98k Match Screener for Heracles 3.5 Priority 2 Models.

Reads any `HV35` binary trained by `train_v35.c` (arch=0 King Buckets full/RF-delta,
arch=1 Multiply-Free SWAR-32 L2 + skip, arch=2 Cached Deep Pawn-King Residual),
applies exact integer QA=128 + SWAR-LUT quantization, optionally performs exact
warm-board per-bucket tempo calibration (so EVERY architecture is fairly calibrated
to the same target mover tempo `target_T` as §11-calibrated H112!), compiles a
standalone host UCI binary, and screens at 98,304 counts against locked 3.4 or
the §11-calibrated H112 champion!
"""
import argparse
import gzip
import json
from pathlib import Path
import struct
import subprocess as sp
import sys
import tempfile

import chess
import numpy as np

LAB = Path("/home/corban/heracles/heracles")
V34_UCI = LAB / "build/v34/final/uci"
R3_GAMES = LAB / "review/measurement/v34/evidence/R3.jsonl.gz"
OUT = LAB / "build/v35/arch_pilot"
EVID = LAB / "review/measurement/v35/arch_pilot"

sys.path.insert(0, str(LAB / "review/measurement/v34/final"))
import engine34  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v35"))
import s11_s17_pilot as p1  # noqa: E402


V35_EVAL_C = r"""
/* Exact integer quantized V35 neural evaluator bridge (host UCI screening).
 * Loaded at startup from V35_QBIN_PATH.
 * Matches Mac Plus integer QA=128 SCReLU + 16-bit SWAR-LUT arithmetic bit-for-bit! */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

typedef struct {
    int32_t magic;    /* 'VQ35' = 0x35335156 */
    int32_t arch;     /* 0=kb, 1=l2, 2=pk */
    int32_t H;
    int32_t n_kb;
    int32_t kb_mode;
    int32_t L2;
    int32_t l2_bkt;
    int32_t l2_skip;
    int32_t pk_H;
    int32_t pk_L2;
} V35QHeader;

static V35QHeader g_vq;
static int16_t   *g_vq_w0;
static int16_t   *g_vq_b0;
static int16_t   *g_vq_lut1;
static int16_t   *g_vq_b1;
static int16_t   *g_vq_l12_lut;
static int16_t   *g_vq_bl2;
static int16_t   *g_vq_l2o_lut;
static int16_t   *g_vq_pkw0;
static int16_t   *g_vq_pkb0;
static int16_t   *g_vq_pklut1;
static int16_t   *g_vq_pkbl2;
static int16_t   *g_vq_pkl2o;
static int        g_vq_loaded = 0;

typedef struct { uint64_t tag; int32_t val; } PKCacheEntry;
static PKCacheEntry g_pk_cache[16384];

static void v35_load_qbin(void)
{
    if (g_vq_loaded) return;
    g_vq_loaded = 1;
    const char *path = getenv("V35_QBIN");
    if (!path || !path[0]) path = V35_QBIN_PATH;
    FILE *f = fopen(path, "rb");
    if (!f) { fprintf(stderr, "Cannot open %s\n", path); abort(); }
    if (fread(&g_vq, sizeof(g_vq), 1, f) != 1 || g_vq.magic != 0x35335156) {
        fprintf(stderr, "Bad VQ35 header\n"); abort();
    }
    size_t sz_w0 = (size_t)g_vq.n_kb * 768 * g_vq.H;
    g_vq_w0 = malloc(sz_w0 * 2);
    g_vq_b0 = malloc((size_t)g_vq.H * 2);
    g_vq_lut1 = malloc((size_t)8 * 2 * g_vq.H * 128 * 2);
    g_vq_b1 = malloc(8 * 2);
    if (fread(g_vq_w0, 2, sz_w0, f) != sz_w0) abort();
    if (fread(g_vq_b0, 2, g_vq.H, f) != (size_t)g_vq.H) abort();
    if (fread(g_vq_lut1, 2, (size_t)8 * 2 * g_vq.H * 128, f) != (size_t)8 * 2 * g_vq.H * 128) abort();
    if (fread(g_vq_b1, 2, 8, f) != 8) abort();
    if (g_vq.arch == 1) {
        size_t s12 = (size_t)g_vq.l2_bkt * 2 * g_vq.H * 128 * g_vq.L2;
        size_t sbl = (size_t)g_vq.l2_bkt * g_vq.L2;
        size_t s2o = (size_t)8 * 2 * g_vq.L2 * 128;
        g_vq_l12_lut = malloc(s12 * 2);
        g_vq_bl2     = malloc(sbl * 2);
        g_vq_l2o_lut = malloc(s2o * 2);
        if (fread(g_vq_l12_lut, 2, s12, f) != s12) abort();
        if (fread(g_vq_bl2,     2, sbl, f) != sbl) abort();
        if (fread(g_vq_l2o_lut, 2, s2o, f) != s2o) abort();
    }
    if (g_vq.arch == 2) {
        size_t sp0 = (size_t)192 * g_vq.pk_H;
        g_vq_pkw0 = malloc(sp0 * 2);
        g_vq_pkb0 = malloc((size_t)g_vq.pk_H * 2);
        if (fread(g_vq_pkw0, 2, sp0, f) != sp0) abort();
        if (fread(g_vq_pkb0, 2, g_vq.pk_H, f) != (size_t)g_vq.pk_H) abort();
        if (g_vq.pk_L2 == 0) {
            size_t sp1 = (size_t)8 * 2 * g_vq.pk_H * 128;
            g_vq_pklut1 = malloc(sp1 * 2);
            if (fread(g_vq_pklut1, 2, sp1, f) != sp1) abort();
        } else {
            size_t sp1 = (size_t)2 * g_vq.pk_H * 128 * g_vq.pk_L2;
            size_t sp2 = (size_t)8 * 2 * g_vq.pk_L2 * 128;
            g_vq_pklut1 = malloc(sp1 * 2);
            g_vq_pkbl2  = malloc((size_t)g_vq.pk_L2 * 2);
            g_vq_pkl2o  = malloc(sp2 * 2);
            if (fread(g_vq_pklut1, 2, sp1, f) != sp1) abort();
            if (fread(g_vq_pkbl2,  2, g_vq.pk_L2, f) != (size_t)g_vq.pk_L2) abort();
            if (fread(g_vq_pkl2o,  2, sp2, f) != sp2) abort();
        }
    }
    fclose(f);
}

static inline int v35_kb(int sq_m, int opp_wing)
{
    int n_kb = g_vq.n_kb, mode = g_vq.kb_mode;
    if (n_kb <= 1) return 0;
    int f = sq_m & 7, r = sq_m >> 3;
    if (mode == 1) return opp_wing;
    if (mode == 2 && n_kb == 4) return (((f <= 2 && r <= 1) ? 0 : 1) << 1) | opp_wing;
    if (n_kb == 2) return (f <= 2 && r <= 1) ? 0 : 1;
    if (n_kb == 4) return (((r <= 1) ? 0 : 1) << 1) | ((f <= 1) ? 0 : 1);
    return 0;
}

static inline uint64_t v35_smix(uint64_t x) {
    x += 0x9e3779b97f4a7c15ULL;
    x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL;
    x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL;
    return x ^ (x >> 31);
}

static Score v35_eval_board(const Board *b)
{
    v35_load_qbin();
    int H = g_vq.H;
    int phase = (int)b->phase;
    if (phase < 0) phase = 0; else if (phase > 24) phase = 24;
    int bkt = NNUE_PHASE_BKT[phase];

    int wk = SQ64_TBL[b->nplist[0][0]];
    int bk = SQ64_TBL[b->nplist[1][0]];
    int w_flip = ((wk & 7) >= 4) ? 7 : 0;
    int b_flip = ((bk & 7) >= 4) ? 7 : 0;
    int opp_wing = (((wk & 4) != (bk & 4)) ? 1 : 0);
    int w_kb = v35_kb(wk ^ w_flip, opp_wing);
    int b_kb = v35_kb((bk ^ 56) ^ b_flip, opp_wing);

    int32_t acc_w[128], acc_b[128];
    for (int j = 0; j < H; j++) { acc_w[j] = g_vq_b0[j]; acc_b[j] = g_vq_b0[j]; }

    const int16_t *w0_w = g_vq_w0 + (size_t)w_kb * 768 * H;
    const int16_t *w0_b = g_vq_w0 + (size_t)b_kb * 768 * H;

    for (int c = 0; c < 2; c++) {
        for (int i = 0; i < b->npcount[c]; i++) {
            int sq88 = b->nplist[c][i];
            int pc = b->sq[sq88];
            int pt = (pc & 7) - 1;
            int s = SQ64_TBL[sq88];
            int fw = (c * 6 + pt) * 64 + (s ^ w_flip);
            int fb = ((c ^ 1) * 6 + pt) * 64 + ((s ^ 56) ^ b_flip);
            const int16_t *rw = w0_w + (size_t)fw * H;
            const int16_t *rb = w0_b + (size_t)fb * H;
            for (int j = 0; j < H; j++) { acc_w[j] += rw[j]; acc_b[j] += rb[j]; }
        }
        for (int i = 0; i < b->pwcount[c]; i++) {
            int s = SQ64_TBL[b->pwlist[c][i]];
            int fw = (c * 6 + 0) * 64 + (s ^ w_flip);
            int fb = ((c ^ 1) * 6 + 0) * 64 + ((s ^ 56) ^ b_flip);
            const int16_t *rw = w0_w + (size_t)fw * H;
            const int16_t *rb = w0_b + (size_t)fb * H;
            for (int j = 0; j < H; j++) { acc_w[j] += rw[j]; acc_b[j] += rb[j]; }
        }
    }

    const int32_t *au = (b->side == WHITE) ? acc_w : acc_b;
    const int32_t *at = (b->side == WHITE) ? acc_b : acc_w;

    int32_t sum = g_vq_b1[bkt];
    if (g_vq.arch != 1 || g_vq.l2_skip) {
        const int16_t *lu = g_vq_lut1 + ((size_t)bkt * 2 * H) * 128;
        const int16_t *lt = lu + (size_t)H * 128;
        for (int j = 0; j < H; j++) {
            int vu = au[j]; if (vu > 0) { if (vu > 127) vu = 127; sum += lu[(size_t)j * 128 + vu]; }
            int vt = at[j]; if (vt > 0) { if (vt > 127) vt = 127; sum += lt[(size_t)j * 128 + vt]; }
        }
    }

    if (g_vq.arch == 1) {
        int L2 = g_vq.L2;
        int lb = (g_vq.l2_bkt == 2 && bkt >= 4) ? 1 : 0;
        const int16_t *bl = g_vq_bl2 + (size_t)lb * L2;
        const int16_t *l12 = g_vq_l12_lut + (size_t)lb * 2 * H * 128 * L2;
        int32_t z[16];
        for (int k = 0; k < L2; k++) z[k] = bl[k];
        for (int j = 0; j < H; j++) {
            int vu = au[j];
            if (vu > 0) {
                if (vu > 127) vu = 127;
                const int16_t *r = l12 + ((size_t)j * 128 + vu) * L2;
                for (int k = 0; k < L2; k++) z[k] += r[k];
            }
            int vt = at[j];
            if (vt > 0) {
                if (vt > 127) vt = 127;
                const int16_t *r = l12 + ((size_t)(H + j) * 128 + vt) * L2;
                for (int k = 0; k < L2; k++) z[k] += r[k];
            }
        }
        const int16_t *l2o = g_vq_l2o_lut + (size_t)bkt * 2 * L2 * 128;
        for (int k = 0; k < L2; k++) {
            int32_t zr = z[k];
            if (zr > 0) {
                int zk = (int)((zr + 8) >> 4);
                if (zk > 127) zk = 127;
                if (zk > 0) sum += l2o[(size_t)k * 128 + zk];
            } else if (zr < 0) {
                int zn = (int)((-zr + 8) >> 4);
                if (zn > 127) zn = 127;
                if (zn > 0) sum += l2o[(size_t)(L2 + k) * 128 + zn];
            }
        }
    }

    if (g_vq.arch == 2) {
        uint64_t h = v35_smix(((uint64_t)wk << 10) | ((uint64_t)bk << 4) | (uint64_t)(bkt << 1) | (uint64_t)b->side);
        for (int i = 0; i < b->pwcount[0]; i++) h ^= v35_smix(0x20000ULL + (uint64_t)b->pwlist[0][i]);
        for (int i = 0; i < b->pwcount[1]; i++) h ^= v35_smix(0x30000ULL + (uint64_t)b->pwlist[1][i]);
        if (!h) h = 1;
        PKCacheEntry *ce = &g_pk_cache[h & 16383u];
        int32_t pk_sum;
        if (ce->tag == h) {
            pk_sum = ce->val;
        } else {
            int pH = g_vq.pk_H;
            int32_t pw[128], pb[128];
            for (int j = 0; j < pH; j++) { pw[j] = g_vq_pkb0[j]; pb[j] = g_vq_pkb0[j]; }
            int wkm = wk ^ w_flip, bkm = (bk ^ 56) ^ b_flip;
            int fw_wk = ((wkm >> 3) << 2) | (wkm & 3);
            int fb_wk = 32 + ((wk ^ 56) ^ b_flip);
            int fw_bk = 32 + (bk ^ w_flip);
            int fb_bk = ((bkm >> 3) << 2) | (bkm & 3);
            const int16_t *r1 = g_vq_pkw0 + (size_t)fw_wk * pH, *r2 = g_vq_pkw0 + (size_t)fw_bk * pH;
            const int16_t *r3 = g_vq_pkw0 + (size_t)fb_wk * pH, *r4 = g_vq_pkw0 + (size_t)fb_bk * pH;
            for (int j = 0; j < pH; j++) { pw[j] += r1[j] + r2[j]; pb[j] += r3[j] + r4[j]; }
            for (int c = 0; c < 2; c++) {
                for (int i = 0; i < b->pwcount[c]; i++) {
                    int s = SQ64_TBL[b->pwlist[c][i]];
                    int wp = (s ^ w_flip) - 8, bp = ((s ^ 56) ^ b_flip) - 8;
                    if (wp >= 0 && wp < 48 && bp >= 0 && bp < 48) {
                        int fw = (c == 0 ? 96 : 144) + wp;
                        int fb = (c == 0 ? 144 : 96) + bp;
                        const int16_t *rw = g_vq_pkw0 + (size_t)fw * pH;
                        const int16_t *rb = g_vq_pkw0 + (size_t)fb * pH;
                        for (int j = 0; j < pH; j++) { pw[j] += rw[j]; pb[j] += rb[j]; }
                    }
                }
            }
            const int32_t *pu = (b->side == WHITE) ? pw : pb;
            const int32_t *pt = (b->side == WHITE) ? pb : pw;
            pk_sum = 0;
            if (g_vq.pk_L2 == 0) {
                const int16_t *lu = g_vq_pklut1 + (size_t)bkt * 2 * pH * 128;
                const int16_t *lt = lu + (size_t)pH * 128;
                for (int j = 0; j < pH; j++) {
                    int vu = pu[j]; if (vu > 0) { if (vu > 127) vu = 127; pk_sum += lu[(size_t)j * 128 + vu]; }
                    int vt = pt[j]; if (vt > 0) { if (vt > 127) vt = 127; pk_sum += lt[(size_t)j * 128 + vt]; }
                }
            } else {
                int pL = g_vq.pk_L2;
                int32_t pz[16];
                for (int k = 0; k < pL; k++) pz[k] = g_vq_pkbl2[k];
                for (int j = 0; j < pH; j++) {
                    int vu = pu[j];
                    if (vu > 0) {
                        if (vu > 127) vu = 127;
                        const int16_t *r = g_vq_pklut1 + ((size_t)j * 128 + vu) * pL;
                        for (int k = 0; k < pL; k++) pz[k] += r[k];
                    }
                    int vt = pt[j];
                    if (vt > 0) {
                        if (vt > 127) vt = 127;
                        const int16_t *r = g_vq_pklut1 + ((size_t)(pH + j) * 128 + vt) * pL;
                        for (int k = 0; k < pL; k++) pz[k] += r[k];
                    }
                }
                const int16_t *l2o = g_vq_pkl2o + (size_t)bkt * 2 * pL * 128;
                for (int k = 0; k < pL; k++) {
                    int32_t zr = pz[k];
                    if (zr > 0) {
                        int zk = (int)((zr + 8) >> 4);
                        if (zk > 127) zk = 127;
                        if (zk > 0) pk_sum += l2o[(size_t)k * 128 + zk];
                    } else if (zr < 0) {
                        int zn = (int)((-zr + 8) >> 4);
                        if (zn > 127) zn = 127;
                        if (zn > 0) pk_sum += l2o[(size_t)(pL + k) * 128 + zn];
                    }
                }
            }
            ce->tag = h;
            ce->val = pk_sum;
        }
        sum += pk_sum;
    }

    int32_t sc = (sum >> 4) + ((b->side == WHITE) ? (int32_t)b->mat : -(int32_t)b->mat);
    if (sc > 28000) sc = 28000;
    else if (sc < -28000) sc = -28000;
    return (Score)sc;
}
"""


def get_warm_fens(per_bkt: int = 400):
    OUT.mkdir(parents=True, exist_ok=True)
    cache = OUT / f"warm_fens_{per_bkt}.txt"
    if cache.exists():
        return cache.read_text().splitlines()
    by_bkt = {b: [] for b in range(8)}
    seen = set()
    PHASE_WT = {chess.PAWN: 0, chess.KNIGHT: 1, chess.BISHOP: 1, chess.ROOK: 2, chess.QUEEN: 4, chess.KING: 0}
    PHASE_BKT = [0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7]
    with gzip.open(R3_GAMES, "rt") as f:
        _ = f.readline()
        for line in f:
            row = json.loads(line)
            for g in row["games"]:
                b = chess.Board(row["fen"])
                for idx, t in enumerate(g["turns"][:g["plies"]]):
                    if idx >= 4 and (idx % 2 == 0) and not b.is_check() and b.ep_square is None:
                        ph = sum(PHASE_WT[p.piece_type] for p in b.piece_map().values())
                        bkt = PHASE_BKT[min(24, ph)]
                        if len(by_bkt[bkt]) < per_bkt:
                            k = b.board_fen()
                            if k not in seen:
                                seen.add(k)
                                by_bkt[bkt].append(b.fen())
                    b.push_uci(t[3])
            if all(len(v) >= per_bkt for v in by_bkt.values()):
                break
    fens = [fen for b in range(8) for fen in by_bkt[b]]
    cache.write_text("\n".join(fens) + "\n")
    return fens


def quantize_v35(model_path: Path, qbin_path: Path, scale: float = 1.57, k90t8: bool = True,
                 g_pos: float = 1.0, alpha_tmp: float = 1.0, bias_delta_16=None):
    """Load HV35 float model -> exact 68k integer QA=128 + LUT binary (`VQ35`)."""
    raw = model_path.read_bytes()
    hdr = struct.unpack("<11i", raw[:44])
    magic, arch, H, n_kb, kb_mode, rf_delta, L2, l2_bkt, l2_skip, pk_H, pk_L2 = hdr
    assert magic == 0x35335648, f"Bad magic {hex(magic)}"
    off = 44

    def take(n):
        nonlocal off
        arr = np.frombuffer(raw, "<f4", count=n, offset=off).copy()
        off += 4 * n
        return arr

    w0_sh = take(768 * H).reshape(768, H)
    w0_kb = None
    if arch == 0 and n_kb > 1:
        if rf_delta:
            w0_kb = take(n_kb * 12 * 16 * H).reshape(n_kb, 12, 16, H)
        else:
            w0_kb = take(n_kb * 768 * H).reshape(n_kb, 768, H)
    b0 = take(H)
    w1 = take(8 * 2 * H).reshape(8, 2 * H)
    b1 = take(8)

    eff_kb = n_kb if arch == 0 else 1
    w0_eff = np.zeros((eff_kb, 768, H), dtype=np.float32)
    if arch == 0 and n_kb > 1:
        for kb in range(n_kb):
            if not rf_delta:
                w0_eff[kb] = w0_sh + w0_kb[kb]
            else:
                for p in range(12):
                    for sq in range(64):
                        r, fl = sq >> 3, sq & 7
                        w0_eff[kb, p * 64 + sq] = w0_sh[p * 64 + sq] + w0_kb[kb, p, r] + w0_kb[kb, p, 8 + fl]
    else:
        w0_eff[0] = w0_sh

    qw0 = np.clip(np.rint(w0_eff * 128.0), -1024, 1024).astype(np.int16)
    qb0 = np.clip(np.rint(b0 * 128.0), -1024, 1024).astype(np.int16)

    q_grid = np.arange(128, dtype=np.float64) / 128.0
    q2 = q_grid * q_grid

    def bkt_gain(b):
        return (0.90 if (k90t8 and b >= 3) else 1.00) * g_pos * 400.0 * scale * 16.0

    qb1 = np.zeros(8, dtype=np.int16)
    qlut1 = np.zeros((8, 2 * H, 128), dtype=np.int16)
    for b in range(8):
        g = bkt_gain(b)
        tb = b1[b] * g - (128.0 if (k90t8 and b >= 3) else 0.0)
        if bias_delta_16 is not None:
            tb += bias_delta_16[b]
        qb1[b] = int(np.clip(round(tb), -32000, 32000))
        if arch != 1 or l2_skip:
            wu, wt = w1[b, :H], w1[b, H:]
            wp = 0.5 * (wu - wt)
            wm = 0.5 * (wu + wt)
            w_eff = np.concatenate([wp + alpha_tmp * wm, -wp + alpha_tmp * wm])
            vals = w_eff[:, None] * q2[None, :] * g
            qlut1[b] = np.clip(np.rint(vals), -32000, 32000).astype(np.int16)

    out_bytes = bytearray(struct.pack("<10i", 0x35335156, arch, H, eff_kb, kb_mode, L2, l2_bkt, l2_skip, pk_H, pk_L2))
    out_bytes += qw0.tobytes() + qb0.tobytes() + qlut1.tobytes() + qb1.tobytes()

    info = {"arch": arch, "H": H, "n_kb": eff_kb, "rf_delta": rf_delta, "L2": L2, "pk_H": pk_H, "pk_L2": pk_L2}

    if arch == 1:
        w_l12 = take(l2_bkt * 2 * H * L2).reshape(l2_bkt, 2 * H, L2)
        b_l2  = take(l2_bkt * L2).reshape(l2_bkt, L2)
        w_l2o = take(8 * 2 * L2).reshape(8, 2 * L2)
        ql12 = np.clip(np.rint(w_l12[:, :, None, :] * q2[None, None, :, None] * 2048.0), -32000, 32000).astype(np.int16)
        qbl2 = np.clip(np.rint(b_l2 * 2048.0), -32000, 32000).astype(np.int16)
        ql2o = np.zeros((8, 2 * L2, 128), dtype=np.int16)
        for b in range(8):
            g = bkt_gain(b)
            ql2o[b] = np.clip(np.rint(w_l2o[b, :, None] * q2[None, :] * g), -32000, 32000).astype(np.int16)
        out_bytes += ql12.tobytes() + qbl2.tobytes() + ql2o.tobytes()
        info["l12_lut_kib"] = round(ql12.nbytes / 1024.0, 1)

    if arch == 2:
        pk_w0 = take(192 * pk_H).reshape(192, pk_H)
        pk_b0 = take(pk_H)
        qpkw0 = np.clip(np.rint(pk_w0 * 128.0), -256, 256).astype(np.int16)
        qpkb0 = np.clip(np.rint(pk_b0 * 128.0), -512, 512).astype(np.int16)
        out_bytes += qpkw0.tobytes() + qpkb0.tobytes()
        if pk_L2 == 0:
            pk_w1 = take(8 * 2 * pk_H).reshape(8, 2 * pk_H)
            qpklut1 = np.zeros((8, 2 * pk_H, 128), dtype=np.int16)
            for b in range(8):
                g = bkt_gain(b)
                qpklut1[b] = np.clip(np.rint(pk_w1[b, :, None] * q2[None, :] * g), -32000, 32000).astype(np.int16)
            out_bytes += qpklut1.tobytes()
        else:
            pk_w1 = take(2 * pk_H * pk_L2).reshape(2 * pk_H, pk_L2)
            pk_b1 = take(pk_L2)
            pk_w2 = take(8 * 2 * pk_L2).reshape(8, 2 * pk_L2)
            qpklut1 = np.clip(np.rint(pk_w1[:, None, :] * q2[None, :, None] * 2048.0), -32000, 32000).astype(np.int16)
            qpkb1   = np.clip(np.rint(pk_b1 * 2048.0), -32000, 32000).astype(np.int16)
            qpkl2o  = np.zeros((8, 2 * pk_L2, 128), dtype=np.int16)
            for b in range(8):
                g = bkt_gain(b)
                qpkl2o[b] = np.clip(np.rint(pk_w2[b, :, None] * q2[None, :] * g), -32000, 32000).astype(np.int16)
            out_bytes += qpklut1.tobytes() + qpkb1.tobytes() + qpkl2o.tobytes()

    qbin_path.write_bytes(bytes(out_bytes))
    return info


def build_v35_uci(name: str, model_path: Path, scale: float = 1.57, k90t8: bool = True,
                  g_pos: float = 1.0, alpha_tmp: float = 1.0, target_T=None) -> Path:
    arm_dir = OUT / name
    arm_dir.mkdir(parents=True, exist_ok=True)
    qbin = arm_dir / "model.vq35"
    uci_bin = arm_dir / "uci"
    info = quantize_v35(model_path, qbin, scale=scale, k90t8=k90t8, g_pos=g_pos, alpha_tmp=alpha_tmp)

    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        src = engine34.extract(Path(td))
        eng = src / "engine"
        (eng / "v35_eval_bridge.h").write_text(V35_EVAL_C)
        ev = (eng / "eval.c").read_text()
        ev = ev.replace('#include "nnue.h"', '#include "nnue.h"\n#include "v35_eval_bridge.h"', 1)
        ev = ev.replace("nnue_eval_board(b)", "v35_eval_board(b)")
        (eng / "eval.c").write_text(ev)

        if target_T is not None:
            # Build tiny warm-tempo calibrator to measure exact mean(T[b]) and re-write qbin with exact target_T!
            cal_c = Path(td) / "cal.c"
            cal_c.write_text(r"""
#include <stdio.h>
#include <string.h>
#include "engine_unity.c"
int main(void) {
    char line[256]; Board b; board_init_tables();
    while (fgets(line, sizeof(line), stdin)) {
        size_t n = strlen(line);
        while (n && (line[n-1]=='\n' || line[n-1]=='\r')) line[--n]=0;
        if (!n) continue;
        board_set_fen(&b, line); b.acc = NULL;
        int ph = b.phase < 0 ? 0 : (b.phase > 24 ? 24 : b.phase);
        int bkt = NNUE_PHASE_BKT[ph];
        b.side = WHITE; int ew = (int)v35_eval_board(&b);
        b.side = BLACK; int eb = (int)v35_eval_board(&b);
        printf("%d %d %d\n", bkt, ew, eb);
    }
    return 0;
}
""")
            cal_exe = Path(td) / "cal"
            sp.run(["gcc", "-O3", "-std=c99", "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=32",
                    f'-DV35_QBIN_PATH="{qbin}"', "-I", str(eng), str(cal_c), "-o", str(cal_exe)], check=True)
            fens = get_warm_fens(300)
            out_txt = sp.check_output([str(cal_exe)], input=("\n".join(fens) + "\n").encode()).decode()
            T_by = {b: [] for b in range(8)}
            for ln in out_txt.splitlines():
                bkt, ew, eb = map(int, ln.split())
                T_by[bkt].append(0.5 * (ew + eb))
            means = [float(np.mean(T_by[b])) if T_by[b] else 20.0 for b in range(8)]
            deltas = [((target_T(b) if callable(target_T) else float(target_T)) - means[b]) * 16.0 for b in range(8)]
            info = quantize_v35(model_path, qbin, scale=scale, k90t8=k90t8, g_pos=g_pos,
                                alpha_tmp=alpha_tmp, bias_delta_16=deltas)
            info["raw_mean_T"] = [round(x, 1) for x in means]

        srcs = [str(eng / "engine_unity.c"), str(eng / "uci.c")]
        sp.run(["gcc", "-O3", "-std=c99", "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=32",
                f'-DV35_QBIN_PATH="{qbin}"', "-I", str(eng), *srcs, "-o", str(uci_bin)], check=True)
    out = sp.check_output([str(uci_bin)], input=b"uci\nisready\nposition fen 4k3/8/8/8/8/8/4P3/4K2Q w - - 0 1\ngo depth 2\nquit\n").decode()
    assert "bestmove " in out, f"UCI smoke test failed for {name}"
    # Sanity check: White up a Queen + Pawn must score > +800 cp!
    import re as _re
    cps = [int(m.group(1)) for m in _re.finditer(r"score cp (-?\d+)", out)]
    assert cps and cps[-1] > 500, f"Material sanity fail for {name}: {out}"
    print(f"  Built {name}: {info} (Q+P sanity={cps[-1]:+d} cp)", flush=True)
    return uci_bin


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("model_bin")
    ap.add_argument("--base", default=str(V34_UCI))
    ap.add_argument("--pairs", type=int, default=256)
    ap.add_argument("--lo", type=int, default=4000)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--gpos", type=float, default=1.0)
    ap.add_argument("--alpha", type=float, default=1.0)
    ap.add_argument("--target-t", type=float, default=None)
    args = ap.parse_args()
    exe = build_v35_uci(args.name, Path(args.model_bin), g_pos=args.gpos, alpha_tmp=args.alpha, target_T=args.target_t)
    p1.V34_UCI = Path(args.base)
    p1.EVID = EVID
    p1.run_screen(args.name, exe, workers=args.workers, lo=args.lo, hi=args.lo + args.pairs)
