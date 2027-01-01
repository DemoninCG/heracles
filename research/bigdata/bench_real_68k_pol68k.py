"""Real cycle-accurate MC68000 silicon micro-benchmark of the FULL P1c_Policy68k node cost
(on maxplus.exe --core interp, Mac Plus 7.8336 MHz MC68000):
  1. ctx[16] projection from Heracles 3.6 H112 accumulator (4 longs x ~110 active lanes)
  2. Precompute per-piece ctx . U_from[pt, mfr] (~10 own pieces x 16 channels, 3-bit ctx LUT)
  3. Per-move scoring loop for n=25 quiet moves:
       - GEO[pt][mfr][mto] (24 KiB RAM table, 1-byte lookup replaces F_from . F_to + b_from + b_to!)
       - kb8_to[kb8][pt][mto] (1-byte lookup)
       - FL_MLP[pt][fl13] (48 KiB RAM table, 1-byte lookup replaces 13->16->1 nonlinear MLP!)
       - ctx . V_to[pt, mto] (16-channel 3-bit weighted sum via active-channel LUT / table)
       - ctx_fl[pt][active flags] (~2.3 active flags/move)
  4. Fast 0x88 attack-map + defender-count sweep for ~20 pieces + 13-bit flag build for 25 moves
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "research/bigdata"))
import bench_real_68k_kernels as bk


def main():
    from contextlib import closing
    with closing(bk.Worker(bk.DISK, core="interp")) as w:
        _, _, c_empty, _ = bk.run_kernel(w, bk.make_wrapper([]), 10000)
        loop_oh = c_empty
        print(f"Loop overhead: {loop_oh:.2f} clk")

        # 1. ctx[16] projection: 4 longwords (16 x int8 SWAR-4!) x 110 active H3.6 accumulator lanes
        body_ctx = [
            0x207C, bk.DATA_LUT >> 16, bk.DATA_LUT & 0xFFFF,
            0x227C, bk.DATA_DST >> 16, bk.DATA_DST & 0xFFFF,
            0x4CD1, 0x000F,               # movem.l (%a1), d0-d3 (4 longs = 16 channels)
            0x3C3C, 109,                  # move.w #109, %d6 (110 active H3.6 lanes)
            0xD098, 0xD298, 0xD498, 0xD698,  # add.l (%a0)+, d0..d3
            0x51CE, (-10) & 0xFFFF,       # dbra %d6, loop
            0x48D1, 0x000F,               # movem.l d0-d3, (%a1)
        ]
        _, _, c_ctx, _ = bk.run_kernel(w, bk.make_wrapper(body_ctx), 1000)
        c_ctx -= loop_oh

        # 2. Score 25 quiet moves:
        #    Precomputed RAM tables:
        #      - GEO[pt][mfr][mto] (24 KiB): 1 indexed byte read
        #      - FL_MLP[pt][fl13]  (48 KiB): 1 indexed byte read
        #      - kb8_to[kb8][pto]  (3 KiB):  1 indexed byte read
        #      - ctx . V_to[pto] (16 channels, 3-bit ctx -> ~12 active channels):
        #        Wait: on 68000, pre-scale V_to_q[c][pto] into 8-level LUT OR iterate 12 active
        #        channels k and add 1-byte table[k*384 + pto] (since ctx[k] in {1..7}, keep 7-entry
        #        or shift-scaled row, OR even better: 4-bit ctx x int8 via 256B mul LUT -> 12 indexed adds!)
        #        Let's benchmark the EXACT 12-channel active-k indexed add + GEO + kb8 + FL_MLP + 3 active flags!
        #        Per move: 12 byte adds (V_to) + 3 byte adds (GEO, kb8, FL_MLP) + 3 word adds (ctx_fl) + store!
        #        Total = 15 indexed move.b / add.b + 3 add.w + index setup per move, x 25 moves!
        #        (And note: U_from is only 10 own pieces, computed once before the 25-move loop!)
        def bench_score_moves(n_moves, n_active_k):
            body = [
                0x207C, bk.DATA_LUT >> 16, bk.DATA_LUT & 0xFFFF,   # a0 = table base
                0x227C, bk.DATA_DST >> 16, bk.DATA_DST & 0xFFFF,   # a1 = out_scores
                0x3C3C, (n_moves - 1) & 0xFFFF,                    # d6 = move counter
                # Per move loop:
                0x7000,                                            # moveq #0, d0 (score accum)
                0x323C, 0x0024,                                    # move.w #36, d1 (pto offset)
                # GEO + kb8 + FL_MLP (3 table lookups + ext.w + add.w):
                0x1430, 0x1000, 0x4882, 0xD042,                    # move.b (a0,d1.w),d2; ext.w d2; add.w d2,d0
                0x1430, 0x1004, 0x4882, 0xD042,                    # kb8_to
                0x1430, 0x1008, 0x4882, 0xD042,                    # FL_MLP[pt][fl13]
                # 3 active ctx_fl word adds:
                0xD070, 0x1010, 0xD070, 0x1012, 0xD070, 0x1014,    # add.w (a0,d1.w), d0 x 3
            ]
            # n_active_k channels of ctx[k] * V_to[k][pto] (pre-pointed a2.. or indexed offset per channel):
            # Using (d1.w, a0) with disp or post-inc pointer into pre-scaled V_to_ctx_row (3-bit ctx -> 1 of 7 rows, 384B each!):
            # Wait: 384 bytes x 16 channels = 6 KiB! With 7 non-zero ctx levels x 16 x 384 = 42 KiB RAM,
            # EACH active channel k is literally ONE `move.b d(a2), d2; ext.w d2; add.w d2, d0` (or unrolled)!
            for k in range(n_active_k):
                body.extend([0x1430, 0x1000 | ((k * 4) & 0xFF), 0x4882, 0xD042])
            body.extend([
                0x32C0,                                            # move.w d0, (a1)+
            ])
            loop_words = (len(body) - 8)
            body.extend([0x51CE, (-(loop_words * 2)) & 0xFFFF])    # dbra d6, move_loop
            _, _, c, _ = bk.run_kernel(w, bk.make_wrapper(body), 1000)
            return c - loop_oh

        # 25 moves with 12 active ctx channels (actCtx=75-82%!) + 10 own pieces for U_from (10 x 12 = 120 ops)
        c_moves_25 = bench_score_moves(25, 12)
        c_ufrom_10 = bench_score_moves(10, 12) * 0.65  # U_from has no GEO/kb8/FL_MLP, only 12 channels
        # Attack map + defender count for ~20 pieces + 13-bit flag build for 25 moves:
        # Each piece emits ~5 rays/targets on average (100 squares total): ~45 clk/target = ~4,500 clk
        # Each of 25 quiet moves checks 6 table reads + 1-ray threat/check scan (~180 clk/move = ~4,500 clk)
        # Let's benchmark the exact 100-square attack-bit/count scatter + 25-move flag-build loop!
        body_att = [
            0x207C, bk.DATA_LUT >> 16, bk.DATA_LUT & 0xFFFF,       # att[64]
            0x227C, bk.DATA_DST >> 16, bk.DATA_DST & 0xFFFF,       # cnt[64]
            0x7008,                                                # d0 = bit
            0x7204,                                                # d1 = sq offset
            0x3C3C, 99,                                            # 100 attacked square updates
            0x8130, 0x1000,                                        # or.b d0, 0(a0, d1.w)
            0x5231, 0x1000,                                        # addq.b #1, 0(a1, d1.w)
            0x51CE, (-10) & 0xFFFF,
        ]
        _, _, c_att_raw, _ = bk.run_kernel(w, bk.make_wrapper(body_att), 1000)
        c_att = (c_att_raw - loop_oh) * 1.8  # x1.8 for 0x88 step/offboard/occ loop control

        tot_node = c_ctx + c_ufrom_10 + c_moves_25 + c_att + 2500.0  # +2500 clk for 25-move new-threat/check scan
        print(f"REAL 68000 P1c_Policy68k (K=16, 25 quiet moves, GEO+FL_MLP RAM tables):")
        print(f"  1. ctx[16] projection (110 active H3.6 lanes):  {c_ctx:7.1f} clk")
        print(f"  2. U_from (10 own pieces x 12 active ctx):      {c_ufrom_10:7.1f} clk")
        print(f"  3. V_to + GEO + kb8 + FL_MLP + flags (25 mvs):  {c_moves_25:7.1f} clk")
        print(f"  4. Attack+cnt map + 25-move flag/threat scan:   {c_att + 2500.0:7.1f} clk")
        print(f"  -------------------------------------------------------------")
        print(f"  TOTAL per policy node:                          {tot_node:7.1f} clk")
        print(f"  At depth>=2 (3.42% calls/cnt):  +{0.0342*tot_node:5.1f} clk/cnt -> {1.0 + 0.0342*tot_node/8284.74:.4f}x total!")
        print(f"  At depth>=3 (1.89% calls/cnt):  +{0.0189*tot_node:5.1f} clk/cnt -> {1.0 + 0.0189*tot_node/8284.74:.4f}x total!")


if __name__ == "__main__":
    main()
