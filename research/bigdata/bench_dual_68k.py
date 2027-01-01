"""Real Cycle-Accurate MC68000 Hardware Micro-Benchmark on maxplus.exe (--core interp)
for Round-2 Candidates:
  1. Single-Turn 16-bit ADD.W vs Packed Dual-Turn 32-bit ADD.L 2D-PairLUT readout
     at H=64 (16 quads/view), H=80 (20 quads/view), and H=96 (24 quads/view),
     across realistic active-lane rates (15%, 18%, 25%), with exact Python checksum verification!
  2. Incremental 4xint8 SWAR `subadd` update: 16 longs (H=64), 20 longs (H=80), 24 longs (H=96)
     vs Heracles 3.6's 56 longs (H=112).
  3. Exact 8 KiB zero-MULS XOR-table RAM1C 3-slot continuation history probe
     vs old MULU-based RAM1C probe (verifying exact 68000 cycle savings!).
"""
from contextlib import closing
import random
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "floppy"))
sys.path.insert(0, str(ROOT / "research/bigdata"))
from check import Worker
from bench_real_68k_kernels import (
    DISK, CLOCKS_PER_TICK, DATA_ACC, DATA_W1, DATA_W2, DATA_DST, DATA_Q2D, DATA_LUT,
    pack_words, poke_big, run_kernel,
)

def make_wrapper(body_words, setup_words=()):
    """Exact uint64_t m68k ABI wrapper: returns checksum d7 in BOTH d0 and d1 (low 32 bits of uint64_t!)."""
    pro = [
        0x48E7, 0x3F3E,       # movem.l d2-d7/a2-a6, -(sp)
        0x3F2F, 0x0036,       # move.w  54(%sp), -(%sp)
        0x4287,               # clr.l   %d7
    ] + list(setup_words)
    loop_start = len(pro)
    code = pro + list(body_words)
    code.append(0x5357)       # subq.w  #1, (%sp)
    disp = (loop_start - (len(code) + 1)) * 2
    code.extend([0x6600, disp & 0xFFFF])
    code.extend([
        0x544F,               # addq.w  #2, %sp
        0x2007,               # move.l  %d7, %d0
        0x2207,               # move.l  %d7, %d1  (low 32 bits of uint64_t return!)
        0x4CDF, 0x7CFC,       # movem.l (sp)+, d2-d7/a2-a6
        0x4E75,               # rts
    ])
    return pack_words(code)

DATA_LUT2 = 0x260000  # 2nd LUT bank / XOR tables


def build_q2d(scale=32):
    q2d = bytearray(65536)
    for u16 in range(65536):
        s16 = u16 - 65536 if u16 >= 32768 else u16
        b0 = (u16 & 0xFF) - 256 if (u16 & 0xFF) >= 128 else (u16 & 0xFF)
        raw_b1 = (u16 >> 8) & 0xFF
        b1 = (raw_b1 - 256 if raw_b1 >= 128 else raw_b1) + (1 if b0 < 0 else 0)
        q0 = 0 if b0 >= 0 else min(7, (-b0 * 7 + (scale >> 1)) // scale)
        q1 = 0 if b1 >= 0 else min(7, (-b1 * 7 + (scale >> 1)) // scale)
        idx = (s16 + 32768) & 0xFFFF
        q2d[idx] = ((q0 << 3) | q1) * 4  # [0..252], byte offset into 4-byte-strided table!
    return q2d


def bench_readout(w, loop_oh, q2d, H, acc_longs, dual: bool):
    Q = H // 4
    # Build LUT data (Q quads x 2 pairs x 64 cells):
    #   Single: interleaved (pair0_i16, pair1_i16) per 4-byte slot -> 256 B/quad (exact bench_real_68k_kernels layout!)
    #   Dual  : two separate 256-B tables per quad (pair0 packed32 at DATA_LUT + q*256, pair1 packed32 at DATA_LUT2 + q*256)
    lut0 = bytearray(Q * 256)
    lut1 = bytearray(Q * 256)
    for q in range(Q):
        for e in range(1, 64):  # e==0 is zero-folded into bias!
            if not dual:
                v0 = ((q * 17 + e * 5) % 41) - 20
                v1 = ((q * 13 + e * 7) % 41) - 20
                struct.pack_into(">hh", lut0, q * 256 + e * 4, v0, v1)
            else:
                n0 = ((q * 17 + e * 5) % 41) - 20
                p0 = ((q * 11 + e * 3) % 41) - 20
                n1 = ((q * 13 + e * 7) % 41) - 20
                p1 = ((q * 19 + e * 9) % 41) - 20
                pk0 = (((n0 & 0xFFFF) << 16) + (p0 & 0xFFFFFFFF)) & 0xFFFFFFFF
                pk1 = (((n1 & 0xFFFF) << 16) + (p1 & 0xFFFFFFFF)) & 0xFFFFFFFF
                struct.pack_into(">I", lut0, q * 256 + e * 4, pk0)
                struct.pack_into(">I", lut1, q * 256 + e * 4, pk1)
    poke_big(w, DATA_LUT, bytes(lut0))
    if dual:
        poke_big(w, DATA_LUT2, bytes(lut1))

    exp_acc32 = 0
    for q, reg in enumerate(acc_longs):
        lo16 = reg & 0xFFFF
        hi16 = ((reg >> 16) + (1 if (lo16 & 0x8000) else 0)) & 0xFFFF
        q_lo = q2d[((lo16 - 65536 if lo16 >= 32768 else lo16) + 32768) & 0xFFFF]
        q_hi = q2d[((hi16 - 65536 if hi16 >= 32768 else hi16) + 32768) & 0xFFFF]
        if not dual:
            if q_lo:
                exp_acc32 = (exp_acc32 + struct.unpack_from(">h", lut0, q * 256 + q_lo)[0]) & 0xFFFF
            if q_hi:
                exp_acc32 = (exp_acc32 + struct.unpack_from(">h", lut0, q * 256 + q_hi + 2)[0]) & 0xFFFF
        else:
            if q_lo:
                exp_acc32 = (exp_acc32 + struct.unpack_from(">I", lut0, q * 256 + q_lo)[0]) & 0xFFFFFFFF
            if q_hi:
                exp_acc32 = (exp_acc32 + struct.unpack_from(">I", lut1, q * 256 + q_hi)[0]) & 0xFFFFFFFF
    w._poke_bytes(DATA_ACC, b"".join(struct.pack(">I", x) for x in acc_longs))

    setup = [
        0x2A7C, (DATA_Q2D + 32768) >> 16, (DATA_Q2D + 32768) & 0xFFFF,  # movea.l #Q2D+32768, %a5
        0x2A3C, 0x8080, 0x8080,                                         # move.l  #0x80808080, %d5
    ]
    if not dual:
        body = [
            0x207C, DATA_ACC >> 16, DATA_ACC & 0xFFFF,  # movea.l #DATA_ACC, %a0
            0x227C, DATA_LUT >> 16, DATA_LUT & 0xFFFF,  # movea.l #DATA_LUT, %a1
            0x7600 | (Q - 1),                           # moveq   #(Q-1), %d3
            # .qloop:
            0x2018,                                     # move.l  (%a0)+, %d0
            0x2C00,                                     # move.l  %d0, %d6
            0xCC85,                                     # and.l   %d5, %d6
            0x671C,                                     # beq.s   .skip4 (+28 B)
            0x7C00,                                     # moveq   #0, %d6
            0x1C35, 0x0000,                             # move.b  0(%a5, %d0.w), %d6
            0x6704,                                     # beq.s   .p0_skip
            0xDE71, 0x6000,                             # add.w   0(%a1, %d6.w), %d7
            0x4840,                                     # swap    %d0
            0x6A02,                                     # bpl.s   .no_fix
            0x5240,                                     # addq.w  #1, %d0
            0x1C35, 0x0000,                             # move.b  0(%a5, %d0.w), %d6
            0x6704,                                     # beq.s   .p1_skip
            0xDE71, 0x6002,                             # add.w   2(%a1, %d6.w), %d7
            # .skip4:
            0x43E9, 0x0100,                             # lea     256(%a1), %a1
            0x51CB, 0xFFD6,                             # dbra    %d3, .qloop (-42 B)
        ]
    else:
        # Dual-Turn packed 32-bit ADD.L: a1 = even-pair LUT bank, a2 = odd-pair LUT bank (both stride +256!)
        body = [
            0x207C, DATA_ACC >> 16, DATA_ACC & 0xFFFF,  # movea.l #DATA_ACC, %a0
            0x227C, DATA_LUT >> 16, DATA_LUT & 0xFFFF,  # movea.l #DATA_LUT, %a1
            0x247C, DATA_LUT2 >> 16, DATA_LUT2 & 0xFFFF,# movea.l #DATA_LUT2, %a2
            0x7600 | (Q - 1),                           # moveq   #(Q-1), %d3
            # .qloop: (offset 0)
            0x2018,                                     #  0: move.l (%a0)+, %d0
            0x2C00,                                     #  2: move.l %d0, %d6
            0xCC85,                                     #  4: and.l  %d5, %d6
            0x671C,                                     #  6: beq.s  .skip4 -> target at +36 (disp = 36 - 8 = 28 = 0x1C!)
            0x7C00,                                     #  8: moveq  #0, %d6
            0x1C35, 0x0000,                             # 10: move.b 0(%a5, %d0.w), %d6
            0x6704,                                     # 14: beq.s  .p0_skip -> +20
            0xDEB1, 0x6000,                             # 16: add.l  0(%a1, %d6.w), %d7
            0x4840,                                     # 20: swap   %d0
            0x6A02,                                     # 22: bpl.s  .no_fix -> +26
            0x5240,                                     # 24: addq.w #1, %d0
            0x1C35, 0x0000,                             # 26: move.b 0(%a5, %d0.w), %d6
            0x6704,                                     # 30: beq.s  .p1_skip -> +36
            0xDEB2, 0x6000,                             # 32: add.l  0(%a2, %d6.w), %d7
            # .skip4: (offset 36)
            0x43E9, 0x0100,                             # 36: lea    256(%a1), %a1
            0x45EA, 0x0100,                             # 40: lea    256(%a2), %a2
            0x51CB, (-46) & 0xFFFF,                     # 44: dbra   %d3, .qloop (46 - 46 = 0!)
        ]

    ret1, _, _, _ = run_kernel(w, make_wrapper(body, setup), 1)
    mask = 0xFFFFFFFF if dual else 0xFFFF
    assert (ret1 & mask) == exp_acc32, f"CHECKSUM MISMATCH dual={dual} H={H}: got {ret1 & mask:#x} want {exp_acc32:#x}"
    _, _, c, _ = run_kernel(w, make_wrapper(body, setup), 16000)
    return c - loop_oh


def bench_subadd(w, loop_oh, n_longs):
    body = [
        0x207C, DATA_ACC >> 16, DATA_ACC & 0xFFFF,
        0x247C, DATA_W1 >> 16, DATA_W1 & 0xFFFF,
        0x267C, DATA_W2 >> 16, DATA_W2 & 0xFFFF,
        0x287C, DATA_DST >> 16, DATA_DST & 0xFFFF,
        0x7600 | ((n_longs // 4) - 1),
    ]
    for _ in range(4):
        body.extend([0x2018, 0x909A, 0xD09B, 0x28C0])
    body.extend([0x51CB, (-34) & 0xFFFF])
    _, _, c, _ = run_kernel(w, make_wrapper(body), 10000)
    return c - loop_oh


def bench_ram1c_hash(w, loop_oh):
    """Compare exact 8 KiB zero-MULS XOR-table RAM1C (3 continuation slots, prev hoisted!)
    vs old MULU-based RAM1C hashing (exact 3-slot quiet_score inner-loop cost per move!)."""
    # Zero-MULS XOR table (prev1, prev2, prev4 ALREADY loaded in d2, d3, d4 outside the move loop!):
    # Per quiet move (cur in d0 = piece*64+to):
    #   lsl.w #2, d0 (or table byte-indexed via cur*4) -> move.l 0(a5, d0.w), d1  [cur_xor]
    #   slot 0..2: move.l d1, d5; eor.l d2, d5; add.l d5, d5; movea.l a1, a0; adda.l d5, a0; add.w (a0), d7
    # Note: store XOR table ALREADY pre-doubled (byte offset = index*2 in [0..262142]!) -> ZERO add.l d5, d5!!
    setup_xor = [
        0x227C, DATA_LUT >> 16, DATA_LUT & 0xFFFF,   # a1 = cont[0]
        0x247C, DATA_LUT >> 16, DATA_LUT & 0xFFFF,   # a2 = cont[1]
        0x267C, DATA_LUT >> 16, DATA_LUT & 0xFFFF,   # a3 = cont[2]
        0x2A7C, DATA_LUT2 >> 16, DATA_LUT2 & 0xFFFF, # a5 = rc_xor_cur_x2[1024] (pre-doubled byte offsets!)
        0x7410, 0x7620, 0x7830,                      # d2, d3, d4 = hoisted prev_xor_x2 for slots 0,1,2
    ]
    # Fill rc_xor_cur_x2 with small valid offsets so reads stay in RAM!
    poke_big(w, DATA_LUT2, struct.pack(">I", 0x00000020) * 16)
    body_xor = [
        0x7004,                         # moveq   #4, %d0 (cur * 4)
        0x2235, 0x0000,                 # move.l  0(%a5, %d0.w), %d1  (cur_xor_x2!)
        # slot 0
        0x2A01,                         # move.l  %d1, %d5
        0xB585,                         # eor.l   %d2, %d5
        0x2049,                         # movea.l %a1, %a0
        0xD1C5,                         # adda.l  %d5, %a0
        0xDE50,                         # add.w   (%a0), %d7
        # slot 1
        0x2A01,                         # move.l  %d1, %d5
        0xB785,                         # eor.l   %d3, %d5
        0x204A,                         # movea.l %a2, %a0
        0xD1C5,                         # adda.l  %d5, %a0
        0xDE50,                         # add.w   (%a0), %d7
        # slot 2
        0x2A01,                         # move.l  %d1, %d5
        0xB985,                         # eor.l   %d4, %d5
        0x204B,                         # movea.l %a3, %a0
        0xD1C5,                         # adda.l  %d5, %a0
        0xDE50,                         # add.w   (%a0), %d7
    ]
    _, _, c_xor, _ = run_kernel(w, make_wrapper(body_xor, setup_xor), 20000)

    # Old MULU-based RAM1C (cur * 40503u + 3x (prev * 2654435761u -> 2 mulu + shift + eor + mask))
    # Even with prev*2654435761u hoisted, cur*40503u costs ONE mulu.w + 3x (eor + shift15 + eor + and + add.l)!
    setup_mul = [
        0x227C, DATA_LUT >> 16, DATA_LUT & 0xFFFF,
        0x247C, DATA_LUT >> 16, DATA_LUT & 0xFFFF,
        0x267C, DATA_LUT >> 16, DATA_LUT & 0xFFFF,
        0x7410, 0x7620, 0x7830,
        0x2C3C, 0x0000, 0x001E,         # d6 = small mask (same timing as 0x1FFFF!)
    ]
    body_mul = [
        0x7025,                         # moveq   #37, %d0 (cur)
        0xC0FC, 0x9E37,                 # mulu.w  #40503, %d0   (70 clocks on 68000!)
        # 3 slots: eor + copy + swap + add.l + eor + and.l + add.l + adda + add.w
        0x2A00, 0xB585, 0x2205, 0x4841, 0xD281, 0xB385, 0xCA86, 0xDA85, 0x2049, 0xD1C5, 0xDE50,
        0x2A00, 0xB785, 0x2205, 0x4841, 0xD281, 0xB385, 0xCA86, 0xDA85, 0x204A, 0xD1C5, 0xDE50,
        0x2A00, 0xB985, 0x2205, 0x4841, 0xD281, 0xB385, 0xCA86, 0xDA85, 0x204B, 0xD1C5, 0xDE50,
    ]
    _, _, c_mul, _ = run_kernel(w, make_wrapper(body_mul, setup_mul), 20000)
    return c_xor - loop_oh, c_mul - loop_oh


def main():
    rng = random.Random(2026)
    q2d = build_q2d(32)
    with closing(Worker(DISK, core="interp")) as w:
        w.new_game()
        _, _, loop_oh, _ = run_kernel(w, make_wrapper([]), 50000)
        poke_big(w, DATA_Q2D, bytes(q2d))

        print(f"=== REAL CYCLE-ACCURATE MC68000 KERNEL BENCHMARK (maxplus.exe --core interp, loop_oh={loop_oh:.2f} clk) ===", flush=True)
        c56 = bench_subadd(w, loop_oh, 56)
        c24 = bench_subadd(w, loop_oh, 24)
        c20 = bench_subadd(w, loop_oh, 20)
        c16 = bench_subadd(w, loop_oh, 16)
        print(f"1. Incremental subadd (1 view): H3.6(56L)={c56:6.1f} | H96(24L)={c24:5.1f} ({c56/c24:.2f}x) | "
              f"H80(20L)={c20:5.1f} ({c56/c20:.2f}x) | H64(16L)={c16:5.1f} ({c56/c16:.2f}x)", flush=True)

        print("2. 4xint8 Q2D 3-bit 2D-PairLUT Readout (2 views = full eval, IDENTICAL vectors, exact checksum!):")
        for H in (64, 80, 96):
            Q = H // 4
            for lp in (0.15, 0.20):
                acc_longs = []
                act_l = act_q = 0
                for q in range(Q):
                    vals = [-(rng.randint(1, 32)) if rng.random() < lp else rng.randint(0, 40) for _ in range(4)]
                    reg = (vals[0] + (vals[1] << 8) + (vals[2] << 16) + (vals[3] << 24)) & 0xFFFFFFFF
                    acc_longs.append(reg)
                    if reg & 0x80808080: act_q += 1
                    act_l += sum(1 for v in vals if v < 0)
                cs = bench_readout(w, loop_oh, q2d, H, acc_longs, False)
                cd = bench_readout(w, loop_oh, q2d, H, acc_longs, True)
                print(f"   H={H:2d} ({100*act_l/H:4.1f}%L / {100*act_q/Q:4.1f}%Q): "
                      f"Single ADD.W = {2*cs:6.1f} clk/eval | Packed Dual ADD.L = {2*cd:6.1f} clk/eval "
                      f"(dual delta = {2*(cd-cs):+5.1f} clk/eval = {100*(cd/cs-1):+4.1f}%)", flush=True)

        cx, cm = bench_ram1c_hash(w, loop_oh)
        print(f"3. RAM1C 3-slot cont-history probe per quiet move: "
              f"8 KiB XOR-table (pre-doubled) = {cx:5.1f} clk | Old MULU hash = {cm:5.1f} clk "
              f"(SAVED {cm-cx:5.1f} clk/move = {cm/cx:.2f}x faster!)", flush=True)


if __name__ == "__main__":
    main()
