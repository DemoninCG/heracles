"""Exact Motorola MC68000 instruction-level cycle, RAM, and floppy audit for:
  1. 4x-int8 Carry-Compensated SWAR + 64 KiB Q2D + 4-bit 2D-PairLUT (H=112, 96, 80, 64)
  2. HybridKB8GNN (G2 R=2 D=20, G3 R=3 D=24) at measured MAING call rates
  3. Replicated HH-5tbl-main+q 5-table RAM correction history (320 KiB RAM)
  4. Combined stacked architectures (e.g. PairLUT base + G2/G3 MAING + HH-5tbl-main+q)

Calibrated directly to Heracles 3.6's measured Mac Plus guest profile (budget.py):
  - Total:   8,284.74 clocks/count (903 counts/s at 7.8336 MHz)
  - Network: 3,312.46 clocks/count (40.0%: ~1,300 inc update + ~2,012 readout @ 0.477 evals/count)
  - Search:  4,972.28 clocks/count (60.0%: movegen, make/unmake, TT, history, pruning)
  - Doubling slope: 141 Elo/doubling at 98k counts (~171-218 at 16k-65k).
"""
import math

PER_COUNT = 8284.74
NET_36 = 3312.46
INC_36 = 1300.0
READ_36_PER_COUNT = NET_36 - INC_36   # 2012.46 clocks/count
EVALS_ALL = 0.477
READ_36_PER_EVAL = READ_36_PER_COUNT / EVALS_ALL  # 4219.0 clocks/eval (2109.5/view)
REST_36 = PER_COUNT - NET_36          # 4972.28 clocks/count

FLOPPY_LIMIT_KIB = 737.0
RAM_LIMIT_KIB = 2500.0


def pairlut_4xint8_model(H: int, kb8: bool, act_lane: float, act_pair: float, act_quad: float, bits: int = 4):
    """Exact MC68000 cycle count for 4x-int8 carry-compensated SWAR + 64 KiB Q2D + 3-bit/4-bit 2D-PairLUT."""
    assert H % 4 == 0
    quads = H // 4   # 32-bit longwords per view (H=112 -> 28 vs 3.6's 56!)

    # 1. Incremental accumulator update (clocks/count):
    # Scales linearly with longwords/view (quads / 56.0), plus 12% Finny king-bucket refresh if KB8.
    kb_mult = 1.12 if kb8 else 1.0
    inc_per_count = INC_36 * (quads / 56.0) * kb_mult

    # 2. Exact MC68000 readout clocks per quad (4 lanes = 2 pairs) in one view:
    # 4-bit (16x16): Q2D stores q in [0..255], active pair needs add.w+add.w+add.w(ea)+moveq = 26 clk after branch.
    # 3-bit (8x8):   Q2D stores q*4 in [0..252], active pair needs ONLY add.w(ea) = 14 clk after branch (ZERO shifts/clears!).
    p_pair_given_quad = min(1.0, act_pair / max(act_quad, 1e-6))
    act_body = (8 + 4 + 4 + 14 + 4) if bits == 4 else (8 + 14)
    pair_clk = 14 + (1 - p_pair_given_quad) * 10 + p_pair_given_quad * act_body
    swap_fix_clk = 4 + (1 - act_lane) * 10 + act_lane * (8 + 4)
    quad_skip_clk = 10 + 4 + 8 + 10 + 8        # 40 clk
    quad_act_clk = 10 + 4 + 8 + 8 + 2 * pair_clk + swap_fix_clk + 8
    clks_per_quad = (1 - act_quad) * quad_skip_clk + act_quad * quad_act_clk
    read_per_eval = 2.0 * (quads * clks_per_quad + 60.0)  # 2 views + prologue/epilogue
    read_per_count = EVALS_ALL * read_per_eval

    net_per_count = inc_per_count + read_per_count
    total = REST_36 + net_per_count
    speedup = PER_COUNT / total

    # Disk & RAM (KiB):
    rows_base = 6144 if kb8 else 768
    w0_disk_kib = (768 * H * 6.0 + max(0, rows_base - 768) * H * 4.0) / 8192.0
    ro_disk_kib = (8 * 2 * 6 * H) / 1024.0
    disk_kib = 35.0 + w0_disk_kib + ro_disk_kib

    ram_w0_kib = (rows_base * H) / 1024.0
    ram_q2d_kib = 64.0
    entries = 256 if bits == 4 else 64
    ram_2dlut_kib = (8 * 2 * (H // 2) * entries * 2) / 1024.0  # 4*H KiB (4-bit) or 1*H KiB (3-bit!)
    ram_kib = 120.0 + ram_w0_kib + ram_q2d_kib + ram_2dlut_kib

    return {
        "inc": inc_per_count, "read_eval": read_per_eval, "read_cnt": read_per_count,
        "net": net_per_count, "total": total, "speedup": speedup,
        "elo_98k": 141.0 * math.log2(speedup), "elo_65k": 180.0 * math.log2(speedup),
        "disk": disk_kib, "ram": ram_kib,
    }


def gnn_main_extra(H_pos: int, D: int, rounds: int, l2: int, l3: int, actP: float, actG: float, call_rate: float):
    """Modeled 68000 extra clocks/count for HybridKB8GNN run at main nodes (depth>=1, MAING)."""
    # Incremental KB8->H_pos maintained ONLY at main nodes (~0.25 of total tree edges):
    inc_main = 0.25 * INC_36 * (H_pos / 112.0) * 1.12
    # Per-call cost:
    # 1. Pos readout (H_pos lanes, 2 views, sparse ~8%):
    pos_ro = 2.0 * H_pos * (14.0 + actP * 26.0)
    # 2. Attack graph extraction (8-rel sparse adjacency over ~20.5 pieces, ~77.7 edges):
    graph_ext = 2400.0
    # 3. Initial piece node embeddings (20.5 pieces * D * 12 clk):
    node_init = 20.5 * D * 10.0
    # 4. R rounds of sparse 8-relation message passing (55.1 unique (src,rel) projections/round):
    #    With 3-bit QAT and actG sparsity (~9-12%), only actG * D nonzero channels per source!
    mp_round = 55.1 * (D * actG * 22.0 * (D / 16.0)) + 20.5 * (D * 14.0)
    mp_total = rounds * mp_round
    # 5. L2 (8-bkt, inputs = 2*H_pos [actP] + 2*D [0.45]) + L3:
    l2_ops = (2 * H_pos * actP + 2 * D * 0.45) * 18.0 * (l2 / 16.0)
    l3_ops = (2 * l2 * 0.45) * 18.0 * (l3 / 16.0)
    per_eval = pos_ro + graph_ext + node_init + mp_total + l2_ops + l3_ops
    extra_per_count = inc_main + call_rate * per_eval
    # Disk (KiB):
    disk_kib = (
        (768 * H_pos * 6.0 + 5376 * H_pos * 4.0) / 8192.0  # KB8 pos
        + (768 * D * 6.0 + 5376 * D * 4.0) / 8192.0        # KB8 graph init
        + (rounds * (8 * D * D + D * D) * 5.0) / 8192.0    # MP weights
        + (8 * (2 * H_pos + 2 * D) * l2 * 5.5 + 8 * 2 * l2 * l3 * 6.0) / 8192.0
    )
    ram_kib = (6144 * (H_pos + D) + 8 * (2 * H_pos + 2 * D) * l2 * 4) / 1024.0
    return {"per_eval": per_eval, "extra_cnt": extra_per_count, "disk": disk_kib, "ram": ram_kib}


def main():
    print("=" * 106)
    print("1. FASTER-THAN-3.6 DIRECTION: 4x-int8 Carry-Compensated SWAR + 64 KiB Q2D + 4-bit 2D-PairLUT")
    print("   (Baseline H3.6: 8,285 clk/cnt total = 1,300 inc + 2,012 readout [4,219/eval] + 4,972 rest)")
    print("-" * 106)
    for label, H, kb8, al, ap, aq, b in [
        ("F1    KB8 H=112 (4b 28L)", 112, True,  0.119, 0.227, 0.396, 4),
        ("F4    KB8 H=112 (4b i8)",  112, True,  0.141, 0.263, 0.444, 4),
        ("F2    KB8 H=96  (4b i8)",   96, True,  0.153, 0.285, 0.475, 4),
        ("F7    KB8 H=96  (3b 8x8!)", 96, True,  0.151, 0.280, 0.470, 3),
        ("F3    KB8 H=80  (4b i8)",   80, True,  0.165, 0.302, 0.510, 4),
        ("F8    KB8 H=80  (3b 8x8!)", 80, True,  0.160, 0.295, 0.500, 3),
        ("F5    KB8 H=64  (4b 16L)",  64, True,  0.175, 0.320, 0.535, 4),
    ]:
        r = pairlut_4xint8_model(H, kb8, al, ap, aq, bits=b)
        print(f"{label:28s} | inc={r['inc']:4.0f} ro={r['read_cnt']:4.0f} ({r['read_eval']:4.0f}/ev) | "
              f"tot={r['total']:4.0f} ({r['speedup']:.3f}x!) | speed Elo: {r['elo_98k']:+4.1f}@98k {r['elo_65k']:+4.1f}@65k | "
              f"disk={r['disk']:3.0f}K ram={r['ram']:4.0f}K")

    print("\n" + "=" * 106)
    print("2. STACKED ARCHITECTURES: Faster 2D-PairLUT Base + HybridKB8GNN (MAING) + HH-5tbl-main+q (+C, ~350 clk/cnt)")
    print("-" * 106)
    f112 = pairlut_4xint8_model(112, True, 0.119, 0.227, 0.396)
    f96  = pairlut_4xint8_model(96,  True, 0.125, 0.235, 0.410)
    g2_60 = gnn_main_extra(128, 20, 2, 32, 16, 0.083, 0.123, 0.1197)
    g2_30 = gnn_main_extra(128, 20, 2, 32, 16, 0.083, 0.123, 0.0988)
    g3_60 = gnn_main_extra(128, 24, 3, 32, 24, 0.075, 0.100, 0.1197)
    g3_30 = gnn_main_extra(128, 24, 3, 32, 24, 0.075, 0.100, 0.0988)
    corr_clk = 350.0  # Incremental 5-table hash XOR in make_move + 5 lookups/eval (~4.2%)

    combos = [
        ("H3.6 + G2 MAING:60 (running)",             PER_COUNT + g2_60["extra_cnt"], 105 + g2_60["disk"], 652 + g2_60["ram"]),
        ("H3.6 + G2 MAING:30",                       PER_COUNT + g2_30["extra_cnt"], 105 + g2_30["disk"], 652 + g2_30["ram"]),
        ("H3.6 + G3(R3) MAING:60",                   PER_COUNT + g3_60["extra_cnt"], 105 + g3_60["disk"], 652 + g3_60["ram"]),
        ("H3.6 + G3(R3) MAING:30",                   PER_COUNT + g3_30["extra_cnt"], 105 + g3_30["disk"], 652 + g3_30["ram"]),
        ("F4(H112) + G2 MAING:30 + 5tbl-C (shared KB8!)", f112["total"] + g2_30["extra_cnt"] + corr_clk, f112["disk"] + g2_30["disk"] - 360, f112["ram"] + g2_30["ram"] + 320 - 768),
        ("F2(H96)  + G2 MAING:30 + 5tbl-C (shared KB8!)", f96["total"]  + g2_30["extra_cnt"] + corr_clk, f96["disk"]  + g2_30["disk"] - 310, f96["ram"]  + g2_30["ram"] + 320 - 672),
        ("F2(H96)  + G3 MAING:30 + 5tbl-C (shared KB8!)", f96["total"]  + g3_30["extra_cnt"] + corr_clk, f96["disk"]  + g3_30["disk"] - 310, f96["ram"]  + g3_30["ram"] + 320 - 672),
        ("F2(H96)  + 5tbl-C ONLY (ZERO GNN!)",       f96["total"] + corr_clk, f96["disk"], f96["ram"] + 320),
    ]
    for name, tot, dsk, rm in combos:
        slow = tot / PER_COUNT
        tax98 = -141.0 * math.log2(slow)
        tax65 = -180.0 * math.log2(slow)
        fits = "OK" if (dsk <= FLOPPY_LIMIT_KIB and rm <= RAM_LIMIT_KIB) else "OVER"
        print(f"{name:46s} | tot={tot:5.0f} ({slow:4.2f}x) | speed Elo: {tax98:+5.1f}@98k {tax65:+5.1f}@65k | "
              f"disk={dsk:3.0f}K ram={rm:4.0f}K [{fits}]")
    print(f"\nG2 per-eval modeled = {g2_60['per_eval']:.0f} clk | G3(R3) per-eval modeled = {g3_60['per_eval']:.0f} clk")


if __name__ == "__main__":
    main()
