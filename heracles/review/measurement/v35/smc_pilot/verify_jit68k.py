#!/usr/bin/env python3
"""Host-side bit-exact MC68000 emulator verification of all 7 kernels in jit68k.c."""
import random
import struct
import subprocess as sp
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent

DRIVER_C = r"""
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include "jit68k.c"

int main(int argc, char **argv) {
    (void)argc;
    uint8_t *buf = calloc(1, 100000);
    void *sc = calloc(1, sizeof(EmitScratch));
    int ok = jit68k_build_all(buf, 100000, sc);
    free(sc);
    if (!ok) { fprintf(stderr, "overflow!\n"); return 1; }
    uint16_t *w = (uint16_t *)buf;
    uint32_t nw = g_ram_code_bytes >> 1;
    FILE *f = fopen(argv[1], "wb");
    for (uint32_t i = 0; i < nw; i++) {
        fputc((uint8_t)(w[i] >> 8), f);
        fputc((uint8_t)(w[i] & 0xFF), f);
    }
    fclose(f);
    printf("%lu %lu %lu %lu %lu %lu %lu %u\n",
        (unsigned long)((uint8_t *)g_ram_view_eval - buf),
        (unsigned long)((uint8_t *)g_ram_view_q_wr - buf),
        (unsigned long)((uint8_t *)g_ram_view_q_ro - buf),
        (unsigned long)((uint8_t *)g_ram_view_c_ro - buf),
        (unsigned long)((uint8_t *)g_ram_view_c_wr - buf),
        (unsigned long)((uint8_t *)g_ram_upd_q     - buf),
        (unsigned long)((uint8_t *)g_ram_upd_c     - buf),
        g_ram_code_bytes);
    return 0;
}
"""


def s16(x):
    x &= 0xFFFF
    return x - 0x10000 if x & 0x8000 else x


def s32(x):
    x &= 0xFFFFFFFF
    return x - 0x100000000 if x & 0x80000000 else x


def s8(x):
    x &= 0xFF
    return x - 0x100 if x & 0x80 else x


def run_m68k(code: bytes, entry: int, mem: bytearray, regs_d, regs_a):
    D = [x & 0xFFFFFFFF for x in regs_d]
    A = [x & 0xFFFFFFFF for x in regs_a]
    pc = entry
    N = Z = V = C = 0
    cyc = 0
    steps = 0

    def rd16(addr): return struct.unpack_from(">H", mem, addr)[0]
    def rd32(addr): return struct.unpack_from(">I", mem, addr)[0]
    def wr32(addr, val): struct.pack_into(">I", mem, addr, val & 0xFFFFFFFF)

    def fetch16():
        nonlocal pc
        v = struct.unpack_from(">H", code, pc)[0]
        pc += 2
        return v

    def set_nz_l(v):
        nonlocal N, Z, V, C
        v &= 0xFFFFFFFF
        N = 1 if (v & 0x80000000) else 0
        Z = 1 if v == 0 else 0
        V = 0; C = 0

    def cond_ok(cc):
        if cc == 0x0: return True
        if cc == 0x3: return (C == 1) or (Z == 1)
        if cc == 0xA: return N == 0
        if cc == 0xB: return N == 1
        if cc == 0xE: return (Z == 0) and (N == V)
        if cc == 0xF: return (Z == 1) or (N != V)
        raise ValueError(f"Unsupported cc 0x{cc:x}")

    while True:
        steps += 1
        assert steps < 100000
        op_pc = pc
        op = fetch16()

        if op == 0x4E75:
            cyc += 16
            return D, A, cyc
        elif op == 0x2018:
            v = rd32(A[0]); A[0] += 4
            D[0] = v; set_nz_l(v); cyc += 12
        elif op == 0x4CD8:
            mask = fetch16(); nregs = 0
            for r in range(8):
                if mask & (1 << r):
                    D[r] = rd32(A[0]); A[0] += 4; nregs += 1
            cyc += 12 + 8 * nregs
        elif op == 0x48D3:  # movem.l <list>, (%a3)
            mask = fetch16(); addr = A[3]; nregs = 0
            for r in range(8):
                if mask & (1 << r):
                    wr32(addr, D[r]); addr += 4; nregs += 1
            cyc += 8 + 8 * nregs
        elif op == 0x48EB:  # movem.l <list>, d16(%a3)
            mask = fetch16(); disp = s16(fetch16()); addr = A[3] + disp; nregs = 0
            for r in range(8):
                if mask & (1 << r):
                    wr32(addr, D[r]); addr += 4; nregs += 1
            cyc += 12 + 8 * nregs
        elif (op & 0xF1F8) == 0x9098:
            R = (op >> 9) & 7; an = op & 7
            src = rd32(A[an]); A[an] += 4
            D[R] = (D[R] - src) & 0xFFFFFFFF; set_nz_l(D[R]); cyc += 14
        elif (op & 0xF1F8) == 0xD098:
            R = (op >> 9) & 7; an = op & 7
            src = rd32(A[an]); A[an] += 4
            D[R] = (D[R] + src) & 0xFFFFFFFF; set_nz_l(D[R]); cyc += 14
        elif (op & 0xFFF8) == 0x28C0:
            R = op & 7; wr32(A[4], D[R]); A[4] += 4; set_nz_l(D[R]); cyc += 12
        elif (op & 0xF000) == 0x6000:
            cc = (op >> 8) & 0xF; disp8 = op & 0xFF
            if disp8 == 0:
                disp = s16(fetch16())
                if cond_ok(cc): pc = op_pc + 2 + disp; cyc += 10
                else: cyc += 12
            else:
                disp = s8(disp8)
                if cond_ok(cc): pc = op_pc + 2 + disp; cyc += 10
                else: cyc += 8
        elif (op & 0xF1FF) == 0xB044:
            R = (op >> 9) & 7
            src = D[4] & 0xFFFF; dst = D[R] & 0xFFFF
            res = (dst - src) & 0xFFFF
            N = 1 if (res & 0x8000) else 0
            Z = 1 if res == 0 else 0
            C = 1 if dst < src else 0
            V = 1 if (((dst ^ src) & (dst ^ res)) & 0x8000) else 0
            cyc += 4
        elif (op & 0xFFF8) == 0x4A40:
            R = op & 7; v = D[R] & 0xFFFF
            N = 1 if (v & 0x8000) else 0; Z = 1 if v == 0 else 0; V = 0; C = 0; cyc += 4
        elif (op & 0xFFF8) == 0x4840:
            R = op & 7; v = D[R]
            D[R] = ((v & 0xFFFF) << 16) | ((v >> 16) & 0xFFFF); set_nz_l(D[R]); cyc += 4
        elif op == 0xD6E9:
            disp = s16(fetch16())
            A[3] = (A[3] + s16(rd16(A[1] + disp))) & 0xFFFFFFFF; cyc += 16
        elif op == 0xD6F1:
            ext = fetch16(); assert (ext & 0x8F00) == 0
            R = (ext >> 12) & 7; d8 = s8(ext & 0xFF); idx = s16(D[R] & 0xFFFF)
            ea = A[1] + d8 + idx; assert (ea & 1) == 0
            A[3] = (A[3] + s16(rd16(ea))) & 0xFFFFFFFF; cyc += 18
        elif op == 0x43E9:
            disp = s16(fetch16()); A[1] = (A[1] + disp) & 0xFFFFFFFF; cyc += 8
        else:
            raise ValueError(f"Unknown opcode 0x{op:04x} at pc=0x{op_pc:x}")


def pack_swar(lo4, hi4):
    return ((hi4 << 16) + lo4) & 0xFFFFFFFF


def ref_eval(acc, lut):
    s = 0
    for j in range(56):
        v = acc[j]; lo = s16(v); hi = s16((v + 0x8000) >> 16)
        if lo > 0: s += lut[j][min(lo, 508) >> 2][0]
        if hi > 0: s += lut[j][min(hi, 508) >> 2][1]
    return s


def main():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        drv = td / "drv.c"; drv.write_text(DRIVER_C)
        exe = td / "drv"; binf = td / "jit.bin"
        sp.run(["gcc", "-O2", "-Wall", "-Wextra", "-I", str(HERE), str(drv), "-o", str(exe)], check=True)
        out = sp.check_output([str(exe), str(binf)], text=True).strip().split()
        entries = list(map(int, out[:7]))
        tot_bytes = int(out[7])
        code = binf.read_bytes()

    names = ["VMODE_EVAL", "VMODE_Q_WR", "VMODE_Q_RO", "VMODE_C_RO", "VMODE_C_WR(K0)", "UPD_Q", "UPD_C"]
    sizes = [entries[i+1] - entries[i] for i in range(6)] + [tot_bytes - entries[6]]
    print(f"Emitted total RAM code: {tot_bytes:,} bytes ({tot_bytes/1024:.2f} KiB) [cap 72,000 B]")
    assert tot_bytes <= 72000
    for nm, off, sz in zip(names, entries, sizes):
        print(f"  {nm:15s}: offset={off:6d}  size={sz:6d} B ({sz/1024:.2f} KiB)")

    LUT_BASE, PREV_BASE, CUR_BASE, WF_BASE, WT_BASE, WC_BASE = 0x10000, 0x20000, 0x21000, 0x22000, 0x23000, 0x24000
    mem = bytearray(0x30000)
    rng = random.Random(20261221)
    lut = [[[0, 0] for _ in range(128)] for _ in range(56)]
    for p in range(56):
        for q in range(1, 128):
            lo_v, hi_v = rng.randint(-500, 500), rng.randint(-500, 500)
            lut[p][q] = [lo_v, hi_v]
            struct.pack_into(">hh", mem, LUT_BASE + p * 512 + q * 4, lo_v, hi_v)

    EDGE = [-400, -128, -4, 0, 4, 8, 252, 504, 508, 512, 600, 1200]
    for idx, (nm, entry) in enumerate(zip(names, entries)):
        cyc_sum = 0
        for t in range(300):
            prev, wf, wt, wc = [], [], [], []
            for j in range(56):
                if t < 60:
                    prev.append(pack_swar(rng.choice(EDGE), rng.choice(EDGE)))
                    wf.append(pack_swar(rng.choice([-12, 0, 12]), rng.choice([-12, 0, 12])))
                    wt.append(pack_swar(rng.choice([-12, 0, 12]), rng.choice([-12, 0, 12])))
                    wc.append(pack_swar(rng.choice([-12, 0, 12]), rng.choice([-12, 0, 12])))
                else:
                    prev.append(pack_swar(rng.randint(-300, 220)*4, rng.randint(-300, 220)*4))
                    wf.append(pack_swar(rng.randint(-15, 15)*4, rng.randint(-15, 15)*4))
                    wt.append(pack_swar(rng.randint(-15, 15)*4, rng.randint(-15, 15)*4))
                    wc.append(pack_swar(rng.randint(-15, 15)*4, rng.randint(-15, 15)*4))
            for j in range(56):
                struct.pack_into(">I", mem, PREV_BASE + 4*j, prev[j])
                struct.pack_into(">I", mem, WF_BASE + 4*j, wf[j])
                struct.pack_into(">I", mem, WT_BASE + 4*j, wt[j])
                struct.pack_into(">I", mem, WC_BASE + 4*j, wc[j])
                struct.pack_into(">I", mem, CUR_BASE + 4*j, 0xDEADBEEF)

            if idx >= 5:  # UPD_Q / UPD_C
                exp_acc = [(prev[j] - wf[j] + wt[j] - (wc[j] if idx == 6 else 0)) & 0xFFFFFFFF for j in range(56)]
                A = [PREV_BASE, WF_BASE, WT_BASE, CUR_BASE, WC_BASE, 0, 0, 0]
                _, A_out, cyc = run_m68k(code, entry, mem, [0]*8, A)
                if t >= 60: cyc_sum += cyc
                assert A_out[0] == PREV_BASE + 224 and A_out[1] == WF_BASE + 224 and A_out[2] == WT_BASE + 224
                if idx == 6: assert A_out[4] == WC_BASE + 224
                for j in range(56):
                    assert struct.unpack_from(">I", mem, CUR_BASE + 4*j)[0] == exp_acc[j]
            else:
                if idx == 0: exp_acc = prev
                elif idx in (1, 2): exp_acc = [(prev[j] - wf[j] + wt[j]) & 0xFFFFFFFF for j in range(56)]
                else: exp_acc = [(prev[j] - wf[j] + wt[j] - wc[j]) & 0xFFFFFFFF for j in range(56)]
                bias = rng.randint(-5000, 5000)
                exp_sum = (bias + ref_eval(exp_acc, lut)) & 0xFFFFFFFF
                D = [0, 0, 0, 0, 508, 0, 0, 0]
                if idx == 3: A = [PREV_BASE, LUT_BASE, WF_BASE, bias & 0xFFFFFFFF, WC_BASE, 0, WT_BASE, 0]
                else: A = [PREV_BASE, LUT_BASE, WF_BASE, bias & 0xFFFFFFFF, CUR_BASE, WC_BASE, WT_BASE, 0]
                _, A_out, cyc = run_m68k(code, entry, mem, D, A)
                if t >= 60: cyc_sum += cyc
                assert A_out[3] == exp_sum
                assert A_out[1] == LUT_BASE + 56 * 512
                if idx in (1, 4):
                    assert A_out[4] == CUR_BASE + 224
                    for j in range(56):
                        assert struct.unpack_from(">I", mem, CUR_BASE + 4*j)[0] == exp_acc[j]
                elif idx in (2, 3):
                    for j in range(56):
                        assert struct.unpack_from(">I", mem, CUR_BASE + 4*j)[0] == 0xDEADBEEF
        print(f"  PASS {nm:15s}: 300/300 bit-exact! avg {cyc_sum/240:.1f} cyc/view")


if __name__ == "__main__":
    main()
