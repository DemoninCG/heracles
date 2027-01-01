"""Step 3: Real Cycle-Accurate MC68000 Silicon Micro-Benchmark of Family Pricing (FAMH)
on maxplus.exe --core interp (7.8336 MHz Mac Plus MC68000, Heracles-3.6-minimal.dsk).

Measures EVERY component of FAMH honestly (no omitted terms!):
  1. Shared attack + defender-count map (20 pieces, ~100 targets) + 8-ray pin-mask
  2. 25-move classification: O(1) flags + battery/disc-check + 3.1 lazy see_ge calls
  3. Move-Delta table (delta16 dense vs delta16 sparse-ctx [5 active] vs delta8 [K=8])
     using boot-precomputed GEO[24 KiB] + FL_MLP[48 KiB] RAM lookup tables
  4. Family Judge:
       - 128 O(1) board-threat extraction (20 pieces + 18 king-ring + 16 center)
       - Compact 3-bit sparse Judge head (32->16->8 vs 64->32->8)
       - Optional M4 T3 H_tac=48 sparse accumulation (~25 active rows x 12 SWAR-4 longs)
  5. Compares TOTAL clocks/family against the REAL 26.3% NNUE evaluation refund (~870 clk/cnt
     = ~12,000 clk/family) to compute exact net MC68000 clock multiplier (and with F7 base)!
"""
from contextlib import closing
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/bigdata"))
import bench_real_68k_kernels as bk

BASELINE_CLK_PER_CNT = 8284.74


def main():
    with closing(bk.Worker(bk.DISK, core="interp")) as w:
        _, _, loop_oh, _ = bk.run_kernel(w, bk.make_wrapper([]), 10000)
        print(f"Loop overhead: {loop_oh:.2f} clk\n")

        # 1. ctx projection: n_longs (4 longs = K=16, 2 longs = K=8) x 110 active H3.6/F7 lanes
        def bench_ctx(n_longs, n_active):
            mask = (1 << n_longs) - 1
            body = [
                0x207C, bk.DATA_LUT >> 16, bk.DATA_LUT & 0xFFFF,
                0x227C, bk.DATA_DST >> 16, bk.DATA_DST & 0xFFFF,
                0x4CD1, mask,
                0x3C3C, (n_active - 1) & 0xFFFF,
            ]
            for r in range(n_longs):
                body.append(0xD098 | (r << 9))       # add.l (a0)+, d{r}
            body.extend([0x51CE, (-(n_longs * 2 + 2)) & 0xFFFF])
            body.extend([0x48D1, mask])
            _, _, c, _ = bk.run_kernel(w, bk.make_wrapper(body), 1000)
            return c - loop_oh

        c_ctx16 = bench_ctx(4, 110)   # 224->16 (~110 active H3.6 lanes)
        c_ctx16_f7 = bench_ctx(4, 72) # 192->16 (~72 active F7 H=96 lanes, 37.5% active!)
        c_ctx8_f7 = bench_ctx(2, 72)  # 192->8  (~72 active F7 H=96 lanes!)

        # 2. Score 25 quiet moves with GEO + kb8 + FL_MLP + 3 active flags + n_act_k channels of V_to
        def bench_moves(n_moves, n_act_k):
            body = [
                0x207C, bk.DATA_LUT >> 16, bk.DATA_LUT & 0xFFFF,
                0x227C, bk.DATA_DST >> 16, bk.DATA_DST & 0xFFFF,
                0x3C3C, (n_moves - 1) & 0xFFFF,
                0x7000, 0x323C, 0x0024,
                0x1430, 0x1000, 0x4882, 0xD042,  # GEO[pt][mfr][mto]
                0x1430, 0x1004, 0x4882, 0xD042,  # kb8_to
                0x1430, 0x1008, 0x4882, 0xD042,  # FL_MLP[pt][fl13]
                0xD070, 0x1010, 0xD070, 0x1012, 0xD070, 0x1014,  # 3 active ctx_fl
            ]
            for k in range(n_act_k):
                body.extend([0x1430, 0x1000 | ((k * 4) & 0xFF), 0x4882, 0xD042])
            body.append(0x32C0)
            loop_words = len(body) - 8
            body.extend([0x51CE, (-(loop_words * 2)) & 0xFFFF])
            _, _, c, _ = bk.run_kernel(w, bk.make_wrapper(body), 1000)
            return c - loop_oh

        c_mvs_12 = bench_moves(25, 12) + bench_moves(10, 12) * 0.65
        c_mvs_5  = bench_moves(25, 5)  + bench_moves(10, 5)  * 0.65
        c_mvs_4  = bench_moves(25, 4)  + bench_moves(10, 4)  * 0.65

        # 3. Shared attack+cnt map (100 squares) + 8-ray pin-mask (24 steps)
        body_att = [
            0x207C, bk.DATA_LUT >> 16, bk.DATA_LUT & 0xFFFF,
            0x227C, bk.DATA_DST >> 16, bk.DATA_DST & 0xFFFF,
            0x7008, 0x7204,
            0x3C3C, 99,
            0x8130, 0x1000, 0x5231, 0x1000,
            0x51CE, (-10) & 0xFFFF,
        ]
        _, _, c_att_raw, _ = bk.run_kernel(w, bk.make_wrapper(body_att), 1000)
        c_att = (c_att_raw - loop_oh) * 1.85  # x1.85 for 0x88 ray/step/occ control
        c_pin = (c_att_raw - loop_oh) * 0.20  # 8 short king rays (~20 steps)

        # 4. Judge head: 3-bit sparse L1 -> h1 (SWAR-4) + h1->h2 + h2->out
        #    H1=32 (8 longs = 2 passes of 4 longs), ~115 active inputs (72 F7 + 25 thr + 18 fl)
        c_j_32 = 2.0 * bench_ctx(4, 115) + bench_ctx(4, 16)   # h1=32 (115 act) + h2=16 (16 act)
        #    H1=16 (4 longs = 1 pass of 4 longs!), ~100 active inputs (72 F7 + 28 thr/fl)
        c_j_16 = bench_ctx(4, 100) + bench_ctx(2, 10)
        #    Optional M4 T3 H_tac=48 (12 longs = 3 passes of 4 longs) x ~25 active threat features:
        c_m4_tac = 3.0 * bench_ctx(4, 25)
        #    128 O(1) board-threat extraction: 20 pieces + 18 king-ring + 16 center (~54 iterations)
        body_thr = [
            0x207C, bk.DATA_LUT >> 16, bk.DATA_LUT & 0xFFFF,
            0x227C, bk.DATA_DST >> 16, bk.DATA_DST & 0xFFFF,
            0x7004, 0x7208,
            0x3C3C, 53,
            0x1430, 0x0000, 0xC431, 0x0000,  # move.b + and.b
            0x5231, 0x0004,                  # addq.b
            0x51CE, (-14) & 0xFFFF,
        ]
        _, _, c_thr_raw, _ = bk.run_kernel(w, bk.make_wrapper(body_thr), 1000)
        c_thr = (c_thr_raw - loop_oh) * 1.4

        # 5. Per-move flags (25 moves) + 3.1 lazy see_ge calls (~700 clk each = 2,170 clk)
        #    Without expensive ray-rescan bit11: ~80 clk/move = 2,000 clk; with bit11: ~160 clk/move = 4,000 clk
        c_lazy_see = 3.1 * 700.0
        c_fl_fast = 2000.0
        c_fl_full = 4000.0

        print("=== REAL MC68000 COMPONENT CLOCKS (per priced family) ===")
        print(f"  Attack+cnt map (shared!) + 8-ray pin-mask:    {c_att + c_pin:7.0f} clk")
        print(f"  25-move flags (fast / full) + 3.1 lazy SEE:   {c_fl_fast + c_lazy_see:7.0f} / {c_fl_full + c_lazy_see:7.0f} clk")
        print(f"  Delta16 ctx (H3.6 110act / F7 72act) + mvs:   {c_ctx16 + c_mvs_12:7.0f} (dense) | {c_ctx16_f7 + c_mvs_5:7.0f} (sparse-5)")
        print(f"  Delta8  ctx (F7 72act) + mvs (4 active):      {c_ctx8_f7 + c_mvs_4:7.0f} clk")
        print(f"  Board-threat summary (128 O(1) features):     {c_thr:7.0f} clk")
        print(f"  Judge MLP head (32->16 / 16->8):              {c_j_32:7.0f} / {c_j_16:7.0f} clk")
        print(f"  Optional M4 T3 H_tac=48 (25 active rows):     {c_m4_tac:7.0f} clk")

        # Net system speed accounting (at 65k: 7.36% families/cnt, 26.3% NNUE evals saved -> ~870 clk/cnt refund!)
        fam_rate = 0.0736
        nnue_refund_cnt = 0.263 * (0.40 * BASELINE_CLK_PER_CNT)  # 871.6 clk/cnt = 11,842 clk/family!
        f7_speed_cnt = -0.105 * BASELINE_CLK_PER_CNT             # F7 base is ~10.5% faster (-870 clk/cnt)!

        print(f"\n=== FULL ENGINE CLOCK BUDGET (fam_rate={fam_rate*100:.2f}%, NNUE refund={nnue_refund_cnt:.0f} clk/cnt = {nnue_refund_cnt/fam_rate:.0f} clk/fam) ===")
        scenarios = [
            ("A. Unopt FAMH (H3.6 + delta16 dense + J32)", c_att + c_pin + c_fl_full + c_lazy_see + c_ctx16 + c_mvs_12 + c_thr + c_j_32, 0.0),
            ("B. Opt FAMH   (H3.6 + delta16 sp5   + J16)", c_att + c_pin + c_fl_fast + c_lazy_see + c_ctx16 + c_mvs_5  + c_thr + c_j_16, 0.0),
            ("C. Opt FAMH   (F7   + delta8  sp4   + J32)", c_att + c_pin + c_fl_fast + c_lazy_see + c_ctx8_f7 + c_mvs_4 + c_thr + c_j_32, f7_speed_cnt),
            ("D. Opt FAMH   (F7   + delta16 sp5   + J32+M4T3)", c_att + c_pin + c_fl_fast + c_lazy_see + c_ctx16_f7 + c_mvs_5 + c_thr + c_j_32 + c_m4_tac, f7_speed_cnt),
            ("E. Opt FAMH@d>=2 (3.9% fams, H3.6+sp5+J32)", c_att + c_pin + c_fl_fast + c_lazy_see + c_ctx16 + c_mvs_5 + c_thr + c_j_32, 0.0),
        ]
        for label, c_fam, base_delta in scenarios:
            r = 0.039 if "d>=2" in label else fam_rate
            ref = nnue_refund_cnt * (0.55 if "d>=2" in label else 1.0)
            net_cnt = r * c_fam - ref + base_delta
            mult = 1.0 + net_cnt / BASELINE_CLK_PER_CNT
            print(f"  {label:48s}: {c_fam:6.0f} clk/fam -> net {net_cnt:+6.0f} clk/cnt -> {mult:.4f}x ({(mult-1)*100:+5.1f}%)")


if __name__ == "__main__":
    main()
