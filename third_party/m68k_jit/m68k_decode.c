/* m68k_decode.c: 68k basic-block decoder and intra-block flag liveness for the shared JIT (see m68k_jit.h for the IR).
 * Pure C11; depends only on m68k_jit.h. Anything this file does not translate becomes IR_FALLBACK (the host interpreter runs it), so the
 * rule for every instruction here is: decode it only if the emitter's semantics are certain; otherwise fall back. Illegal combinations of
 * addressing modes fall back too (the host raises the exception). */
#include <string.h>
#include "m68k_jit.h"

static inline int32_t sext8(uint32_t v)  { return (int32_t)(int8_t)(uint8_t)v; }
static inline int32_t sext16(uint32_t v) { return (int32_t)(int16_t)(uint16_t)v; }

/* ---- code fetch: only the flat windows; a fetch outside them fails (the block ends with a fallback at that pc) ---- */
typedef struct { const m68k_jit_state_t *st; uint32_t pc; int ok; } cur_t;

static int code16(const m68k_jit_state_t *st, uint32_t addr, uint32_t *out)
{
    addr &= st->addr_mask;
    for (int i = 0; i < M68K_JIT_NWIN; i++) {
        const m68k_jit_win_t *w = &st->win[i];
        uint32_t off = addr - w->base;
        if (w->size && off < w->size && off + 1 < w->size) {
            *out = (uint32_t)w->ptr[off] << 8 | w->ptr[off + 1];
            return 1;
        }
    }
    return 0;
}
static uint32_t next16(cur_t *c)
{
    uint32_t v = 0;
    if (!code16(c->st, c->pc, &v)) { c->ok = 0; return 0; }
    c->pc += 2;
    return v;
}
static uint32_t next32(cur_t *c) { uint32_t hi = next16(c); uint32_t lo = next16(c); return hi << 16 | lo; }

/* ---- effective addresses ---- */
enum { CL_ANY, CL_DATA, CL_ALTER, CL_MEMALT, CL_CTRL, CL_CTRLALT_MEM };
static int ea_class_ok(unsigned mode, unsigned reg, int cl, unsigned sz)
{
    switch (cl) {
    case CL_ANY:    return mode <= 6 ? (mode != 1 || sz != 1) : reg <= 4;
    case CL_DATA:   return mode != 1 && (mode <= 6 || reg <= 4);
    case CL_ALTER:  return mode == 0 || (mode >= 2 && mode <= 6) || (mode == 7 && reg <= 1);
    case CL_MEMALT: return (mode >= 2 && mode <= 6) || (mode == 7 && reg <= 1);
    case CL_CTRL:   return mode == 2 || mode == 5 || mode == 6 || (mode == 7 && reg <= 3);
    default:        return 0;
    }
}

/* Decode the EA (mode, reg) of an operand of size sz, reading its extension words from c. Returns 0 if unsupported (fallback). */
static int decode_ea(cur_t *c, unsigned mode, unsigned reg, unsigned sz, m68k_ea_t *e)
{
    memset(e, 0, sizeof *e);
    e->idx = 0xff;
    e->reg = (uint8_t)reg;
    switch (mode) {
    case 0: e->mode = EA_DN; return 1;
    case 1: e->mode = EA_AN; return 1;
    case 2: e->mode = EA_IND; return 1;
    case 3: e->mode = EA_PI; return 1;
    case 4: e->mode = EA_PD; return 1;
    case 5: e->mode = EA_D16; e->disp = sext16(next16(c)); return c->ok;
    case 6: {
        uint32_t ext = next16(c);
        if (!c->ok) return 0;
        if (c->st->mode68000) {                       /* 68000: bits 8-10 are ignored (no scale, no full format) */
            e->scale = 0;
        } else {
            if (ext & 0x100) return 0;                /* 68020 full-format extension word: the host interpreter */
            e->scale = (uint8_t)((ext >> 9) & 3);
        }
        e->mode = EA_D8IX;
        e->idx = (uint8_t)(ext >> 12);                /* bit 15 = An, bits 14-12 = number: 0..15 */
        e->idx_long = (ext >> 11) & 1;
        e->disp = sext8(ext);
        return 1;
    }
    default: break;
    }
    switch (reg) {
    case 0: e->mode = EA_ABS; e->disp = sext16(next16(c)); return c->ok;
    case 1: e->mode = EA_ABS; e->disp = (int32_t)next32(c); return c->ok;
    case 2: { uint32_t base = c->pc; int32_t d = sext16(next16(c)); e->mode = EA_ABS; e->disp = (int32_t)(base + (uint32_t)d); return c->ok; }
    case 3: {
        uint32_t base = c->pc, ext = next16(c);
        if (!c->ok) return 0;
        if (c->st->mode68000) e->scale = 0;
        else { if (ext & 0x100) return 0; e->scale = (uint8_t)((ext >> 9) & 3); }
        e->mode = EA_PCIX;
        e->idx = (uint8_t)(ext >> 12);
        e->idx_long = (ext >> 11) & 1;
        e->disp = (int32_t)(base + (uint32_t)sext8(ext));      /* PC base and the 8-bit displacement fold into one constant */
        return 1;
    }
    case 4:
        e->mode = EA_IMM;
        if (sz == 1) e->disp = (int32_t)(next16(c) & 0xff);
        else if (sz == 2) e->disp = (int32_t)next16(c);
        else e->disp = (int32_t)next32(c);
        return c->ok;
    default: return 0;
    }
}

static void set_ea_dn(m68k_ea_t *e, unsigned r) { memset(e, 0, sizeof *e); e->mode = EA_DN; e->reg = (uint8_t)r; e->idx = 0xff; }
static void set_ea_an(m68k_ea_t *e, unsigned r) { memset(e, 0, sizeof *e); e->mode = EA_AN; e->reg = (uint8_t)r; e->idx = 0xff; }
static void set_ea_imm(m68k_ea_t *e, uint32_t v) { memset(e, 0, sizeof *e); e->mode = EA_IMM; e->disp = (int32_t)v; e->idx = 0xff; }

static unsigned size_of(unsigned bits) { return bits == 0 ? 1 : bits == 1 ? 2 : 4; }

/* ---- the opcode map ---- */
/* Fills `in` (op, sz, cc, subop, src, dst, target, imm) and advances c->pc over the extension words. Returns 1 if translated, 0 for IR_FALLBACK. */
static int decode_one(cur_t *c, uint32_t op, m68k_ir_insn_t *in)
{
    const unsigned mode = (op >> 3) & 7, reg = op & 7, rn = (op >> 9) & 7;
    const int m68000 = c->st->mode68000;
    (void)m68000;
    in->src.idx = in->dst.idx = 0xff;

    switch (op >> 12) {
    case 0: {
        if (op & 0x100) {                                                  /* dynamic bit operation (mode 1 = MOVEP) */
            const unsigned ss = (op >> 6) & 3;
            if (mode == 1) return 0;
            if (ss == 0) { if (!ea_class_ok(mode, reg, CL_DATA, 1)) return 0; }
            else if (!ea_class_ok(mode, reg, CL_ALTER, 1)) return 0;
            in->op = IR_BIT; in->subop = (uint8_t)ss; in->sz = mode == 0 ? 4 : 1;
            set_ea_dn(&in->src, rn);
            return decode_ea(c, mode, reg, in->sz, &in->dst);
        }
        if ((op & 0xff00) == 0x0800) {                                     /* static bit operation */
            const unsigned ss = (op >> 6) & 3;
            if (ss == 0) { if (!ea_class_ok(mode, reg, CL_DATA, 1) || (mode == 7 && reg == 4)) return 0; }
            else if (!ea_class_ok(mode, reg, CL_ALTER, 1)) return 0;
            in->op = IR_BIT; in->subop = (uint8_t)ss; in->sz = mode == 0 ? 4 : 1;
            uint32_t bit = next16(c) & (mode == 0 ? 31u : 7u);
            set_ea_imm(&in->src, bit);
            return decode_ea(c, mode, reg, in->sz, &in->dst);
        }
        const unsigned sub = (op >> 9) & 7, szb = (op >> 6) & 3;
        if (szb == 3 || sub == 4 || sub == 7) return 0;                    /* 68020 CMP2/CHK2/CAS, MOVES, static bit ops handled above */
        if (mode == 7 && reg == 4) {                                       /* ORI/ANDI/EORI to CCR / SR */
            if (!c->st->fast_sys || !m68000) return 0;
            if ((sub != 0 && sub != 1 && sub != 5) || (szb != 0 && szb != 1)) return 0;
            in->op = szb == 0 ? IR_CCR_OP : IR_SR_OP;
            in->sz = 2;
            in->subop = (uint8_t)(sub == 0 ? 1 : sub == 1 ? 2 : 3);
            uint32_t imm = next16(c);
            set_ea_imm(&in->src, szb == 0 ? (imm & 0xffu) : imm);
            return c->ok;
        }
        if (sub == 6 ? !(mode == 0 || ea_class_ok(mode, reg, CL_ALTER, 1)) : !ea_class_ok(mode, reg, CL_ALTER, 1)) return 0;
        static const uint8_t opmap[8] = { IR_OR, IR_AND, IR_SUB, IR_ADD, 0, IR_EOR, IR_CMP, 0 };
        in->op = opmap[sub]; in->sz = (uint8_t)size_of(szb);
        {
            uint32_t imm = in->sz == 1 ? (next16(c) & 0xff) : in->sz == 2 ? next16(c) : next32(c);
            set_ea_imm(&in->src, imm);
        }
        return decode_ea(c, mode, reg, in->sz, &in->dst);
    }
    case 1: case 2: case 3: {                                              /* MOVE / MOVEA */
        const unsigned sz = (op >> 12) == 1 ? 1 : (op >> 12) == 2 ? 4 : 2;
        const unsigned dmode = (op >> 6) & 7, dreg = rn;
        if (!ea_class_ok(mode, reg, CL_ANY, sz)) return 0;
        in->sz = (uint8_t)sz;
        if (dmode == 1) {                                                  /* MOVEA */
            if (sz == 1) return 0;
            in->op = IR_MOVEA;
            if (!decode_ea(c, mode, reg, sz, &in->src)) return 0;
            set_ea_an(&in->dst, dreg);
            return 1;
        }
        if (!ea_class_ok(dmode, dreg, CL_ALTER, sz)) return 0;
        in->op = IR_MOVE;
        if (!decode_ea(c, mode, reg, sz, &in->src)) return 0;
        return decode_ea(c, dmode, dreg, sz, &in->dst);
    }
    case 4: {
        if ((op & 0xf1c0) == 0x41c0) {                                     /* LEA */
            if (!ea_class_ok(mode, reg, CL_CTRL, 4)) return 0;
            in->op = IR_LEA; in->sz = 4;
            if (!decode_ea(c, mode, reg, 4, &in->src)) return 0;
            set_ea_an(&in->dst, rn);
            return 1;
        }
        if ((op & 0xf1c0) == 0x4180 || (op & 0xf1c0) == 0x4100) return 0;  /* CHK */
        const unsigned szb = (op >> 6) & 3;
        switch ((op >> 8) & 0xf) {
        case 0x0:                                                          /* NEGX (fall back); MOVE from SR (szb == 3) */
            if (szb == 3 && c->st->fast_sys && m68000 && ea_class_ok(mode, reg, CL_ALTER, 2)) {
                in->op = IR_MOVE_FROM_SR; in->sz = 2;
                return decode_ea(c, mode, reg, 2, &in->dst);
            }
            return 0;
        case 0x2: case 0x4: case 0x6: {                                    /* CLR NEG NOT (sizes 0-2); MOVE to CCR/SR (szb == 3) */
            if (szb == 3) {
                unsigned grp = (op >> 8) & 0xf;
                if (c->st->fast_sys && m68000 && (grp == 4 || grp == 6) && ea_class_ok(mode, reg, CL_DATA, 2)) {
                    in->op = grp == 4 ? IR_CCR_OP : IR_SR_OP;
                    in->sz = 2; in->subop = 0;
                    return decode_ea(c, mode, reg, 2, &in->src);
                }
                return 0;
            }
            if (!ea_class_ok(mode, reg, CL_ALTER, 1)) return 0;
            in->op = ((op >> 8) & 0xf) == 2 ? IR_CLR : ((op >> 8) & 0xf) == 4 ? IR_NEG : IR_NOT;
            in->sz = (uint8_t)size_of(szb);
            return decode_ea(c, mode, reg, in->sz, &in->dst);
        }
        case 0xa:                                                          /* TST; TAS (Dn or alterable memory; ILLEGAL and the rest fall back) */
            if (szb == 3) {
                if (!ea_class_ok(mode, reg, CL_ALTER, 1)) return 0;        /* An is not alterable here: 0x4ac8+ falls back */
                in->op = IR_TAS; in->sz = 1;
                return decode_ea(c, mode, reg, 1, &in->dst);
            }
            if (!ea_class_ok(mode, reg, CL_ALTER, 1)) return 0;
            in->op = IR_TST; in->sz = (uint8_t)size_of(szb);
            return decode_ea(c, mode, reg, in->sz, &in->dst);
        case 0x8:
            if ((op & 0xfff8) == 0x4840) { in->op = IR_SWAP; in->sz = 4; set_ea_dn(&in->dst, reg); return 1; }
            if ((op & 0xffc0) == 0x4840) {                                  /* PEA */
                if (!ea_class_ok(mode, reg, CL_CTRL, 4)) return 0;
                in->op = IR_PEA; in->sz = 4;
                return decode_ea(c, mode, reg, 4, &in->src);
            }
            if ((op & 0xfff8) == 0x4880) { in->op = IR_EXT; in->sz = 2; set_ea_dn(&in->dst, reg); return 1; }
            if ((op & 0xfff8) == 0x48c0) { in->op = IR_EXT; in->sz = 4; set_ea_dn(&in->dst, reg); return 1; }
            if ((op & 0xff80) == 0x4880) {                                  /* MOVEM registers to memory */
                const unsigned l = (op >> 6) & 1;
                if (!(mode == 4 || ea_class_ok(mode, reg, CL_MEMALT, 4)) || mode == 3) return 0;
                if (mode == 7 && reg > 1) return 0;
                in->op = IR_MOVEM; in->sz = l ? 4 : 2; in->subop = 0;
                in->imm = next16(c);
                return decode_ea(c, mode, reg, in->sz, &in->dst);
            }
            return 0;
        case 0xc:
            if ((op & 0xff80) == 0x4c80) {                                  /* MOVEM memory to registers */
                const unsigned l = (op >> 6) & 1;
                if (!(mode == 3 || mode == 2 || mode == 5 || mode == 6 || (mode == 7 && reg <= 3))) return 0;
                in->op = IR_MOVEM; in->sz = l ? 4 : 2; in->subop = 1;
                in->imm = next16(c);
                return decode_ea(c, mode, reg, in->sz, &in->src);
            }
            return 0;                                                       /* MULS.L / DIVS.L (68020) */
        case 0xe:
            if (op == 0x4e71) { in->op = IR_NOP; return 1; }
            if (op == 0x4e73 && c->st->fast_sys && m68000) { in->op = IR_RTE; return 1; }
            if (op == 0x4e75) { in->op = IR_RTS; return 1; }
            if ((op & 0xfff8) == 0x4e50) {                                  /* LINK.W */
                in->op = IR_LINK; in->sz = 4; in->src.mode = EA_AN; in->src.reg = (uint8_t)reg;
                in->dst.mode = EA_IMM; in->dst.disp = sext16(next16(c));
                return c->ok;
            }
            if ((op & 0xfff8) == 0x4e58) { in->op = IR_UNLK; in->sz = 4; in->src.mode = EA_AN; in->src.reg = (uint8_t)reg; return 1; }
            if ((op & 0xffc0) == 0x4e80 || (op & 0xffc0) == 0x4ec0) {       /* JSR / JMP */
                if (!ea_class_ok(mode, reg, CL_CTRL, 4)) return 0;
                in->op = (op & 0x40) ? IR_JMP : IR_JSR; in->sz = 4;
                if (!decode_ea(c, mode, reg, 4, &in->src)) return 0;
                if (in->src.mode == EA_ABS) in->target = (uint32_t)in->src.disp & c->st->addr_mask;
                return 1;
            }
            return 0;                                                       /* TRAP, RTE, STOP, RESET, MOVEC, MOVE USP, RTR, RTD, TRAPV */
        default: return 0;                                                  /* NEGX, MOVE from SR, NBCD, MOVE to CCR/SR, LINK.L, EXTB, ... */
        }
    }
    case 5: {
        const unsigned szb = (op >> 6) & 3;
        if (szb == 3) {
            const unsigned cc = (op >> 8) & 0xf;
            if (mode == 1) {                                               /* DBcc */
                uint32_t base = c->pc;
                in->op = IR_DBCC; in->cc = (uint8_t)cc; in->sz = 2;
                set_ea_dn(&in->dst, reg);
                in->target = (base + (uint32_t)sext16(next16(c))) & c->st->addr_mask;
                return c->ok;
            }
            if (mode == 7 && reg >= 2) return 0;                           /* TRAPcc */
            if (!ea_class_ok(mode, reg, CL_ALTER, 1)) return 0;
            in->op = IR_SCC; in->cc = (uint8_t)cc; in->sz = 1;
            return decode_ea(c, mode, reg, 1, &in->dst);
        }
        in->sz = (uint8_t)size_of(szb);
        unsigned q = (op >> 9) & 7; if (!q) q = 8;
        set_ea_imm(&in->src, q);
        if (mode == 1) {                                                   /* ADDQ/SUBQ to An: the whole register, no flags */
            if (in->sz == 1) return 0;
            in->op = (op & 0x100) ? IR_SUBA : IR_ADDA; in->sz = 4;
            set_ea_an(&in->dst, reg);
            return 1;
        }
        if (!ea_class_ok(mode, reg, CL_ALTER, 1)) return 0;
        in->op = (op & 0x100) ? IR_SUB : IR_ADD;
        return decode_ea(c, mode, reg, in->sz, &in->dst);
    }
    case 6: {
        const unsigned cc = (op >> 8) & 0xf;
        uint32_t base = c->pc, disp = op & 0xff, d;
        if (disp == 0) d = (uint32_t)sext16(next16(c));
        else if (disp == 0xff) { if (!m68000) return 0; d = (uint32_t)sext8(disp); }   /* 68020 32-bit displacement: the host interpreter */
        else d = (uint32_t)sext8(disp);
        if (!c->ok) return 0;
        in->target = (base + d) & c->st->addr_mask;
        in->sz = disp == 0 ? 2 : 1;
        in->cc = (uint8_t)cc;
        in->op = cc == 0 ? IR_BRA : cc == 1 ? IR_BSR : IR_BCC;
        return 1;
    }
    case 7:
        if (op & 0x100) return 0;
        in->op = IR_MOVEQ; in->sz = 4;
        set_ea_imm(&in->src, (uint32_t)sext8(op & 0xff));
        set_ea_dn(&in->dst, rn);
        return 1;
    case 8: case 9: case 0xb: case 0xc: case 0xd: {
        const unsigned g = op >> 12, opm = (op >> 6) & 7;
        const unsigned szb = opm & 3;
        if (g == 0x8) {                                                    /* OR; DIVU/DIVS/SBCD/PACK/UNPK fall back */
            if (opm == 3 || opm == 7) return 0;
            if (opm >= 4 && mode <= 1) return 0;
        } else if (g == 0xc) {                                             /* AND, MULU/MULS, EXG; ABCD falls back */
            if (opm == 3 || opm == 7) {                                    /* MULU.W / MULS.W */
                if (!ea_class_ok(mode, reg, CL_DATA, 2)) return 0;
                in->op = IR_MUL; in->sz = 2; in->subop = opm == 7 ? 1 : 0;
                if (!decode_ea(c, mode, reg, 2, &in->src)) return 0;
                set_ea_dn(&in->dst, rn);
                return 1;
            }
            if (opm >= 4 && mode <= 1) {
                const unsigned em = (op >> 3) & 0x1f;
                if (opm == 5 && (em == 0x08 || em == 0x09)) {              /* EXG Dx,Dy / Ax,Ay */
                    in->op = IR_EXG; in->sz = 4;
                    in->src.mode = em == 0x08 ? EA_DN : EA_AN; in->src.reg = (uint8_t)rn;
                    in->dst = in->src; in->dst.reg = (uint8_t)reg;
                    return 1;
                }
                if (opm == 6 && em == 0x11) {                              /* EXG Dx,Ay */
                    in->op = IR_EXG; in->sz = 4;
                    in->src.mode = EA_DN; in->src.reg = (uint8_t)rn;
                    in->dst.mode = EA_AN; in->dst.reg = (uint8_t)reg;
                    return 1;
                }
                return 0;
            }
        } else if (g == 0xb) {                                             /* CMP / CMPA / EOR; CMPM falls back */
            if (opm >= 4 && opm <= 6 && mode == 1) return 0;
        } else {                                                           /* ADD / SUB: ADDX/SUBX fall back */
            if (opm >= 4 && opm <= 6 && mode <= 1) return 0;
        }
        /* ADDA/SUBA/CMPA */
        if ((g == 9 || g == 0xb || g == 0xd) && (opm == 3 || opm == 7)) {
            const unsigned sz = opm == 3 ? 2 : 4;
            if (!ea_class_ok(mode, reg, CL_ANY, sz)) return 0;
            in->op = g == 9 ? IR_SUBA : g == 0xb ? IR_CMPA : IR_ADDA; in->sz = (uint8_t)sz;
            if (!decode_ea(c, mode, reg, sz, &in->src)) return 0;
            set_ea_an(&in->dst, rn);
            return 1;
        }
        if (szb == 3) return 0;
        in->sz = (uint8_t)size_of(szb);
        if (opm < 3) {                                                     /* <ea>,Dn */
            if (g == 0xb) { if (!ea_class_ok(mode, reg, CL_ANY, in->sz)) return 0; }
            else if (g == 0x8 || g == 0xc) { if (!ea_class_ok(mode, reg, CL_DATA, in->sz)) return 0; }
            else if (!ea_class_ok(mode, reg, CL_ANY, in->sz)) return 0;
            in->op = g == 8 ? IR_OR : g == 9 ? IR_SUB : g == 0xb ? IR_CMP : g == 0xc ? IR_AND : IR_ADD;
            if (!decode_ea(c, mode, reg, in->sz, &in->src)) return 0;
            set_ea_dn(&in->dst, rn);
            return 1;
        }
        /* Dn,<ea> (opm 4-6): EOR may name Dn; the others need alterable memory */
        if (g == 0xb) { if (!ea_class_ok(mode, reg, CL_ALTER, in->sz)) return 0; }
        else if (!ea_class_ok(mode, reg, CL_MEMALT, in->sz)) return 0;
        in->op = g == 8 ? IR_OR : g == 9 ? IR_SUB : g == 0xb ? IR_EOR : g == 0xc ? IR_AND : IR_ADD;
        set_ea_dn(&in->src, rn);
        return decode_ea(c, mode, reg, in->sz, &in->dst);
    }
    case 0xe: {
        const unsigned szb = (op >> 6) & 3;
        if (szb == 3) {                                                    /* memory shift/rotate: word, count 1 */
            if ((op & 0x0800)) return 0;                                   /* 68020 bit-field instructions */
            const unsigned kind = (op >> 9) & 3, left = (op >> 8) & 1;
            if (!ea_class_ok(mode, reg, CL_MEMALT, 2)) return 0;
            in->op = IR_SHIFT; in->sz = 2; in->subop = SHIFT_SUBOP(kind, left, 0);
            set_ea_imm(&in->src, 1);
            return decode_ea(c, mode, reg, 2, &in->dst);
        }
        const unsigned kind = (op >> 3) & 3, left = (op >> 8) & 1, regcount = (op >> 5) & 1;
        in->op = IR_SHIFT; in->sz = (uint8_t)size_of(szb); in->subop = SHIFT_SUBOP(kind, left, regcount);
        if (regcount) set_ea_dn(&in->src, rn);
        else { unsigned n = rn ? rn : 8; set_ea_imm(&in->src, n); }
        set_ea_dn(&in->dst, reg);
        return 1;
    }
    case 0xa:
        if (c->st->fast_sys && m68000) {
            const uint32_t t2 = c->st->tier2_flags;
            if ((t2 & (M68K_JIT_T2_HLE_BLOCKMV | M68K_JIT_T2_FAST_SMC)) && (op == 0xA02Eu || op == 0xA22Eu)) return 0;
            if ((t2 & M68K_JIT_T2_FAST_SMC) && (op == 0xA9F0u || op == 0xA9F1u || op == 0xA047u || op == 0xA247u || op == 0xA647u)) return 0;
            if ((t2 & M68K_JIT_T2_IDLE_HOOK) && (op == 0xA970u || op == 0xA971u || op == 0xA860u)) return 0;
            in->op = IR_LINEA;
            return 1;
        }
        return 0;
    default:                                                               /* line F */
        return 0;
    }
}

static int insn_writes_mem(const m68k_ir_insn_t *in)
{
    if (in->op == IR_PEA) return 1;
    if (in->op == IR_CMP || in->op == IR_CMPA || in->op == IR_TST || in->op == IR_LEA ||
        in->op == IR_BCC || in->op == IR_BRA || in->op == IR_RTS || in->op == IR_NOP) return 0;
    if (in->op == IR_BIT && in->subop == 0) return 0;
    return in->dst.mode != EA_DN && in->dst.mode != EA_AN && in->dst.mode != EA_IMM;
}

static int ea_uses_a7(const m68k_ea_t *ea)
{
    if ((ea->mode == EA_AN || ea->mode == EA_IND || ea->mode == EA_PI || ea->mode == EA_PD || ea->mode == EA_D16 || ea->mode == EA_D8IX) && ea->reg == 7) return 1;
    if ((ea->mode == EA_D8IX || ea->mode == EA_PCIX) && ea->idx == 15) return 1;
    return 0;
}

static int ea_modifies_a7(const m68k_ea_t *ea, int is_dst_wr)
{
    if ((ea->mode == EA_PI || ea->mode == EA_PD) && ea->reg == 7) return 1;
    if (is_dst_wr && ea->mode == EA_AN && ea->reg == 7) return 1;
    return 0;
}

int m68k_decode_block(const m68k_jit_state_t *st, uint32_t pc, m68k_ir_insn_t *blk, int max_insn)
{
    int n = 0, follows = 0;
    pc &= st->addr_mask;
    while (n < max_insn) {
        m68k_ir_insn_t *in = &blk[n];
        memset(in, 0, sizeof *in);
        in->pc = pc;
        cur_t c = { st, pc, 1 };
        uint32_t op = next16(&c);
        int ok = c.ok;
        if (ok) {
            in->opcode = (uint16_t)op;
            in->base_cycles = st->cyc_base[op];
            ok = decode_one(&c, op, in) && c.ok;
            if (ok) {                                                      /* the alternate-path cost */
                int32_t alt = in->base_cycles;
                if (st->cyc_alt) alt = st->cyc_alt[op];
                else if (in->op == IR_BCC) alt += in->sz == 2 ? st->cyc_bcc_notake_w : st->cyc_bcc_notake_b;
                else if (in->op == IR_SCC && in->dst.mode == EA_DN) alt += st->cyc_scc_true;
                in->alt_cycles = (uint16_t)alt;
            }
        }
        if (!ok) {                                                         /* the host interpreter runs this instruction */
            const uint16_t oc = in->opcode, bc = in->base_cycles;
            memset(in, 0, sizeof *in);
            in->op = IR_FALLBACK; in->pc = pc; in->next_pc = pc; in->opcode = oc; in->base_cycles = bc;
            n++;
            break;
        }
        in->next_pc = c.pc & st->addr_mask;
        n++;
        pc = in->next_pc;
        if ((in->op == IR_BRA || (in->op == IR_JMP && in->src.mode == EA_ABS)) && n < max_insn && follows < 3 && !(in->target & 1)) {
            int seen = 0;
            for (int k = 0; k < n; k++) if (blk[k].pc == in->target) { seen = 1; break; }
            uint32_t probe = 0;
            if (!seen && code16(st, in->target, &probe)) {
                in->subop = 1;                                             /* inlined unconditional jump: continue decoding at target */
                pc = in->target;
                follows++;
                continue;
            }
        }
        /* Leaf-only BSR / constant JSR inlining: peek callee and inline ONLY if it reaches RTS cleanly within 14 insns without MOVEM/LINK/calls */
        if ((in->op == IR_BSR || (in->op == IR_JSR && in->src.mode == EA_ABS)) && n + 1 < max_insn && follows < 3 && !(in->target & 1)) {
            m68k_ir_insn_t sub[16];
            int sn = 0, sfollows = 0, found_rts = 0;
            int stack_pure = 1, sp_off = 0, min_sp_off = 0;
            int max_sub = max_insn - n;
            if (max_sub > 14) max_sub = 14;
            uint32_t spc = in->target;
            while (sn < max_sub) {
                int seen = 0;
                for (int k = 0; k < n; k++) if (blk[k].pc == spc) { seen = 1; break; }
                for (int k = 0; k < sn && !seen; k++) if (sub[k].pc == spc) { seen = 1; break; }
                if (seen || (spc & 1)) break;
                m68k_ir_insn_t *si = &sub[sn];
                memset(si, 0, sizeof *si);
                si->pc = spc;
                cur_t sc = { st, spc, 1 };
                uint32_t sop = next16(&sc);
                int sok = sc.ok;
                if (sok) {
                    si->opcode = (uint16_t)sop;
                    si->base_cycles = st->cyc_base[sop];
                    sok = decode_one(&sc, sop, si) && sc.ok;
                    if (sok) {
                        int32_t salt = si->base_cycles;
                        if (st->cyc_alt) salt = st->cyc_alt[sop];
                        else if (si->op == IR_BCC) salt += si->sz == 2 ? st->cyc_bcc_notake_w : st->cyc_bcc_notake_b;
                        else if (si->op == IR_SCC && si->dst.mode == EA_DN) salt += st->cyc_scc_true;
                        si->alt_cycles = (uint16_t)salt;
                    }
                }
                if (!sok) break;
                si->next_pc = sc.pc & st->addr_mask;
                if (si->op == IR_MOVEM || si->op == IR_LINK || si->op == IR_UNLK || si->op == IR_LINEA ||
                    si->op == IR_RTE || si->op == IR_SR_OP || si->op == IR_TAS || si->op == IR_BSR ||
                    si->op == IR_JSR || si->op == IR_DBCC || si->op == IR_FALLBACK ||
                    (si->op == IR_JMP && si->src.mode != EA_ABS)) break;
                if (si->op == IR_RTS) {
                    sn++;
                    found_rts = 1;
                    break;
                }
                /* Track whether the callee strictly preserves [A7_at_bsr] (only balanced pushes/pops below A7_at_bsr, zero other writes) */
                if (stack_pure) {
                    if ((si->op == IR_MOVE || si->op == IR_PEA) &&
                        ((si->op == IR_PEA && !ea_uses_a7(&si->src)) ||
                         (si->op == IR_MOVE && si->dst.mode == EA_PD && si->dst.reg == 7 && !ea_uses_a7(&si->src)))) {
                        int inc = (si->op == IR_PEA) ? 4 : (si->sz == 1 ? 2 : (int)si->sz);
                        sp_off -= inc;
                        if (sp_off < min_sp_off) min_sp_off = sp_off;
                    } else if ((si->op == IR_MOVE || si->op == IR_MOVEA) &&
                               si->src.mode == EA_PI && si->src.reg == 7 &&
                               (si->dst.mode == EA_DN || (si->dst.mode == EA_AN && si->dst.reg != 7))) {
                        int inc = (si->sz == 1 ? 2 : (int)si->sz);
                        sp_off += inc;
                        if (sp_off > 0) stack_pure = 0;
                    } else if (insn_writes_mem(si) || ea_modifies_a7(&si->src, 0) ||
                               ea_modifies_a7(&si->dst, si->op != IR_CMP && si->op != IR_CMPA && si->op != IR_TST) ||
                               (si->op == IR_EXG && (ea_uses_a7(&si->src) || ea_uses_a7(&si->dst)))) {
                        stack_pure = 0;
                    }
                }
                sn++;
                if (si->op == IR_BRA || (si->op == IR_JMP && si->src.mode == EA_ABS)) {
                    if (sfollows >= 2) break;
                    si->subop = 1;
                    spc = si->target;
                    sfollows++;
                } else {
                    spc = si->next_pc;
                }
            }
            if (found_rts) {
                uint32_t ret_pc = in->next_pc;
                int pure_ok = (stack_pure && sp_off == 0 && min_sp_off >= -64 && st->mode68000 &&
                               st->win[0].base == 0 && st->win[0].wr && st->win[0].size >= (uint32_t)(-min_sp_off) + 4);
                in->subop = pure_ok ? 2 : 1;
                in->imm = pure_ok ? (uint32_t)(-min_sp_off) : 0;
                memcpy(&blk[n], sub, (size_t)sn * sizeof(m68k_ir_insn_t));
                n += sn;
                blk[n - 1].subop = pure_ok ? 2 : 1;
                blk[n - 1].target = ret_pc;
                follows++;
                /* Continue decoding caller at ret_pc if not already visited in this block */
                int seen_ret = 0;
                for (int k = 0; k < n; k++) if (blk[k].pc == ret_pc) { seen_ret = 1; break; }
                uint32_t probe = 0;
                if (!seen_ret && !(ret_pc & 1) && n < max_insn && code16(st, ret_pc, &probe)) {
                    pc = ret_pc;
                    continue;
                }
                return n;
            }
        }
        switch (in->op) {
        case IR_BRA: case IR_BSR: case IR_DBCC: case IR_JMP: case IR_JSR: case IR_RTS: case IR_LINEA: case IR_RTE: return n;   /* IR_BCC continues (extended block) */
        default: break;
        }
    }
    return n;
}

const char *m68k_ir_opname(int op)
{
    static const char *const nm[] = { "nop", "move", "movea", "moveq", "add", "sub", "cmp", "and", "or", "eor", "adda", "suba", "cmpa", "tst", "clr",
        "neg", "not", "ext", "swap", "lea", "pea", "exg", "shift", "bit", "mul", "movem", "link", "unlk", "scc", "bcc", "bra", "bsr", "dbcc", "jmp",
        "jsr", "rts", "tas", "linea", "rte", "move_from_sr", "sr_op", "ccr_op", "fallback" };
    return (unsigned)op < sizeof nm / sizeof nm[0] ? nm[op] : "?";
}

/* ---- liveness ---- */
/* the NZVC bits a condition reads */
static unsigned cc_reads(unsigned cc)
{
    switch (cc) {
    case 0: case 1: return 0;
    case 2: case 3: return NZVC_C | NZVC_Z;              /* HI LS */
    case 4: case 5: return NZVC_C;                       /* CC CS */
    case 6: case 7: return NZVC_Z;                       /* NE EQ */
    case 8: case 9: return NZVC_V;                       /* VC VS */
    case 10: case 11: return NZVC_N;                     /* PL MI */
    case 12: case 13: return NZVC_N | NZVC_V;            /* GE LT */
    default: return NZVC_N | NZVC_V | NZVC_Z;            /* GT LE */
    }
}

static void insn_flags(const m68k_ir_insn_t *in, unsigned *rd, unsigned *wr, unsigned *rdx, unsigned *wrx)
{
    *rd = *wr = *rdx = *wrx = 0;
    switch (in->op) {
    case IR_ADD: case IR_SUB: case IR_NEG: *wr = NZVC_ALL; *wrx = 1; break;
    case IR_CMP: case IR_CMPA: case IR_MOVE: case IR_MOVEQ: case IR_AND: case IR_OR: case IR_EOR: case IR_TST: case IR_CLR: case IR_NOT:
    case IR_EXT: case IR_SWAP: case IR_MUL: case IR_TAS: *wr = NZVC_ALL; break;
    case IR_SHIFT: {
        *wr = NZVC_ALL;
        const unsigned kind = in->subop & 3, regcount = (in->subop >> 4) & 1;
        /* X: ROX reads it (rdx below). Immediate counts (1..8) always write it; a register count may be 0, which leaves X alone, so it is not
         * a kill (the earlier X producers stay live). The rotates without X (RO) never touch it. */
        if (kind == SH_ROX) *rdx = 1;
        if (kind != SH_RO && !regcount) *wrx = 1;
        break;
    }
    case IR_BIT: *wr = NZVC_Z; break;
    case IR_BCC: case IR_SCC: *rd = cc_reads(in->cc); break;
    case IR_DBCC: *rd = cc_reads(in->cc); break;
    case IR_LINEA: case IR_MOVE_FROM_SR: *rd = NZVC_ALL; *rdx = 1; break;
    case IR_SR_OP:
        *rd = NZVC_ALL; *rdx = 1;
        if (in->subop == 0 || ((in->subop == 1 || in->subop == 3) && (in->src.disp & 0x1f)) || (in->subop == 2 && (in->src.disp & 0x1f) != 0x1f)) {
            *wr = NZVC_ALL; *wrx = 1;
        }
        break;
    case IR_CCR_OP:
        if (in->subop != 0) { *rd = NZVC_ALL; *rdx = 1; }
        *wr = NZVC_ALL; *wrx = 1;
        break;
    case IR_RTE: *rd = NZVC_ALL; *rdx = 1; *wr = NZVC_ALL; *wrx = 1; break;
    case IR_FALLBACK: *rd = NZVC_ALL; *rdx = 1; *wr = NZVC_ALL; break;   /* the host interpreter reads the CCR from the state and writes it back */
    default: break;
    }
}

void m68k_ir_liveness(m68k_ir_insn_t *blk, int n, unsigned flags_live_out, unsigned x_live_out)
{
    unsigned live = flags_live_out & NZVC_ALL, xlive = x_live_out ? 1 : 0;
    for (int i = n - 1; i >= 0; i--) {
        m68k_ir_insn_t *in = &blk[i];
        unsigned rd, wr, rdx, wrx;
        insn_flags(in, &rd, &wr, &rdx, &wrx);
        in->rd_flags = (uint8_t)rd; in->wr_flags = (uint8_t)wr; in->wr_x = (uint8_t)wrx;
        in->live_nzvc = (uint8_t)live; in->live_x = (uint8_t)xlive;
        in->need_nzvc = (uint8_t)(wr & live);
        in->need_x = (uint8_t)(wrx & xlive);
        in->fuse_bcc = 0;
        if (i + 1 < n && wr && (blk[i + 1].op == IR_BCC || blk[i + 1].op == IR_SCC || blk[i + 1].op == IR_DBCC) && (blk[i + 1].rd_flags & wr)) in->fuse_bcc = 1;
        live = (live & ~wr) | rd;
        if (wrx) xlive = 0;
        xlive |= rdx;
        if (in->op == IR_BCC || (in->op == IR_RTS && in->subop == 1)) { live = NZVC_ALL; xlive = 1; }       /* a conditional branch or guarded RTS exit: taken path may read anything */
    }
}
