/* x64_emit.h: a small x86-64 instruction encoder for the shared 68k JIT (tools/m68k_jit). Header only, C11/C++ compatible, no dependencies.
 *
 * Derived in style from tools/chessarm/src/jit.inc (which encodes only the 32-bit forms it needs); this one adds the 8/16/32/64-bit operand
 * sizes, [base + index*scale + disp] memory operands, movbe/bswap/movzx/movsx, shifts and rotates, bt*, imul, setcc, jcc (rel8/rel32),
 * lahf/sahf, push/pop and labels with fixups. Every encoder appends to an x64_t buffer; nothing here executes code.
 * tests/x64_selftest.c checks each form against objdump.
 *
 * Conventions: `sz` is the operand size in bytes (1, 2, 4, 8). Registers are the hardware numbers (RAX = 0 ... R15 = 15). An x64_mem is
 * [base + index * (1 << scale) + disp]; index < 0 means none; base < 0 is not supported (use a register). 8-bit operands that name
 * SPL/BPL/SIL/DIL get a REX prefix automatically, so AH/CH/DH/BH are never meant by accident (the JIT never uses them except through
 * lahf/sahf, which are fixed-operand instructions). */
#ifndef X64_EMIT_H
#define X64_EMIT_H

#include <stdint.h>
#include <string.h>

#ifdef __cplusplus
extern "C" {
#endif

enum { RAX, RCX, RDX, RBX, RSP, RBP, RSI, RDI, R8, R9, R10, R11, R12, R13, R14, R15 };

/* ALU opcodes (the /digit of the 0x80 group and the row of the 00..3f block) */
enum { X_ADD, X_OR, X_ADC, X_SBB, X_AND, X_SUB, X_XOR, X_CMP };
/* shift/rotate digits */
enum { X_ROL, X_ROR, X_RCL, X_RCR, X_SHL, X_SHR, X_SAL = X_SHL, X_SAR = 7 };
/* unary group F6/F7 digits */
enum { X_TEST_I = 0, X_NOT = 2, X_NEG = 3, X_MUL = 4, X_IMUL1 = 5, X_DIV = 6, X_IDIV = 7 };
/* condition codes (the low nibble of jcc/setcc/cmovcc) */
enum { CC_O, CC_NO, CC_B, CC_AE, CC_E, CC_NE, CC_BE, CC_A, CC_S, CC_NS, CC_P, CC_NP, CC_L, CC_GE, CC_LE, CC_G };
/* bit test group digits (0F BA /n) */
enum { X_BT = 4, X_BTS = 5, X_BTR = 6, X_BTC = 7 };

typedef struct {
    uint8_t *p;        /* write pointer */
    uint8_t *end;      /* hard limit: emitters set `overflow` instead of writing past it */
    int overflow;
} x64_t;

typedef struct { int8_t base, index; uint8_t scale; int32_t disp; } x64_mem;
#define XM(b, d)            ((x64_mem){ (int8_t)(b), -1, 0, (int32_t)(d) })
#define XMX(b, i, s, d)     ((x64_mem){ (int8_t)(b), (int8_t)(i), (uint8_t)(s), (int32_t)(d) })

static inline void x_b(x64_t *a, uint8_t v) { if (a->p < a->end) *a->p++ = v; else a->overflow = 1; }
static inline void x_d(x64_t *a, uint32_t v) { x_b(a, (uint8_t)v); x_b(a, (uint8_t)(v >> 8)); x_b(a, (uint8_t)(v >> 16)); x_b(a, (uint8_t)(v >> 24)); }
static inline void x_q(x64_t *a, uint64_t v) { x_d(a, (uint32_t)v); x_d(a, (uint32_t)(v >> 32)); }
static inline void x_w(x64_t *a, uint16_t v) { x_b(a, (uint8_t)v); x_b(a, (uint8_t)(v >> 8)); }
static inline int x_fits8(int32_t v) { return v >= -128 && v <= 127; }

/* ---- prefixes and ModRM ---- */
/* sz-dependent prefix: 0x66 for 16-bit operands */
static inline void x_p66(x64_t *a, int sz) { if (sz == 2) x_b(a, 0x66); }
/* REX: w from sz == 8; r = reg field high bit, x = index high bit, b = rm/base high bit; byte regs 4..7 need an empty REX */
static inline void x_rex(x64_t *a, int sz, int reg, int index, int rm, int bytereg_a, int bytereg_b)
{
    int force = (bytereg_a && reg >= 4 && reg < 8) || (bytereg_b && rm >= 4 && rm < 8);
    uint8_t r = (uint8_t)(0x40 | (sz == 8 ? 8 : 0) | ((reg & 8) ? 4 : 0) | ((index >= 0 && (index & 8)) ? 2 : 0) | ((rm & 8) ? 1 : 0));
    if (r != 0x40 || force) x_b(a, r);
}
static inline void x_modrm_rr(x64_t *a, int reg, int rm) { x_b(a, (uint8_t)(0xC0 | ((reg & 7) << 3) | (rm & 7))); }
static inline void x_modrm_mem(x64_t *a, int reg, x64_mem m)
{
    const int base = m.base, idx = m.index;
    const int need_sib = idx >= 0 || (base & 7) == 4;
    int mod;
    if (m.disp == 0 && (base & 7) != 5) mod = 0;
    else if (x_fits8(m.disp)) mod = 1;
    else mod = 2;
    if (need_sib) {
        x_b(a, (uint8_t)((mod << 6) | ((reg & 7) << 3) | 4));
        x_b(a, (uint8_t)((m.scale << 6) | (((idx >= 0 ? idx : 4) & 7) << 3) | (base & 7)));
    } else {
        x_b(a, (uint8_t)((mod << 6) | ((reg & 7) << 3) | (base & 7)));
    }
    if (mod == 1) x_b(a, (uint8_t)m.disp);
    else if (mod == 2) x_d(a, (uint32_t)m.disp);
}

/* generic "opcode reg, r/m (register)" and "opcode reg, r/m (memory)" emitters. `op2` = 0 for one-byte opcodes, else the byte after 0F */
static inline void x_op_rr(x64_t *a, int sz, int op0f, int op, int reg, int rm, int bytereg)
{
    x_p66(a, sz);
    x_rex(a, sz, reg, -1, rm, bytereg, bytereg);
    if (op0f) x_b(a, 0x0F);
    x_b(a, (uint8_t)op);
    x_modrm_rr(a, reg, rm);
}
static inline void x_op_rm(x64_t *a, int sz, int op0f, int op, int reg, x64_mem m, int bytereg)
{
    x_p66(a, sz);
    x_rex(a, sz, reg, m.index, m.base, bytereg, 0);
    if (op0f) x_b(a, 0x0F);
    x_b(a, (uint8_t)op);
    x_modrm_mem(a, reg, m);
}

/* ---- mov ---- */
static inline void x_mov_rr(x64_t *a, int sz, int dst, int src) { x_op_rr(a, sz, 0, sz == 1 ? 0x88 : 0x89, src, dst, sz == 1); }
static inline void x_mov_rm(x64_t *a, int sz, int dst, x64_mem m) { x_op_rm(a, sz, 0, sz == 1 ? 0x8A : 0x8B, dst, m, sz == 1); }    /* load */
static inline void x_mov_mr(x64_t *a, int sz, x64_mem m, int src) { x_op_rm(a, sz, 0, sz == 1 ? 0x88 : 0x89, src, m, sz == 1); }    /* store */
static inline void x_mov_ri(x64_t *a, int sz, int dst, uint64_t imm)
{
    if (sz == 8) {
        if (imm <= 0xffffffffull) { x_mov_ri(a, 4, dst, imm); return; }          /* zero-extends */
        if ((int64_t)imm >= INT32_MIN && (int64_t)imm < 0) {                     /* sign-extended imm32 */
            x_rex(a, 8, 0, -1, dst, 0, 0); x_b(a, 0xC7); x_modrm_rr(a, 0, dst); x_d(a, (uint32_t)imm); return;
        }
        x_rex(a, 8, 0, -1, dst, 0, 0); x_b(a, (uint8_t)(0xB8 | (dst & 7))); x_q(a, imm); return;
    }
    if (sz == 1) { x_rex(a, 1, 0, -1, dst, 0, 1); x_b(a, (uint8_t)(0xB0 | (dst & 7))); x_b(a, (uint8_t)imm); return; }
    x_p66(a, sz);
    x_rex(a, 4, 0, -1, dst, 0, 0);
    x_b(a, (uint8_t)(0xB8 | (dst & 7)));
    if (sz == 2) x_w(a, (uint16_t)imm); else x_d(a, (uint32_t)imm);
}
static inline void x_mov_mi(x64_t *a, int sz, x64_mem m, int32_t imm)                  /* store imm (8/16/32; 64 = sign-extended imm32) */
{
    x_op_rm(a, sz, 0, sz == 1 ? 0xC6 : 0xC7, 0, m, sz == 1);
    if (sz == 1) x_b(a, (uint8_t)imm); else if (sz == 2) x_w(a, (uint16_t)imm); else x_d(a, (uint32_t)imm);
}
static inline void x_xor_zero(x64_t *a, int dst) { x_op_rr(a, 4, 0, 0x31, dst, dst, 0); }                  /* xor r32, r32 (clobbers flags) */

/* ---- movzx / movsx / movsxd. ssz = source size (1, 2, 4), dst is 32 bit (or 64 for movsxd / when dsz == 8) ---- */
static inline void x_movzx_rr(x64_t *a, int dsz, int ssz, int dst, int src)
{
    if (ssz == 4) { x_mov_rr(a, 4, dst, src); return; }
    x_rex(a, dsz == 8 ? 8 : 4, dst, -1, src, 0, ssz == 1);
    x_b(a, 0x0F); x_b(a, ssz == 1 ? 0xB6 : 0xB7); x_modrm_rr(a, dst, src);
}
static inline void x_movzx_rm(x64_t *a, int dsz, int ssz, int dst, x64_mem m)
{
    if (ssz == 4) { x_mov_rm(a, 4, dst, m); return; }
    x_op_rm(a, dsz == 8 ? 8 : 4, 1, ssz == 1 ? 0xB6 : 0xB7, dst, m, 0);
}
static inline void x_movsx_rr(x64_t *a, int dsz, int ssz, int dst, int src)
{
    if (ssz == 4) { x_rex(a, 8, dst, -1, src, 0, 0); x_b(a, 0x63); x_modrm_rr(a, dst, src); return; }       /* movsxd r64, r32 */
    x_rex(a, dsz == 8 ? 8 : 4, dst, -1, src, 0, ssz == 1);
    x_b(a, 0x0F); x_b(a, ssz == 1 ? 0xBE : 0xBF); x_modrm_rr(a, dst, src);
}
static inline void x_movsx_rm(x64_t *a, int dsz, int ssz, int dst, x64_mem m)
{
    if (ssz == 4) { x_op_rm(a, 8, 0, 0x63, dst, m, 0); return; }
    x_op_rm(a, dsz == 8 ? 8 : 4, 1, ssz == 1 ? 0xBE : 0xBF, dst, m, 0);
}

/* ---- movbe (big-endian load/store) and bswap. sz 2 or 4 (or 8) ---- */
static inline void x_movbe_rm(x64_t *a, int sz, int dst, x64_mem m)        /* dst = bswap(*m) */
{
    x_p66(a, sz); x_rex(a, sz, dst, m.index, m.base, 0, 0);
    x_b(a, 0x0F); x_b(a, 0x38); x_b(a, 0xF0); x_modrm_mem(a, dst, m);
}
static inline void x_movbe_mr(x64_t *a, int sz, x64_mem m, int src)        /* *m = bswap(src) */
{
    x_p66(a, sz); x_rex(a, sz, src, m.index, m.base, 0, 0);
    x_b(a, 0x0F); x_b(a, 0x38); x_b(a, 0xF1); x_modrm_mem(a, src, m);
}
static inline void x_bswap(x64_t *a, int sz, int r) { x_rex(a, sz, 0, -1, r, 0, 0); x_b(a, 0x0F); x_b(a, (uint8_t)(0xC8 | (r & 7))); }
static inline void x_rol16_8(x64_t *a, int r);   /* defined below: rol r16, 8 (byte swap of a word) */

/* ---- ALU: add or adc sbb and sub xor cmp ---- */
static inline void x_alu_rr(x64_t *a, int k, int sz, int dst, int src) { x_op_rr(a, sz, 0, (k << 3) | (sz == 1 ? 0 : 1), src, dst, sz == 1); }
static inline void x_alu_rm(x64_t *a, int k, int sz, int dst, x64_mem m) { x_op_rm(a, sz, 0, (k << 3) | (sz == 1 ? 2 : 3), dst, m, sz == 1); }   /* dst op= [m] */
static inline void x_alu_mr(x64_t *a, int k, int sz, x64_mem m, int src) { x_op_rm(a, sz, 0, (k << 3) | (sz == 1 ? 0 : 1), src, m, sz == 1); }   /* [m] op= src */
static inline void x_alu_imm_tail(x64_t *a, int sz, int32_t imm, int short_form)
{
    if (sz == 1 || short_form) x_b(a, (uint8_t)imm); else if (sz == 2) x_w(a, (uint16_t)imm); else x_d(a, (uint32_t)imm);
}
static inline void x_alu_ri(x64_t *a, int k, int sz, int dst, int32_t imm)
{
    const int sh = sz != 1 && x_fits8(imm);
    x_p66(a, sz); x_rex(a, sz, 0, -1, dst, 0, sz == 1);
    x_b(a, sz == 1 ? 0x80 : sh ? 0x83 : 0x81); x_modrm_rr(a, k, dst);
    x_alu_imm_tail(a, sz, imm, sh);
}
static inline void x_alu_mi(x64_t *a, int k, int sz, x64_mem m, int32_t imm)
{
    const int sh = sz != 1 && x_fits8(imm);
    x_p66(a, sz); x_rex(a, sz, 0, m.index, m.base, 0, 0);
    x_b(a, sz == 1 ? 0x80 : sh ? 0x83 : 0x81); x_modrm_mem(a, k, m);
    x_alu_imm_tail(a, sz, imm, sh);
}
static inline void x_test_rr(x64_t *a, int sz, int r1, int r2) { x_op_rr(a, sz, 0, sz == 1 ? 0x84 : 0x85, r2, r1, sz == 1); }
static inline void x_test_ri(x64_t *a, int sz, int r, int32_t imm)
{
    x_p66(a, sz); x_rex(a, sz, 0, -1, r, 0, sz == 1);
    x_b(a, sz == 1 ? 0xF6 : 0xF7); x_modrm_rr(a, 0, r);
    x_alu_imm_tail(a, sz, imm, 0);
}
static inline void x_test_mi(x64_t *a, int sz, x64_mem m, int32_t imm)
{
    x_p66(a, sz); x_rex(a, sz, 0, m.index, m.base, 0, 0);
    x_b(a, sz == 1 ? 0xF6 : 0xF7); x_modrm_mem(a, 0, m);
    x_alu_imm_tail(a, sz, imm, 0);
}

/* ---- unary: not neg mul imul(1-op) div idiv ---- */
static inline void x_unary_r(x64_t *a, int k, int sz, int r)
{
    x_p66(a, sz); x_rex(a, sz, 0, -1, r, 0, sz == 1);
    x_b(a, sz == 1 ? 0xF6 : 0xF7); x_modrm_rr(a, k, r);
}
static inline void x_unary_m(x64_t *a, int k, int sz, x64_mem m)
{
    x_p66(a, sz); x_rex(a, sz, 0, m.index, m.base, 0, 0);
    x_b(a, sz == 1 ? 0xF6 : 0xF7); x_modrm_mem(a, k, m);
}
static inline void x_inc_r(x64_t *a, int sz, int r) { x_p66(a, sz); x_rex(a, sz, 0, -1, r, 0, sz == 1); x_b(a, sz == 1 ? 0xFE : 0xFF); x_modrm_rr(a, 0, r); }
static inline void x_dec_r(x64_t *a, int sz, int r) { x_p66(a, sz); x_rex(a, sz, 0, -1, r, 0, sz == 1); x_b(a, sz == 1 ? 0xFE : 0xFF); x_modrm_rr(a, 1, r); }

/* ---- shifts/rotates: by imm8 (imm == 1 uses the short D0/D1 form), by CL ---- */
static inline void x_shift_ri(x64_t *a, int k, int sz, int r, int imm)
{
    x_p66(a, sz); x_rex(a, sz, 0, -1, r, 0, sz == 1);
    if (imm == 1) { x_b(a, sz == 1 ? 0xD0 : 0xD1); x_modrm_rr(a, k, r); }
    else { x_b(a, sz == 1 ? 0xC0 : 0xC1); x_modrm_rr(a, k, r); x_b(a, (uint8_t)imm); }
}
static inline void x_shift_cl(x64_t *a, int k, int sz, int r)
{
    x_p66(a, sz); x_rex(a, sz, 0, -1, r, 0, sz == 1);
    x_b(a, sz == 1 ? 0xD2 : 0xD3); x_modrm_rr(a, k, r);
}
static inline void x_rol16_8(x64_t *a, int r) { x_shift_ri(a, X_ROL, 2, r, 8); }

/* ---- imul r, r/m (two operand) and imul r, r/m, imm ---- */
static inline void x_imul_rr(x64_t *a, int sz, int dst, int src) { x_op_rr(a, sz, 1, 0xAF, dst, src, 0); }
static inline void x_imul_rm(x64_t *a, int sz, int dst, x64_mem m) { x_op_rm(a, sz, 1, 0xAF, dst, m, 0); }
static inline void x_imul_rri(x64_t *a, int sz, int dst, int src, int32_t imm)
{
    const int sh = x_fits8(imm);
    x_p66(a, sz); x_rex(a, sz, dst, -1, src, 0, 0);
    x_b(a, sh ? 0x6B : 0x69); x_modrm_rr(a, dst, src);
    x_alu_imm_tail(a, sz == 8 ? 4 : sz, imm, sh);
}

/* ---- lea ---- */
static inline void x_lea(x64_t *a, int sz, int dst, x64_mem m) { x_op_rm(a, sz, 0, 0x8D, dst, m, 0); }

/* ---- bit test: bt/bts/btr/btc r/m, r  and  r/m, imm8 ---- */
static inline void x_bt_rr(x64_t *a, int k, int sz, int rm, int bit)                       /* k: X_BT.. */
{
    static const uint8_t op[8] = { 0, 0, 0, 0, 0xA3, 0xAB, 0xB3, 0xBB };
    x_op_rr(a, sz, 1, op[k], bit, rm, 0);
}
static inline void x_bt_ri(x64_t *a, int k, int sz, int rm, int imm)
{
    x_p66(a, sz); x_rex(a, sz, 0, -1, rm, 0, 0);
    x_b(a, 0x0F); x_b(a, 0xBA); x_modrm_rr(a, k, rm); x_b(a, (uint8_t)imm);
}

/* ---- popcnt (needs the POPCNT cpuid bit: every x86-64 host this runs on has it) ---- */
static inline void x_popcnt_rr(x64_t *a, int sz, int dst, int src) { x_b(a, 0xF3); x_rex(a, sz, dst, -1, src, 0, 0); x_b(a, 0x0F); x_b(a, 0xB8); x_modrm_rr(a, dst, src); }

/* ---- setcc / cmovcc ---- */
static inline void x_setcc(x64_t *a, int cc, int r) { x_rex(a, 1, 0, -1, r, 0, 1); x_b(a, 0x0F); x_b(a, (uint8_t)(0x90 | cc)); x_modrm_rr(a, 0, r); }
static inline void x_setcc_m(x64_t *a, int cc, x64_mem m) { x_rex(a, 1, 0, m.index, m.base, 0, 0); x_b(a, 0x0F); x_b(a, (uint8_t)(0x90 | cc)); x_modrm_mem(a, 0, m); }
static inline void x_cmov_rr(x64_t *a, int cc, int sz, int dst, int src) { x_op_rr(a, sz, 1, 0x40 | cc, dst, src, 0); }

/* ---- sign extension of the accumulator ---- */
static inline void x_cbw(x64_t *a) { x_b(a, 0x66); x_b(a, 0x98); }          /* ax = sext(al) */
static inline void x_cwde(x64_t *a) { x_b(a, 0x98); }                       /* eax = sext(ax) */
static inline void x_cdq(x64_t *a) { x_b(a, 0x99); }                        /* edx:eax = sext(eax) */

/* mov byte [m], ah (needs a base register below r8 and no index: no REX prefix, or AH would be SPL) */
static inline void x_mov_m_ah(x64_t *a, x64_mem m) { x_b(a, 0x88); x_modrm_mem(a, 4, m); }

/* ---- flags transfer ---- */
static inline void x_lahf(x64_t *a) { x_b(a, 0x9F); }
static inline void x_sahf(x64_t *a) { x_b(a, 0x9E); }
static inline void x_pushfq(x64_t *a) { x_b(a, 0x9C); }
static inline void x_popfq(x64_t *a) { x_b(a, 0x9D); }
static inline void x_cmc(x64_t *a) { x_b(a, 0xF5); }
static inline void x_stc(x64_t *a) { x_b(a, 0xF9); }
static inline void x_clc(x64_t *a) { x_b(a, 0xF8); }

/* ---- stack, calls, jumps ---- */
static inline void x_push_r(x64_t *a, int r) { if (r & 8) x_b(a, 0x41); x_b(a, (uint8_t)(0x50 | (r & 7))); }
static inline void x_pop_r(x64_t *a, int r) { if (r & 8) x_b(a, 0x41); x_b(a, (uint8_t)(0x58 | (r & 7))); }
static inline void x_ret(x64_t *a) { x_b(a, 0xC3); }
static inline void x_ud2(x64_t *a) { x_b(a, 0x0F); x_b(a, 0x0B); }
static inline void x_int3(x64_t *a) { x_b(a, 0xCC); }
static inline void x_call_m(x64_t *a, x64_mem m) { x_rex(a, 4, 0, m.index, m.base, 0, 0); x_b(a, 0xFF); x_modrm_mem(a, 2, m); }   /* call [m] */
static inline void x_call_r(x64_t *a, int r) { x_rex(a, 4, 0, -1, r, 0, 0); x_b(a, 0xFF); x_modrm_rr(a, 2, r); }
static inline void x_jmp_m(x64_t *a, x64_mem m) { x_rex(a, 4, 0, m.index, m.base, 0, 0); x_b(a, 0xFF); x_modrm_mem(a, 4, m); }     /* jmp [m] */
static inline void x_jmp_r(x64_t *a, int r) { x_rex(a, 4, 0, -1, r, 0, 0); x_b(a, 0xFF); x_modrm_rr(a, 4, r); }
static inline void x_nop(x64_t *a, int n)
{
    static const uint8_t nops[9][9] = { {0}, {0x90}, {0x66, 0x90}, {0x0F, 0x1F, 0x00}, {0x0F, 0x1F, 0x40, 0x00}, {0x0F, 0x1F, 0x44, 0x00, 0x00},
        {0x66, 0x0F, 0x1F, 0x44, 0x00, 0x00}, {0x0F, 0x1F, 0x80, 0, 0, 0, 0}, {0x0F, 0x1F, 0x84, 0, 0, 0, 0, 0} };
    while (n > 0) { int k = n > 8 ? 8 : n; for (int i = 0; i < k; i++) x_b(a, nops[k][i]); n -= k; }
}

/* rel32 jumps to an absolute target (the target must be within +-2 GB of the code: the JIT buffer is one mmap) */
static inline void x_jmp_abs(x64_t *a, const uint8_t *target) { x_b(a, 0xE9); x_d(a, (uint32_t)(int32_t)(target - (a->p + 4))); }
static inline void x_jcc_abs(x64_t *a, int cc, const uint8_t *target) { x_b(a, 0x0F); x_b(a, (uint8_t)(0x80 | cc)); x_d(a, (uint32_t)(int32_t)(target - (a->p + 4))); }
static inline void x_call_abs(x64_t *a, const uint8_t *target) { x_b(a, 0xE8); x_d(a, (uint32_t)(int32_t)(target - (a->p + 4))); }
/* patch the rel32 that ends at `end` (a pointer just past the 4 bytes) to point at target */
static inline void x_patch_rel32(uint8_t *end, const uint8_t *target) { int32_t r = (int32_t)(target - end); memcpy(end - 4, &r, 4); }

/* ---- labels: forward jumps get a fixup; rel8 and rel32 forms ---- */
#define X_MAXFIX 64
typedef struct {
    uint8_t *at;                       /* bound position, or NULL */
    struct { uint8_t *end; uint8_t is8; } fix[X_MAXFIX];   /* pending forward references: the byte just past the displacement */
    int nfix;
} x64_label;

static inline void x_label_init(x64_label *l) { l->at = 0; l->nfix = 0; }
static inline void x_label_bind(x64_t *a, x64_label *l)
{
    l->at = a->p;
    for (int i = 0; i < l->nfix; i++) {
        long d = (long)(l->at - l->fix[i].end);
        if (l->fix[i].is8) {
            if (d < -128 || d > 127) { a->overflow = 1; continue; }          /* a rel8 reach error: caught by the caller's overflow check */
            *(l->fix[i].end - 1) = (uint8_t)(int8_t)d;
        } else {
            int32_t d32 = (int32_t)d; memcpy(l->fix[i].end - 4, &d32, 4);
        }
    }
    l->nfix = 0;
}
static inline void x_label_ref(x64_t *a, x64_label *l, int is8)
{
    if (l->at) {                                                              /* backward */
        long d = (long)(l->at - (a->p + (is8 ? 1 : 4)));
        if (is8) { if (d < -128) a->overflow = 1; x_b(a, (uint8_t)(int8_t)d); } else x_d(a, (uint32_t)(int32_t)d);
        return;
    }
    if (l->nfix >= X_MAXFIX) { a->overflow = 1; return; }
    if (is8) x_b(a, 0); else x_d(a, 0);
    l->fix[l->nfix].end = a->p; l->fix[l->nfix].is8 = (uint8_t)is8; l->nfix++;
}
static inline void x_jmp_l(x64_t *a, x64_label *l, int is8) { x_b(a, is8 ? 0xEB : 0xE9); x_label_ref(a, l, is8); }
static inline void x_jcc_l(x64_t *a, int cc, x64_label *l, int is8)
{
    if (is8) x_b(a, (uint8_t)(0x70 | cc)); else { x_b(a, 0x0F); x_b(a, (uint8_t)(0x80 | cc)); }
    x_label_ref(a, l, is8);
}

#ifdef __cplusplus
}
#endif
#endif /* X64_EMIT_H */
