#!/usr/bin/env python3
"""Heracles 3.5 §15: Generalized Variable-Width NNUE in Quiescence Pilot (e.g., 64+48=112, 64+80=144, 80+64=144).

Trains jointly-shared (H_fast + H_slow = H_tot) on exact BIG20, calibrates BOTH b1_full[8]
and b1_fast[8] to exact +12 cp warm tempo, and builds TWO UCI binaries from the SAME net:
  - `uci_full`: always evaluates all H_tot lanes (measures joint-training cost / full-trunk strength)
  - `uci_fast_q`: uses H_fast lanes in q_entry (with width-specific eval cache keys!) and
    H_tot lanes in main search!
"""
import argparse
import json
import os
from pathlib import Path
import struct
import subprocess as sp
import sys
import tempfile
import time

import numpy as np

LAB = Path("/home/corban/heracles/heracles")
OUT = LAB / "build/v35/s15_splitq"
EVID = LAB / "review/measurement/v35/s15_splitq"
TRAINER = OUT / "train_splitq"
BASE_T12 = LAB / "build/v35/s11_deep/a10_g100_t12/uci"
Q = Path("/home/corban/heracles_review_work/qq")
DATA = Path("/home/corban/heracles-tune-data")

BIG20_ARGS = [
    "--data", str(Q / "base_E.epd"),
    "--extra", str(Q / "targeted_E.epd"),
    "--extra", str(Q / "main_E.epd"),
    "--extra", str(DATA / "sf/big_avg_part00.epd"),
    "--extra", str(DATA / "sf/big_avg_part01.epd"),
    "--extra", str(DATA / "sf/big_avg_part02.epd"),
]

sys.path.insert(0, str(LAB / "review/measurement/v34/final"))
import engine34  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v35"))
import s11_s17_pilot as p1  # noqa: E402
sys.path.insert(0, str(LAB / "review/measurement/v35/arch_pilot"))
import eval_v35_uci as ev  # noqa: E402

SQ_BRIDGE_H = r"""
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>

static int g_sq_in_q = 0;
static int g_sq_loaded = 0;
static int32_t g_sq_hfast = 64, g_sq_htot = 112;
static int16_t *g_sq_w0, *g_sq_b0, *g_sq_lut1;
static int16_t g_sq_b1_full[8], g_sq_b1_fast[8];

static void sq_load(void) {
    if (g_sq_loaded) return;
    g_sq_loaded = 1;
    FILE *f = fopen(SQ_QBIN_PATH, "rb");
    if (!f) abort();
    int32_t hdr[2];
    if (fread(hdr, 4, 2, f) != 2) abort();
    g_sq_hfast = hdr[0]; g_sq_htot = hdr[1];
    size_t sw0 = (size_t)768 * g_sq_htot, sl1 = (size_t)8 * 2 * g_sq_htot * 128;
    g_sq_w0 = malloc(sw0 * 2); g_sq_b0 = malloc((size_t)g_sq_htot * 2); g_sq_lut1 = malloc(sl1 * 2);
    if (fread(g_sq_w0, 2, sw0, f) != sw0) abort();
    if (fread(g_sq_b0, 2, g_sq_htot, f) != (size_t)g_sq_htot) abort();
    if (fread(g_sq_lut1, 2, sl1, f) != sl1) abort();
    if (fread(g_sq_b1_full, 2, 8, f) != 8) abort();
    if (fread(g_sq_b1_fast, 2, 8, f) != 8) abort();
    fclose(f);
}

static Score sq_eval_board(const Board *b, int fast_only) {
    sq_load();
    int HT = g_sq_htot, H = fast_only ? g_sq_hfast : HT;
    int ph = b->phase < 0 ? 0 : (b->phase > 24 ? 24 : b->phase);
    int bkt = NNUE_PHASE_BKT[ph];
    int wk = SQ64_TBL[b->nplist[0][0]], bk = SQ64_TBL[b->nplist[1][0]];
    int wf = ((wk & 7) >= 4) ? 7 : 0, bf = ((bk & 7) >= 4) ? 7 : 0;
    int32_t aw[192], ab[192];
    for (int j = 0; j < H; j++) { aw[j] = g_sq_b0[j]; ab[j] = g_sq_b0[j]; }
    for (int c = 0; c < 2; c++) {
        for (int i = 0; i < b->npcount[c]; i++) {
            int sq88 = b->nplist[c][i];
            int pt = (b->sq[sq88] & 7) - 1;
            int s = SQ64_TBL[sq88];
            const int16_t *rw = g_sq_w0 + (size_t)((c * 6 + pt) * 64 + (s ^ wf)) * HT;
            const int16_t *rb = g_sq_w0 + (size_t)(((c ^ 1) * 6 + pt) * 64 + ((s ^ 56) ^ bf)) * HT;
            for (int j = 0; j < H; j++) { aw[j] += rw[j]; ab[j] += rb[j]; }
        }
        for (int i = 0; i < b->pwcount[c]; i++) {
            int s = SQ64_TBL[b->pwlist[c][i]];
            const int16_t *rw = g_sq_w0 + (size_t)((c * 6) * 64 + (s ^ wf)) * HT;
            const int16_t *rb = g_sq_w0 + (size_t)(((c ^ 1) * 6) * 64 + ((s ^ 56) ^ bf)) * HT;
            for (int j = 0; j < H; j++) { aw[j] += rw[j]; ab[j] += rb[j]; }
        }
    }
    const int32_t *au = (b->side == WHITE) ? aw : ab;
    const int32_t *at = (b->side == WHITE) ? ab : aw;
    int32_t sum = fast_only ? g_sq_b1_fast[bkt] : g_sq_b1_full[bkt];
    const int16_t *lu = g_sq_lut1 + ((size_t)bkt * 2 * HT) * 128;
    const int16_t *lt = lu + (size_t)HT * 128;
    for (int j = 0; j < H; j++) {
        int vu = au[j]; if (vu > 0) { if (vu > 127) vu = 127; sum += lu[(size_t)j * 128 + vu]; }
        int vt = at[j]; if (vt > 0) { if (vt > 127) vt = 127; sum += lt[(size_t)j * 128 + vt]; }
    }
    int32_t sc = (sum >> 4) + ((b->side == WHITE) ? (int32_t)b->mat : -(int32_t)b->mat);
    if (sc > 28000) sc = 28000; else if (sc < -28000) sc = -28000;
    return (Score)sc;
}
"""


def quantize_sq(model_path: Path, qbin: Path, d_full=None, d_fast=None):
    raw = model_path.read_bytes()
    magic, hf, ht, nb = struct.unpack("<4i", raw[:16])
    assert magic == 0x51533533 and nb == 8
    off = 16
    def take(n):
        nonlocal off
        a = np.frombuffer(raw, "<f4", count=n, offset=off).copy()
        off += 4 * n
        return a
    w0 = take(768 * ht).reshape(768, ht)
    b0 = take(ht)
    w1 = take(8 * 2 * ht).reshape(8, 2 * ht)
    b1_full = take(8)
    b1_fast = take(8)

    qw0 = np.clip(np.rint(w0 * 128.0), -1024, 1024).astype(np.int16)
    qb0 = np.clip(np.rint(b0 * 128.0), -1024, 1024).astype(np.int16)
    q2 = (np.arange(128, dtype=np.float64) / 128.0) ** 2
    qlut1 = np.zeros((8, 2 * ht, 128), dtype=np.int16)
    qb1_full = np.zeros(8, dtype=np.int16)
    qb1_fast = np.zeros(8, dtype=np.int16)
    for b in range(8):
        g = (0.90 if b >= 3 else 1.00) * 400.0 * 1.57 * 16.0
        tf = b1_full[b] * g - (128.0 if b >= 3 else 0.0) + (d_full[b] if d_full else 0.0)
        tq = b1_fast[b] * g - (128.0 if b >= 3 else 0.0) + (d_fast[b] if d_fast else 0.0)
        qb1_full[b] = int(np.clip(round(tf), -32000, 32000))
        qb1_fast[b] = int(np.clip(round(tq), -32000, 32000))
        qlut1[b] = np.clip(np.rint(w1[b, :, None] * q2[None, :] * g), -32000, 32000).astype(np.int16)
    qbin.write_bytes(struct.pack("<2i", hf, ht) + qw0.tobytes() + qb0.tobytes() + qlut1.tobytes() + qb1_full.tobytes() + qb1_fast.tobytes())


def build_sq_ucis(model_path: Path, tag: str, target_t: float = 12.0):
    arm_dir = OUT / tag
    arm_dir.mkdir(parents=True, exist_ok=True)
    qbin = arm_dir / "model.sqbin"
    u_full = arm_dir / "uci_full"
    u_fast = arm_dir / "uci_fast_q"
    if u_full.exists() and u_fast.exists():
        return u_full, u_fast

    quantize_sq(model_path, qbin)
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        src = engine34.extract(Path(td))
        eng = src / "engine"
        (eng / "sq_bridge.h").write_text(SQ_BRIDGE_H)

        cal_c = Path(td) / "cal.c"
        cal_c.write_text(r"""
#include <stdio.h>
#include <string.h>
#include "engine_unity.c"
#include "sq_bridge.h"
int main(void) {
    char line[256]; Board b; board_init_tables();
    while (fgets(line, sizeof(line), stdin)) {
        size_t n = strlen(line);
        while (n && (line[n-1]=='\n' || line[n-1]=='\r')) line[--n]=0;
        if (!n) continue;
        board_set_fen(&b, line); b.acc = NULL;
        int ph = b.phase < 0 ? 0 : (b.phase > 24 ? 24 : b.phase);
        int bkt = NNUE_PHASE_BKT[ph];
        b.side = WHITE; int fw = sq_eval_board(&b, 0), qw = sq_eval_board(&b, 1);
        b.side = BLACK; int fb = sq_eval_board(&b, 0), qb = sq_eval_board(&b, 1);
        printf("%d %d %d %d %d\n", bkt, fw, fb, qw, qb);
    }
    return 0;
}
""")
        cal_exe = Path(td) / "cal"
        sp.run(["gcc", "-O3", "-std=c99", *p1.BASE_FLAGS, f'-DSQ_QBIN_PATH="{qbin}"', "-I", str(eng), str(cal_c), "-o", str(cal_exe)], check=True)
        fens = ev.get_warm_fens(300)
        out_txt = sp.check_output([str(cal_exe)], input=("\n".join(fens) + "\n").encode()).decode()
        tf, tq = {b: [] for b in range(8)}, {b: [] for b in range(8)}
        for ln in out_txt.splitlines():
            bkt, fw, fb, qw, qb = map(int, ln.split())
            tf[bkt].append(0.5 * (fw + fb)); tq[bkt].append(0.5 * (qw + qb))
        df = [(target_t - float(np.mean(tf[b]))) * 16.0 for b in range(8)]
        dq = [(target_t - float(np.mean(tq[b]))) * 16.0 for b in range(8)]
        quantize_sq(model_path, qbin, d_full=df, d_fast=dq)

        ev_c = (eng / "eval.c").read_text()
        ev_c = ev_c.replace('#include "nnue.h"', '#include "nnue.h"\n#include "sq_bridge.h"', 1)
        ev_c = ev_c.replace("uint16_t k16 = (uint16_t)(b->hash_hi | 1u);",
                            "#ifdef SQ_FAST_Q\n        uint16_t k16 = (uint16_t)((b->hash_hi ^ (g_sq_in_q ? 0xA5A4u : 0u)) | 1u);\n#else\n        uint16_t k16 = (uint16_t)(b->hash_hi | 1u);\n#endif", 1)
        ev_c = ev_c.replace("nnue_eval_board(b)", "sq_eval_board(b, g_sq_in_q)")
        (eng / "eval.c").write_text(ev_c)

        sc_c = (eng / "search.c").read_text()
        old_q = "Score q_entry(Board *b, Score alpha, Score beta, int PLY_PARAM, int mode)\n{"
        new_q = "static Score q_entry_inner(Board *b, Score alpha, Score beta, int PLY_PARAM, int mode);\nScore q_entry(Board *b, Score alpha, Score beta, int PLY_PARAM, int mode) {\n#ifdef SQ_FAST_Q\n    int sv = g_sq_in_q; g_sq_in_q = 1;\n    Score r = q_entry_inner(b, alpha, beta, ply, mode);\n    g_sq_in_q = sv; return r;\n#else\n    return q_entry_inner(b, alpha, beta, ply, mode);\n#endif\n}\nstatic Score q_entry_inner(Board *b, Score alpha, Score beta, int PLY_PARAM, int mode)\n{"
        assert sc_c.count(old_q) == 1
        sc_c = sc_c.replace(old_q, new_q, 1)
        (eng / "search.c").write_text(sc_c)

        srcs = [str(eng / "engine_unity.c"), str(eng / "uci.c")]
        sp.run(["gcc", "-O3", "-std=c99", *p1.BASE_FLAGS, f'-DSQ_QBIN_PATH="{qbin}"', "-I", str(eng), *srcs, "-o", str(u_full)], check=True)
        sp.run(["gcc", "-O3", "-std=c99", *p1.BASE_FLAGS, "-DSQ_FAST_Q", f'-DSQ_QBIN_PATH="{qbin}"', "-I", str(eng), *srcs, "-o", str(u_fast)], check=True)

    for exe in (u_full, u_fast):
        out = sp.check_output([str(exe)], input=b"uci\nisready\nposition fen 4k3/8/8/8/8/8/4P3/4K2Q w - - 0 1\ngo depth 2\nquit\n").decode()
        assert "bestmove " in out
    return u_full, u_fast


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--H-fast", type=int, default=64)
    ap.add_argument("--H-tot", type=int, default=112)
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--pairs", type=int, default=256)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--w-fast", type=float, default=0.25)
    ap.add_argument("--lo", type=int, default=8600)
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    EVID.mkdir(parents=True, exist_ok=True)
    tag = f"splitq_{args.H_fast}_{args.H_tot}_wf{int(args.w_fast*100)}_s{args.seed}"
    mp_path = OUT / f"{tag}.sq"
    log = EVID / f"{tag}.train.log"
    if not mp_path.exists():
        p1.cool_if_hot()
        tmp = OUT / f"{tag}.tmp.sq"
        env = dict(os.environ, OMP_NUM_THREADS=str(args.threads), OMP_DYNAMIC="FALSE")
        print(f"=== Training {tag} ({args.epochs} ep, Tctl={p1.read_tctl():.1f}C) ===", flush=True)
        with log.open("w") as lf:
            sp.run([str(TRAINER), *BIG20_ARGS, "--H-fast", str(args.H_fast), "--H-tot", str(args.H_tot),
                    "--epochs", str(args.epochs), "--w-fast", str(args.w_fast),
                    "--seed", str(args.seed), "--save", str(tmp)],
                   stdout=lf, stderr=sp.STDOUT, env=env, check=True)
        tmp.rename(mp_path)
        print("  " + " | ".join(log.read_text().splitlines()[-3:]), flush=True)

    u_full, u_fast = build_sq_ucis(mp_path, tag, target_t=12.0)
    p1.EVID = EVID
    p1.V34_UCI = BASE_T12
    r_train = p1.run_screen(f"{tag}_full_vs_h112", u_full, workers=args.workers, lo=args.lo, hi=args.lo + args.pairs)
    p1.V34_UCI = u_full
    r_fast = p1.run_screen(f"{tag}_fast_vs_full", u_fast, workers=args.workers, lo=args.lo, hi=args.lo + args.pairs)
    p1.V34_UCI = BASE_T12
    r_direct = p1.run_screen(f"{tag}_fast_vs_h112", u_fast, workers=args.workers, lo=args.lo, hi=args.lo + args.pairs)
    (EVID / f"{tag}_summary.json").write_text(json.dumps({"train_cost": r_train, "fast_cost": r_fast, "direct": r_direct}, indent=2) + "\n")


if __name__ == "__main__":
    main()
