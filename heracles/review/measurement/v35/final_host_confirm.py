#!/usr/bin/env python3
"""Heracles 3.5 Final High-Precision Host Confirmation Suite (512 fresh pairs / 1,024 games).

Builds clean standalone C binaries directly from Astra's `W112_s2-loop` combined source tree
using our EXACT 68000-identical exported headers (`nnue_data_v33.h` Rice + `pk_data_v35.h`
int8@64 + biased SWAR-16 accumulation + 16K x 8 B STM-shared PK cache), and confirms every
final 3.5 candidate component on completely fresh openings (`lines 12000..12512` @ 98,304
counts, keeping `32700..34700` strictly untouched for final Max Plus 40/2!):

  1. corr32k_vs_groupAB          (512p): 32K pawn + 32K cont CORR (+64 KiB) vs 16K CORR on groupAB_t12
  2. corr32k_s23b_vs_groupAB     (512p): 32K (pawn^kings) + 32K cont CORR (§23b) vs 16K CORR on groupAB_t12
  3. pk_s1_i8_groupAB_vs_groupAB (512p): exact int8@64 pk_shallow_s1 + groupAB vs H112_3.4 + groupAB
  4. pk_s1_i8_vs_pk_s2_i8        (256p): exact int8@64 pk_shallow_s1 vs pk_shallow_s2 on groupAB
  5. pk_s1_i8_groupAB_vs_v34     (512p): full 3.5 host candidate vs locked Heracles 3.4!
"""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import tempfile

LAB = Path("/home/corban/heracles/heracles")
ASTRA_SRC = LAB / "build/v35/astra_base/heracles"
V34_UCI = LAB / "build/v34/final/uci"
OUT = LAB / "build/v35/final_confirm"
EVID = LAB / "review/measurement/v35/final_confirm"

sys.path.insert(0, str(LAB / "review/measurement/v35"))
import s11_s17_pilot as p1  # noqa: E402
import export_pk35 as exp  # noqa: E402

PK_EVAL_C = r"""
/* Exact Host & 68000 bit-identical §22 Cached Pawn-King Residual (pk_H=64, pk_L2=0, int8@64).
 * Uses:
 *   - 16K x 8 B (128 KiB) STM-shared cache keyed by (pk_hash, bkt): stores BOTH vw16 & vb16!
 *   - Biased non-negative SWAR-16 pair accumulation (u8 = w0 + 128 in [0..255], 0 carry risk!)
 *   - Sparse int16 SCReLU LUT (65 entries, [0..256]) x PK_W1_I16 -> exact 1/16 cp units! */
#include "pk_data_v35.h"

typedef struct {
    uint32_t tag;
    int16_t  vw;
    int16_t  vb;
} PKCacheSlot;

static PKCacheSlot g_pk_tt[PK_CACHE_SIZE];
static uint32_t    g_pk_w0_swar[192][PK_H2];
static uint32_t    g_pk_b0_swar[PK_H2];
static uint32_t    g_pk_pzob[2][128];
static uint32_t    g_pk_kzob[2][64];
static uint32_t    g_pk_bzob[8];
static int         g_pk_ready = 0;

static const uint16_t PK_SC_LUT[65] = {
      0,   0,   0,   1,   1,   2,   2,   3,   4,   5,   6,   8,   9,  11,  12,  14,
     16,  18,  20,  23,  25,  28,  30,  33,  36,  39,  42,  46,  49,  53,  56,  60,
     64,  68,  72,  77,  81,  86,  90,  95, 100, 105, 110, 116, 121, 127, 132, 138,
    144, 150, 156, 163, 169, 176, 182, 189, 196, 203, 210, 218, 225, 233, 240, 248,
    256
};

static uint32_t pk_xorshift(uint32_t *st)
{
    uint32_t x = *st;
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    *st = x;
    return x;
}

static void pk_init(void)
{
    uint32_t st = 0x51A7B3C9u;
    int i, j;
    if (g_pk_ready) return;
    g_pk_ready = 1;
    memset(g_pk_tt, 0, sizeof(g_pk_tt));
    for (i = 0; i < 192; i++) {
        for (j = 0; j < PK_H2; j++) {
            uint32_t u0 = (uint32_t)((int)PK_W0_I8[i * PK_H + j * 2] + 128);
            uint32_t u1 = (uint32_t)((int)PK_W0_I8[i * PK_H + j * 2 + 1] + 128);
            g_pk_w0_swar[i][j] = (u0 << 16) | u1;
        }
    }
    for (j = 0; j < PK_H2; j++) {
        uint32_t b0 = (uint32_t)((int)PK_B0_I16[j * 2] + 4096);
        uint32_t b1 = (uint32_t)((int)PK_B0_I16[j * 2 + 1] + 4096);
        g_pk_b0_swar[j] = (b0 << 16) | b1;
    }
    for (i = 0; i < 2; i++) {
        for (j = 0; j < 128; j++) g_pk_pzob[i][j] = pk_xorshift(&st);
        for (j = 0; j < 64;  j++) g_pk_kzob[i][j] = pk_xorshift(&st);
    }
    for (i = 0; i < 8; i++) g_pk_bzob[i] = pk_xorshift(&st);
}

static int16_t pk_eval_cached(const Board *b, int bkt)
{
    uint8_t wk = SQ64_TBL[b->nplist[WHITE][0]];
    uint8_t bk = SQ64_TBL[b->nplist[BLACK][0]];
    uint32_t h = g_pk_kzob[0][wk] ^ g_pk_kzob[1][bk] ^ g_pk_bzob[bkt];
    int i, j;
    for (i = 0; i < (int)b->pwcount[WHITE]; i++) h ^= g_pk_pzob[0][b->pwlist[WHITE][i]];
    for (i = 0; i < (int)b->pwcount[BLACK]; i++) h ^= g_pk_pzob[1][b->pwlist[BLACK][i]];

    uint32_t tag = (h ^ ((uint32_t)wk << 24) ^ ((uint32_t)bk << 18) ^ ((uint32_t)bkt << 15)) | 1u;
    PKCacheSlot *slot = &g_pk_tt[h & PK_CACHE_MASK];
    if (slot->tag == tag) {
        return (b->side == WHITE) ? slot->vw : slot->vb;
    }

    /* Cache miss: build White & Black pawn-king feature lists (2 kings + up to 16 pawns) */
    uint8_t wf = (wk & 7u) >= 4u ? 7u : 0u;
    uint8_t bf = (bk & 7u) >= 4u ? 7u : 0u;
    uint8_t fw[18], fb[18];
    int npk = 2;
    {
        uint8_t wkm = wk ^ wf, bkm = (bk ^ 56u) ^ bf;
        fw[0] = (uint8_t)(((wkm >> 3) << 2) | (wkm & 3u));
        fw[1] = (uint8_t)(32u + (bk ^ wf));
        fb[0] = (uint8_t)(((bkm >> 3) << 2) | (bkm & 3u));
        fb[1] = (uint8_t)(32u + ((wk ^ 56u) ^ bf));
    }
    for (i = 0; i < (int)b->pwcount[WHITE] && npk < 18; i++) {
        uint8_t sq = SQ64_TBL[b->pwlist[WHITE][i]];
        fw[npk] = (uint8_t)(96u  + (sq ^ wf) - 8u);
        fb[npk] = (uint8_t)(144u + ((sq ^ 56u) ^ bf) - 8u);
        npk++;
    }
    for (i = 0; i < (int)b->pwcount[BLACK] && npk < 18; i++) {
        uint8_t sq = SQ64_TBL[b->pwlist[BLACK][i]];
        fw[npk] = (uint8_t)(144u + (sq ^ wf) - 8u);
        fb[npk] = (uint8_t)(96u  + ((sq ^ 56u) ^ bf) - 8u);
        npk++;
    }

    /* Biased non-negative SWAR-16 accumulation (exact match to 68000 add.l pair kernel!) */
    uint32_t acc_w[PK_H2], acc_b[PK_H2];
    for (j = 0; j < PK_H2; j++) {
        acc_w[j] = g_pk_b0_swar[j];
        acc_b[j] = g_pk_b0_swar[j];
    }
    for (i = 0; i < npk; i++) {
        const uint32_t *rw = g_pk_w0_swar[fw[i]];
        const uint32_t *rb = g_pk_w0_swar[fb[i]];
        for (j = 0; j < PK_H2; j++) {
            acc_w[j] += rw[j];
            acc_b[j] += rb[j];
        }
    }

    /* Compute BOTH vw (White STM) and vb (Black STM) in ONE sparse pass! */
    int bias_off = 4096 + (npk << 7);
    const int16_t *wu = &PK_W1_I16[bkt * (2 * PK_H)];
    const int16_t *wt = wu + PK_H;
    int32_t sw = 0, sb = 0;
    for (j = 0; j < PK_H2; j++) {
        uint32_t pw = acc_w[j], pb = acc_b[j];
        int x0 = (int)(pw >> 16) - bias_off;
        int x1 = (int)(pw & 0xFFFFu) - bias_off;
        int y0 = (int)(pb >> 16) - bias_off;
        int y1 = (int)(pb & 0xFFFFu) - bias_off;
        int k = j * 2;
        if (x0 > 0) {
            uint16_t s = PK_SC_LUT[x0 > 64 ? 64 : x0];
            sw += (int32_t)wu[k] * s;
            sb += (int32_t)wt[k] * s;
        }
        if (x1 > 0) {
            uint16_t s = PK_SC_LUT[x1 > 64 ? 64 : x1];
            sw += (int32_t)wu[k + 1] * s;
            sb += (int32_t)wt[k + 1] * s;
        }
        if (y0 > 0) {
            uint16_t s = PK_SC_LUT[y0 > 64 ? 64 : y0];
            sw += (int32_t)wt[k] * s;
            sb += (int32_t)wu[k] * s;
        }
        if (y1 > 0) {
            uint16_t s = PK_SC_LUT[y1 > 64 ? 64 : y1];
            sw += (int32_t)wt[k + 1] * s;
            sb += (int32_t)wu[k + 1] * s;
        }
    }

    int16_t vw = (int16_t)((sw + 128) >> 8);
    int16_t vb = (int16_t)((sb + 128) >> 8);
    slot->tag = tag;
    slot->vw = vw;
    slot->vb = vb;
    return (b->side == WHITE) ? vw : vb;
}
"""


def build_variant(name: str, fab: dict, stats, pk_export_dir: Path | None = None,
                  corr32k: bool = False, s23b: bool = False,
                  eval_cache_512k: bool = False, tt_1mb: bool = False) -> Path:
    arm_dir = OUT / name
    exe = arm_dir / "uci"
    if exe.exists():
        return exe
    arm_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
        eng = Path(td) / "engine"
        shutil.copytree(ASTRA_SRC / "engine", eng)

        # 1. Install neural weights: either exported PK35 (H112 + PK) or §11-calibrated 3.4 H112
        if pk_export_dir is not None:
            shutil.copy2(pk_export_dir / "nnue_data_v33.h", eng / "nnue_data_v33.h")
            shutil.copy2(pk_export_dir / "pk_data_v35.h", eng / "pk_data_v35.h")
            nn = (eng / "nnue.c").read_text()
            nn = nn.replace('#include <string.h>', '#include <string.h>\n' + PK_EVAL_C, 1)
            nn = nn.replace("    rice_unpack();", "    rice_unpack();\n    pk_init();", 1)
            # Hook pk_eval_cached(b, bkt) directly into nnue_eval_board before >> 4!
            old_ret = "        int16_t mat_stm = (b->side == WHITE) ? b->mat : (int16_t)(-b->mat);"
            assert nn.count(old_ret) == 1, "Cannot find mat_stm in nnue.c"
            nn = nn.replace(old_ret, "        sum += (int32_t)pk_eval_cached(b, bkt);\n" + old_ret, 1)
            (eng / "nnue.c").write_text(nn)
        else:
            p1.rewrite_head(eng / "nnue_data_v33.h", lambda b: 1.0, lambda b: 1.00, lambda b, m: 12.0, stats)

        # 2. Apply §16 Group A+B SPSA tuned search parameters
        tp = (eng / "tune_params.h").read_text()
        tp += "\nTP(corr_gain,      16)\nTP(q_margin,       32)\n"
        for k, v in fab.items():
            pat = rf"TP\(\s*{k}\s*,\s*-?\d+\s*\)"
            assert re.search(pat, tp), f"Param {k} not found"
            tp = re.sub(pat, f"TP({k}, {int(v)})", tp, count=1)
        (eng / "tune_params.h").write_text(tp)

        ch = (eng / "correction.h").read_text()
        old_c = "    Score v = raw + (c >> 4);"
        new_c = "#ifdef HERACLES_TUNE\n    Score v = raw + (Score)(((int32_t)c * tp_corr_gain) >> 8);\n#else\n    Score v = raw + (c >> 4);\n#endif"
        assert ch.count(old_c) == 1
        ch = ch.replace(old_c, new_c, 1)

        # 3. Optional 32K CORR & §23b (pawn^kings)
        if corr32k:
            ch = ch.replace("int16_t pawn[2][16384];", "int16_t pawn[2][32768];", 1)
            ch = ch.replace("int16_t cont[2][16384];", "int16_t cont[2][32768];", 1)
            ch = ch.replace("return last && prev ? (int16_t)((last << 4) ^ prev) : -1;",
                            "return last && prev ? (int16_t)(((last << 5) ^ prev) & 32767u) : -1;", 1)
            # Extend pawn_key to 15 bits in board.c (PCSQ_TBL pad is generated with 14-bit mask -> 15-bit!)
            bc = (eng / "board.c").read_text()
            old_pad = "& 0x3FFFu"
            if old_pad in bc:
                bc = bc.replace(old_pad, "& 0x7FFFu")
            else:
                old_pad2 = "& 16383u"
                assert old_pad2 in bc, "Cannot find 14-bit pawn_key mask in board.c"
                bc = bc.replace(old_pad2, "& 32767u")
            (eng / "board.c").write_text(bc)

        if s23b:
            mask = "32767u" if corr32k else "16383u"
            pk_expr = f"(uint16_t)((b->acc->pawn_key ^ ((uint16_t)SQ64_TBL[b->nplist[0][0]] * 521u) ^ ((uint16_t)SQ64_TBL[b->nplist[1][0]] * 2053u)) & {mask})"
            ch = ch.replace("uint16_t key = b->acc->pawn_key;", f"uint16_t key = {pk_expr};", 1)
            ch = ch.replace("correction.pawn[b->side][b->acc->pawn_key]",
                            f"correction.pawn[b->side][{pk_expr}]", 1)
        (eng / "correction.h").write_text(ch)

        qh = (eng / "quiet.h").read_text()
        qh = qh.replace("Q_MARGIN", "tp_q_margin")
        (eng / "quiet.h").write_text(qh)

        if eval_cache_512k:
            ev = (eng / "eval.c").read_text()
            ev = ev.replace("#define EVAL_TT_SIZE 65536u", "#define EVAL_TT_SIZE 131072u", 1)
            (eng / "eval.c").write_text(ev)

        if tt_1mb:
            uc = (eng / "uci.c").read_text()
            uc = uc.replace("2u * 1024u * 1024u", "1u * 1024u * 1024u")
            (eng / "uci.c").write_text(uc)

        srcs = [str(eng / "engine_unity.c"), str(eng / "uci.c")]
        sp.run(["gcc", "-O3", "-std=c99", "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=32",
                "-DHERACLES_TUNE", "-I", str(eng), *srcs, "-o", str(exe)], check=True)
    # Smoke test + Q+P sanity check!
    out = sp.check_output([str(exe)], input=b"uci\nisready\nposition startpos\ngo nodes 4096\nposition fen 4k3/8/8/8/8/8/4P3/3QK3 w - - 0 1\ngo nodes 2048\nquit\n").decode()
    assert out.count("bestmove ") == 2, out
    m = re.findall(r"score cp (-?\d+)", out)
    print(f"  Built {name:26s}: startpos={m[0] if m else '?'} cp, Q+P={m[-1] if m else '?'} cp", flush=True)
    return exe


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--pairs", type=int, default=512)
    ap.add_argument("--lo", type=int, default=12000)
    ap.add_argument("--build-only", action="store_true")
    args = ap.parse_args()

    EVID.mkdir(parents=True, exist_ok=True)
    fa = json.loads((LAB / "review/measurement/v35/s16_spsa/groupA_prune_lmr_t12/frozen.json").read_text())
    fb = json.loads((LAB / "review/measurement/v35/s16_spsa/groupB_hist_corr_q_t12/frozen.json").read_text())
    fab = {**fa, **fb}

    # Ensure both pk_shallow s1 & s2 are exported cleanly
    s1_dir = LAB / "build/v35/exported/pk_shallow_s1_t12"
    s2_dir = LAB / "build/v35/exported/pk_shallow_s2_t12"
    if not (s1_dir / "pk_data_v35.h").exists():
        exp.export_pk_shallow(LAB / "build/v35/arch_pilot/pk_shallow_h112_s1.v35", s1_dir, 12.0)
    if not (s2_dir / "pk_data_v35.h").exists():
        exp.export_pk_shallow(LAB / "build/v35/arch_pilot/pk_shallow_h112_s2.v35", s2_dir, 12.0)

    stats = p1.measure_warm_tempo()
    u_ab       = build_variant("groupAB_t12",          fab, stats, pk_export_dir=None)
    u_c32      = build_variant("groupAB_t12_corr32k",  fab, stats, pk_export_dir=None, corr32k=True)
    u_c32_s23b = build_variant("groupAB_t12_c32_s23b", fab, stats, pk_export_dir=None, corr32k=True, s23b=True)
    u_pk1_ab   = build_variant("pk_s1_i8_groupAB",     fab, stats, pk_export_dir=s1_dir)
    u_pk2_ab   = build_variant("pk_s2_i8_groupAB",     fab, stats, pk_export_dir=s2_dir)
    if args.build_only:
        return

    p1.EVID = EVID
    matches = [
        ("corr32k_vs_groupAB",          u_c32,      u_ab,     args.pairs),
        ("corr32k_s23b_vs_groupAB",     u_c32_s23b, u_ab,     args.pairs),
        ("pk_s1_i8_groupAB_vs_groupAB", u_pk1_ab,   u_ab,     args.pairs),
        ("pk_s1_i8_vs_pk_s2_i8",        u_pk1_ab,   u_pk2_ab, args.pairs // 2),
        ("pk_s1_i8_groupAB_vs_v34",     u_pk1_ab,   V34_UCI,  args.pairs),
    ]
    res = []
    for tag, test_e, base_e, npairs in matches:
        p1.V34_UCI = base_e
        res.append(p1.run_screen(tag, test_e, workers=args.workers, lo=args.lo, hi=args.lo + npairs))
        (EVID / "summary.json").write_text(json.dumps(res, indent=2) + "\n")

    print("\n" + "=" * 88)
    print(f"HERACLES 3.5 FINAL HOST CONFIRMATION ({args.pairs} fresh pairs @ 98,304 counts, lines {args.lo}+)")
    print("=" * 88)
    for r in res:
        print(f"  {r['arm']:30s} ({r['pairs']:3d}p): Elo {r['elo']:+6.2f} [{r['ci95'][0]:+6.2f}, {r['ci95'][1]:+6.2f}]  WDL={r['wdl']}")


if __name__ == "__main__":
    main()
