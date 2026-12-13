/* m68k_jit.h: the shared 68k basic-block x86-64 JIT (tools/m68k_jit). Public contract between the JIT core and the host bridges
 * (tools/chess68k for the 68020/68030 Musashi machines, tools/chess68000 for the 68000 MINEM/exact machines) and the fuzz harness.
 * Plan: docs/Plan_Shared_68k_JIT_05Dec2026.md. Design notes and the deviations from the plan: tools/m68k_jit/README.md.
 *
 * What the JIT is: it translates straight-line 68k integer code (up to M68K_JIT_MAXINSN instructions, ended by a control transfer or by an
 * instruction it does not translate) into x86-64 and runs it against m68k_jit_state_t. Everything it does not translate is handed back to the
 * host's own interpreter one instruction at a time (exec_fallback_1), so the JIT never has to be complete.
 *
 * Exactness contract (the reason this JIT can replace the interpreter without drifting the emulated clock):
 *   - Registers, CCR (X N Z V C), memory and the cycle count after every instruction are identical to the host interpreter's.
 *   - A slice ends at the same instruction as in the interpreter: a block is entered only when icount is large enough that every instruction
 *     in it would also have started in the interpreter (`icount > cycles of all but the last instruction, worst case`); otherwise the JIT
 *     returns M68K_JIT_TAIL and the host interprets the rest of the slice. Interrupts are therefore taken at the same instruction boundary
 *     (the hosts check them only between slices).
 *   - icount is exact at every call into a host bus callback (the bus callbacks timestamp their writes with it: LED/PWM timing).
 * Not modelled (the same as the flat interpreters it replaces): the 68020 I-cache model, prefetch-word effects of self-modifying code inside
 * the running block (stores to a page that holds translated code flush the cache before the next block starts), address errors on odd 68000
 * accesses (a fatal diagnostic from the host callback), trace mode. */
#ifndef M68K_JIT_H
#define M68K_JIT_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define M68K_JIT_MAXINSN   64         /* instructions per block */
#define M68K_JIT_NWIN      3          /* flat memory windows (pinned host pointers in r14, r13, r12) */
#define M68K_JIT_DIRTY_PG  1024       /* 4 KB pages tracked per window (a window may be up to 4 MB; larger windows are shrunk by the host) */

/* Optional Tier 2 relaxation bitmask in m68k_jit_state_t.tier2_flags (0 = strict Tier 1 bit-exact mode) */
#define M68K_JIT_T2_RELAX_SLICE  (1u << 0)  /* test r15d,r15d instead of cmp r15d,S; eliminates interpreter tail exits */
#define M68K_JIT_T2_NO_ALIGN     (1u << 1)  /* omit 68000 odd-address checks on flat RAM/ROM + hoist word/long D8IX */
#define M68K_JIT_T2_STATIC_CYC   (1u << 2)  /* drop dynamic MUL/SHIFT/BIT/SCC cycle deltas (use calibrated static averages) */
#define M68K_JIT_T2_FAST_SMC     (1u << 3)  /* omit inline RAM-store dirty[] probes (host invalidates on disk/trap writes) */
#define M68K_JIT_T2_HLE_BLOCKMV  (1u << 4)  /* exit A-line _BlockMove (0xA02E/0xA22E) to native host HLE handler */
#define M68K_JIT_T2_IDLE_HOOK    (1u << 5)  /* exit event-poll traps (0xA970/0xA971/0xA860) to host idle-skip detector */

/* CCR in the state, canonical form (what `seto al; lahf; mov [flags], ax` stores, so the JIT needs no conversion on the hot path):
 *   bit 0  V   (host OF)      bit 8  C  (host CF)      bit 14  Z  (host ZF)      bit 15  N  (host SF)
 * X is kept apart (x_flag: 0 or 1). The other bits of `flags` are undefined and must be ignored by the host. */
#define M68K_JF_V  (1u << 0)
#define M68K_JF_C  (1u << 8)
#define M68K_JF_Z  (1u << 14)
#define M68K_JF_N  (1u << 15)

typedef struct m68k_jit_win {
    uint8_t *ptr;          /* the host byte for guest address `base` */
    uint32_t base;         /* guest address (after addr_mask), a multiple of 4096 */
    uint32_t size;         /* bytes, a multiple of 4096, at most M68K_JIT_DIRTY_PG * 4096; 0 = window unused */
    uint32_t wr;           /* nonzero: RAM (stores go inline); zero: ROM (reads inline, stores go to the host's wr callbacks) */
} m68k_jit_win_t;

/* The machine state the translated code runs on. The host fills it from its own CPU state before m68k_jit_run and reads it back after.
 * Offsets used by generated code are checked with _Static_assert in m68k_jit.c: do not reorder the first part. */
typedef struct m68k_jit_state {
    uint32_t d[8];                 /* 0x00 D0..D7 */
    uint32_t a[8];                 /* 0x20 A0..A7 (a[7] = the active stack pointer) */
    uint32_t pc;                   /* 0x40 guest PC: where execution continues */
    uint32_t flags;                /* 0x44 N Z V C in the canonical form above */
    uint32_t x_flag;               /* 0x48 X (0 or 1) */
    int32_t  icount;               /* 0x4C cycles left in the slice (exact at every callback and at every exit) */
    void    *host_ctx;             /* 0x50 first argument of every callback */
    uint32_t (*rd8)(void *ctx, uint32_t addr);     /* 0x58 cold-path memory: the address is already masked with addr_mask */
    uint32_t (*rd16)(void *ctx, uint32_t addr);    /* 0x60 */
    uint32_t (*rd32)(void *ctx, uint32_t addr);    /* 0x68 */
    void     (*wr8)(void *ctx, uint32_t addr, uint32_t val);    /* 0x70 */
    void     (*wr16)(void *ctx, uint32_t addr, uint32_t val);   /* 0x78 */
    void     (*wr32)(void *ctx, uint32_t addr, uint32_t val);   /* 0x80 */
    /* Runs ONE instruction at st->pc in the host's exact interpreter (the host copies the state in, steps, copies it back; icount is
     * reduced by the instruction's cycles). Returns 0 to continue in the JIT, nonzero to leave m68k_jit_run now (stopped CPU, exception
     * entered with a state the host wants to look at, ...). */
    int (*exec_fallback_1)(void *ctx, struct m68k_jit_state *st);   /* 0x88 */

    /* ---- configuration (set by the host once, before the first m68k_jit_run; changing a window needs m68k_jit_flush) ---- */
    uint32_t addr_mask;            /* 0x90 0xffffffff (68020/030) or 0x00ffffff (68000) */
    uint32_t mode68000;            /* 0x94 nonzero: 68000 rules (odd word/long accesses leave the fast path; no scaled index; no 32-bit Bcc) */
    uint32_t jit_flush_req;        /* 0x98 set by generated code when a store hit a page holding translated code; run() flushes and clears it */
    uint32_t poisoned;             /* 0x9C internal: icount carries the SMC poison (see m68k_jit.c) */
    m68k_jit_win_t win[M68K_JIT_NWIN];   /* 0xA0 (3 * 24 bytes): searched in this order: put the hottest window first */

    /* cycle model: the host's table (indexed by opcode) and the dynamic adjustments its interpreter makes on top of it */
    const uint16_t *cyc_base;      /* 65536 entries */
    int32_t cyc_bcc_notake_b, cyc_bcc_notake_w;   /* added when a Bcc with an 8-bit / 16-bit displacement is not taken (Musashi: -2 / +2 on the 68000 table) */
    int32_t cyc_dbcc_exp, cyc_dbcc_noexp;         /* DBcc, condition false: counter expired (falls through) / not expired (loops); condition true adds 0 */
    int32_t cyc_scc_true;                         /* Scc Dn when the condition is true */
    int32_t cyc_shift;                            /* shifts and rotates: per shifted bit (registers and memory forms both use the count) */
    int32_t cyc_movem_w, cyc_movem_l;             /* MOVEM: per register */
    /* optional extensions of the cycle model (all zero/NULL = the Musashi model above; the 68000 / MINEM bridge sets them) */
    const uint16_t *cyc_alt;       /* per opcode, 65536 entries: the cost of the OTHER path: Bcc not taken, DBcc condition true, Scc Dn true. NULL: derived from the fields above */
    int32_t cyc_mul_data;          /* nonzero: MULU.W costs base + 2 * (ones in the source word), MULS.W base + 2 * (bit transitions of source << 1): the 68000 */
    int32_t cyc_bitdn_hi;          /* BCHG/BCLR/BSET Dn,Dn cost this many more cycles when the bit number (mod 32) is >= 16 (68000: 2) */
    int32_t entry_slack;           /* added to the worst-case cycles a block needs before it may be entered (a host whose interpreter charges an instruction before
                                    * testing its budget needs this: MINEM68K pre-charges the next instruction's decode cost) */
    const uint16_t *cyc_decode;    /* optional 65536-entry per-opcode decode cost table; replaces global entry_slack with exact per-block slack */
    int32_t stamp_precharge;       /* nonzero: the icount a bus callback sees already includes the current instruction's base cost (the interpreter pre-charges it) */
    uint32_t sr_hi;                /* upper byte of SR: (T1<<15)|(S<<13)|(intmask<<8), synced by host when fast_sys != 0 */
    uint32_t fast_sys;             /* nonzero: inline 68000 Supervisor A-line traps, SR/CCR ops, and RTE */
    uint32_t tier2_flags;          /* optional Tier 2 relaxation bitmask (0 = strict Tier 1 exact mode) */
    const uint8_t *ipl_ptr;        /* host pointer to current external IPL byte (0..7), required when fast_sys != 0 */
    const uint8_t *code_bmp;       /* JIT-owned pointer to exact 2-byte-word SMC bitmap (1 MB + pad) for inline cold-path filtering */
    uint8_t       *jbuf;           /* JIT-owned pointer to j->buf (for restoring R12 after 6th/7th RC slot in self-loops) */
    uint16_t ccr_to_jf[16];        /* LUT mapping 4-bit NZVC (bits 3..0) -> canonical 16-bit flags */
    uint8_t  ah_to_nzc[256];       /* LUT mapping LAHF high byte -> CCR N|Z|C bits (bits 3,2,0) */

    uint8_t *page_dirty;           /* optional (host-owned, 1M bytes, indexed by (guest address & addr_mask) >> 12): the JIT sets a page's byte when it translates code
                                    * from it and clears it on flush, so the host's INTERPRETER (slice tails, fallbacks) can test its stores against it and request a flush
                                    * (jit_flush_req = 1): a store by anything but translated code must not leave stale blocks behind */
    uint8_t dirty[M68K_JIT_NWIN][M68K_JIT_DIRTY_PG];   /* 1 per 4 KB page of a window that translated code was read from (JIT-owned) */
    uint64_t stat[16];             /* counters (JIT-owned): blocks, insns translated, fallbacks, flushes, tail exits, cold reads/writes ... */
    uint8_t  scratch[128];         /* JIT-owned: cold-path register save area */
} m68k_jit_state_t;

/* ---- return values of m68k_jit_run ---- */
enum {
    M68K_JIT_DONE = 0,      /* icount <= 0: the slice is over */
    M68K_JIT_TAIL = 1,      /* icount > 0 but too small for the next block: the host interprets until icount <= 0 (exactness: see above) */
    M68K_JIT_STOP = 2       /* exec_fallback_1 asked to leave: the host looks at its CPU state (stopped, trace, exception, ...) */
};

typedef struct m68k_jit m68k_jit_t;   /* opaque: the code cache, the block table, the stubs */

/* One JIT per process is the norm; `m68k_jit_create` mmaps the code cache (32 MB RWX). Returns NULL when the host cannot run it (no x86-64 /
 * no movbe unless allow_nomovbe); the host then keeps its interpreter. */
m68k_jit_t *m68k_jit_create(void);
void        m68k_jit_destroy(m68k_jit_t *j);
/* Drop every translated block (the host calls it when a window, the cycle model or the boot overlay changes). */
void        m68k_jit_flush(m68k_jit_t *j, m68k_jit_state_t *st);
/* Run translated code from st->pc until the slice ends (icount <= 0), a tail or a stop. Handles jit_flush_req itself. */
int         m68k_jit_run(m68k_jit_t *j, m68k_jit_state_t *st);

/* diagnostics */
const char *m68k_jit_stat_name(int i);
void        m68k_jit_print_stats(const m68k_jit_t *j, const m68k_jit_state_t *st, void *file /* FILE* */);

/* ======================================================================================================================================
 * Decoded basic-block IR (m68k_decode.c produces it, m68k_emit.c consumes it; tests/jit_decode_test checks the decoder alone).
 * ==================================================================================================================================== */

typedef enum {
    IR_NOP = 0,
    IR_MOVE, IR_MOVEA, IR_MOVEQ,
    IR_ADD, IR_SUB, IR_CMP, IR_AND, IR_OR, IR_EOR,        /* ADD/SUB/CMP/AND/OR/EOR and their I and Q forms (src = IMM); dst is any alterable EA or Dn */
    IR_ADDA, IR_SUBA, IR_CMPA,                            /* ADDA/SUBA/CMPA and ADDQ/SUBQ to An (no flags except CMPA) */
    IR_TST, IR_CLR, IR_NEG, IR_NOT, IR_EXT, IR_SWAP,
    IR_LEA, IR_PEA, IR_EXG,
    IR_SHIFT,        /* subop: shift kind (SH_ASL.. ) in bits 0-2, direction in bit 3, register count in bit 4; memory form (word, count 1) when dst is memory */
    IR_BIT,          /* subop: 0 BTST 1 BCHG 2 BCLR 3 BSET; src = bit number (Dn or IMM), dst = Dn (32-bit) or memory byte */
    IR_MUL,          /* MULU.W / MULS.W: subop 0 unsigned, 1 signed; src = word EA, dst = Dn */
    IR_MOVEM,        /* subop bit 0: 1 = memory to registers; reglist in `imm` (for -(An) the mask is as in the opcode: bit 0 = A7) */
    IR_LINK, IR_UNLK,
    IR_SCC,
    IR_BCC, IR_BRA, IR_BSR, IR_DBCC, IR_JMP, IR_JSR, IR_RTS,
    IR_TAS,          /* byte; dst = Dn or alterable memory (one read, one write); N Z from the old byte, V = C = 0, X unchanged */
    IR_LINEA,        /* 0xAxxx A-line trap (68000 Supervisor fast path when fast_sys != 0) */
    IR_RTE,          /* 0x4E73 RTE (68000 Supervisor fast path when fast_sys != 0) */
    IR_MOVE_FROM_SR, /* MOVE.W SR, <ea> */
    IR_SR_OP,        /* subop: 0 MOVE <ea>,SR; 1 ORI #imm,SR; 2 ANDI #imm,SR; 3 EORI #imm,SR */
    IR_CCR_OP,       /* subop: 0 MOVE <ea>,CCR; 1 ORI #imm,CCR; 2 ANDI #imm,CCR; 3 EORI #imm,CCR */
    IR_FALLBACK      /* terminates the block: the host's interpreter runs this instruction */
} m68k_ir_op_t;

enum { SH_AS = 0, SH_LS = 1, SH_ROX = 2, SH_RO = 3 };      /* IR_SHIFT kinds (ROX: rotate through X; reads X, writes it unless the count is a register) */
#define SHIFT_SUBOP(kind, left, regcount) ((uint8_t)((kind) | ((left) ? 8 : 0) | ((regcount) ? 16 : 0)))

typedef enum {
    EA_NONE = 0, EA_DN, EA_AN, EA_IND, EA_PI, EA_PD, EA_D16, EA_D8IX,
    EA_ABS,          /* absolute (abs.w sign-extended, abs.l, and (d16,PC) / PC-relative resolved at decode time): value in `disp` */
    EA_PCIX,         /* (d8,PC,Xn): base = the extension word's address in `disp`, the index applies as in EA_D8IX */
    EA_IMM           /* immediate: the value in `disp` (already masked to the operand size) */
} m68k_ea_mode_t;

typedef struct m68k_ea {
    uint8_t  mode;       /* m68k_ea_mode_t */
    uint8_t  reg;        /* Dn / An number (0-7), or the base An of IND/PI/PD/D16/D8IX */
    uint8_t  idx;        /* index register 0..15 (D0-D7, A0-A7) for D8IX / PCIX, 0xff = none */
    uint8_t  idx_long;   /* index size: 1 = .L, 0 = .W (sign-extended) */
    uint8_t  scale;      /* index scale shift 0..3 (68020 brief format; always 0 in 68000 mode) */
    int32_t  disp;       /* displacement / absolute address / immediate / PC base */
} m68k_ea_t;

typedef struct m68k_ir_insn {
    uint8_t  op;              /* m68k_ir_op_t */
    uint8_t  sz;              /* operand size in bytes: 1, 2, 4 (0 for sizeless instructions) */
    uint8_t  cc;              /* condition code 0..15 (Bcc DBcc Scc), 0 = T 1 = F 2 = HI 3 = LS 4 = CC 5 = CS 6 = NE 7 = EQ 8 = VC 9 = VS 10 = PL 11 = MI 12 = GE 13 = LT 14 = GT 15 = LE */
    uint8_t  subop;
    m68k_ea_t src, dst;
    uint32_t pc;              /* address of the opcode word */
    uint32_t next_pc;         /* address of the next instruction */
    uint32_t target;          /* BRA/Bcc/BSR/DBcc target; JMP/JSR with a constant target (EA_ABS) */
    uint32_t imm;             /* MOVEM register list, EXT/ADDQ misc */
    uint16_t opcode;
    uint16_t base_cycles;     /* cyc_base[opcode] */
    uint16_t alt_cycles;      /* the other path's cost: Bcc not taken, DBcc condition true, Scc Dn true (see cyc_alt) */
    /* filled by m68k_ir_liveness(): which condition codes the instruction must really produce */
    uint8_t  rd_flags;        /* NZVC bits it reads (bit 0 C, 1 V, 2 Z, 3 N) */
    uint8_t  wr_flags;        /* NZVC bits it writes (all of them when it writes any, except shifts with count 0 and the like: treated as a write) */
    uint8_t  need_nzvc;       /* bits of its NZVC output that a later instruction in the block (or the block exit) can observe */
    uint8_t  need_x;          /* X is observed later */
    uint8_t  wr_x;            /* writes X */
    uint8_t  fuse_bcc;        /* the next instruction is a Bcc/Scc/DBcc... that consumes these flags: the emitter may branch on the host flags directly */
    uint8_t  live_nzvc;       /* NZVC bits live AFTER this instruction (a conditional branch inside the block is an exit: everything is live there) */
    uint8_t  live_x;          /* X live after this instruction */
} m68k_ir_insn_t;

#define NZVC_C 1
#define NZVC_V 2
#define NZVC_Z 4
#define NZVC_N 8
#define NZVC_ALL 15

/* Decode up to max_insn instructions starting at pc into blk. Code bytes come from the state's windows (no side effects); returns the
 * number of instructions (>= 1). The block is an EXTENDED basic block: it continues past a conditional branch (Bcc) along the not-taken path;
 * the last instruction is BRA/BSR/DBcc/JMP/JSR/RTS, an IR_FALLBACK, or the instruction limit. An address outside the windows decodes as
 * IR_FALLBACK. */
int  m68k_decode_block(const m68k_jit_state_t *st, uint32_t pc, m68k_ir_insn_t *blk, int max_insn);
/* Backward pass: fills rd_flags/wr_flags/need_nzvc/need_x/fuse_bcc. flags_live_out = NZVC bits live after the last instruction. */
void m68k_ir_liveness(m68k_ir_insn_t *blk, int n, unsigned flags_live_out, unsigned x_live_out);
/* Names for the tools. */
const char *m68k_ir_opname(int op);

#ifdef __cplusplus
}
#endif
#endif /* M68K_JIT_H */
