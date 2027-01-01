"""Exact 68000 Mac Plus disk, RAM, and modeled clock/Elo audit using research/rootwise/budget.py's
measured Heracles 3.6 profile (8,284.74 clocks/count; 3,312.46 clocks/count network = 40.0%;
0.477 evals/count everywhere; 0.132 evals/count at main nodes depth>=1; 141 Elo/doubling).
"""
import math

PER_COUNT = 8284.74
NET_36 = 2937.46 + 375.0   # 3,312.46 clocks/count (40.0%)
REST_36 = PER_COUNT - NET_36  # 4,972.28 clocks/count (60.0%)
MISSES_ALL = 0.477         # evals/count everywhere
MISSES_MAIN = 0.132        # evals/count at depth >= 1 main nodes
SLOPE = 141.0              # Elo per 2x speed at 98k counts

# Mac Plus limits (no System 6 / Finder needed, 27 Dec 2026 rule)
FLOPPY_BUDGET_KIB = 737.0
RAM_BUDGET_KIB = 2500.0    # leaves ~1.5 MiB for TT + corrhist + stack + OS/screen


def audit_model(
    name: str,
    n_base_rows: int,       # e.g. 768 (plain), 6144 (kb8 folded), 12288 (kb16 folded)
    H_pos: int,             # positional accumulator width per view
    n_tac_rows: int = 0,    # threat feature rows (0 if none, 864 T1, 4368 T2)
    H_tac: int = 0,         # threat width (if split, else = H_pos when fused)
    fused_tac: bool = True, # True if threats add directly into H_pos; False if separate H_tac stream
    mean_tac_active: float = 0.0,
    vis_clocks: float = 0.0,# visibility/threat extraction clocks per eval
    l2_dim: int = 0,        # 0 = linear, else L2 width
    l3_dim: int = 0,        # 0 = no L3, else L3 width
    bkt_l2: bool = False,   # True if 8 phase-specialized L2 matrices
    pairwise: bool = False, # True if L2 consumes H_pos/2 pairwise products per view
    bits_base: float = 6.2, # Rice-compressed bits/weight for plain 768 (3.6 measured ~6.1)
    bits_delta: float = 4.2,# Rice-compressed bits/weight for sparse KB deltas / threats
    active_l1_frac: float = 0.35,
):
    # 1. Disk size (KiB)
    w0_plain_kib = (768 * H_pos * bits_base) / 8192.0
    w0_kb_rows = max(0, n_base_rows - 768)
    w0_kb_kib = (w0_kb_rows * H_pos * bits_delta) / 8192.0
    ht = H_pos if fused_tac else H_tac
    w0_tac_kib = (n_tac_rows * ht * bits_delta) / 8192.0

    # Linear/skip readout (8 buckets x 2 views x H_pos x 3 basis * 1 byte or LUT)
    H_tot = H_pos if fused_tac else (H_pos + H_tac)
    readout_disk_kib = (8 * 2 * H_tot * 3 * 1.0) / 1024.0
    l2_in = (H_pos if pairwise else 2 * H_pos) + (0 if fused_tac else 2 * H_tac)
    l2_copies = 8 if bkt_l2 else 1
    l2_disk_kib = (l2_copies * l2_in * l2_dim * 1.0) / 1024.0 if l2_dim else 0.0
    l3_disk_kib = (8 * 2 * l2_dim * l3_dim * 1.0) / 1024.0 if l3_dim else 0.0
    code_kib = 35.0
    disk_kib = code_kib + w0_plain_kib + w0_kb_kib + w0_tac_kib + readout_disk_kib + l2_disk_kib + l3_disk_kib

    # 2. RAM size (KiB): unpacked 8-bit weights + 128-entry readout LUTs + sparse L2 LUTs
    ram_w0_kib = (n_base_rows * H_pos + n_tac_rows * ht) / 1024.0
    # 3.6 uses 128-entry 16-bit LUT per (8 bkt x 2 views x H) = 256 bytes * 16 * H = 4*H KiB!
    # For main-only big nets (or linear skip), 64-entry LUT or direct poly uses <= 2*H KiB
    ram_lut_kib = (8 * 2 * H_tot * 128 * 2) / 1024.0 if H_tot <= 160 else (8 * 2 * H_tot * 64 * 2) / 1024.0
    ram_l2_kib = (l2_copies * l2_in * 8 * l2_dim) / 1024.0 if l2_dim else 0.0  # 3-bit SWAR LUTs
    ram_l3_kib = l3_disk_kib * 2.0
    ram_kib = 120.0 + ram_w0_kib + ram_lut_kib + ram_l2_kib + ram_l3_kib

    # 3. Modeled 68000 clocks per evaluation (calibrated to 3.6's measured 3,312 clocks/count @ H=112!)
    # In 3.6: H=112 linear everywhere = 3,312 clocks/count = 6,944 clocks/eval (inc updates + 224-lane LUT).
    # Split of 3.6's 3,312 clocks/count: ~1,300 inc accumulator updates + ~2,012 readout (4,218 clocks/eval).
    inc_ratio = H_pos / 112.0
    kb_refresh_extra = 0.0 if n_base_rows <= 768 else (0.12 if n_base_rows <= 6144 else 0.18)
    # Everywhere mode (replaces H3.6 at every eval):
    inc_clocks_all = 1300.0 * inc_ratio * (1.0 + kb_refresh_extra)
    readout_clocks_eval = 4218.0 * (H_tot / 112.0)
    # Threat accumulation: 2 views * mean_tac_active * ht lanes * ~6 clocks/lane (SWAR-2 add)
    tac_clocks_eval = (2.0 * mean_tac_active * ht * 5.5) if n_tac_rows > 0 else 0.0
    # Sparse 3-bit L2 (SWAR-32 4x8-bit regs: ~18 clocks per active input per 16 outputs)
    n_act_l2 = l2_in * active_l1_frac
    pw_clocks = (H_pos * 18.0) if pairwise else 0.0  # 1 MULU/LUT per pair
    l2_clocks_eval = (n_act_l2 * 18.0 * (l2_dim / 16.0) + pw_clocks) if l2_dim else 0.0
    # L3: 2*l2_dim inputs * ~0.4 active * l3_dim outputs * ~16 clocks
    l3_clocks_eval = (2 * l2_dim * 0.45 * 18.0 * (l3_dim / 16.0)) if l3_dim else 0.0

    # Total clocks/count if used EVERYWHERE (replaces 3.6 net):
    all_net_per_count = inc_clocks_all + MISSES_ALL * (readout_clocks_eval + vis_clocks + tac_clocks_eval + l2_clocks_eval + l3_clocks_eval)
    all_total = REST_36 + all_net_per_count
    all_slowdown = all_total / PER_COUNT
    all_elo_tax = -SLOPE * math.log2(all_slowdown)

    # Total clocks/count if used ONLY AT MAIN NODES (depth>=1, 0.132/count) WITH H3.6 kept for qsearch!
    main_eval_clocks = readout_clocks_eval + vis_clocks + tac_clocks_eval + l2_clocks_eval + l3_clocks_eval
    main_extra_per_count = (0.25 * inc_clocks_all) + MISSES_MAIN * main_eval_clocks
    main_total = PER_COUNT + main_extra_per_count
    main_slowdown = main_total / PER_COUNT
    main_elo_tax = -SLOPE * math.log2(main_slowdown)

    # Window-gated depth==1 (MAING: ~0.070 calls/count instead of 0.132, keeping depth>=2 unconditional!)
    gate_extra_per_count = (0.25 * inc_clocks_all) + 0.070 * main_eval_clocks
    gate_total = PER_COUNT + gate_extra_per_count
    gate_slowdown = gate_total / PER_COUNT
    gate_elo_tax = -SLOPE * math.log2(gate_slowdown)

    fits = "OK" if (disk_kib <= FLOPPY_BUDGET_KIB and ram_kib <= RAM_BUDGET_KIB) else "OVER"
    print(f"{name:24s} | disk={disk_kib:5.0f}K ram={ram_kib:4.0f}K [{fits:4s}] | "
          f"ALL: {all_slowdown:4.2f}x ({all_elo_tax:+4.0f}) | "
          f"MAIN: {main_slowdown:4.2f}x ({main_elo_tax:+4.0f}) | "
          f"GATE: {gate_slowdown:4.2f}x ({gate_elo_tax:+4.0f})")


def main():
    print("68000 Mac Plus Resource & Speed-Tax Audit (budget.py: 40% net share, 141 Elo/doubling)")
    print("-" * 105)
    audit_model("H3.6 baseline (H112)",    768,  112)
    audit_model("B0_H112 (bigdata)",       768,  112)
    audit_model("B1_KB8_H128_linear",     6144,  128)
    audit_model("B2_KB8_H128_bktPW(16)",  6144,  128, l2_dim=16, l3_dim=16, bkt_l2=True, pairwise=True)
    audit_model("B3_KB8_T1_H128_bktPW",   6144,  128, 864, 128, True, 7.2, 1200, 16, 16, bkt_l2=True, pairwise=True)
    audit_model("B4_KB8_H160_linear",     6144,  160)
    audit_model("B5_H256_bktPW(16)",       768,  256, l2_dim=16, l3_dim=16, bkt_l2=True, pairwise=True)
    audit_model("M1_Dual(KB8_128+T2_48)", 6144,  128, 4368,  48, False, 19.4, 2200, 16, 16, bkt_l2=True, pairwise=True)
    audit_model("M2_Dual(KB8_128+T2_64)", 6144,  128, 4368,  64, False, 19.4, 2200, 24, 16, bkt_l2=True, pairwise=True)
    audit_model("M3_H128+T2_64_bktPW",     768,  128, 4368,  64, False, 19.4, 2200, 24, 16, bkt_l2=True, pairwise=True)


if __name__ == "__main__":
    main()
