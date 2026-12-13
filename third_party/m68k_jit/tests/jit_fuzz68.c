/* jit_fuzz68.c: differential fuzz harness for the shared 68k JIT (tools/m68k_jit), 68000 mode, MINEM68K as the oracle.
 *
 * WHAT IT DOES
 *   Per case it builds a random initial state (D0-D7, A0-A7, CCR, RAM, ROM, code RAM) and a random 68000 program of 1..N instruction groups
 *   followed by a terminating `BRA.S *`, places the program in ROM, code RAM or high RAM, and runs it TWICE on a freshly reset core:
 *     (a) ORACLE: MINEM68K, CM_jit_hook == NULL (the plain interpreter loop, m68k_go_nCycles);
 *     (b) JIT:    the same MINEM68K with the hook of tools/chess68000/src/jit_bridge.c installed (jb_init), i.e. the real bridge
 *                 driving the real JIT (tools/m68k_jit/m68k_decode.c + m68k_emit.c), untranslated instructions through exec_fallback_1.
 *   Both runs use the same slices (mm_run, as minem_glue's core_run does). After every slice it compares D0-D7, A0-A7, PC, CCR, the
 *   executed cycles (CM_total_executed, scaled units) and the residual budget; at the end of the case it compares the device log (every
 *   bus access that left the flat windows: order, direction, address, lane mask, value, and the timestamp CM_total_executed_now() at the
 *   access) and every byte of the three windows (RAM 64 KB, ROM 64 KB, code RAM 16 KB).
 *   A case is skipped when the oracle changed a program byte (the stores of a random program may clobber its own code: the JIT's
 *   self-modifying-code contract only covers stores made by translated code).
 *
 * MEMORY MAP (guest, 24-bit): W0 RAM 0x000000..0x00ffff (writable) | W1 ROM 0x200000..0x20ffff (read-only: stores reach the bus) |
 *   W2 code RAM 0x300000..0x303fff (writable) | everything else is the logging device (MMDV: bus_read16/bus_write16 in this file).
 *   Programs are placed in ROM (50%), code RAM (25%) or high RAM (25%) at a random even offset.
 *
 * INSTRUCTION FAMILIES (-only takes a comma list of these names; default = all)
 *   move    MOVE.B/W/L with every source mode (Dn An (An) (An)+ -(An) d16(An) d8(An,Xn) abs.w abs.l d16(PC) d8(PC,Xn) #imm) to every
 *           data-alterable destination, MOVEA.W/L, MOVEQ. Immediate bytes carry garbage in the upper extension byte; brief extension
 *           words carry garbage in bits 8-10 (the 68000 ignores them).
 *   add     ADD/SUB both directions, ADDA/SUBA, ADDI/SUBI, ADDQ/SUBQ (also to An)
 *   cmp     CMP, CMPA, CMPI
 *   logic   AND/OR/EOR (both directions), ANDI/ORI/EORI
 *   unary   CLR NEG NOT TST, EXT.W/.L, SWAP
 *   lea     LEA and PEA (every control mode)
 *   exg     EXG Dx,Dy / Ax,Ay / Dx,Ay
 *   shift   ASL/ASR/LSL/LSR/ROL/ROR/ROXL/ROXR: immediate counts 1..8, register counts (random 0..63), B/W/L, and the memory (word, count 1) forms
 *   bit     BTST/BCHG/BCLR/BSET static (incl. #imm source for BTST) and dynamic: Dn (mod 32) and memory byte (mod 8)
 *   mul     MULU.W / MULS.W (data-dependent cycles)
 *   div     DIVU.W / DIVS.W, divisor a Dn or #imm, guaranteed nonzero (a preceding ORI.W in the same group)
 *   movem   MOVEM.W/L both directions, every legal mode, random masks (empty, full, random)
 *   link    LINK.W (A7 too) / UNLK
 *   scc     Scc to every data-alterable EA, all 16 conditions
 *   branch  Bcc/BRA/BSR (8-bit and 16-bit displacements) and DBcc; targets are group boundaries (forward 85%, backward 15%)
 *   jump    JMP/JSR abs.l, LEA abs.l + JMP (An), PEA abs.l + RTS (targets are group boundaries)
 *   sr      MOVE from SR/CCR, MOVE to CCR, ORI/ANDI/EORI to CCR, ORI/ANDI/EORI to SR (system byte kept), MOVE to SR #imm
 *   bcd     ABCD, SBCD, NBCD
 *   fb      the instructions the JIT hands to the host: TAS, ADDX/SUBX/NEGX (Dn and -(An)), CMPM, MOVEP
 *   Exceptions are not generated (no TRAP, CHK, illegal opcode, divide by zero, STOP, RESET); odd word and long addresses ARE generated
 *   (MINEM tolerates them: get_word_ext splits them into byte accesses, and the JIT sends them through the same get_vm_* path).
 *
 * OPTIONS
 *   -n N       N compared cases (skipped ones are replaced; case indexes keep counting)     -seed S   seed (default 1)
 *   -noic      do not compare the cycle stamps of the device accesses (see the findings in the build notes below)
 *   -list      one line per mismatch: case index, kind, family (for re-running with -case)
 *   -len N     at most N instruction groups per program (default 16, max 36; without -len 3% of the programs are 30..36 groups)
 *   -only a,b  restrict the families     -dev  address registers and pointers aim 45% at the device region (default 15%)
 *   -slice     short slices only         -noslice  one large slice (4000 cycles) only (default: 80% large, 20% short)
 *   -case N    run only case N of the seed, verbose dump (program, state, both runs' slices and device logs)
 *   -v         print the first mismatch in full      -q  quiet (no per-mismatch output)     -k N  stop after N mismatches (default 1)
 *   -nomin     do not minimize the mismatches (default: the first 3 are reduced group by group to a smaller program that still differs)
 *   -inject    self-check: corrupt one JIT-side value per case (D, A, PC, CCR, cycles, RAM byte, device entry, residual); every compared
 *              case must then be reported as a mismatch (exit status 0 only if all were)
 *   -sl a,b,.. with -case: force these slice lengths (cycles) instead of the case's own (e.g. 1,1,1.. to find an instruction boundary)
 *   -dbgop HEX / -dbgcost  print MINEM's decode cost and the JIT's base cost (CM_BASE) for an opcode / for every family
 *
 * THE TWO BUILDS: build/jit_fuzz68 compares against the stock MINEM68K.c of tools/chess68000 (the core the chess68000 binary runs);
 *   build/jit_fuzz68_patched (make fuzz68-patched) compares against a corrected COPY of it made by fz68_patch_minem.py (four MINEM
 *   defects that the JIT does not share, see that file). The repository's MINEM68K.c is never changed.
 *
 * FINDINGS (1M cases, seed 1)
 *   - device-access stamps (CM_total_executed_now) inside an instruction: the bridge charges CM_BASE before the handler, MINEM charges the
 *     decode-table cost (disp_table), which differs from CM_BASE for almost every non-static opcode, and MOVEM charges per register before
 *     each access while the JIT adds the register cost after the instruction. -noic hides these.
 *   - MINEM defects (patched copy fixes them): lazy X after shifts/adds is not settled by later flag producers; UNLK A7 and LINK A7 use
 *     non-68000 values; PC kept at 32 bits (the bridge keeps 24). MINEM also keeps a stale X across MOVE to SR/CCR in some sequences,
 *     which the patched copy does not fix (the JIT's X is the architectural one in every case checked).
 *   - MINEM's DIVS traps the host (SIGFPE) on -2^31 / -1: the harness skips and counts those cases.
 *
 * BUILD/RUN: make -C tools/m68k_jit/tests fuzz68 && tools/m68k_jit/tests/build/jit_fuzz68 -n 1000000 -seed 1
 *            make -C tools/m68k_jit/tests fuzz68-patched && tools/m68k_jit/tests/build/jit_fuzz68_patched -n 1000000 -seed 1 -noic */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <time.h>
#include <setjmp.h>
#include <signal.h>
#include "PICOMMON.h"
#include "MINEM68K.h"
#include "machine68.h"
#include "m68k_jit.h"
#include "cycle_table.h"                   /* CM_BASE, CM_ALT, CM_FAM (-dbgop only) */

/* ---- the core and the bridge (minem_glue.c, jit_bridge.c) ---- */
void mm_init(void);
void mm_reset(void);
void mm_run(uint64_t target);
void jb_init(void);
extern long long CM_total_executed_now(void);
extern int CM_exc_last;

/* ---- the machine layer the glue and the bridge expect (machine68.c, mach_*.c, sched68.c are not linked) ---- */
const mdesc68 *MD = NULL;                  /* jit_bridge.c: the window order for an unnamed machine (writable first, smallest first) */
memreg68 MEMREG[MEMREG_MAX];
int NMEMREG = 0;
sched_t S;                                 /* only its address is taken (glue's sched_time(&S)) */
unsigned g_cpu_clock = 16000000;
at_t sched_time(sched_t *s) { (void)s; return 0; }
void m68k_irq_acknowledge(int line) { (void)line; }

/* the flat windows (the arrays the core and the JIT read and write directly) */
enum { W0_SZ = 0x10000, W1_SZ = 0x10000, W2_SZ = 0x4000 };
static uint8_t W_RAM[W0_SZ], W_ROM[W1_SZ], W_CODE[W2_SZ];
static const uint32_t WBASE[3] = { 0x000000u, 0x200000u, 0x300000u };

/* ======================================================================================================= RNG */
typedef struct { uint64_t s; } rng_t;
static uint64_t rnext(rng_t *r)
{
    uint64_t z = (r->s += 0x9E3779B97F4A7C15ull);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
    return z ^ (z >> 31);
}
static uint32_t rn(rng_t *r, uint32_t n) { return (uint32_t)(rnext(r) % n); }
static int chance(rng_t *r, int pct) { return (int)rn(r, 100) < pct; }

/* ======================================================================================================= options */
#define MAXG 40
#define MAXSL 1024
#define LOGMAX 8192
#define POOLSZ (1u << 20)
enum { FAM_MOVE, FAM_ADD, FAM_CMP, FAM_LOGIC, FAM_UNARY, FAM_LEA, FAM_EXG, FAM_SHIFT, FAM_BIT, FAM_MUL, FAM_DIV,
       FAM_MOVEM, FAM_LINK, FAM_SCC, FAM_BRANCH, FAM_JUMP, FAM_SR, FAM_BCD, FAM_FB, NFAM };
static const char *fam_name[NFAM] = { "move", "add", "cmp", "logic", "unary", "lea", "exg", "shift", "bit", "mul", "div",
                                      "movem", "link", "scc", "branch", "jump", "sr", "bcd", "fb" };

static struct {
    long ncases; uint64_t seed; int len; int len_set; uint32_t only; int dev; int slice_mode; long only_case;
    int verbose, quiet, keep, inject, nomin, noic, list;
} cfg = { 100000, 1, 16, 0, 0xffffffffu, 0, 1, -1, 0, 0, 0, 0, 0, 0, 0 };   /* keep 0: count every mismatch */

/* ======================================================================================================= operand encoding */
enum { M_DN = 1u << 0, M_AN = 1u << 1, M_IND = 1u << 2, M_PI = 1u << 3, M_PD = 1u << 4, M_D16 = 1u << 5, M_D8 = 1u << 6,
       M_ABSW = 1u << 7, M_ABSL = 1u << 8, M_PCD16 = 1u << 9, M_PCD8 = 1u << 10, M_IMM = 1u << 11 };
#define M_DATA_ALT (M_DN | M_IND | M_PI | M_PD | M_D16 | M_D8 | M_ABSW | M_ABSL)
#define M_MEM_ALT  (M_IND | M_PI | M_PD | M_D16 | M_D8 | M_ABSW | M_ABSL)
#define M_CONTROL  (M_IND | M_D16 | M_D8 | M_ABSW | M_ABSL | M_PCD16 | M_PCD8)
#define M_DATA_ALL (M_DN | M_IND | M_PI | M_PD | M_D16 | M_D8 | M_ABSW | M_ABSL | M_PCD16 | M_PCD8 | M_IMM)
#define M_MEM_RD   (M_IND | M_PI | M_PD | M_D16 | M_D8 | M_ABSW | M_ABSL | M_PCD16 | M_PCD8)
#define M_ANY      (M_DATA_ALL | M_AN)

typedef struct { uint16_t m; int nx; uint16_t x[2]; } ea_t;   /* m = mode << 3 | reg (the opcode's 6-bit EA field) */

/* a random address for an absolute or a base register: RAM, ROM, code RAM, the device (wild addresses too) */
static uint32_t pool_addr(rng_t *r)
{
    uint32_t k = rn(r, 100);
    uint32_t dev = cfg.dev ? 45 : 15;
    if (k < 35) return rn(r, 0x10000);
    if (k < 50) return 0x200000u + rn(r, 0x10000);
    if (k < 60) return 0x300000u + rn(r, 0x4000);
    if (k < 60 + dev) return 0x400000u + rn(r, 0x20000);
    return rnext(r) & 0x00ffffffu;
}

static uint16_t brief_ext(rng_t *r)
{
    uint16_t w = (uint16_t)((rn(r, 16) << 12) | (rn(r, 2) << 11) | rn(r, 256));
    if (chance(r, 33)) w |= (uint16_t)(rn(r, 8) << 8);     /* bits 8-10: ignored by the 68000 */
    return w;
}

static void ea_gen(rng_t *r, unsigned allowed, int sz, ea_t *e)
{
    static const unsigned bits[12] = { M_DN, M_AN, M_IND, M_PI, M_PD, M_D16, M_D8, M_ABSW, M_ABSL, M_PCD16, M_PCD8, M_IMM };
    int c[12], n = 0, i;
    for (i = 0; i < 12; i++) if (allowed & bits[i]) c[n++] = i;
    if (!n) { fprintf(stderr, "ea_gen: no class\n"); exit(2); }
    {
        int k = c[rn(r, (uint32_t)n)];
        uint16_t reg = (uint16_t)rn(r, 8);
        e->nx = 0;
        switch (k) {
        case 0: e->m = reg; break;                                     /* Dn */
        case 1: e->m = (uint16_t)(8 | reg); break;                     /* An */
        case 2: e->m = (uint16_t)(16 | reg); break;                    /* (An) */
        case 3: e->m = (uint16_t)(24 | reg); break;                    /* (An)+ */
        case 4: e->m = (uint16_t)(32 | reg); break;                    /* -(An) */
        case 5: e->m = (uint16_t)(40 | reg); e->x[0] = (uint16_t)rnext(r); e->nx = 1; break;   /* d16(An) */
        case 6: e->m = (uint16_t)(48 | reg); e->x[0] = brief_ext(r); e->nx = 1; break;        /* d8(An,Xn) */
        case 7: e->m = 56; e->x[0] = (uint16_t)(chance(r, 50) ? rn(r, 0x8000) : 0x8000u | rn(r, 0x8000)); e->nx = 1; break; /* abs.w */
        case 8: e->m = 57; { uint32_t a = pool_addr(r); e->x[0] = (uint16_t)(a >> 16); e->x[1] = (uint16_t)a; } e->nx = 2; break;
        case 9: e->m = 58; e->x[0] = (uint16_t)rnext(r); e->nx = 1; break;                  /* d16(PC) */
        case 10: e->m = 59; e->x[0] = brief_ext(r); e->nx = 1; break;                       /* d8(PC,Xn) */
        default:                                                                            /* #imm */
            e->m = 60;
            if (sz == 2) { e->x[0] = (uint16_t)rnext(r); e->x[1] = (uint16_t)rnext(r); e->nx = 2; }
            else { e->x[0] = (uint16_t)rnext(r); e->nx = 1; }
            break;
        }
    }
}

/* ======================================================================================================= groups */
enum { FX_NONE, FX_BR, FX_ABS };
typedef struct {
    uint16_t w[12]; int n;
    int fam;
    int fix, fpos;          /* FX_BR: disp word at 1 (opcode 0); FX_ABS: absolute address in words fpos, fpos+1 */
    int tgt;                /* generated index of the target group (ngen = the terminator) */
    int shortable;          /* a Bcc/BRA/BSR: the 8-bit form when the displacement fits */
} grp;

static void gput(grp *g, uint16_t w) { g->w[g->n++] = w; }
static void gput_ea(grp *g, const ea_t *e) { int i; for (i = 0; i < e->nx; i++) gput(g, e->x[i]); }
static int pick_tgt(rng_t *r, int i, int ngen)
{
    if (chance(r, 85)) return i + 1 + (int)rn(r, (uint32_t)(ngen - i));
    return (int)rn(r, (uint32_t)(i + 1));
}

static void g_move(rng_t *r, grp *g)
{
    static const uint16_t szb[3] = { 1, 3, 2 };     /* MOVE size field: B 01, W 11, L 10 */
    int sz = (int)rn(r, 3);
    ea_t s, d;
    if (sz > 0 && chance(r, 20)) {                  /* MOVEA */
        ea_gen(r, M_ANY, sz, &s);
        d.m = (uint16_t)(8 | rn(r, 8)); d.nx = 0;
        gput(g, (uint16_t)((szb[sz] << 12) | ((d.m & 7) << 9) | (1 << 6) | s.m));
        gput_ea(g, &s);
        return;
    }
    if (chance(r, 15)) { gput(g, (uint16_t)(0x7000 | (rn(r, 8) << 9) | rn(r, 256))); return; }   /* MOVEQ */
    ea_gen(r, sz == 0 ? (M_ANY & ~M_AN) : M_ANY, sz, &s);
    ea_gen(r, M_DATA_ALT, sz, &d);
    gput(g, (uint16_t)((szb[sz] << 12) | ((d.m & 7) << 9) | ((d.m >> 3) << 6) | s.m));
    gput_ea(g, &s);
    gput_ea(g, &d);
}

static void g_add(rng_t *r, grp *g)
{
    int sz = (int)rn(r, 3), v = (int)rn(r, 5);
    uint16_t base = chance(r, 50) ? 0xD000 : 0x9000;
    ea_t s, d, im;
    switch (v) {
    case 0:                                         /* ADD/SUB <ea>,Dn */
        ea_gen(r, sz == 0 ? (M_ANY & ~M_AN) : M_ANY, sz, &s);
        gput(g, (uint16_t)(base | (rn(r, 8) << 9) | (sz << 6) | s.m));
        gput_ea(g, &s);
        break;
    case 1:                                         /* ADD/SUB Dn,<ea> */
        ea_gen(r, M_MEM_ALT, sz, &d);
        gput(g, (uint16_t)(base | (rn(r, 8) << 9) | ((4 + sz) << 6) | d.m));
        gput_ea(g, &d);
        break;
    case 2:                                         /* ADDA/SUBA */
        if (sz == 0) sz = 1;
        ea_gen(r, M_ANY, sz, &s);
        gput(g, (uint16_t)(base | (rn(r, 8) << 9) | ((sz == 1 ? 3 : 7) << 6) | s.m));
        gput_ea(g, &s);
        break;
    case 3:                                         /* ADDI/SUBI */
        ea_gen(r, M_IMM, sz, &im);
        ea_gen(r, M_DATA_ALT, sz, &d);
        gput(g, (uint16_t)((base == 0xD000 ? 0x0600 : 0x0400) | (sz << 6) | d.m));
        gput_ea(g, &im);
        gput_ea(g, &d);
        break;
    default: {                                      /* ADDQ/SUBQ, also to An (W, L) */
        unsigned q = 1 + rn(r, 8);
        ea_gen(r, M_DATA_ALT | (sz > 0 ? M_AN : 0), sz, &d);
        gput(g, (uint16_t)((base == 0xD000 ? 0x5000 : 0x5100) | ((q & 7) << 9) | (sz << 6) | d.m));
        gput_ea(g, &d);
        break;
    }
    }
}

static void g_cmp(rng_t *r, grp *g)
{
    int sz = (int)rn(r, 3), v = (int)rn(r, 3);
    ea_t s, d, im;
    if (v == 0) {
        ea_gen(r, sz == 0 ? (M_ANY & ~M_AN) : M_ANY, sz, &s);
        gput(g, (uint16_t)(0xB000 | (rn(r, 8) << 9) | (sz << 6) | s.m));
        gput_ea(g, &s);
    } else if (v == 1) {
        if (sz == 0) sz = 1;
        ea_gen(r, M_ANY, sz, &s);
        gput(g, (uint16_t)(0xB000 | (rn(r, 8) << 9) | ((sz == 1 ? 3 : 7) << 6) | s.m));
        gput_ea(g, &s);
    } else {
        ea_gen(r, M_IMM, sz, &im);
        ea_gen(r, M_DATA_ALT, sz, &d);
        gput(g, (uint16_t)(0x0C00 | (sz << 6) | d.m));
        gput_ea(g, &im);
        gput_ea(g, &d);
    }
}

static void g_logic(rng_t *r, grp *g)
{
    int sz = (int)rn(r, 3), v = (int)rn(r, 4);
    ea_t s, d, im;
    if (v == 0) {                                   /* AND/OR <ea>,Dn */
        uint16_t base = chance(r, 50) ? 0xC000 : 0x8000;
        ea_gen(r, M_DATA_ALL, sz, &s);
        gput(g, (uint16_t)(base | (rn(r, 8) << 9) | (sz << 6) | s.m));
        gput_ea(g, &s);
    } else if (v == 1) {                            /* AND/OR Dn,<ea> */
        uint16_t base = chance(r, 50) ? 0xC000 : 0x8000;
        ea_gen(r, M_MEM_ALT, sz, &d);
        gput(g, (uint16_t)(base | (rn(r, 8) << 9) | ((4 + sz) << 6) | d.m));
        gput_ea(g, &d);
    } else if (v == 2) {                            /* EOR Dn,<ea> */
        ea_gen(r, M_DATA_ALT, sz, &d);
        gput(g, (uint16_t)(0xB000 | (rn(r, 8) << 9) | ((4 + sz) << 6) | d.m));
        gput_ea(g, &d);
    } else {                                        /* ANDI/ORI/EORI */
        static const uint16_t ib[3] = { 0x0200, 0x0000, 0x0A00 };
        ea_gen(r, M_IMM, sz, &im);
        ea_gen(r, M_DATA_ALT, sz, &d);
        gput(g, (uint16_t)(ib[rn(r, 3)] | (sz << 6) | d.m));
        gput_ea(g, &im);
        gput_ea(g, &d);
    }
}

static void g_unary(rng_t *r, grp *g)
{
    int sz = (int)rn(r, 3), v = (int)rn(r, 6);
    ea_t d;
    if (v == 0) { ea_gen(r, M_DATA_ALT, sz, &d); gput(g, (uint16_t)(0x4200 | (sz << 6) | d.m)); gput_ea(g, &d); }
    else if (v == 1) { ea_gen(r, M_DATA_ALT, sz, &d); gput(g, (uint16_t)(0x4400 | (sz << 6) | d.m)); gput_ea(g, &d); }
    else if (v == 2) { ea_gen(r, M_DATA_ALT, sz, &d); gput(g, (uint16_t)(0x4600 | (sz << 6) | d.m)); gput_ea(g, &d); }
    else if (v == 3) { ea_gen(r, M_DATA_ALT, sz, &d); gput(g, (uint16_t)(0x4A00 | (sz << 6) | d.m)); gput_ea(g, &d); }
    else if (v == 4) gput(g, (uint16_t)(0x4880 | rn(r, 8)) + 0x00 + ((chance(r, 50) ? 1u : 0u) << 6));   /* EXT.W (0x4880) / EXT.L (0x48C0) */
    else gput(g, (uint16_t)(0x4840 | rn(r, 8)));                                                        /* SWAP */
}

static void g_lea(rng_t *r, grp *g)
{
    ea_t e;
    if (chance(r, 50)) { ea_gen(r, M_CONTROL, 1, &e); gput(g, (uint16_t)(0x41C0 | (rn(r, 8) << 9) | e.m)); }
    else { ea_gen(r, M_CONTROL, 1, &e); gput(g, (uint16_t)(0x4840 | e.m)); }                           /* PEA */
    gput_ea(g, &e);
}

static void g_exg(rng_t *r, grp *g)
{
    uint32_t a = rn(r, 8), b = rn(r, 8);
    switch (rn(r, 3)) {
    case 0: gput(g, (uint16_t)(0xC140 | (a << 9) | b)); break;     /* Dx,Dy */
    case 1: gput(g, (uint16_t)(0xC148 | (a << 9) | b)); break;     /* Ax,Ay */
    default: gput(g, (uint16_t)(0xC188 | (a << 9) | b)); break;    /* Dx,Ay */
    }
}

static void g_shift(rng_t *r, grp *g)
{
    uint32_t type = rn(r, 4), dr = rn(r, 2), sz = rn(r, 3), reg = rn(r, 8);
    ea_t d;
    if (chance(r, 25)) {                            /* memory form: word, count 1 */
        ea_gen(r, M_MEM_ALT, 1, &d);
        gput(g, (uint16_t)(0xE0C0 | (type << 9) | (dr << 8) | d.m));
        gput_ea(g, &d);
    } else if (chance(r, 50)) {                     /* register count */
        gput(g, (uint16_t)(0xE000 | (rn(r, 8) << 9) | (dr << 8) | (sz << 6) | (1 << 5) | (type << 3) | reg));
    } else {                                        /* immediate count 1..8 (8 is field 0) */
        uint32_t c = 1 + rn(r, 8);
        gput(g, (uint16_t)(0xE000 | ((c & 7) << 9) | (dr << 8) | (sz << 6) | (type << 3) | reg));
    }
}

static void g_bit(rng_t *r, grp *g)
{
    uint32_t tt = rn(r, 4);
    ea_t d;
    if (chance(r, 50)) {                            /* dynamic: bit number in Dn */
        ea_gen(r, tt == 0 ? M_DN | M_MEM_RD : M_DN | M_MEM_ALT, 0, &d);
        gput(g, (uint16_t)(0x0100 | (rn(r, 8) << 9) | (tt << 6) | d.m));
        gput_ea(g, &d);
    } else {                                        /* static: bit number in the extension word */
        ea_gen(r, tt == 0 ? M_DN | M_MEM_RD : M_DN | M_MEM_ALT, 0, &d);    /* (BTST with an immediate operand is illegal in MINEM: not generated) */
        gput(g, (uint16_t)(0x0800 | (tt << 6) | d.m));
        gput(g, (uint16_t)rnext(r));
        gput_ea(g, &d);
    }
}

static void g_mul(rng_t *r, grp *g)
{
    ea_t s;
    ea_gen(r, M_DATA_ALL, 1, &s);
    gput(g, (uint16_t)((chance(r, 50) ? 0xC0C0 : 0xC1C0) | (rn(r, 8) << 9) | s.m));
    gput_ea(g, &s);
}

static void g_div(rng_t *r, grp *g)
{
    uint32_t k = rn(r, 8);
    ea_t s;
    gput(g, (uint16_t)(0x0040 | k));                /* ORI.W #v,Dk: the divisor's low word becomes nonzero */
    gput(g, (uint16_t)(1 + rn(r, 65535)));
    if (chance(r, 50)) { s.m = (uint16_t)k; s.nx = 0; }
    else { s.m = 60; s.nx = 1; s.x[0] = (uint16_t)(1 + rn(r, 65535)); }
    gput(g, (uint16_t)((chance(r, 50) ? 0x80C0 : 0x81C0) | (rn(r, 8) << 9) | s.m));
    gput_ea(g, &s);
}

static void g_movem(rng_t *r, grp *g)
{
    uint32_t sz = rn(r, 2);
    uint16_t mask = (uint16_t)(chance(r, 8) ? 0 : chance(r, 14) ? 0xffff : rn(r, 65536));
    ea_t e;
    if (chance(r, 50)) { ea_gen(r, M_IND | M_PD | M_D16 | M_D8 | M_ABSW | M_ABSL, 1, &e); gput(g, (uint16_t)(0x4880 | (sz << 6) | e.m)); }
    else { ea_gen(r, M_IND | M_PI | M_D16 | M_D8 | M_ABSW | M_ABSL | M_PCD16 | M_PCD8, 1, &e); gput(g, (uint16_t)(0x4C80 | (sz << 6) | e.m)); }
    gput(g, mask);
    gput_ea(g, &e);
}

static void g_link(rng_t *r, grp *g)
{
    if (chance(r, 60)) { gput(g, (uint16_t)(0x4E50 | rn(r, 8))); gput(g, (uint16_t)rnext(r)); }
    else gput(g, (uint16_t)(0x4E58 | rn(r, 8)));
}

static void g_scc(rng_t *r, grp *g)
{
    ea_t d;
    ea_gen(r, M_DATA_ALT, 0, &d);
    gput(g, (uint16_t)(0x50C0 | (rn(r, 16) << 8) | d.m));
    gput_ea(g, &d);
}

static void g_branch(rng_t *r, grp *g, int i, int ngen)
{
    if (chance(r, 30)) {                            /* DBcc Dn,target (16-bit displacement only) */
        gput(g, (uint16_t)(0x50C8 | (rn(r, 16) << 8) | rn(r, 8)));
        gput(g, 0);
        g->fix = FX_BR; g->fpos = 1; g->shortable = 0;
    } else {                                        /* Bcc / BRA / BSR (cc 0 = BRA, 1 = BSR) */
        gput(g, (uint16_t)(0x6000 | (rn(r, 16) << 8)));
        gput(g, 0);
        g->fix = FX_BR; g->fpos = 1; g->shortable = 1;
    }
    g->tgt = pick_tgt(r, i, ngen);
}

static void g_jump(rng_t *r, grp *g, int i, int ngen)
{
    switch (rn(r, 4)) {
    case 0: gput(g, 0x4EF9); gput(g, 0); gput(g, 0); break;                         /* JMP abs.l */
    case 1: gput(g, 0x4EB9); gput(g, 0); gput(g, 0); break;                         /* JSR abs.l */
    case 2: gput(g, (uint16_t)(0x41F9 | (rn(r, 8) << 9))); gput(g, 0); gput(g, 0);  /* LEA abs.l,An */
            gput(g, (uint16_t)(0x4ED0 | (g->w[0] >> 9 & 7))); break;                 /* JMP (An) */
    default: gput(g, 0x4879); gput(g, 0); gput(g, 0); gput(g, 0x4E75); break;     /* PEA abs.l; RTS */
    }
    g->fix = FX_ABS; g->fpos = 1;
    g->tgt = pick_tgt(r, i, ngen);
}

static void g_sr(rng_t *r, grp *g)
{
    ea_t e;
    switch (rn(r, 10)) {
    case 0: ea_gen(r, M_DATA_ALT, 1, &e); gput(g, (uint16_t)(0x40C0 | e.m)); gput_ea(g, &e); break;    /* MOVE from SR */
    case 1: ea_gen(r, M_DATA_ALL, 1, &e); gput(g, (uint16_t)(0x44C0 | e.m)); gput_ea(g, &e); break;    /* MOVE to CCR (MOVE from CCR, 0x42C0, is 68010+: not generated) */
    case 2: ea_gen(r, M_DATA_ALL, 1, &e); gput(g, (uint16_t)(0x44C0 | e.m)); gput_ea(g, &e); break;
    case 3: gput(g, 0x003C); gput(g, (uint16_t)rnext(r)); break;                                    /* ORI to CCR */
    case 4: gput(g, 0x023C); gput(g, (uint16_t)rnext(r)); break;                                    /* ANDI to CCR */
    case 5: gput(g, 0x0A3C); gput(g, (uint16_t)rnext(r)); break;                                    /* EORI to CCR */
    case 6: gput(g, 0x007C); gput(g, (uint16_t)rn(r, 32)); break;                                   /* ORI to SR */
    case 7: gput(g, 0x027C); gput(g, (uint16_t)(0xFF00 | rn(r, 32))); break;                        /* ANDI to SR */
    case 8: gput(g, 0x0A7C); gput(g, (uint16_t)rn(r, 32)); break;                                   /* EORI to SR */
    default: gput(g, 0x46FC); gput(g, (uint16_t)(0x2700 | rn(r, 32))); break;                       /* MOVE #imm,SR */
    }
}

static void g_bcd(rng_t *r, grp *g)
{
    uint32_t rx = rn(r, 8), ry = rn(r, 8), rm = rn(r, 2);
    switch (rn(r, 3)) {
    case 0: gput(g, (uint16_t)(0xC100 | (rx << 9) | (rm << 3) | ry)); break;     /* ABCD */
    case 1: gput(g, (uint16_t)(0x8100 | (rx << 9) | (rm << 3) | ry)); break;     /* SBCD */
    default: { ea_t e; ea_gen(r, M_DATA_ALT, 0, &e); gput(g, (uint16_t)(0x4800 | e.m)); gput_ea(g, &e); break; }   /* NBCD */
    }
}

static void g_fb(rng_t *r, grp *g)
{
    uint32_t sz = rn(r, 3), rx = rn(r, 8), ry = rn(r, 8), rm = rn(r, 2);
    ea_t e;
    switch (rn(r, 5)) {
    case 0: ea_gen(r, M_DATA_ALT, 0, &e); gput(g, (uint16_t)(0x4AC0 | e.m)); gput_ea(g, &e); break;                 /* TAS */
    case 1: gput(g, (uint16_t)(0xD100 | (rx << 9) | (sz << 6) | (rm << 3) | ry)); break;                              /* ADDX */
    case 2: gput(g, (uint16_t)(0x9100 | (rx << 9) | (sz << 6) | (rm << 3) | ry)); break;                              /* SUBX */
    case 3: ea_gen(r, M_DATA_ALT, (int)sz, &e); gput(g, (uint16_t)(0x4000 | (sz << 6) | e.m)); gput_ea(g, &e); break; /* NEGX */
    default:
        if (chance(r, 50)) gput(g, (uint16_t)(0xB108 | (rx << 9) | (sz << 6) | ry));                                  /* CMPM */
        else { gput(g, (uint16_t)(0x0108 | (rx << 9) | (rn(r, 4) << 6) | ry)); gput(g, (uint16_t)rnext(r)); }         /* MOVEP */
        break;
    }
}

static void gen_group(rng_t *r, grp *g, int i, int ngen, uint32_t enabled)
{
    int fam, tries = 0;
    do { fam = (int)rn(r, NFAM); } while (!((enabled >> fam) & 1) && ++tries < 1000);
    memset(g, 0, sizeof *g);
    g->fam = fam; g->tgt = ngen; g->fix = FX_NONE;
    switch (fam) {
    case FAM_MOVE: g_move(r, g); break;
    case FAM_ADD: g_add(r, g); break;
    case FAM_CMP: g_cmp(r, g); break;
    case FAM_LOGIC: g_logic(r, g); break;
    case FAM_UNARY: g_unary(r, g); break;
    case FAM_LEA: g_lea(r, g); break;
    case FAM_EXG: g_exg(r, g); break;
    case FAM_SHIFT: g_shift(r, g); break;
    case FAM_BIT: g_bit(r, g); break;
    case FAM_MUL: g_mul(r, g); break;
    case FAM_DIV: g_div(r, g); break;
    case FAM_MOVEM: g_movem(r, g); break;
    case FAM_LINK: g_link(r, g); break;
    case FAM_SCC: g_scc(r, g); break;
    case FAM_BRANCH: g_branch(r, g, i, ngen); break;
    case FAM_JUMP: g_jump(r, g, i, ngen); break;
    case FAM_SR: g_sr(r, g); break;
    case FAM_BCD: g_bcd(r, g); break;
    default: g_fb(r, g); break;
    }
}

/* ======================================================================================================= a case */
typedef struct {
    grp G[MAXG]; int ngen;
    int win;                          /* 0 RAM, 1 ROM, 2 code RAM */
    uint32_t off, base;               /* program placement inside the window, and its guest address */
    uint32_t d[8], a[8], pc, ccr;
    int nsl; uint32_t sl[MAXSL];      /* slice lengths, cycles */
    uint32_t pr, pq, pc2;             /* pool offsets of the RAM, ROM and code RAM images */
    /* placement results */
    int na, ag[MAXG], ct[MAXG], sh[MAXG];
    uint32_t ad[MAXG + 1];
    uint8_t prog[2 * 12 * MAXG + 8]; int plen;
} case_t;

static uint8_t POOL[POOLSZ];
static uint8_t IM_RAM[W0_SZ], IM_ROM[W1_SZ], IM_CODE[W2_SZ];

/* everything random about a case, in a fixed order: the groups first (so -case and the minimizer regenerate them exactly) */
static void case_gen(case_t *c, uint64_t seed, long idx)
{
    rng_t r;
    int i, k;
    uint32_t enabled = cfg.only;
    r.s = seed * 0x9E3779B97F4A7C15ull ^ ((uint64_t)idx * 0xD1B54A32D192ED03ull) ^ 0x1234567ull;
    rnext(&r); rnext(&r);
    memset(c, 0, sizeof *c);
    if (cfg.len_set) c->ngen = 1 + (int)rn(&r, (uint32_t)cfg.len);
    else if (chance(&r, 3)) c->ngen = 30 + (int)rn(&r, 7);
    else c->ngen = 1 + (int)rn(&r, (uint32_t)cfg.len);
    for (i = 0; i < c->ngen; i++) gen_group(&r, &c->G[i], i, c->ngen, enabled);
    {
        uint32_t p = rn(&r, 100);
        c->win = p < 50 ? 1 : p < 75 ? 2 : 0;
        if (c->win == 1) c->off = rn(&r, 0xf000) & ~1u;
        else if (c->win == 2) c->off = rn(&r, 0x3000) & ~1u;
        else c->off = (0x8000u + (rn(&r, 0x7000) & ~1u));
        c->base = WBASE[c->win] + c->off;
    }
    for (k = 0; k < 8; k++) {
        uint32_t p = rn(&r, 100);
        if (p < 15) c->d[k] = 0;
        else if (p < 25) c->d[k] = 1 + rn(&r, 255);
        else if (p < 35) c->d[k] = 0xffffffffu;
        else if (p < 45) c->d[k] = chance(&r, 50) ? 0x8000u : 0x7fffu;
        else c->d[k] = (uint32_t)rnext(&r);
    }
    for (k = 0; k < 7; k++) c->a[k] = pool_addr(&r);
    c->a[7] = 0x8000u + (rn(&r, 0x7000) & ~1u);
    if (chance(&r, 20)) c->a[7] |= 1;               /* odd stack pointer (MINEM tolerates it, both sides must agree) */
    c->ccr = rn(&r, 32);
    c->pc = c->base;
    c->pr = rn(&r, POOLSZ - W0_SZ);
    c->pq = rn(&r, POOLSZ - W1_SZ);
    c->pc2 = rn(&r, POOLSZ - W2_SZ);
    if (cfg.slice_mode == 0 || (cfg.slice_mode == 1 && chance(&r, 80))) { c->nsl = 1; c->sl[0] = 4000; }
    else {
        c->nsl = 1 + (int)rn(&r, 4);
        for (k = 0; k < c->nsl; k++) c->sl[k] = 1 + rn(&r, 90);
    }
}

/* the active groups (act: NULL = all), the layout (iterative: an 8-bit branch whose displacement stops fitting goes back to the
 * 16-bit form) and the encoding into c->prog; the images of the three windows (pool contents, then the program and the vectors) */
static void case_place(case_t *c, const uint8_t *act)
{
    int map[MAXG + 1], nact = 0, nxt, t, k, changed, p;
    int ngen = c->ngen;
    for (t = 0; t < ngen; t++) if (!act || act[t]) c->ag[nact++] = t;
    c->na = nact;
    nxt = nact;
    map[ngen] = nact;
    for (t = ngen - 1; t >= 0; t--) {
        if (!act || act[t]) { nxt--; map[t] = nxt; }
        else map[t] = nxt;
    }
    for (k = 0; k < nact; k++) {
        grp *g = &c->G[c->ag[k]];
        c->ct[k] = g->fix ? map[g->tgt] : 0;
        c->sh[k] = (g->fix == FX_BR && g->shortable);
    }
    c->ad[0] = c->base;
    for (;;) {
        for (k = 0; k < nact; k++) c->ad[k + 1] = c->ad[k] + (uint32_t)(c->sh[k] ? 2 : 2 * c->G[c->ag[k]].n);
        changed = 0;
        for (k = 0; k < nact; k++) {
            if (!c->sh[k]) continue;
            {
                int32_t disp = (int32_t)c->ad[c->ct[k]] - (int32_t)(c->ad[k] + 2);
                if (!(disp >= -128 && disp <= 127 && disp != 0 && disp != -1)) { c->sh[k] = 0; changed = 1; }
            }
        }
        if (!changed) break;
    }
    p = 0;
    for (k = 0; k < nact; k++) {
        const grp *g = &c->G[c->ag[k]];
        uint16_t w[12];
        int n = g->n, j;
        memcpy(w, g->w, sizeof w);
        if (g->fix == FX_BR) {
            int32_t disp = (int32_t)c->ad[c->ct[k]] - (int32_t)(c->ad[k] + 2);
            if (c->sh[k]) {
                w[0] = (uint16_t)((w[0] & 0xff00) | ((uint32_t)disp & 0xff));
                n = 1;
            } else w[1] = (uint16_t)disp;
        } else if (g->fix == FX_ABS) {
            uint32_t a = c->ad[c->ct[k]];
            w[g->fpos] = (uint16_t)(a >> 16);
            w[g->fpos + 1] = (uint16_t)a;
        }
        for (j = 0; j < n; j++) { c->prog[p++] = (uint8_t)(w[j] >> 8); c->prog[p++] = (uint8_t)w[j]; }
    }
    c->prog[p++] = 0x60; c->prog[p++] = 0xFE;      /* terminator: BRA.S * */
    c->plen = p;
    /* the images */
    memcpy(IM_RAM, POOL + c->pr, W0_SZ);
    memcpy(IM_ROM, POOL + c->pq, W1_SZ);
    memcpy(IM_CODE, POOL + c->pc2, W2_SZ);
    IM_RAM[0] = 0; IM_RAM[1] = 0; IM_RAM[2] = 0x7f; IM_RAM[3] = 0x00;           /* the reset SSP vector */
    IM_RAM[4] = (uint8_t)(c->base >> 24); IM_RAM[5] = (uint8_t)(c->base >> 16);   /* the reset PC vector */
    IM_RAM[6] = (uint8_t)(c->base >> 8); IM_RAM[7] = (uint8_t)c->base;
    {
        uint8_t *dst = c->win == 0 ? IM_RAM : c->win == 1 ? IM_ROM : IM_CODE;
        memcpy(dst + c->off, c->prog, (size_t)c->plen);
    }
}

/* ======================================================================================================= runs and comparison */
typedef struct { uint32_t d[8], a[8], pc, ccr; long long total, resid; } snap_t;
typedef struct { uint8_t rw, slice; uint32_t addr; uint16_t mask, val; long long t; } lent_t;
static snap_t SN[2][MAXSL];
static int NSN[2];
static lent_t LG[2][LOGMAX];
static int NLG[2], LOVF[2];
static int cur_run, cur_slice;
static uint8_t FM[2][W0_SZ + W1_SZ + W2_SZ];          /* the final windows: RAM, ROM, code RAM */
static int (*jit_hook_fn)(void);                      /* jit_bridge.c's hook, as jb_init installed it */
static int clob_seen;                                 /* the oracle changed a program byte during the run (see run_side) */

static uint16_t dev_val(uint32_t addr, uint16_t mask, int seq)
{
    uint32_t h = addr * 0x9E3779B1u ^ (uint32_t)seq * 0x85EBCA77u ^ (uint32_t)mask * 0xC2B2AE3Du;
    h ^= h >> 15; h *= 0x2C1B3C6Du; h ^= h >> 12;
    return (uint16_t)h;
}

static void dev_log(int rw, uint32_t addr, uint16_t mask, uint16_t val)
{
    lent_t *e;
    if (NLG[cur_run] >= LOGMAX) { LOVF[cur_run] = 1; return; }
    e = &LG[cur_run][NLG[cur_run]++];
    e->rw = (uint8_t)rw; e->slice = (uint8_t)cur_slice; e->addr = addr & 0xffffffu; e->mask = mask; e->val = val;
    e->t = CM_total_executed_now();
}

/* the machine's bus for everything outside the windows (MMDV_Access in minem_glue.c calls these) */
uint16_t bus_read16(uint32_t addr, uint16_t mask)
{
    uint16_t v = dev_val(addr & 0xffffffu, mask, NLG[cur_run]);
    dev_log(0, addr, mask, v);
    return v;
}
void bus_write16(uint32_t addr, uint16_t data, uint16_t mask) { dev_log(1, addr, mask, data); }

static void snap(int side, int k)
{
    snap_t *s = &SN[side][k];
    ui5r d[8], a[8], pc, ccr;
    int i;
    CM_jit_get_state(d, a, &pc, &ccr);
    for (i = 0; i < 8; i++) { s->d[i] = d[i]; s->a[i] = a[i]; }
    s->pc = pc; s->ccr = ccr;
    s->total = CM_total_executed();
    s->resid = CM_residual();
}

static void run_side(const case_t *c, int side)
{
    uint64_t tgt = 0;
    int k;
    ui5r d[8], a[8];
    for (k = 0; k < 8; k++) { d[k] = c->d[k]; a[k] = c->a[k]; }
    cur_run = side;
    memcpy(W_RAM, IM_RAM, W0_SZ);
    memcpy(W_ROM, IM_ROM, W1_SZ);
    memcpy(W_CODE, IM_CODE, W2_SZ);
    mm_reset();                                       /* the reset sequence reads the vectors; also flushes the JIT's blocks */
    CM_jit_set_state(d, a, c->pc, c->ccr);
    CM_jit_hook = side ? jit_hook_fn : NULL;
    NLG[side] = 0; LOVF[side] = 0;
    NSN[side] = c->nsl;
    CM_exc_last = -1;
    clob_seen = 0;
    for (k = 0; k < c->nsl; k++) {
        cur_slice = k;
        tgt += c->sl[k];
        mm_run(tgt);
        snap(side, k);
        if (side == 0) {                             /* a program byte changed at any slice end (even if restored later) */
            const uint8_t *wb = c->win == 0 ? W_RAM : c->win == 1 ? W_ROM : W_CODE;
            if (memcmp(wb + c->off, c->prog, (size_t)c->plen) != 0) clob_seen = 1;
        }
    }
    memcpy(FM[side], W_RAM, W0_SZ);
    memcpy(FM[side] + W0_SZ, W_ROM, W1_SZ);
    memcpy(FM[side] + W0_SZ + W1_SZ, W_CODE, W2_SZ);
    CM_jit_hook = NULL;
}

enum { K_NONE, K_REG, K_PC, K_CCR, K_CYC, K_DEV, K_MEM, K_PCHI, K_COUNT, K_FPE_JIT };
static const char *kind_name[] = { "none", "regs", "pc", "ccr", "cycles", "device", "memory", "pc-hi", "count", "host-fault" };

/* the first difference between the oracle (side 0) and the JIT (side 1); desc gets a one-line account of it */
static int compare(const case_t *c, int *slice_out, char *desc, size_t dsz)
{
    int k, i;
    (void)c;
    if (NSN[0] != NSN[1]) { snprintf(desc, dsz, "slice count %d vs %d", NSN[0], NSN[1]); return K_COUNT; }
    for (k = 0; k < NSN[0]; k++) {
        const snap_t *o = &SN[0][k], *j = &SN[1][k];
        for (i = 0; i < 8; i++)
            if (o->d[i] != j->d[i]) { *slice_out = k; snprintf(desc, dsz, "D%d oracle %08x jit %08x after slice %d", i, o->d[i], j->d[i], k); return K_REG; }
        for (i = 0; i < 8; i++)
            if (o->a[i] != j->a[i]) { *slice_out = k; snprintf(desc, dsz, "A%d oracle %08x jit %08x after slice %d", i, o->a[i], j->a[i], k); return K_REG; }
        if (o->pc != j->pc) {
            *slice_out = k;
            if ((o->pc & 0xffffffu) == j->pc) { snprintf(desc, dsz, "PC high byte: oracle %08x jit %06x after slice %d (the bridge keeps 24 bits)", o->pc, j->pc, k); return K_PCHI; }
            snprintf(desc, dsz, "PC oracle %08x jit %08x after slice %d", o->pc, j->pc, k);
            return K_PC;
        }
        if (o->ccr != j->ccr) { *slice_out = k; snprintf(desc, dsz, "CCR oracle %02x jit %02x after slice %d", o->ccr, j->ccr, k); return K_CCR; }
        if (o->total != j->total) { *slice_out = k; snprintf(desc, dsz, "executed oracle %lld jit %lld (scaled) after slice %d", o->total, j->total, k); return K_CYC; }
        if (o->resid != j->resid) { *slice_out = k; snprintf(desc, dsz, "residual oracle %lld jit %lld after slice %d", o->resid, j->resid, k); return K_CYC; }
    }
    if (NLG[0] != NLG[1]) { *slice_out = NSN[0] - 1; snprintf(desc, dsz, "device accesses %d vs %d", NLG[0], NLG[1]); return K_DEV; }
    for (i = 0; i < NLG[0]; i++) {
        const lent_t *o = &LG[0][i], *j = &LG[1][i];
        if (o->rw != j->rw || o->addr != j->addr || o->mask != j->mask || o->val != j->val || (!cfg.noic && o->t != j->t) || o->slice != j->slice) {
            *slice_out = o->slice;
            snprintf(desc, dsz, "device #%d: oracle %s %06x mask %04x val %04x t %lld | jit %s %06x mask %04x val %04x t %lld",
                     i, o->rw ? "W" : "R", o->addr, o->mask, o->val, o->t, j->rw ? "W" : "R", j->addr, j->mask, j->val, j->t);
            return K_DEV;
        }
    }
    for (i = 0; i < W0_SZ + W1_SZ + W2_SZ; i++)
        if (FM[0][i] != FM[1][i]) {
            uint32_t off = (uint32_t)i;
            const char *reg = off < W0_SZ ? "RAM" : off < W0_SZ + W1_SZ ? "ROM" : "CODE";
            uint32_t ro = off < W0_SZ ? off : off < W0_SZ + W1_SZ ? off - W0_SZ : off - W0_SZ - W1_SZ;
            *slice_out = NSN[0] - 1;
            snprintf(desc, dsz, "%s+%04x oracle %02x jit %02x", reg, ro, FM[0][i], FM[1][i]);
            return K_MEM;
        }
    return K_NONE;
}

/* ======================================================================================================= reporting */
static void print_words(const case_t *c)
{
    int i;
    for (i = 0; i < c->plen; i += 2) printf("%04x ", (c->prog[i] << 8) | c->prog[i + 1]);
    printf("\n");
}

static void print_case(const case_t *c, long idx)
{
    int k, i;
    printf("case %ld: %d groups, %s at %06x, %d slices (", idx, c->ngen, c->win == 0 ? "RAM" : c->win == 1 ? "ROM" : "CODE", c->base, c->nsl);
    for (k = 0; k < c->nsl; k++) printf("%s%u", k ? "," : "", c->sl[k]);
    printf(" cycles)\n  program (%d bytes): ", c->plen);
    print_words(c);
    printf("  groups:");
    for (k = 0; k < c->na; k++) printf(" [%06x %s]", c->ad[k], fam_name[c->G[c->ag[k]].fam]);
    printf("\n  init: ");
    for (i = 0; i < 8; i++) printf("D%d=%08x ", i, c->d[i]);
    printf("\n        ");
    for (i = 0; i < 8; i++) printf("A%d=%08x ", i, c->a[i]);
    printf("CCR=%02x\n", c->ccr);
}

static void print_runs(const case_t *c)
{
    int side, k;
    for (side = 0; side < 2; side++) {
        printf("  %s:\n", side ? "jit" : "oracle");
        for (k = 0; k < NSN[side]; k++)
            printf("    slice %d: pc %06x ccr %02x executed %lld residual %lld  D0 %08x D7 %08x A7 %08x\n", k, SN[side][k].pc,
                   SN[side][k].ccr, SN[side][k].total, SN[side][k].resid, SN[side][k].d[0], SN[side][k].d[7], SN[side][k].a[7]);
        printf("    device accesses: %d%s\n", NLG[side], LOVF[side] ? " (overflow)" : "");
        if (cfg.verbose)
            for (k = 0; k < NLG[side] && k < 40; k++)
                printf("      #%d %s %06x mask %04x val %04x t %lld slice %d\n", k, LG[side][k].rw ? "W" : "R", LG[side][k].addr,
                       LG[side][k].mask, LG[side][k].val, LG[side][k].t, LG[side][k].slice);
    }
    (void)c;
}

/* mismatch classes: (family of the group the slice started in, kind) */
#define MAXCLS 256
static struct { char fam[16]; int kind; long n; long first; int ng; } CLS[MAXCLS];
static int NCLS;
static void class_add(const char *fam, int kind, long idx, int ng)
{
    int i;
    for (i = 0; i < NCLS; i++)
        if (!strcmp(CLS[i].fam, fam) && CLS[i].kind == kind) { CLS[i].n++; return; }
    if (NCLS < MAXCLS) {
        strncpy(CLS[NCLS].fam, fam, sizeof CLS[NCLS].fam - 1); CLS[NCLS].fam[sizeof CLS[NCLS].fam - 1] = 0;
        CLS[NCLS].kind = kind; CLS[NCLS].n = 1; CLS[NCLS].first = idx; CLS[NCLS].ng = ng; NCLS++;
    }
}

/* the family of the group that contains the given address (the program's own groups) */
static const char *fam_at(const case_t *c, uint32_t pc)
{
    int k;
    for (k = 0; k < c->na; k++) {
        if (pc >= c->ad[k] && pc < c->ad[k + 1]) return fam_name[c->G[c->ag[k]].fam];
    }
    return "terminator";
}

/* MINEM's DIVS computes the host's signed division: a dividend of -2^31 divided by -1 traps (SIGFPE) on x86. A guest program can
 * reach it, so the host core dies. The harness catches the trap in each run, skips the case and counts it (a defect report, not a
 * mismatch: the oracle's own host crashes). */
static sigjmp_buf fpe_jb;
static volatile sig_atomic_t fpe_armed = 0;
static long nfpe = 0;
extern int CM_in_call;
static void on_fpe(int sig)
{
    if (fpe_armed) siglongjmp(fpe_jb, 1);
    signal(sig, SIG_DFL);
    raise(sig);
}

/* one eval: the oracle, the JIT, the comparison. Returns K_NONE (equal), a kind (mismatch), or -1 (skipped: the oracle clobbered the
 * program, or a host trap in the core) */
static int eval_case(case_t *c, const uint8_t *act, int inject, long idx, int *slice, char *desc, size_t dsz)
{
    int kind;
    case_place(c, act);
    fpe_armed = 1;
    if (sigsetjmp(fpe_jb, 1)) {
        fpe_armed = 0;
        CM_in_call = 0;
        nfpe++;
        snprintf(desc, dsz, "host SIGFPE in MINEM (DIVS -2^31 / -1)");
        return -1;
    }
    run_side(c, 0);
    fpe_armed = 0;
    if (clob_seen || memcmp(FM[0] + (c->win == 0 ? 0 : c->win == 1 ? W0_SZ : W0_SZ + W1_SZ) + c->off, c->prog, (size_t)c->plen) != 0) return -1;
    fpe_armed = 1;
    if (sigsetjmp(fpe_jb, 1)) {
        fpe_armed = 0;
        CM_in_call = 0;
        snprintf(desc, dsz, "host SIGFPE in the JIT run only (the oracle did not trap)");
        return K_FPE_JIT;
    }
    run_side(c, 1);
    fpe_armed = 0;
    if (inject) {
        int what = (int)(idx % 8);
        if (what == 6 && NLG[1] == 0) what = 5;
        switch (what) {
        case 0: SN[1][NSN[1] - 1].d[idx % 8] ^= 1u << (idx % 31); break;
        case 1: SN[1][NSN[1] - 1].a[idx % 8] ^= 1u << (idx % 31); break;
        case 2: SN[1][NSN[1] - 1].pc ^= 2; break;
        case 3: SN[1][NSN[1] - 1].ccr ^= 1u << (idx % 5); break;
        case 4: SN[1][NSN[1] - 1].total += 64; break;
        case 5: FM[1][1234 + (idx % 1000)] ^= 1; break;
        case 6: LG[1][NLG[1] - 1].val ^= 1; break;
        default: SN[1][NSN[1] - 1].resid += 64; break;
        }
    }
    kind = compare(c, slice, desc, dsz);
    return kind;
}

/* the family of the group the slice started in (the oracle's PC at the slice's start), for the mismatch class */
static const char *class_fam(const case_t *c, int slice)
{
    uint32_t pc = slice > 0 ? SN[0][slice - 1].pc : c->base;
    return fam_at(c, pc);
}

static long nmis = 0, ncmp = 0, nskip = 0;
static uint32_t forced[MAXSL];                       /* -sl: forced slice lengths (-case) */
static int nforced = 0;

/* reduce a mismatching program: drop groups one at a time (last first) while some difference remains; the branch targets of the
 * dropped groups go to the next kept group. Then report the reduced program, its state and both runs. */
static void minimize_and_report(case_t *c, long idx, const char *desc)
{
    uint8_t act[MAXG];
    int t, changed = 1, kept;
    char d2[256];
    int s2 = 0;
    for (t = 0; t < c->ngen; t++) act[t] = 1;
    while (!cfg.nomin && changed) {
        changed = 0;
        for (t = c->ngen - 1; t >= 0; t--) {
            int r, kk, nact = 0;
            case_t c2;
            if (!act[t]) continue;
            for (kk = 0; kk < c->ngen; kk++) nact += act[kk];
            if (nact == 1) break;
            act[t] = 0;
            c2 = *c;
            r = eval_case(&c2, act, 0, idx, &s2, d2, sizeof d2);
            if (r > 0) changed = 1;
            else act[t] = 1;
        }
    }
    {
        case_t c3 = *c;
        int r;
        r = eval_case(&c3, cfg.nomin ? NULL : act, 0, idx, &s2, d2, sizeof d2);
        kept = 0;
        for (t = 0; t < c->ngen; t++) kept += cfg.nomin ? 1 : act[t];
        printf("MISMATCH case %ld (seed %llu): %s\n", idx, (unsigned long long)cfg.seed, desc);
        printf("  reduced to %d of %d groups:", kept, c->ngen);
        for (t = 0; t < c->ngen; t++) if (cfg.nomin || act[t]) printf(" %s", fam_name[c->G[t].fam]);
        printf("\n");
        print_case(&c3, idx);
        printf("  reduced run (%s): %s\n", r > 0 ? "still differs" : "no longer differs (reduction stopped early)", d2);
        print_runs(&c3);
    }
}

/* ======================================================================================================= main */
static double now_s(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec + ts.tv_nsec * 1e-9;
}

static uint32_t parse_only(const char *s)
{
    uint32_t m = 0;
    char buf[256];
    char *tok;
    int f;
    strncpy(buf, s, sizeof buf - 1); buf[sizeof buf - 1] = 0;
    for (tok = strtok(buf, ","); tok; tok = strtok(NULL, ",")) {
        for (f = 0; f < NFAM; f++) if (!strcmp(tok, fam_name[f])) m |= 1u << f;
        if (!strcmp(tok, "all")) m = 0xffffffffu;
    }
    return m ? m : 0xffffffffu;
}

int main(int argc, char **argv)
{
    long idx, start = 0;
    int i;
    double t0, t1;
    long cases_run = 0;
    uint64_t rs = 0x5eed5eedull;
    unsigned dbgop = 0xffffffffu;

    for (i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "-n") && i + 1 < argc) cfg.ncases = atol(argv[++i]);
        else if (!strcmp(argv[i], "-seed") && i + 1 < argc) cfg.seed = strtoull(argv[++i], NULL, 10);
        else if (!strcmp(argv[i], "-len") && i + 1 < argc) { cfg.len = atoi(argv[++i]); cfg.len_set = 1; if (cfg.len < 1) cfg.len = 1; if (cfg.len > 36) cfg.len = 36; }
        else if (!strcmp(argv[i], "-only") && i + 1 < argc) cfg.only = parse_only(argv[++i]);
        else if (!strcmp(argv[i], "-k") && i + 1 < argc) cfg.keep = atoi(argv[++i]);
        else if (!strcmp(argv[i], "-case") && i + 1 < argc) cfg.only_case = atol(argv[++i]);
        else if (!strcmp(argv[i], "-v")) cfg.verbose = 1;     /* with -case: also the device logs */
        else if (!strcmp(argv[i], "-q")) cfg.quiet = 1;
        else if (!strcmp(argv[i], "-dev")) cfg.dev = 1;
        else if (!strcmp(argv[i], "-slice")) cfg.slice_mode = 2;
        else if (!strcmp(argv[i], "-noslice")) cfg.slice_mode = 0;
        else if (!strcmp(argv[i], "-inject")) cfg.inject = 1;
        else if (!strcmp(argv[i], "-nomin")) cfg.nomin = 1;
        else if (!strcmp(argv[i], "-noic")) cfg.noic = 1;
        else if (!strcmp(argv[i], "-list")) cfg.list = 1;      /* one line per mismatch: case, kind, family */
        else if (!strcmp(argv[i], "-sl") && i + 1 < argc) {    /* with -case: these slice lengths (cycles), in order */
            char *tok, buf[1024];
            strncpy(buf, argv[++i], sizeof buf - 1); buf[sizeof buf - 1] = 0;
            for (tok = strtok(buf, ","); tok && nforced < MAXSL; tok = strtok(NULL, ",")) forced[nforced++] = (uint32_t)strtoul(tok, NULL, 10);
        }
        else if (!strcmp(argv[i], "-dbgop") && i + 1 < argc) dbgop = (unsigned)strtoul(argv[++i], NULL, 16);   /* cycle-table dump */
        else if (!strcmp(argv[i], "-dbgcost")) dbgop = 0xfffffffeu;                                          /* pre-charge vs base, all families */
        else { fprintf(stderr, "usage: %s [-n N] [-seed S] [-len N] [-only fam,..] [-k N] [-case N] [-v] [-q] [-dev] [-slice|-noslice] [-inject] [-nomin]\n", argv[0]); return 2; }
    }
    for (i = 0; i < (int)POOLSZ; i++) { if ((i & 7) == 0) rs = rs * 6364136223846793005ull + 1442695040888963407ull; POOL[i] = (uint8_t)(rs >> ((i & 7) * 8)); }

    /* the machine: the three windows (the order is the one a machine with no name gets from jb_windows) */
    MEMREG[0] = (memreg68){ 0x000000u, 0x010000u, W_RAM, 1 };
    MEMREG[1] = (memreg68){ 0x200000u, 0x210000u, W_ROM, 0 };
    MEMREG[2] = (memreg68){ 0x300000u, 0x304000u, W_CODE, 1 };
    NMEMREG = 3;
    mm_init();
    jb_init();
    jit_hook_fn = CM_jit_hook;
    if (!jit_hook_fn) { fprintf(stderr, "jit_fuzz68: the JIT is not available on this host\n"); return 2; }
    signal(SIGFPE, on_fpe);
    if (dbgop == 0xfffffffeu) {                       /* -dbgcost: the opcodes whose MINEM pre-charge is not the JIT's base cost, by family */
        unsigned op, nd[NFAM + 1] = { 0 }, nt[NFAM + 1] = { 0 };
        for (op = 0; op < 65536; op++) {
            unsigned f = CM_FAM[op];
            int dec = CM_jit_decode_cost(op), base = CM_BASE[op];
            if (f == 255) continue;
            nt[f < NFAM ? f : NFAM]++;
            if (dec != base) nd[f < NFAM ? f : NFAM]++;
        }
        for (op = 0; op < NFAM + 1; op++) if (nt[op]) printf("cmd family %u: %u opcodes, %u with decode cost != base\n", op, nt[op], nd[op]);
        return 0;
    }
    if (dbgop != 0xffffffffu) {
        printf("opcode %04x: decode cost (MINEM pre-charge) %d cycles, table base %d, table alt %d, family %u\n", dbgop,
               CM_jit_decode_cost(dbgop), CM_BASE[dbgop], CM_ALT[dbgop], (unsigned)CM_FAM[dbgop]);
        return 0;
    }

    t0 = now_s();
    if (cfg.only_case >= 0) { start = cfg.only_case; cfg.ncases = 1; }
    for (idx = start; cases_run < cfg.ncases; idx++) {
        static case_t C;
        int kind, slice = 0;
        char desc[256];
        case_gen(&C, cfg.seed, idx);
        if (cfg.only_case >= 0) {
            /* reproduce: a verbose dump of this case, passing or not */
            if (nforced) { C.nsl = nforced; memcpy(C.sl, forced, (size_t)nforced * sizeof forced[0]); }
            kind = eval_case(&C, NULL, cfg.inject, idx, &slice, desc, sizeof desc);
            print_case(&C, idx);
            print_runs(&C);
            if (cfg.verbose) {                       /* the program bytes after the oracle's run (the clobber check compares these) */
                int q;
                size_t base_off = (C.win == 0 ? 0 : C.win == 1 ? W0_SZ : W0_SZ + W1_SZ) + C.off;
                printf("  program bytes after the oracle run: ");
                for (q = 0; q < C.plen; q += 2) printf("%02x%02x ", FM[0][base_off + q], FM[0][base_off + q + 1]);
                printf("\n");
            }
            printf("  result: %s%s%s\n", kind < 0 ? "skipped (the oracle changed a program byte)" : kind_name[kind],
                   kind > 0 ? " - " : "", kind > 0 ? desc : "");
            cases_run++;
            if (kind > 0) {
                nmis++;
                if (!cfg.quiet && !cfg.inject) minimize_and_report(&C, idx, desc);
            }
            break;
        }
        kind = eval_case(&C, NULL, cfg.inject, idx, &slice, desc, sizeof desc);
        if (kind < 0) { nskip++; continue; }
        ncmp++;
        cases_run++;
        if (kind == K_NONE) continue;
        nmis++;
        class_add(class_fam(&C, slice), kind, idx, C.ngen);
        if (cfg.list) printf("%ld %s %s\n", idx, kind_name[kind], class_fam(&C, slice));
        if (!cfg.quiet && !cfg.inject && nmis <= 3) minimize_and_report(&C, idx, desc);
        if (cfg.keep > 0 && nmis >= cfg.keep) break;
    }
    t1 = now_s();
    if (NCLS && !cfg.inject) {
        printf("mismatch classes (family of the group the slice started in, first difference):\n");
        for (i = 0; i < NCLS; i++)
            printf("  %-10s %-8s %ld (first case %ld)\n", CLS[i].fam, kind_name[CLS[i].kind], CLS[i].n, CLS[i].first);
    }
    fprintf(stderr, "jit_fuzz68: %.2f s, %.0f cases/s, %ld skipped (oracle clobbered the program), %ld skipped (host SIGFPE in MINEM's DIVS)\n",
            t1 - t0, (double)cases_run / (t1 - t0 > 0 ? t1 - t0 : 1e-9), nskip, nfpe);
    printf("jit_fuzz68: %ld cases, %ld mismatches\n", cases_run, nmis);
    if (cfg.inject) return nmis == cases_run ? 0 : 1;
    return nmis ? 1 : 0;
}
