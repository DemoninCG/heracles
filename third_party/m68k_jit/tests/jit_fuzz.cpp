/* jit_fuzz.cpp: differential fuzz harness for the shared 68k JIT (tools/m68k_jit), 68020 mode, Musashi as the oracle.
 *
 * WHAT IT DOES
 *   Per case it builds a random initial state (D0-D7, A0-A7, CCR, 64 KB RAM) and a random program of 1..N instruction groups (plus a
 *   terminating `STOP #$2700` at a known halt address), then runs the SAME program twice:
 *     (a) ORACLE: Musashi (tools/chess68k m68k_core::fast_exact_insn, one instruction at a time, the interpreter the hosts use as exact path);
 *     (b) JIT:    m68k_jit_run with a m68k_jit_state_t whose exec_fallback_1 steps a second Musashi instance for one instruction
 *                 (state <-> core sync as the host bridges do it). TAIL is handled like a host: interpret until icount <= 0.
 *   and compares, per slice end: D0-D7, A0-A7, PC, CCR (X N Z V C), icount; at the end of the case: every byte of the three memory windows
 *   (64 KB RAM, 64 KB ROM, 16 KB code RAM) and the log of every bus access that left the flat windows (the "device": reads return a
 *   hash of address and read sequence number, so order and count matter; writes, including writes to ROM, are logged): same sequence,
 *   same addresses/masks/values and the same icount at every access (unless -noic).
 *   Run against the STUB m68k_emit.c (exec_fallback_1 loop) it must report 0 mismatches.
 *
 * MEMORY MAP (guest, 32-bit): W0 RAM 0x00000000..0xffff (win[0]) | W1 ROM 0x00200000..0x20ffff (win[1], wr=0: stores go to the host
 *   callbacks) | W2 code RAM 0x00300000..0x303fff (win[2]) | everything else is the logging "device" (0x00400000 region is the one the
 *   generator aims at; wild pointers, wrap-around and straddles of window ends reach the rest).
 *   The program is placed in ROM (40%), high pages of W0 (30%) or W2 (30%) at a random even offset, 15% of the time straddling a 4 KB page.
 *
 * COVERED INSTRUCTION FAMILIES (-only takes a comma list of these names; default = all)
 *   move   MOVE.B/W/L all source modes (Dn An (An) (An)+ -(An) d16(An) d8(An,Xn.W/L*scale) abs.w abs.l d16(PC) d8(PC,Xn) #imm; An only W/L)
 *          to every alterable destination, MOVEA.W/L, MOVEQ. A7 byte increments, immediate bytes with garbage in the upper extension byte.
 *   add    ADD/SUB (both directions), ADDA/SUBA, ADDI/SUBI, ADDQ/SUBQ (incl. to An and An.W)
 *   cmp    CMP, CMPA, CMPI (also d16(PC)/d8(PC,Xn) destination forms, which the decoder hands to the fallback)
 *   logic  AND/OR/EOR (Dn, <ea> forms), ANDI/ORI/EORI
 *   unary  TST (all modes incl. An, PC-relative, #imm) CLR NEG NOT EXT.W/.L SWAP
 *   lea    LEA/PEA (every control mode)
 *   exg    EXG Dx,Dy / Ax,Ay / Dx,Ay
 *   shift  ASL/ASR/LSL/LSR/ROL/ROR, immediate counts 1..8 and register counts (0, >= size, >= 32, up to 63), B/W/L, and the memory (word, count 1) forms
 *   bit    BTST/BCHG/BCLR/BSET static and dynamic, Dn (mod 32) and memory byte (mod 8), incl. BTST on PC-relative and #imm sources
 *   mul    MULU.W/MULS.W
 *   movem  MOVEM.W/L both directions, every legal mode, random masks (incl. empty, full, An in the list)
 *   link   LINK.W/UNLK (incl. A7), LINK.L (68020, fallback)
 *   scc    Scc to every alterable EA, all 16 conditions
 *   branch Bcc/BRA/BSR with 8-bit, 16-bit and (68020) 32-bit displacements, DBcc; targets land on instruction-group boundaries (forward
 *          85%, backward 15% with the loop bounded by the slice's icount)
 *   jump   JMP/JSR abs.l, d16(PC), d8(PC,Dn.L) (target built by a preceding MOVE.L), (An), d16(An), d8(An,Dn.L) (target built by a preceding
 *          LEA), and RTS (the harness first sets A7 and pushes the target with PEA / MOVE.L #t,-(A7))
 *   fb     things the JIT must hand to the host fallback correctly: TAS, ROXL/ROXR (all forms), ADDX/SUBX/NEGX (Dn and -(An) forms), CMPM,
 *          DIVU/DIVS (divisor guaranteed nonzero by a preceding ORI), ABCD/SBCD/NBCD, MOVE from SR/CCR, MOVE to CCR/SR, ORI/ANDI/EORI to
 *          CCR/SR (system byte kept at 0x2700), MOVEP, EXTB.L, NOP
 *   bf     68020 bit-field instructions (BFTST/BFEXTU/BFEXTS/BFFFO/BFCHG/BFCLR/BFSET/BFINS, Dn and memory, immediate and register offset/width)
 *   long   68020 MULU.L/MULS.L/DIVU.L/DIVS.L (32 and 64-bit forms; divisor nonzero)
 *   Also: 3% of the d8(An,Xn) EAs are 68020 full-format extension words (memory indirect etc.): the decoder must fall back.
 *
 * MODES (command line, see usage below)
 *   default   large slice (4000 cycles) 80%; short slices 20%: 1..4 consecutive slices of 1..~90 cycles, state compared after each slice
 *   -slice    short slices only        -noslice  large slice only
 *   -smc      self-modifying programs only (see below)
 *   -dev      address registers aim 45% at the logging device region (default 7%)
 *   -n N      N compared cases (invalid cases are skipped and replaced; case indexes keep counting)
 *   -len N    at most N instruction groups per program (default 16, max 36; without -len 3% of the programs are 30..36 groups long so
 *             that the 32-instruction block limit is crossed)
 *   -v        print the first failing case in full (default prints it anyway; -v also prints each skipped case's reason)
 *   -case N   run only case N of the seed (verbose dump of that case, even if it passes)
 *   -inject   self-check: corrupt one JIT-side value per case (cycling D reg, A reg, PC, each CCR flag, icount, RAM/ROM/code-RAM byte, log
 *             entry); every case must then be reported as a mismatch (exit status 0 only if all were detected)
 *   -junk     fill the undefined bits 9-13 and 16-31 of st->flags with random bits before the first slice (bits 1-7 stay zero: the JIT's `add al,0x7f` V
 *             reload assumes al is 0 or 1, so junk in bits 1-7 corrupts V; -junkbits 0xfe shows it)
 *   -dstat    also print the decoder's view (IR op histogram, % IR_FALLBACK) of the generated instructions
 *   -strictdev  compare the device log entry by entry (default: writes of one instruction are compared as sorted byte events, see cmp_log)
 *   -classes  do not stop at mismatches: count them by class (instruction tag when the program is a single group, difference type) and
 *             print a table with the smallest example case of each class (use with -len 1 and -only <family> to isolate instructions)
 *   -flatfb   the JIT side's fallback steps the PRODUCTION flat interpreter (fast_execute_run with a one-cycle budget, flat fetch) instead of
 *             fast_exact_insn: with the stub m68k_emit.c this compares exact Musashi against the flat core and lists their disagreements
 *   -rawcorners  turn the generator workarounds for the exact-vs-flat corners below off (to reproduce them with -flatfb on the stub)
 *   -junkbits M  like -junk with the fixed pattern M (hex) in the undefined bits of st->flags instead of random ones
 *   -hostdirty  (DEFAULT) the host model checks st->dirty on every store its own interpreter makes (exec_fallback_1, the TAIL tail) and sets
 *             st->jit_flush_req, as a correct host must. -nohostdirty reproduces the gap in the host bridge (jit_bridge.cpp cb_fallback / cb_wr*,
 *             fastcore's flat tail do not look at st->dirty): a store made by the interpreter into a page holding translated code leaves stale
 *             blocks (found by `-smc -slice -nohostdirty -case 582 -seed 22`)
 *   -noic     do not compare the icount stamped on logged bus accesses
 *   -k N      keep going until N mismatches (default 1); -q quiet
 *
 * SELF-MODIFYING CODE (-smc, programs in W0 or W2; what is tested and what is not)
 *   loop form:    MOVEQ #cnt,D7; X: <patchable insn>; body; MOVE.W/L #new,X(abs.l); DBRA D7,X; ...   (second pass must execute the patched insn)
 *   forward form: MOVE.W/L #new,X(abs.l); BRA X; filler; X: <patchable insn>; ...  (the patched block is not yet translated or is in the dirty page)
 *   X is a 1-word register insn (patched to another) or the immediate of MOVE.L #imm,Dn / ADDI.L #imm,Dn. The patch store is always in
 *   a different block than the patched instruction when it matters (contract: stores to a page that holds translated code flush the
 *   cache BEFORE THE NEXT BLOCK STARTS; patching a later instruction of the block that is running is explicitly not modelled and not tested).
 *   Programs whose random stores clobber program bytes by accident (anything but the planned patch words) are detected after the oracle run
 *   and skipped (counted as "skipped"), as are programs on which the oracle takes an exception (division by zero, address error from an
 *   odd PC, illegal opcode) or leaves the program range. Stores that land on a code page but not on a program byte are legal and stay in.
 *
 * NOT COVERED: 68000 mode / 24-bit addressing (the MINEM harness is separate), exceptions (TRAP, CHK, divide by zero are generated only by
 *   accident and then skipped), interrupts, trace, supervisor/user switches (the system byte stays 0x2700), the 68020 I-cache (cacr = 0,
 *   the harness clears the prefetch word before every instruction like the flat fetch loop does), CAS/CMP2/CHK2/PACK/UNPK/RTD, full-format
 *   EAs are only used inside the d8(An,Xn) slot, bus wait states, multiple JIT instances, cache wrap-around stress (one flush per case).
 *
 * CORNERS WHERE EXACT MUSASHI (fast_exact_insn, the oracle) AND THE PRODUCTION FLAT CORE (fastcore.cpp, which the JIT follows) DISAGREE
 *   Found with `build/jit_fuzz_stub -flatfb` (exact Musashi against the flat core, 5M cases agree with the workarounds below; -rawcorners lifts
 *   them and reproduces every item). None of them occurs in the chess machines' code; the generator keeps clear of them:
 *   1. PC-relative DATA reads, d16(PC) / d8(PC,Xn) (m68ki_read_pcrel_8/16/32 -> m_readimm16): an odd word or a long at an odd address returns
 *      junk in the upper bits (exact), and outside the flat windows the exact path reads the bus in 16-bit pieces (a long = two reads, a byte
 *      = one 16-bit read; the flat core does one access of the operand size), so read count, masks and the hash values differ. Generator:
 *      every PC-relative operand that is READ gets its effective address moved (layout fixup FX_PCD/FX_PCX) inside the window that holds the
 *      code, aligned (byte: any, word/long: even; MOVEM: even, 64 bytes of room); d8(PC,Xn) gets a MOVEQ prelude so the index is known.
 *      LEA/PEA/JMP/JSR with PC-relative EAs read nothing and keep random displacements and indexes.
 *   2. CLR on memory: the flat core does the 68000's dummy read before the write, 68020 Musashi does not. Different only for an address
 *      outside the flat windows (the read reaches the device log). Generator: CLR's memory operand is made to lie inside a window (LEA/MOVEQ
 *      prelude). The JIT's CLR to a device address is therefore NOT exercised (flat core: extra read; exact: none).
 *   3. LINK.W A7,#d: exact pushes the decremented SP, the flat core the old A7. Generator: LINK.W never uses A7 (LINK.L A7 stays: both use exact).
 *   4. Memory-form bit-field instructions BFxxx <mem> (opcodes 0xe8c0-0xefff with mode != 0): the flat core's fexec decodes them as memory
 *      shifts/rotates (no check of bit 11). A flat-core defect; the JIT decoder falls them back to the exact path, so nothing to avoid, but
 *      `-only bf` must not be used with -flatfb. PC-relative bit-field operands are never generated.
 *   5. -(An) long stores: exact Musashi writes two 16-bit halves (m68ki_write_32_pd), the flat core one 32-bit write. Handled in the log
 *      comparison (writes of one instruction are compared as sorted byte events, see cmp_log), not in the generator.
 *
 * BUILD/RUN: make -C tools/m68k_jit/tests fuzz (or fuzz-real: ../m68k_emit_real.c, fuzz-stub: tests/m68k_emit_stub.c) && tools/m68k_jit/tests/build/jit_fuzz -n 1000000 -seed 1 */
#include "m68kshim.h"
extern "C" {
#include "../m68k_jit.h"
}
#include <time.h>
#include <string>
#include <algorithm>

/* the page tables fastcore.o expects from machine68k.o (unused: only fast_exact_insn is called) */
uint8_t *g_fast_rd[1u << 20], *g_fast_wr[1u << 20];
bool g_boot_overlay = false;
/* fastcore.o (THIN_CORE=jit hook) references the host bridge; this harness drives the JIT itself, so the hooks are inert here */
struct chess68k;
bool jit_bridge_active(m68k_core &) { return false; }
void jit_bridge_run(m68k_core &) {}

/* ======================================================================================================= constants and options */
enum : uint32_t {
    W0_BASE = 0x00000000u, W0_SIZE = 0x10000u,     /* RAM (data, and code in the high pages) */
    W1_BASE = 0x00200000u, W1_SIZE = 0x10000u,     /* ROM, code by default */
    W2_BASE = 0x00300000u, W2_SIZE = 0x4000u,      /* code RAM */
    DEV_BASE = 0x00400000u,
    LOGMAX = 4096, TABSZ = 1u << 18
};
#define MAXIT 40
#define MAXSLICE 6

struct Cfg {
    int len = 16; bool len_set = false;
    uint32_t only = 0xffffffffu;
    int slice_mode = 1;           /* 0 large only, 1 mixed, 2 short only */
    bool smc = false, dev = false, junk = false, noic = false, strictdev = false, classes = false, flatfb = false, rawcorners = false, junkfixed = false, hostdirty = true, verbose = false, inject = false, quiet = false, dstat = false;
    long ncases = 100000;
    uint64_t seed = 1;
    long only_case = -1;
    int keep = 1;
    uint32_t junkmask = 0;
} cfg;

/* ======================================================================================================= RNG */
struct Rng {
    uint64_t s;
    explicit Rng(uint64_t seed = 0) : s(seed) {}
    inline uint64_t n64() { s += 0x9e3779b97f4a7c15ull; uint64_t z = s; z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ull; z = (z ^ (z >> 27)) * 0x94d049bb133111ebull; return z ^ (z >> 31); }
    inline uint32_t u32() { return (uint32_t)(n64() >> 16); }
    inline uint32_t below(uint32_t n) { return (uint32_t)(((n64() >> 32) * (uint64_t)n) >> 32); }
    inline bool pct(int p) { return below(100) < (uint32_t)p; }
    inline int range(int lo, int hi) { return lo + (int)below((uint32_t)(hi - lo + 1)); }
};
static inline uint64_t mix64(uint64_t a, uint64_t b) { Rng r(a * 0x9e3779b97f4a7c15ull ^ (b + 0x1234567ull)); r.n64(); return r.n64(); }

static const uint32_t kInt[] = { 0, 1, 2, 3, 4, 7, 8, 0xf, 0x10, 0x1f, 0x20, 0x3f, 0x40, 0x7e, 0x7f, 0x80, 0x81, 0xfe, 0xff, 0x100, 0x101, 0x7fff, 0x8000, 0x8001,
    0xfffe, 0xffff, 0x10000, 0x12345678, 0x7ffffffe, 0x7fffffff, 0x80000000u, 0x80000001u, 0xfffffffe, 0xffffffff, 0xffff0000u, 0xff00ff00u, 0x00ff00ffu,
    0xffffff80u, 0xffffff7fu, 0xffff8000u, 0xffff7fffu, 0x0000ff00, 0xdeadbeefu, 0xaaaaaaaau, 0x55555555u };
#define NINT (sizeof kInt / sizeof kInt[0])

static uint32_t rnd_val(Rng &r)
{
    switch (r.below(12)) {
    case 0: case 1: case 2: case 3: return kInt[r.below(NINT)];
    case 4: return (uint32_t)(int32_t)(int8_t)r.u32();
    case 5: return (uint32_t)(int32_t)(int16_t)r.u32();
    case 6: return r.u32() & 0xff;
    case 7: return r.u32() & 0xffff;
    case 8: return kInt[r.below(NINT)] ^ (r.pct(50) ? 0 : (1u << r.below(32)));
    default: return r.u32();
    }
}

/* ======================================================================================================= machine side (one per core) */
struct LogEnt { uint32_t addr, data, mask, ic, dir; };

struct Side {
    m68k_core core;
    m68k_bus_t bus;
    uint8_t ram[W0_SIZE], rom[W1_SIZE], cram[W2_SIZE];
    LogEnt log[LOGMAX];
    uint32_t nlog, rdseq;
    const int32_t *icp;
    int32_t icbias;
    m68k_jit_state_t *st;
    uint32_t halt_pc, lo_pc;
    int host_interp;         /* inside an interpreter step run for the JIT (fallback / TAIL): -hostdirty checks st->dirty on its stores */
    int hostwin;             /* -hostdirty: RAM stores of this side go through bus_wr (the windows are wr=false on the bus) */
    int bad;                 /* exception / wild PC / stopped CPU seen */
    int why;
};

static inline uint32_t dev_hash(uint32_t a, uint32_t n)
{
    uint32_t h = a * 0x9e3779b1u ^ (n + 1) * 0x85ebca6bu;
    h ^= h >> 15; h *= 0x2c1b3c6du; h ^= h >> 12; h *= 0x297a2d39u; h ^= h >> 15;
    return h;
}
static inline void log_add(Side *s, uint32_t addr, uint32_t data, uint32_t mask, uint32_t dir)
{
    if (s->nlog < LOGMAX) { LogEnt &e = s->log[s->nlog]; e.addr = addr; e.data = data; e.mask = mask; e.ic = (uint32_t)(*s->icp + s->icbias); e.dir = dir; }
    s->nlog++;
}
static u32 bus_rd(void *ctx, u32 addr, u32 mask)
{
    Side *s = (Side *)ctx;
    uint32_t v = dev_hash(addr, s->rdseq++) & mask;
    log_add(s, addr, v, mask, 0);
    return v;
}
static void bus_wr(void *ctx, u32 addr, u32 data, u32 mask)
{
    Side *s = (Side *)ctx;
    if (s->hostwin) {                    /* -hostdirty: a RAM window store: do it here, and flag the page if translated code was read from it */
        uint8_t *base = nullptr; uint32_t off = 0; int w = -1;
        if (addr - W0_BASE < W0_SIZE) { base = s->ram; off = addr - W0_BASE; w = 0; }
        else if (addr - W2_BASE < W2_SIZE) { base = s->cram; off = addr - W2_BASE; w = 2; }
        if (base) {
            for (int i = 0; i < 4; i++) if ((mask >> (24 - 8 * i)) & 0xff) base[off + i] = (uint8_t)(data >> (24 - 8 * i));
            if (s->host_interp && s->st->dirty[w][off >> 12]) s->st->jit_flush_req = 1;
            return;
        }
    }
    log_add(s, addr, data & mask, mask, 1);
}
static u8 bus_iack(void *, int) { return 0x18; }
static void bus_irq_ack(void *, int) {}

static void side_init(Side *s)
{
    s->bus.ctx = s;
    s->bus.rd = bus_rd; s->bus.wr = bus_wr; s->bus.iack = bus_iack; s->bus.irq_ack = bus_irq_ack;
    s->bus.nwin = 3;
    s->bus.win[0] = { W0_BASE, W0_SIZE, s->ram, true };
    s->bus.win[1] = { W1_BASE, W1_SIZE, s->rom, false };
    s->bus.win[2] = { W2_BASE, W2_SIZE, s->cram, true };
    s->core.core_bind(&s->bus);
    s->core.m_interrupt_mixer = true;
    s->core.clear_all();
    s->core.init_cpu_m68020();
    s->core.m_has_fpu = false;
    s->core.m_s_flag = m68k_core::SFLAG_SET;
    s->core.m_int_mask = 0x700;
    s->core.m_cacr = 0;
    s->core.m_t0_flag = s->core.m_t1_flag = 0;
    s->core.m_stopped = 0;
    s->core.m_reset_cycles = 0;
    s->icp = &s->core.m_icount;
}

/* ---- state <-> core (what the host bridge does) ---- */
static inline void st2core(Side *s, const m68k_jit_state_t *st)
{
    m68k_core &c = s->core;
    memcpy(c.m_dar, st->d, 32);
    memcpy(c.m_dar + 8, st->a, 32);
    c.m_pc = st->pc;
    c.m_n_flag = (st->flags & M68K_JF_N) ? 0x80 : 0;
    c.m_not_z_flag = (st->flags & M68K_JF_Z) ? 0 : 1;
    c.m_v_flag = (st->flags & M68K_JF_V) ? 0x80 : 0;
    c.m_c_flag = (st->flags & M68K_JF_C) ? 0x100 : 0;
    c.m_x_flag = st->x_flag ? 0x100 : 0;
    c.m_icount = st->icount;
}
static inline void core2st(Side *s, m68k_jit_state_t *st)
{
    const m68k_core &c = s->core;
    memcpy(st->d, c.m_dar, 32);
    memcpy(st->a, c.m_dar + 8, 32);
    st->pc = c.m_pc;
    st->flags = ((c.m_n_flag & 0x80) ? M68K_JF_N : 0) | (c.m_not_z_flag == 0 ? M68K_JF_Z : 0) | ((c.m_v_flag & 0x80) ? M68K_JF_V : 0) | ((c.m_c_flag & 0x100) ? M68K_JF_C : 0);
    st->x_flag = (c.m_x_flag & 0x100) ? 1 : 0;
    st->icount = c.m_icount;
}
static inline uint32_t core_ccr(const m68k_core &c)
{
    return (((c.m_x_flag >> 8) & 1) << 4) | (((c.m_n_flag >> 7) & 1) << 3) | ((c.m_not_z_flag == 0) << 2) | (((c.m_v_flag >> 7) & 1) << 1) | ((c.m_c_flag >> 8) & 1);
}
static inline uint32_t st_ccr(const m68k_jit_state_t *st)
{
    return (st->x_flag ? 16u : 0) | ((st->flags & M68K_JF_N) ? 8u : 0) | ((st->flags & M68K_JF_Z) ? 4u : 0) | ((st->flags & M68K_JF_V) ? 2u : 0) | ((st->flags & M68K_JF_C) ? 1u : 0);
}

/* one interpreter step on a core (the host's exact path); returns 0 ok, 1 = invalid state (exception, wild PC, stopped) */
static bool g_trace = false;
static Side *O, *F;
static inline int step_core(Side *s)
{
    m68k_core &c = s->core;
    c.m_pref_addr = ~0u;
    if (g_trace) { fprintf(stderr, "%c pc=%08x op=%04x", s == O ? 'O' : 'F', c.m_pc, 0); }
    try { c.fast_exact_insn(); } catch (...) { s->why = 1; return 1; }
    if (g_trace) { fprintf(stderr, " -> pc=%08x ic=%d A5=%08x A6=%08x D0=%08x\n", c.m_pc, c.m_icount, c.m_dar[13], c.m_dar[14], c.m_dar[0]); }
    if (c.m_pc & 1) { s->why = 2; return 1; }
    if (c.m_pc < s->lo_pc || c.m_pc > s->halt_pc) { s->why = 3; return 1; }
    if (c.m_stopped) { s->why = 4; return 1; }
    return 0;
}

/* the production flat interpreter (fastcore.cpp, flat fetch) for one instruction: budget of one cycle, so run_flat executes exactly one */
extern bool g_flat_icache;
static inline int step_core_flat(Side *s)
{
    m68k_core &c = s->core;
    const int before = c.m_icount;
    c.m_icount = 1; s->icbias = before - 1;                    /* bus stamps: the real icount, not the one-cycle budget */
    try { c.fast_execute_run(); } catch (...) { s->icbias = 0; s->why = 1; return 1; }
    s->icbias = 0;
    c.m_icount = before - (1 - c.m_icount);
    if (g_trace) fprintf(stderr, "F(flat) -> pc=%08x ic=%d D1=%08x mem@300fec=%02x%02x%02x%02x%02x%02x\n", c.m_pc, c.m_icount, c.m_dar[1], s->cram[0xfec], s->cram[0xfed], s->cram[0xfee], s->cram[0xfef], s->cram[0xff0], s->cram[0xff1]);
    if (c.m_pc & 1) { s->why = 2; return 1; }
    if (c.m_pc < s->lo_pc || c.m_pc > s->halt_pc) { s->why = 3; return 1; }
    if (c.m_stopped) { s->why = 4; return 1; }
    return 0;
}

/* ---- JIT callbacks: cold-path memory goes through the same core accessors (so the bus sees what the interpreter would produce) ---- */
#define JCB_RD(N, FN, T) static uint32_t cb_rd##N(void *ctx, uint32_t a) { Side *s = (Side *)ctx; s->icp = &s->st->icount; uint32_t v = s->core.FN(a); s->icp = &s->core.m_icount; return (T)v; }
#define JCB_WR(N, FN, T) static void cb_wr##N(void *ctx, uint32_t a, uint32_t v) { Side *s = (Side *)ctx; s->icp = &s->st->icount; s->core.FN(a, (T)v); s->icp = &s->core.m_icount; }
JCB_RD(8, m_read8, uint8_t) JCB_RD(16, m_read16, uint16_t) JCB_RD(32, m_read32, uint32_t)
JCB_WR(8, m_write8, uint8_t) JCB_WR(16, m_write16, uint16_t) JCB_WR(32, m_write32, uint32_t)

static int cb_fallback(void *ctx, m68k_jit_state_t *st)
{
    Side *s = (Side *)ctx;
    if (st->pc == s->halt_pc) return 1;               /* STOP: the host would leave the slice */
    st2core(s, st);
    s->host_interp = 1;
    int bad = cfg.flatfb ? step_core_flat(s) : step_core(s);
    s->host_interp = 0;
    core2st(s, st);
    if (bad) { s->bad = 1; return 1; }
    return 0;
}

/* ======================================================================================================= program representation */
enum { FX_NONE = 0, FX_BR, FX_REL16, FX_ABS32, FX_REL32, FX_PCD, FX_PCX };
struct Fix { uint8_t type, pos, base; int16_t tgt; int32_t add; };
struct Item {
    uint16_t w[28];
    uint8_t nw, form, nfx;
    const char *tag;
    Fix fx[2];
};
struct Prog {
    Item it[MAXIT];
    int n;                      /* items including the final STOP */
    uint32_t start, end, addr[MAXIT + 1];
    int nallow;                 /* SMC: allowed patch ranges (item, first word, word count) */
    uint16_t pnew[2];           /* SMC: the planned patch value (the words the patch store writes into the allowed range) */
    struct { int item, w0, nw; uint32_t lo, hi; } allow[3];
};

struct Case {
    uint32_t d[8], a[8], ccr;
    uint32_t junkbits;
    int nslices;
    int32_t slice[MAXSLICE];
    int where;                  /* 0 ROM, 1 W0, 2 W2 */
    Prog p;
};

static void win_of(uint32_t a, uint32_t &lo, uint32_t &hi)
{
    if (a - W0_BASE < W0_SIZE) { lo = W0_BASE; hi = W0_BASE + W0_SIZE; }
    else if (a - W1_BASE < W1_SIZE) { lo = W1_BASE; hi = W1_BASE + W1_SIZE; }
    else { lo = W2_BASE; hi = W2_BASE + W2_SIZE; }
}

static void layout(Prog &p)
{
    for (;;) {
        uint32_t a = p.start;
        for (int i = 0; i < p.n; i++) { p.addr[i] = a; a += 2u * p.it[i].nw; }
        p.addr[p.n] = a;
        bool ch = false;
        for (int i = 0; i < p.n; i++) {
            Item &t = p.it[i];
            if (t.nfx && t.fx[0].type == FX_BR && t.form == 0) {
                int32_t d = (int32_t)p.addr[t.fx[0].tgt] - (int32_t)(p.addr[i] + 2);
                if (d < -128 || d > 126 || d == 0) { t.form = 1; t.nw = 2; ch = true; }
            }
        }
        if (!ch) break;
    }
    p.end = p.addr[p.n];
    for (int i = 0; i < p.n; i++) {
        Item &t = p.it[i];
        for (int k = 0; k < t.nfx; k++) {
            const Fix &f = t.fx[k];
            const uint32_t me = p.addr[i], tg = p.addr[f.tgt];
            switch (f.type) {
            case FX_BR: {
                int32_t d = (int32_t)tg - (int32_t)(me + 2);
                if (t.form == 0) t.w[0] = (uint16_t)((t.w[0] & 0xff00) | ((uint32_t)d & 0xff));
                else if (t.form == 1) { t.w[0] &= 0xff00; t.w[1] = (uint16_t)d; }
                else { t.w[0] = (uint16_t)((t.w[0] & 0xff00) | 0xff); t.w[1] = (uint16_t)((uint32_t)d >> 16); t.w[2] = (uint16_t)d; }
                break;
            }
            case FX_REL16: t.w[f.pos] = (uint16_t)((int32_t)tg + f.add - (int32_t)(me + 2u * f.pos)); break;
            case FX_PCD: case FX_PCX: {
                /* a PC-relative data read: its effective address is moved into the window of the code and aligned (see the header: corner 1) */
                const int32_t ea0 = (int32_t)(me + 2u * f.pos), ext = f.base;
                uint32_t lo, hi; win_of((uint32_t)ea0, lo, hi);
                int32_t T = ea0 + f.add;
                if (T < (int32_t)lo) T = (int32_t)lo;
                if (T > (int32_t)hi - ext) T = (int32_t)hi - ext;
                if (ext >= 2) T &= ~1;
                int32_t delta = T - ea0;
                if (f.type == FX_PCD) {
                    if (delta < -32768 || delta > 32767) delta = 0;
                    t.w[f.pos] = (uint16_t)delta;
                } else {
                    const int sc = (t.w[f.pos] >> 9) & 3;
                    int v = (delta + ((1 << sc) >> 1)) >> sc;
                    if (v < -128) v = -128;
                    if (v > 127) v = 127;
                    int d8 = delta - (v << sc);
                    if (d8 < -128 || d8 > 127) { v = 0; d8 = 0; }
                    int32_t TT = ea0 + (v << sc) + d8;
                    if (ext >= 2 && (TT & 1)) { d8 += d8 < 127 ? 1 : -1; TT = ea0 + (v << sc) + d8; }
                    if (TT < (int32_t)lo || TT > (int32_t)hi - ext || (ext >= 2 && (TT & 1))) { v = 0; d8 = 0; }
                    t.w[0] = (uint16_t)((t.w[0] & 0xff00) | ((unsigned)v & 0xff));
                    t.w[f.pos] = (uint16_t)((t.w[f.pos] & 0xff00) | ((unsigned)d8 & 0xff));
                }
                break;
            }
            case FX_ABS32: { uint32_t v = tg + (uint32_t)f.add; t.w[f.pos] = (uint16_t)(v >> 16); t.w[f.pos + 1] = (uint16_t)v; break; }
            case FX_REL32: { uint32_t v = tg + (uint32_t)f.add - (me + 2u * f.base); t.w[f.pos] = (uint16_t)(v >> 16); t.w[f.pos + 1] = (uint16_t)v; break; }
            }
        }
    }
    for (int k = 0; k < p.nallow; k++) {
        p.allow[k].lo = p.addr[p.allow[k].item] + 2u * p.allow[k].w0;
        p.allow[k].hi = p.allow[k].lo + 2u * p.allow[k].nw;
    }
}

/* ======================================================================================================= generator */
enum { MD_DN = 1, MD_AN = 2, MD_IND = 4, MD_PI = 8, MD_PD = 16, MD_D16 = 32, MD_IX = 64, MD_AW = 128, MD_AL = 256, MD_PCD = 512, MD_PCX = 1024, MD_IM = 2048 };
static const uint32_t M_ALT = MD_DN | MD_IND | MD_PI | MD_PD | MD_D16 | MD_IX | MD_AW | MD_AL;
static const uint32_t M_MEM = M_ALT & ~MD_DN;
static const uint32_t M_DATA = M_ALT | MD_PCD | MD_PCX | MD_IM;
static const uint32_t M_ALL = M_DATA | MD_AN;
static const uint32_t M_CTRL = MD_IND | MD_D16 | MD_IX | MD_AW | MD_AL | MD_PCD | MD_PCX;

struct EAv { uint8_t mode = 0, reg = 0, nx = 0; uint16_t x[8] = {}; uint8_t pcfix = 0, pcpos = 0, pcext = 0; int32_t pcadd = 0; };

enum Fam { FM_MOVE, FM_ADD, FM_CMP, FM_LOGIC, FM_UNARY, FM_LEA, FM_EXG, FM_SHIFT, FM_BIT, FM_MUL, FM_MOVEM, FM_LINK, FM_SCC, FM_BRANCH, FM_JUMP, FM_FB, FM_BF, FM_LONG, FM_N };
static const char *const famname[FM_N] = { "move", "add", "cmp", "logic", "unary", "lea", "exg", "shift", "bit", "mul", "movem", "link", "scc", "branch", "jump", "fb", "bf", "long" };
static const int famwt[FM_N] = { 22, 14, 6, 9, 8, 4, 2, 9, 6, 2, 5, 2, 3, 8, 3, 7, 1, 1 };

struct Gen {
    Rng r;
    Item *it = nullptr;
    int cur = 0, ngroups = 0;
    int ixa = 5, ixb = 6;           /* index registers that start with small values */
    bool plain_only = false;        /* no control flow (SMC bodies) */

    void w(uint16_t v) { it->w[it->nw++] = v; }
    void put(const EAv &e) { const int b = it->nw; for (int i = 0; i < e.nx; i++) w(e.x[i]); if (e.pcfix) fix(e.pcfix == 1 ? FX_PCD : FX_PCX, (uint8_t)(b + e.pcpos), e.pcext, 0, e.pcadd); }
    void tag(const char *t) { it->tag = t; }
    void fix(uint8_t type, uint8_t pos, uint8_t base, int tgt, int32_t add) { Fix &f = it->fx[it->nfx++]; f.type = type; f.pos = pos; f.base = base; f.tgt = (int16_t)tgt; f.add = add; }

    /* ---- values ---- */
    uint32_t ptr_val()
    {
        const int devp = cfg.dev ? 45 : 7;
        if ((int)r.below(100) < devp) return DEV_BASE + r.below(0x80) - 8;
        uint32_t k = r.below(100);
        uint32_t v;
        if (k < 55) { v = W0_BASE + 0x40 + r.below(W0_SIZE - 0x80); goto align; }
        if (k < 61) { v = r.pct(50) ? W0_BASE + r.below(9) - 4 : W0_BASE + W0_SIZE + r.below(9) - 8; return v; }
        if (k < 70) { v = W1_BASE + 0x40 + r.below(W1_SIZE - 0x80); goto align; }
        if (k < 74) { v = r.pct(50) ? W1_BASE + r.below(9) - 4 : W1_BASE + W1_SIZE + r.below(9) - 8; return v; }
        if (k < 81) { v = W2_BASE + 0x40 + r.below(W2_SIZE - 0x80); goto align; }
        if (k < 85) { v = r.pct(50) ? W2_BASE + r.below(9) - 4 : W2_BASE + W2_SIZE + r.below(9) - 8; return v; }
        if (k < 92) {
            static const uint32_t wild[] = { 0xffffffffu, 0xfffffffeu, 0xfffffff0u, 0x80000000u, 0x7fffffffu, 0x00ffffffu, 0xff000000u, 0x00fffffeu, 0xfffffffcu };
            return r.pct(60) ? wild[r.below(9)] : r.u32();
        }
        return r.below(0x40);
    align:
        switch (r.below(10)) { case 0: case 1: case 2: case 3: case 4: return v & ~3u; case 5: case 6: return v & ~1u; default: return v; }
    }
    uint32_t abs_addr() { return ptr_val(); }
    uint32_t sp_val()
    {
        uint32_t v;
        if (r.pct(4)) return ptr_val();
        v = 0x1000 + r.below(0x6e00);
        return r.pct(85) ? (v & ~3u) : v;
    }
    int16_t disp16()
    {
        switch (r.below(10)) {
        case 0: case 1: case 2: case 3: return (int16_t)(r.below(33) - 16);
        case 4: case 5: return (int16_t)(r.below(0x201) - 0x100);
        case 6: return (int16_t)(r.pct(50) ? 0x7fff : -0x8000);
        default: return (int16_t)r.u32();
        }
    }
    int sz_of(int szb) { return szb == 0 ? 1 : szb == 1 ? 2 : 4; }
    int pick_szb() { uint32_t k = r.below(100); return k < 25 ? 0 : k < 55 ? 1 : 2; }
    int areg() { return r.pct(16) ? 7 : (int)r.below(7); }
    int dreg() { return (int)r.below(8); }

    /* ---- effective addresses ---- */
    void imm_words(int szb, EAv &e)
    {
        uint32_t v = rnd_val(r);
        if (szb == 0) { uint16_t x = (uint16_t)(v & 0xff); if (r.pct(20)) x |= (uint16_t)((r.u32() & 0xff) << 8); e.x[e.nx++] = x; }
        else if (szb == 1) e.x[e.nx++] = (uint16_t)v;
        else { e.x[e.nx++] = (uint16_t)(v >> 16); e.x[e.nx++] = (uint16_t)v; }
    }
    int idx_reg() { return r.pct(60) ? (r.pct(50) ? ixa : ixb) : (int)r.below(16); }
    void ext_ix(EAv &e, bool brief_only = false)
    {
        const int idx = idx_reg(), lng = r.pct(55), scale = r.pct(65) ? 0 : (int)r.range(1, 3);
        if (!brief_only && r.pct(3)) {                           /* 68020 full-format extension word: the JIT must fall back */
            const int bs = r.pct(20), is = r.pct(30), bds = r.range(1, 3);
            static const int iis0[] = { 0, 1, 2, 3, 5, 6, 7 };
            const int iis = is ? (int)r.below(4) : iis0[r.below(7)];
            e.x[e.nx++] = (uint16_t)(0x100 | idx << 12 | lng << 11 | scale << 9 | bs << 7 | is << 6 | bds << 4 | iis);
            if (bds == 2) e.x[e.nx++] = (uint16_t)disp16();
            else if (bds == 3) { uint32_t v = r.u32(); e.x[e.nx++] = (uint16_t)(v >> 16); e.x[e.nx++] = (uint16_t)v; }
            if (iis & 3) {
                if ((iis & 3) == 2) e.x[e.nx++] = (uint16_t)disp16();
                else if ((iis & 3) == 3) { uint32_t v = r.u32(); e.x[e.nx++] = (uint16_t)(v >> 16); e.x[e.nx++] = (uint16_t)v; }
            }
            return;
        }
        const int d8 = r.pct(50) ? (int)r.below(17) - 8 : (int)(r.u32() & 0xff);
        e.x[e.nx++] = (uint16_t)(idx << 12 | lng << 11 | scale << 9 | (d8 & 0xff));
    }
    /* pcext: bytes a PC-relative mode will read (default: the operand size); 0 = the address only (LEA/PEA): no constraint */
    void ea(uint32_t allowed, int szb, EAv &e, int pcext = -1)
    {
        if (cfg.rawcorners) pcext = 0;
        if (pcext != 0 && it->nw != 0) allowed &= ~(uint32_t)MD_PCX;      /* the MOVEQ prelude of d8(PC,Xn) must come first in the item */
        e.pcfix = 0;
        static const struct { uint32_t bit; int wt; } tab[] = { { MD_DN, 22 }, { MD_AN, 8 }, { MD_IND, 14 }, { MD_PI, 10 }, { MD_PD, 10 }, { MD_D16, 12 }, { MD_IX, 8 },
            { MD_AW, 3 }, { MD_AL, 4 }, { MD_PCD, 3 }, { MD_PCX, 2 }, { MD_IM, 9 } };
        int tot = 0;
        for (auto &t : tab) if (allowed & t.bit) tot += t.wt;
        int k = (int)r.below((uint32_t)tot);
        uint32_t bit = MD_DN;
        for (auto &t : tab) if (allowed & t.bit) { if (k < t.wt) { bit = t.bit; break; } k -= t.wt; }
        e.nx = 0; e.reg = 0;
        switch (bit) {
        case MD_DN: e.mode = 0; e.reg = (uint8_t)dreg(); break;
        case MD_AN: e.mode = 1; e.reg = (uint8_t)areg(); break;
        case MD_IND: e.mode = 2; e.reg = (uint8_t)areg(); break;
        case MD_PI: e.mode = 3; e.reg = (uint8_t)areg(); break;
        case MD_PD: e.mode = 4; e.reg = (uint8_t)areg(); break;
        case MD_D16: e.mode = 5; e.reg = (uint8_t)areg(); e.x[e.nx++] = (uint16_t)disp16(); break;
        case MD_IX: e.mode = 6; e.reg = (uint8_t)areg(); ext_ix(e); break;
        case MD_AW: e.mode = 7; e.reg = 0; e.x[e.nx++] = (uint16_t)(r.pct(75) ? r.below(0x4000) * 2 : 0x8000 + r.below(0x8000)); break;
        case MD_AL: { e.mode = 7; e.reg = 1; uint32_t a = abs_addr(); e.x[e.nx++] = (uint16_t)(a >> 16); e.x[e.nx++] = (uint16_t)a; break; }
        case MD_PCD:
            e.mode = 7; e.reg = 2;
            if (pcext == 0) { e.x[e.nx++] = (uint16_t)(r.pct(80) ? (int)r.below(0x181) - 0xc0 : (int)disp16()); break; }
            e.x[e.nx++] = 0; e.pcfix = 1; e.pcpos = (uint8_t)(e.nx - 1); e.pcext = (uint8_t)(pcext > 0 ? pcext : sz_of(szb));
            e.pcadd = r.pct(80) ? (int)r.below(0x181) - 0xc0 : (int)r.below(60001) - 30000;
            break;
        case MD_PCX:
            e.mode = 7; e.reg = 3;
            if (pcext == 0) { ext_ix(e); break; }
            {   /* MOVEQ #v,Dm ; ... d8(PC,Dm.s*scale): v and d8 are solved after layout so that the address is aligned and inside the window */
                const int dm = dreg(), lng = r.pct(55), sc = r.pct(65) ? 0 : (int)r.range(1, 3);
                w((uint16_t)(0x7000 | dm << 9));
                e.x[e.nx++] = (uint16_t)(dm << 12 | lng << 11 | sc << 9);
                e.pcfix = 2; e.pcpos = (uint8_t)(e.nx - 1); e.pcext = (uint8_t)(pcext > 0 ? pcext : sz_of(szb));
                const int lim = 127 * (1 << sc) + 127;
                e.pcadd = (int)r.below((uint32_t)(2 * lim + 1)) - lim;
            }
            break;
        default: e.mode = 7; e.reg = 4; imm_words(szb, e); break;
        }
    }
    uint16_t eab(const EAv &e) { return (uint16_t)(e.mode << 3 | e.reg); }
    uint32_t noan(uint32_t m, int szb) { return szb == 0 ? (m & ~(uint32_t)MD_AN) : m; }

    /* ---- families ---- */
    void gen_move()
    {
        EAv s, d;
        if (r.pct(10)) { tag("moveq"); w((uint16_t)(0x7000 | dreg() << 9 | (rnd_val(r) & 0xff))); return; }
        const int szb = pick_szb();
        const bool movea = szb != 0 && r.pct(10);
        ea(noan(M_ALL, szb), szb, s);
        if (movea) { d.mode = 1; d.reg = (uint8_t)(r.pct(85) ? r.below(7) : 7); d.nx = 0; tag("movea"); }
        else { ea(M_ALT, szb, d); tag("move"); }
        const int sb = szb == 0 ? 1 : szb == 2 ? 2 : 3;
        w((uint16_t)(sb << 12 | d.reg << 9 | d.mode << 6 | eab(s)));
        put(s); put(d);
    }
    void imm_op(int szb) { EAv t; t.nx = 0; imm_words(szb, t); put(t); }
    void gen_add()
    {
        const int k = (int)r.below(100);
        const int szb = pick_szb();
        if (k < 34) {                                              /* ADD/SUB <ea>,Dn  and Dn,<ea> */
            const int g = r.pct(50) ? 0xd : 0x9;
            EAv e;
            if (r.pct(65)) { ea(noan(M_ALL, szb), szb, e); w((uint16_t)(g << 12 | dreg() << 9 | szb << 6 | eab(e))); }
            else { ea(M_MEM, szb, e); w((uint16_t)(g << 12 | dreg() << 9 | (4 + szb) << 6 | eab(e))); }
            put(e); tag(g == 0xd ? "add" : "sub");
        } else if (k < 52) {                                       /* ADDA/SUBA */
            const int g = r.pct(50) ? 0xd : 0x9;
            EAv e; const int l = r.pct(50);
            ea(M_ALL, l ? 2 : 1, e);
            w((uint16_t)(g << 12 | (r.pct(85) ? (int)r.below(7) : 7) << 9 | (l ? 7 : 3) << 6 | eab(e)));
            put(e); tag(g == 0xd ? "adda" : "suba");
        } else if (k < 76) {                                       /* ADDQ/SUBQ */
            EAv e; const int sub = r.pct(50);
            ea(M_ALT | (szb ? MD_AN : 0), szb, e);
            w((uint16_t)(0x5000 | r.below(8) << 9 | sub << 8 | szb << 6 | eab(e)));
            put(e); tag(sub ? "subq" : "addq");
        } else {                                                   /* ADDI/SUBI */
            EAv e; const int sub = r.pct(50);
            ea(M_ALT, szb, e);
            w((uint16_t)((sub ? 0x0400 : 0x0600) | szb << 6 | eab(e)));
            imm_op(szb); put(e); tag(sub ? "subi" : "addi");
        }
    }
    void gen_cmp()
    {
        const int k = (int)r.below(100);
        const int szb = pick_szb();
        EAv e;
        if (k < 50) { ea(noan(M_ALL, szb), szb, e); w((uint16_t)(0xb000 | dreg() << 9 | szb << 6 | eab(e))); put(e); tag("cmp"); }
        else if (k < 75) { const int l = r.pct(50); ea(M_ALL, l ? 2 : 1, e); w((uint16_t)(0xb000 | (r.pct(85) ? (int)r.below(7) : 7) << 9 | (l ? 7 : 3) << 6 | eab(e))); put(e); tag("cmpa"); }
        else { ea(M_ALT | (r.pct(15) ? (MD_PCD | MD_PCX) : 0), szb, e); w((uint16_t)(0x0c00 | szb << 6 | eab(e))); imm_op(szb); put(e); tag("cmpi"); }
    }
    void gen_logic()
    {
        const int k = (int)r.below(100);
        const int szb = pick_szb();
        EAv e;
        if (k < 50) {
            const int g = r.pct(50) ? 0xc : 0x8;
            if (r.pct(65)) { ea(M_DATA, szb, e); w((uint16_t)(g << 12 | dreg() << 9 | szb << 6 | eab(e))); }
            else { ea(M_MEM, szb, e); w((uint16_t)(g << 12 | dreg() << 9 | (4 + szb) << 6 | eab(e))); }
            put(e); tag(g == 0xc ? "and" : "or");
        } else if (k < 70) { ea(M_ALT, szb, e); w((uint16_t)(0xb000 | dreg() << 9 | (4 + szb) << 6 | eab(e))); put(e); tag("eor"); }
        else {
            static const uint16_t base[3] = { 0x0000, 0x0200, 0x0a00 };
            static const char *const nm[3] = { "ori", "andi", "eori" };
            const int t = (int)r.below(3);
            ea(M_ALT, szb, e);
            w((uint16_t)(base[t] | szb << 6 | eab(e)));
            imm_op(szb); put(e); tag(nm[t]);
        }
    }
    /* CLR: the production flat core does the 68000's dummy read before the write, exact Musashi (68020) does not: the two differ only for an
     * address outside the flat windows (the read reaches the device log). So CLR's memory operand is made to lie inside a window by construction. */
    void gen_clr()
    {
        const int szb = pick_szb();
        const int k = (int)r.below(100);
        auto win_addr = [&]() -> uint32_t {
            switch (r.below(4)) { case 0: return W1_BASE + 0x100 + r.below(W1_SIZE - 0x200); case 1: return W2_BASE + 0x100 + r.below(W2_SIZE - 0x200); default: return W0_BASE + 0x100 + r.below(W0_SIZE - 0x200); }
        };
        tag("clr");
        if (k < 22) { w((uint16_t)(0x4200 | szb << 6 | dreg())); return; }
        if (k < 30) { w((uint16_t)(0x4200 | szb << 6 | 0x38)); w((uint16_t)(r.below(0x3ff0))); return; }                 /* abs.w, positive */
        if (k < 42) { const uint32_t a = win_addr(); w((uint16_t)(0x4200 | szb << 6 | 0x39)); w((uint16_t)(a >> 16)); w((uint16_t)a); return; }
        const int an = r.pct(15) ? 7 : (int)r.below(7);
        uint32_t a = win_addr(); if (r.pct(50)) a &= ~3u;
        w((uint16_t)(0x41f9 | an << 9)); w((uint16_t)(a >> 16)); w((uint16_t)a);                                         /* LEA a.l,An */
        const int m = (int)r.below(5);
        if (m == 0) w((uint16_t)(0x4200 | szb << 6 | 0x10 | an));
        else if (m == 1) w((uint16_t)(0x4200 | szb << 6 | 0x18 | an));
        else if (m == 2) w((uint16_t)(0x4200 | szb << 6 | 0x20 | an));
        else if (m == 3) { w((uint16_t)(0x4200 | szb << 6 | 0x28 | an)); w((uint16_t)((int)r.below(33) - 16)); }
        else {
            const int dm = dreg(), v = (int)r.below(33) - 16, sc = r.pct(70) ? 0 : (int)r.range(1, 3);
            w((uint16_t)(0x7000 | dm << 9 | (v & 0xff)));                                                              /* MOVEQ #v,Dm */
            w((uint16_t)(0x4200 | szb << 6 | 0x30 | an)); w((uint16_t)(dm << 12 | (r.pct(50) ? 1 : 0) << 11 | sc << 9 | (((int)r.below(33) - 16) & 0xff)));
        }
    }
    void gen_unary()
    {
        const int k = (int)r.below(100);
        const int szb = pick_szb();
        EAv e;
        if (k < 25) { ea(noan(M_ALL, szb), szb, e); w((uint16_t)(0x4a00 | szb << 6 | eab(e))); put(e); tag("tst"); }
        else if (k < 70) {
            static const uint16_t base[3] = { 0x4200, 0x4400, 0x4600 };
            static const char *const nm[3] = { "clr", "neg", "not" };
            const int t = (int)r.below(3);
            if (t == 0 && !cfg.rawcorners) { gen_clr(); return; }
            ea(M_ALT, szb, e); w((uint16_t)(base[t] | szb << 6 | eab(e))); put(e); tag(nm[t]);
        }
        else if (k < 85) { w((uint16_t)(0x4840 | dreg())); tag("swap"); }
        else { w((uint16_t)((r.pct(50) ? 0x4880 : 0x48c0) | dreg())); tag("ext"); }
    }
    void gen_lea()
    {
        EAv e;
        ea(M_CTRL, 2, e, 0);
        if (r.pct(65)) { w((uint16_t)(0x41c0 | (r.pct(85) ? (int)r.below(7) : 7) << 9 | eab(e))); tag("lea"); }
        else { w((uint16_t)(0x4840 | eab(e))); tag("pea"); }
        put(e);
    }
    void gen_exg()
    {
        const int k = (int)r.below(3), x = (int)r.below(8), y = (int)r.below(8);
        w((uint16_t)(k == 0 ? (0xc140 | x << 9 | y) : k == 1 ? (0xc148 | x << 9 | y) : (0xc188 | x << 9 | y))); tag("exg");
    }
    void gen_shift(bool rox_only = false)
    {
        EAv e;
        static const char *const nm[4] = { "as", "ls", "rox", "ro" };
        int type = rox_only ? 2 : (int)(r.below(3) == 1 ? 1 : (r.pct(50) ? 0 : 3));
        if (!rox_only && r.pct(15)) type = 2;                      /* ROXL/ROXR also in the shift family (register and memory forms) */
        const int dir = (int)r.below(2);
        tag(nm[type]);
        if (r.pct(18)) { ea(M_MEM, 1, e); w((uint16_t)(0xe0c0 | type << 9 | dir << 8 | eab(e))); put(e); return; }
        const int szb = pick_szb(), ir = r.pct(50);
        const int cnt = ir ? dreg() : (int)r.below(8);           /* register count Dm (value & 63) or immediate (0 = 8) */
        if (ir && type == 2 && r.pct(25)) w((uint16_t)(0x4280 | cnt));   /* CLR.L Dm: the ROX count is 0 (C = X, X kept) */
        w((uint16_t)(0xe000 | cnt << 9 | dir << 8 | szb << 6 | ir << 5 | type << 3 | dreg()));
    }
    void gen_bit()
    {
        EAv e;
        const int ss = (int)r.below(4);
        const bool dyn = r.pct(55);
        if (dyn) { ea(ss == 0 ? M_DATA : M_ALT, 0, e); w((uint16_t)(0x0100 | dreg() << 9 | ss << 6 | eab(e))); put(e); }
        else {
            ea(ss == 0 ? (M_DATA & ~(uint32_t)MD_IM) : M_ALT, 0, e);
            w((uint16_t)(0x0800 | ss << 6 | eab(e)));
            uint16_t b = (uint16_t)(r.below(40)); if (r.pct(20)) b |= (uint16_t)((r.u32() & 0xff) << 8);
            w(b); put(e);
        }
        static const char *const nm[4] = { "btst", "bchg", "bclr", "bset" };
        tag(nm[ss]);
    }
    void gen_mul() { EAv e; ea(M_DATA, 1, e); const int s = r.pct(50); w((uint16_t)((s ? 0xc1c0 : 0xc0c0) | dreg() << 9 | eab(e))); put(e); tag(s ? "muls" : "mulu"); }
    uint16_t movem_mask()
    {
        switch (r.below(12)) {
        case 0: case 1: return (uint16_t)(1u << r.below(16));
        case 2: case 3: return (uint16_t)((1u << r.below(16)) | (1u << r.below(16)));
        case 4: case 5: { int a = (int)r.below(16), b = (int)r.below(16); if (a > b) std::swap(a, b); return (uint16_t)(((2u << b) - 1) & ~((1u << a) - 1)); }
        case 6: return 0xffff;
        case 7: return r.pct(50) ? 0x00ff : 0xff00;
        case 8: return 0;
        default: return (uint16_t)r.u32();
        }
    }
    void gen_movem()
    {
        EAv e;
        const int l = r.pct(60);
        if (r.pct(50)) { ea(MD_IND | MD_PD | MD_D16 | MD_IX | MD_AW | MD_AL, 2, e); w((uint16_t)(0x4880 | l << 6 | eab(e))); tag("movem-st"); }
        else { ea(MD_IND | MD_PI | MD_D16 | MD_IX | MD_AW | MD_AL | MD_PCD | MD_PCX, 2, e, 64); w((uint16_t)(0x4c80 | l << 6 | eab(e))); tag("movem-ld"); }
        w(movem_mask()); put(e);
    }
    void gen_link()
    {
        const int an = r.pct(12) ? 7 : (int)r.below(7);
        const int k = (int)r.below(10);
        if (k < 5) { w((uint16_t)(0x4e50 | (an == 7 && !cfg.rawcorners ? 6 : an)));        /* LINK.W A7: exact Musashi pushes the decremented SP, the flat core the old one (corner 3) */ w((uint16_t)(r.pct(70) ? -(int)(r.below(33) * 2) : disp16())); tag("link"); }
        else if (k < 9) { w((uint16_t)(0x4e58 | an)); tag("unlk"); }
        else { w((uint16_t)(0x4808 | an)); uint32_t v = r.pct(70) ? (uint32_t)-(int)(r.below(33) * 2) : r.u32(); w((uint16_t)(v >> 16)); w((uint16_t)v); tag("link.l"); }
    }
    void gen_scc() { EAv e; ea(M_ALT, 0, e); w((uint16_t)(0x50c0 | r.below(16) << 8 | eab(e))); put(e); tag("scc"); }

    int pick_target(bool allow_back, int back_pct)
    {
        if (allow_back && r.pct(back_pct)) return (int)r.below((uint32_t)cur + 1);
        if (cur + 1 > ngroups) return ngroups;
        return cur + 1 + (int)r.below((uint32_t)(ngroups - cur));
    }
    void gen_branch()
    {
        const int k = (int)r.below(100);
        if (k < 28) {                                                 /* DBcc */
            w((uint16_t)(0x50c8 | r.below(16) << 8 | dreg())); w(0); fix(FX_REL16, 1, 0, pick_target(true, 55), 0); tag("dbcc");
            return;
        }
        int cc = k < 40 ? 0 : k < 50 ? 1 : (int)r.range(2, 15);
        const bool back = cc >= 2;
        w((uint16_t)(0x6000 | cc << 8));
        const int f = (int)r.below(100);
        it->form = f < 55 ? 0 : f < 88 ? 1 : 2;
        it->nw = it->form == 0 ? 1 : it->form == 1 ? 2 : 3;
        fix(FX_BR, 0, 0, pick_target(back || r.pct(5), back ? 18 : 6), 0);
        tag(cc == 0 ? "bra" : cc == 1 ? "bsr" : "bcc");
    }
    void lea_abs(int an, int tgt, int32_t add) { w((uint16_t)(0x41f9 | an << 9)); fix(FX_ABS32, (uint8_t)it->nw, 0, tgt, add); w(0); w(0); }
    void gen_jump()
    {
        const bool jsr = r.pct(40);
        const uint16_t base = jsr ? 0x4e80 : 0x4ec0;
        const int tg = pick_target(true, 5);
        const int k = (int)r.below(100);
        if (k < 10) {                                                  /* RTS: A7 set, target pushed */
            const uint32_t sp = 0x1000 + r.below(0x6e00);
            w(0x4ff9); w((uint16_t)(sp >> 16)); w((uint16_t)sp);          /* LEA sp.l,A7 */
            if (r.pct(50)) { w(0x4879); fix(FX_ABS32, (uint8_t)it->nw, 0, tg, 0); w(0); w(0); }   /* PEA target.l */
            else { w(0x2f3c); fix(FX_ABS32, (uint8_t)it->nw, 0, tg, 0); w(0); w(0); }            /* MOVE.L #target,-(A7) */
            w(0x4e75); tag("rts");
        } else if (k < 30) { w((uint16_t)(base | 0x39)); fix(FX_ABS32, 1, 0, tg, 0); w(0); w(0); tag(jsr ? "jsr-abs" : "jmp-abs"); }
        else if (k < 48) { w((uint16_t)(base | 0x3a)); fix(FX_REL16, 1, 0, tg, 0); w(0); tag(jsr ? "jsr-pc" : "jmp-pc"); }
        else if (k < 64) {                                             /* MOVE.L #(target - ext),Dn ; JMP (d8,PC,Dn.L) */
            const int dn = dreg();
            w((uint16_t)(0x203c | dn << 9)); fix(FX_REL32, 1, 4, tg, 0); w(0); w(0);
            w((uint16_t)(base | 0x3b)); w((uint16_t)(dn << 12 | 1 << 11)); tag(jsr ? "jsr-pcix" : "jmp-pcix");
        } else if (k < 80) { const int an = (int)r.below(7); lea_abs(an, tg, 0); w((uint16_t)(base | 0x10 | an)); tag(jsr ? "jsr-ind" : "jmp-ind"); }
        else if (k < 91) { const int an = (int)r.below(7); const int d = disp16(); lea_abs(an, tg, -d); w((uint16_t)(base | 0x28 | an)); w((uint16_t)d); tag(jsr ? "jsr-d16" : "jmp-d16"); }
        else {                                                         /* LEA (target - d8).l,An ; MOVEQ #0,Dm ; JMP (d8,An,Dm.L) */
            const int an = (int)r.below(7), dm = dreg(), d8 = (int)r.below(256) - 128;
            lea_abs(an, tg, -d8); w((uint16_t)(0x7000 | dm << 9));
            w((uint16_t)(base | 0x30 | an)); w((uint16_t)(dm << 12 | 1 << 11 | (d8 & 0xff))); tag(jsr ? "jsr-ix" : "jmp-ix");
        }
    }
    void nzdiv_prelude_dn(int dm) { w((uint16_t)(0x0040 | dm)); w(1); }      /* ORI.W #1,Dm */
    void gen_fb()
    {
        EAv e;
        const int k = (int)r.below(100);
        const int szb = pick_szb();
        if (k < 6) { ea(M_ALT, 0, e); w((uint16_t)(0x4ac0 | eab(e))); put(e); tag("tas"); }
        else if (k < 22) gen_shift(true);
        else if (k < 36) {                                             /* ADDX/SUBX */
            const int sub = r.pct(50), rm = r.pct(40);
            w((uint16_t)((sub ? 0x9100 : 0xd100) | (rm ? (areg()) : dreg()) << 9 | szb << 6 | rm << 3 | (rm ? areg() : dreg()))); tag(sub ? "subx" : "addx");
        } else if (k < 42) { ea(M_ALT, szb, e); w((uint16_t)(0x4000 | szb << 6 | eab(e))); put(e); tag("negx"); }
        else if (k < 48) { w((uint16_t)(0xb108 | (r.pct(15) ? 7 : (int)r.below(7)) << 9 | szb << 6 | (r.pct(15) ? 7 : (int)r.below(7)))); tag("cmpm"); }
        else if (k < 60) {                                             /* DIVU/DIVS, divisor nonzero */
            const int sg = r.pct(50), dn = dreg();
            const uint16_t opb = (uint16_t)((sg ? 0x81c0 : 0x80c0) | dn << 9);
            const int m = (int)r.below(3);
            if (m == 0) { const int dm = dreg(); nzdiv_prelude_dn(dm); w((uint16_t)(opb | dm)); }
            else if (m == 1) { uint16_t v = (uint16_t)rnd_val(r); if (!v) v = 1; w((uint16_t)(opb | 0x3c)); w(v); }
            else {
                const int an = (int)r.below(7), d = (int)disp16() & ~0xfff0;   /* small disp */
                if (r.pct(50)) { w((uint16_t)(0x0050 | an)); w(1); w((uint16_t)(opb | 0x10 | an)); }
                else { w((uint16_t)(0x0068 | an)); w(1); w((uint16_t)d); w((uint16_t)(opb | 0x28 | an)); w((uint16_t)d); }
            }
            tag(sg ? "divs" : "divu");
        } else if (k < 68) {                                           /* ABCD/SBCD */
            const int sb = r.pct(50), rm = r.pct(40);
            w((uint16_t)((sb ? 0x8100 : 0xc100) | (rm ? areg() : dreg()) << 9 | rm << 3 | (rm ? areg() : dreg()))); tag(sb ? "sbcd" : "abcd");
        } else if (k < 71) { ea(M_ALT, 0, e); w((uint16_t)(0x4800 | eab(e))); put(e); tag("nbcd"); }
        else if (k < 78) { ea(M_ALT, 1, e); w((uint16_t)((r.pct(50) ? 0x40c0 : 0x42c0) | eab(e))); put(e); tag("move-from-sr/ccr"); }
        else if (k < 83) { ea(M_DATA, 1, e); w((uint16_t)(0x44c0 | eab(e))); put(e); tag("move-to-ccr"); }
        else if (k < 85) { w(0x46fc); w((uint16_t)(0x2700 | (r.u32() & 0x1f))); tag("move-to-sr"); }
        else if (k < 90) {                                             /* ORI/ANDI/EORI to CCR/SR */
            const int t = (int)r.below(3), sr = r.pct(40);
            static const uint16_t base[3] = { 0x003c, 0x023c, 0x0a3c };
            w((uint16_t)(base[t] | (sr ? 0x40 : 0)));
            uint16_t v = (uint16_t)(r.u32() & 0x1f);
            if (sr) v = t == 1 ? (uint16_t)(0x2700 | (r.u32() & 0x1f)) : v;
            else if (r.pct(25)) v |= (uint16_t)(r.u32() & 0xff00);        /* byte immediates: upper byte is ignored */
            if (!sr && t == 1) v |= (uint16_t)(r.u32() & 0xe0);
            w(v); tag(sr ? "logic-to-sr" : "logic-to-ccr");
        } else if (k < 94) {                                           /* MOVEP */
            const int dir = r.pct(50), l = r.pct(50);
            w((uint16_t)(0x0108 | dreg() << 9 | dir << 7 | l << 6 | (int)r.below(7))); w((uint16_t)disp16()); tag("movep");
        } else if (k < 97) { w((uint16_t)(0x49c0 | dreg())); tag("extb"); }
        else { w(0x4e71); tag("nop"); }
    }
    void gen_bf()
    {
        static const uint16_t base[8] = { 0xe8c0, 0xe9c0, 0xeac0, 0xebc0, 0xecc0, 0xedc0, 0xeec0, 0xefc0 };
        static const char *const nm[8] = { "bftst", "bfextu", "bfchg", "bfexts", "bfclr", "bfffo", "bfset", "bfins" };
        const int t = (int)r.below(8);
        const bool ro = t == 0 || t == 1 || t == 3 || t == 5;           /* read-only forms also accept PC-relative */
        EAv e;
        if (r.pct(30)) { e.mode = 0; e.reg = (uint8_t)dreg(); e.nx = 0; }
        else ea(MD_IND | MD_D16 | MD_IX | MD_AW | MD_AL, 2, e);        /* no PC-relative bit-field operands (corner 4) */
        const int doff = r.pct(30), dwid = r.pct(30);
        uint16_t ext = (uint16_t)((t == 1 || t == 3 || t == 5 || t == 7 ? dreg() << 12 : 0) | doff << 11 | (doff ? dreg() : (int)r.below(32)) << 6 | dwid << 5 | (dwid ? dreg() : (int)r.below(32)));
        w((uint16_t)(base[t] | eab(e))); w(ext); put(e); tag(nm[t]);
    }
    void gen_long()
    {
        EAv e;
        const int sg = r.pct(50), big = r.pct(40), dl = dreg(), dh = dreg();
        if (r.pct(50)) {                                               /* MULU.L / MULS.L */
            ea(M_DATA, 2, e); w((uint16_t)(0x4c00 | eab(e))); w((uint16_t)(dl << 12 | sg << 11 | big << 10 | dh)); put(e); tag(sg ? "muls.l" : "mulu.l");
        } else {                                                       /* DIVU.L / DIVS.L, divisor nonzero */
            if (r.pct(50)) { const int dm = dreg(); w((uint16_t)(0x0080 | dm)); w(0); w(1); w((uint16_t)(0x4c40 | dm)); w((uint16_t)(dl << 12 | sg << 11 | big << 10 | dh)); }
            else { uint32_t v = rnd_val(r); if (!v) v = 1; w(0x4c7c); w((uint16_t)(dl << 12 | sg << 11 | big << 10 | dh)); w((uint16_t)(v >> 16)); w((uint16_t)v); }
            tag(sg ? "divs.l" : "divu.l");
        }
    }

    void gen_group(uint32_t mask)
    {
        int tot = 0;
        for (int f = 0; f < FM_N; f++) if ((mask >> f) & 1 && !(plain_only && (f == FM_BRANCH || f == FM_JUMP))) tot += famwt[f];
        if (!tot) tot = 1;
        int k = (int)r.below((uint32_t)tot), f = 0;
        for (; f < FM_N; f++) if ((mask >> f) & 1 && !(plain_only && (f == FM_BRANCH || f == FM_JUMP))) { if (k < famwt[f]) break; k -= famwt[f]; }
        if (f >= FM_N) f = FM_MOVE;
        switch (f) {
        case FM_MOVE: gen_move(); break;
        case FM_ADD: gen_add(); break;
        case FM_CMP: gen_cmp(); break;
        case FM_LOGIC: gen_logic(); break;
        case FM_UNARY: gen_unary(); break;
        case FM_LEA: gen_lea(); break;
        case FM_EXG: gen_exg(); break;
        case FM_SHIFT: gen_shift(); break;
        case FM_BIT: gen_bit(); break;
        case FM_MUL: gen_mul(); break;
        case FM_MOVEM: gen_movem(); break;
        case FM_LINK: gen_link(); break;
        case FM_SCC: gen_scc(); break;
        case FM_BRANCH: gen_branch(); break;
        case FM_JUMP: gen_jump(); break;
        case FM_FB: gen_fb(); break;
        case FM_BF: gen_bf(); break;
        default: gen_long(); break;
        }
    }
    void new_item(Prog &p) { it = &p.it[p.n++]; memset(it, 0, sizeof *it); }

    /* a one-word register-only instruction (SMC patch material) */
    uint16_t reg1()
    {
        const int szb = pick_szb(), a = dreg(), b = dreg();
        switch (r.below(12)) {
        case 0: return (uint16_t)(0xd000 | a << 9 | szb << 6 | b);
        case 1: return (uint16_t)(0x9000 | a << 9 | szb << 6 | b);
        case 2: return (uint16_t)(0xc000 | a << 9 | szb << 6 | b);
        case 3: return (uint16_t)(0x8000 | a << 9 | szb << 6 | b);
        case 4: return (uint16_t)(0xb100 | a << 9 | szb << 6 | b);
        case 5: return (uint16_t)(0xb000 | a << 9 | szb << 6 | b);
        case 6: return (uint16_t)(0x4400 | szb << 6 | b);
        case 7: return (uint16_t)(0x4600 | szb << 6 | b);
        case 8: return (uint16_t)(0x5000 | a << 9 | (r.pct(50) ? 0x100 : 0) | szb << 6 | b);
        case 9: return (uint16_t)(0xe008 | a << 9 | (r.pct(50) ? 0x100 : 0) | szb << 6 | (int)r.below(4) << 3 | b);
        case 10: return (uint16_t)(0x7000 | a << 9 | (rnd_val(r) & 0xff));
        default: return (uint16_t)(0x4840 | b);
        }
    }
};

static void gen_regs(Gen &g, Case &c)
{
    Rng &r = g.r;
    g.ixa = (int)r.below(8); g.ixb = (int)r.below(8);
    for (int i = 0; i < 8; i++) {
        uint32_t v;
        if ((i == g.ixa || i == g.ixb) && r.pct(75)) v = (uint32_t)(int32_t)((int)r.below(601) - 300);
        else if (r.pct(22)) v = r.below(72);
        else v = rnd_val(r);
        c.d[i] = v;
    }
    for (int i = 0; i < 7; i++) c.a[i] = r.pct(8) ? rnd_val(r) : g.ptr_val();
    c.a[7] = g.sp_val();
    c.ccr = r.below(32);
}

static void gen_prog(Gen &g, Case &c)
{
    Prog &p = c.p;
    Rng &r = g.r;
    p.n = 0; p.nallow = 0;
    int ng = cfg.len_set ? 1 + (int)r.below((uint32_t)cfg.len) : 1 + (r.pct(30) ? (int)r.below(4) : (int)r.below((uint32_t)cfg.len));
    if (!cfg.len_set && r.pct(3)) ng = 30 + (int)r.below(7);        /* crosses the 32-instruction block limit */
    g.ngroups = ng;
    for (int i = 0; i < ng; i++) { g.cur = i; g.new_item(p); g.gen_group(cfg.only); }
    g.cur = ng; g.new_item(p); g.w(0x4e72); g.w(0x2700); g.tag("halt");      /* STOP #$2700: the exit */
}

/* SMC programs: see the header comment */
static void gen_prog_smc(Gen &g, Case &c)
{
    Prog &p = c.p;
    Rng &r = g.r;
    p.n = 0; p.nallow = 0;
    const bool loop = r.pct(50);
    const int npre = (int)r.below(3), nbody = (int)r.below(4), nsuf = (int)r.below(3);
    int total = npre + (loop ? 1 + 1 + nbody + 2 : 2 + (int)r.below(3) + 1 + nbody) + nsuf;   /* rough: indexes are fixed below */
    (void)total;
    /* build in order, remembering the item indexes */
    g.ngroups = 0;
    struct Rec { int kind; } ;
    /* first decide the shape to know ng for target picking */
    const int nfill = loop ? 0 : (int)r.below(3);
    const int ng = loop ? npre + 1 + 1 + nbody + 2 + nsuf : npre + 1 + 1 + nfill + 1 + nbody + nsuf;
    g.ngroups = ng;
    int xi, patch_i;
    uint16_t xw[3]; int xnw; int patch_w0, patch_nw; uint16_t newv[2];
    /* patchable insn */
    if (r.pct(65)) { xnw = 1; xw[0] = g.reg1(); patch_w0 = 0; patch_nw = 1; newv[0] = g.reg1(); }
    else {
        const int dn = (int)r.below(8); const bool addi = r.pct(30);
        xnw = 3; xw[0] = (uint16_t)((addi ? 0x0680 : 0x203c) | (addi ? 0 : dn << 9) | (addi ? dn : 0));
        uint32_t v = rnd_val(r), nv = rnd_val(r);
        xw[1] = (uint16_t)(v >> 16); xw[2] = (uint16_t)v; patch_w0 = 1; patch_nw = 2; newv[0] = (uint16_t)(nv >> 16); newv[1] = (uint16_t)nv;
    }
    int i = 0;
    for (; i < npre; i++) { g.cur = i; g.new_item(p); g.gen_group(cfg.only); }
    g.plain_only = true;
    if (loop) {
        g.cur = i++; g.new_item(p); g.w((uint16_t)(0x7e00 | (1 + r.below(2)))); g.tag("smc-cnt");           /* MOVEQ #1..2,D7 */
        xi = i++; g.cur = xi; g.new_item(p); for (int k = 0; k < xnw; k++) g.w(xw[k]); g.tag("smc-X");
        for (int k = 0; k < nbody; k++) { g.cur = i++; g.new_item(p); g.gen_group(cfg.only); }
        patch_i = i++; g.cur = patch_i; g.new_item(p);
        if (patch_nw == 1) { g.w(0x33fc); g.w(newv[0]); g.fix(FX_ABS32, 2, 0, xi, 2 * patch_w0); g.w(0); g.w(0); }
        else { g.w(0x23fc); g.w(newv[0]); g.w(newv[1]); g.fix(FX_ABS32, 3, 0, xi, 2 * patch_w0); g.w(0); g.w(0); }
        g.tag("smc-patch");
        g.cur = i++; g.new_item(p); g.w(0x51cf); g.w(0); g.fix(FX_REL16, 1, 0, xi, 0); g.tag("smc-dbra");        /* DBRA D7,X */
    } else {
        patch_i = i++; g.cur = patch_i; g.new_item(p);
        const int bi = i;                                                              /* BRA to X */
        g.cur = i++; g.new_item(p); g.w(0x6000); p.it[bi].form = 1; p.it[bi].nw = 2; g.tag("smc-bra");
        for (int k = 0; k < nfill; k++) { g.cur = i++; g.new_item(p); g.gen_group(cfg.only); }
        xi = i++; g.cur = xi; g.new_item(p); for (int k = 0; k < xnw; k++) g.w(xw[k]); g.tag("smc-X");
        Item &pt = p.it[patch_i];
        if (patch_nw == 1) { pt.w[0] = 0x33fc; pt.w[1] = newv[0]; pt.w[2] = 0; pt.w[3] = 0; pt.nw = 4; pt.fx[0] = { FX_ABS32, 2, 0, (int16_t)xi, 2 * patch_w0 }; }
        else { pt.w[0] = 0x23fc; pt.w[1] = newv[0]; pt.w[2] = newv[1]; pt.w[3] = 0; pt.w[4] = 0; pt.nw = 5; pt.fx[0] = { FX_ABS32, 3, 0, (int16_t)xi, 2 * patch_w0 }; }
        pt.nfx = 1; pt.tag = "smc-patch";
        Item &br = p.it[bi]; br.nfx = 1; br.fx[0] = { FX_BR, 0, 0, (int16_t)xi, 0 };
        for (int k = 0; k < nbody; k++) { g.cur = i++; g.new_item(p); g.gen_group(cfg.only); }
    }
    for (int k = 0; k < nsuf; k++) { g.cur = i++; g.new_item(p); g.gen_group(cfg.only); }
    g.plain_only = false;
    g.cur = i; g.new_item(p); g.w(0x4e72); g.w(0x2700); g.tag("halt");
    p.nallow = 1; p.allow[0].item = xi; p.allow[0].w0 = patch_w0; p.allow[0].nw = patch_nw;
    p.pnew[0] = newv[0]; p.pnew[1] = patch_nw == 2 ? newv[1] : 0;
}

static int g_fzslice = 0;
static void gen_case(uint64_t seed, long idx, Case &c)
{
    Gen g; g.r = Rng(mix64(seed, (uint64_t)idx));
    Rng &r = g.r;
    gen_regs(g, c);
    c.where = cfg.smc ? (r.pct(50) ? 1 : 2) : (int)(r.pct(40) ? 0 : r.pct(50) ? 1 : 2);
    if (cfg.smc) gen_prog_smc(g, c); else gen_prog(g, c);
    if (getenv("JF_RAW")) for (int i = 0; i < c.p.n; i++) { fprintf(stderr, "raw[%d] nw=%d form=%d nfx=%d:", i, c.p.it[i].nw, c.p.it[i].form, c.p.it[i].nfx); for (int k = 0; k < c.p.it[i].nw; k++) fprintf(stderr, " %04x", c.p.it[i].w[k]); fprintf(stderr, "\n"); }
    uint32_t base, size, off;
    if (c.where == 0) { base = W1_BASE; size = W1_SIZE; }
    else if (c.where == 1) { base = W0_BASE; size = W0_SIZE; }
    else { base = W2_BASE; size = W2_SIZE; }
    const uint32_t lo = c.where == 1 ? 0x8000u : 0x100u, hi = size - 0x600;
    if (r.pct(15)) { uint32_t pg = ((lo + r.below(hi - lo)) | 0xfff) + 1; if (pg + 0x100 >= hi) pg = 0x1000; off = pg - 2 * r.below(40); }
    else off = (lo + r.below(hi - lo)) & ~1u;
    c.p.start = base + off;
    layout(c.p);
    if (c.where != 0 && r.pct(35)) {          /* an address register aimed at the code page, away from the program bytes: a legal store there only dirties the page */
        for (int tries = 0; tries < 8; tries++) {
            const uint32_t pg = (c.p.start & ~0xfffu) + (r.pct(70) ? 0 : (c.p.end & 0x1000) ? 0x1000u : 0), a = pg + r.below(0x1000);
            if (a + 16 < c.p.start || a > c.p.end + 16) { if (a - base < size) { c.a[r.below(7)] = a; break; } }
        }
    }    /* slices */
    const bool shortm = cfg.slice_mode == 2 || (cfg.slice_mode == 1 && r.pct(20));
    if (shortm) {
        c.nslices = 1 + (int)r.below(4);
        for (int i = 0; i < c.nslices; i++) c.slice[i] = r.pct(85) ? 1 + (int)r.below(60) : 1 + (int)r.below(400);
    } else { c.nslices = 1; c.slice[0] = g_fzslice ? g_fzslice : 4000; }
    c.junkbits = cfg.junkfixed ? cfg.junkmask : cfg.junk ? (r.u32() & ~0xffu) : 0;   /* -junk: bits 1-7 stay 0 (the low byte is `seto al`: 0 or 1; see -junkbits) */
}

/* ======================================================================================================= running a case */
struct Snap { uint32_t d[8], a[8], pc, ccr; int32_t ic; };

static uint8_t *g_tab;            /* random table the RAM images are cut from */
static uint8_t g_rom0[W1_SIZE];   /* pristine ROM image */
static m68k_jit_state_t *ST;
static m68k_jit_t *J;
static uint16_t g_cyc[65536];

static uint8_t *host_ptr(Side *s, uint32_t a)
{
    if (a - W0_BASE < W0_SIZE) return s->ram + (a - W0_BASE);
    if (a - W1_BASE < W1_SIZE) return s->rom + (a - W1_BASE);
    return s->cram + (a - W2_BASE);
}

static void put_program(Side *s, const Case &c)
{
    const Prog &p = c.p;
    uint8_t *h = host_ptr(s, p.start);
    for (int i = 0; i < p.n; i++)
        for (int k = 0; k < p.it[i].nw; k++) { uint16_t v = p.it[i].w[k]; *h++ = (uint8_t)(v >> 8); *h++ = (uint8_t)v; }
}
static void restore_rom(Side *s, const Case &c)
{
    if (c.where != 0) return;
    const uint32_t o = c.p.start - W1_BASE, n = c.p.end - c.p.start;
    memcpy(s->rom + o, g_rom0 + o, n);
}
static void side_prepare(Side *s, const Case &c, Rng &r)
{
    (void)r;
    s->nlog = 0; s->rdseq = 0; s->bad = 0; s->why = 0;
    s->icp = &s->core.m_icount;
    s->halt_pc = c.p.addr[c.p.n - 1];
    s->lo_pc = c.p.start;
    put_program(s, c);
}

/* the supervisor-visible state a skipped case (an exception in the oracle) may have left behind: back to SR=0x2700, no pending anything */
static void core_sys_reset(Side *s)
{
    m68k_core &k = s->core;
    k.m_s_flag = m68k_core::SFLAG_SET; k.m_m_flag = 0; k.m_int_mask = 0x700; k.m_t1_flag = k.m_t0_flag = 0; k.m_stopped = 0; k.m_address_error = 0;
    k.m_vbr = 0; k.m_cacr = 0; k.m_run_mode = 0; k.m_tracing = 0; k.m_mmu_tmp_buserror_occurred = 0; k.m_pref_addr = ~0u;
    for (int i = 0; i < 7; i++) k.m_sp[i] = 0;
}

static void core_load(Side *s, const Case &c)
{
    m68k_core &k = s->core;
    core_sys_reset(s);
    memcpy(k.m_dar, c.d, 32); memcpy(k.m_dar + 8, c.a, 32);
    k.m_pc = c.p.start;
    k.m_x_flag = (c.ccr & 16) ? 0x100 : 0;
    k.m_n_flag = (c.ccr & 8) ? 0x80 : 0;
    k.m_not_z_flag = (c.ccr & 4) ? 0 : 1;
    k.m_v_flag = (c.ccr & 2) ? 0x80 : 0;
    k.m_c_flag = (c.ccr & 1) ? 0x100 : 0;
    k.m_s_flag = m68k_core::SFLAG_SET; k.m_int_mask = 0x700; k.m_t1_flag = k.m_t0_flag = 0; k.m_stopped = 0; k.m_address_error = 0;
}

static void snap_core(const m68k_core &k, Snap &s)
{
    memcpy(s.d, k.m_dar, 32); memcpy(s.a, k.m_dar + 8, 32); s.pc = k.m_pc; s.ccr = core_ccr(k); s.ic = k.m_icount;
}
static void snap_st(const m68k_jit_state_t *st, Snap &s)
{
    memcpy(s.d, st->d, 32); memcpy(s.a, st->a, 32); s.pc = st->pc; s.ccr = st_ccr(st); s.ic = st->icount;
}

enum { RES_OK = 0, RES_SKIP = 1, RES_MISMATCH = 2 };
static char g_msg[1024];
static const char *g_skip_why;
static long g_skip_cnt[8];
static long g_dstat[IR_FALLBACK + 1];
static Snap g_os[MAXSLICE], g_js[MAXSLICE];
static int g_no, g_nj;
static long g_st_steps, g_st_dev, g_st_halt, g_st_logs, g_st_tailish;

/* the oracle: Musashi stepped one instruction at a time. Returns 0, or 1 when the program is invalid (exception, wild PC, clobbered program bytes).
 * Program bytes in RAM are compared with the generated image after EVERY step: a store that changes code (even one restored later) is a write into
 * a running block, which the contract excludes; only the planned -smc patch words may change (the image is then resynchronised on them). */
static bool g_fztrace = false;
static int run_oracle(Side *o, const Case &c, Snap *snaps, int &nsnap)
{
    m68k_core &k = o->core;
    core_load(o, c);
    nsnap = 0;
    uint8_t exp[2 * MAXIT * 28];
    uint32_t nbytes = 0;
    const uint8_t *h = nullptr;
    if (c.where != 0) {
        uint8_t *e = exp;
        for (int i = 0; i < c.p.n; i++) for (int w = 0; w < c.p.it[i].nw; w++) { *e++ = (uint8_t)(c.p.it[i].w[w] >> 8); *e++ = (uint8_t)c.p.it[i].w[w]; }
        nbytes = (uint32_t)(e - exp);
        h = host_ptr(o, c.p.start);
    }
    for (int s = 0; s < c.nslices; s++) {
        k.m_icount = c.slice[s];
        long steps = 0;
        while (k.m_icount > 0) {
            if (k.m_pc == o->halt_pc) break;
            if (g_fztrace) fprintf(stderr, "  trace pc=%08x ic=%d a0=%08x a3=%08x\n", k.m_pc, (int)k.m_icount, k.m_dar[8], k.m_dar[11]);
            if (step_core(o)) { g_skip_why = o->why == 1 ? "exception thrown" : o->why == 2 ? "odd pc" : o->why == 3 ? "pc left program" : "cpu stopped"; return 1; }
            if (++steps > 200000) { g_skip_why = "runaway"; return 1; }
            if (nbytes && memcmp(h, exp, nbytes)) {
                for (uint32_t b = 0; b < nbytes; b++) {
                    if (h[b] == exp[b]) continue;
                    const uint32_t a = c.p.start + b;
                    /* the only accepted change: the planned patch bytes (a stray store into the patched range is still a store into the running code) */
                    bool ok = false;
                    for (int q = 0; q < c.p.nallow && !ok; q++)
                        if (a >= c.p.allow[q].lo && a < c.p.allow[q].hi) {
                            const uint32_t j = a - c.p.allow[q].lo;
                            ok = h[b] == (uint8_t)(c.p.pnew[j / 2] >> (8 * (1 - (j & 1))));
                        }
                    if (!ok) { g_skip_why = "program bytes written during the run"; return 1; }
                    exp[b] = h[b];
                }
            }
        }
        g_st_steps += steps;
        snap_core(k, snaps[nsnap++]);
        if (k.m_pc == o->halt_pc) break;
    }
    return 0;
}

static void corrupt_inject(long idx, Snap *js, int nj, Case &c)
{
    Snap &l = js[nj - 1];
    int k = (int)(idx % 16);
    if ((k == 10 || k >= 13) && (F->nlog == 0 || F->nlog >= LOGMAX)) k = 0;
    switch (k) {
    case 0: l.d[idx / 16 % 8] ^= 0x100; break;
    case 1: l.a[idx / 16 % 8] += 1; break;
    case 2: l.pc ^= 2; break;
    case 3: l.ccr ^= 1; break;
    case 4: l.ccr ^= 2; break;
    case 5: l.ccr ^= 4; break;
    case 6: l.ccr ^= 8; break;
    case 7: l.ccr ^= 16; break;
    case 8: l.ic -= 1; break;
    case 9: F->ram[(idx / 16 * 977) % W0_SIZE] ^= 0x10; break;
    case 10: { LogEnt &e = F->log[(idx / 16) % (F->nlog < LOGMAX ? F->nlog : LOGMAX)]; e.data ^= e.mask & -e.mask; } break;
    case 11: F->rom[(idx / 16 * 131) % W1_SIZE] ^= 1; break;
    case 12: F->cram[(idx / 16 * 131) % W2_SIZE] ^= 0x80; break;
    case 13: F->nlog--; break;                                                     /* a missing access */
    case 14: { LogEnt &e = F->log[F->nlog++]; e = F->log[F->nlog - 2]; e.dir = 1; e.addr = DEV_BASE + 0x1000; e.mask = 0xff000000u; e.data = 0x12000000u; break; }   /* an extra write */
    case 15: { LogEnt &e = F->log[F->nlog - 1]; e.addr += e.dir ? 4 : 8; break; }   /* a wrong address */
    default: l.d[0] ^= 1; break;
    }
    (void)c;
}

static char g_cls[96];
static const char *cmp_snap(const Snap &o, const Snap &j, int sl)
{
    static char b[256];
    for (int i = 0; i < 8; i++) if (o.d[i] != j.d[i]) { snprintf(g_cls, sizeof g_cls, "D%d differs", i); snprintf(b, sizeof b, "slice %d: D%d oracle=%08x jit=%08x", sl, i, o.d[i], j.d[i]); return b; }
    for (int i = 0; i < 8; i++) if (o.a[i] != j.a[i]) { snprintf(g_cls, sizeof g_cls, "A%d differs", i); snprintf(b, sizeof b, "slice %d: A%d oracle=%08x jit=%08x", sl, i, o.a[i], j.a[i]); return b; }
    if (o.pc != j.pc) { snprintf(g_cls, sizeof g_cls, "PC differs"); snprintf(b, sizeof b, "slice %d: PC oracle=%08x jit=%08x", sl, o.pc, j.pc); return b; }
    if (o.ccr != j.ccr) { snprintf(g_cls, sizeof g_cls, "CCR differs, flags %s%s%s%s%s", (o.ccr ^ j.ccr) & 16 ? "X" : "", (o.ccr ^ j.ccr) & 8 ? "N" : "", (o.ccr ^ j.ccr) & 4 ? "Z" : "", (o.ccr ^ j.ccr) & 2 ? "V" : "", (o.ccr ^ j.ccr) & 1 ? "C" : ""); snprintf(b, sizeof b, "slice %d: CCR(XNZVC) oracle=%02x jit=%02x", sl, o.ccr, j.ccr); return b; }
    if (o.ic != j.ic) { snprintf(g_cls, sizeof g_cls, "icount differs (jit - oracle = %d)", j.ic - o.ic); snprintf(b, sizeof b, "slice %d: icount oracle=%d jit=%d", sl, o.ic, j.ic); return b; }
    return nullptr;
}

static const char *cmp_mem(const char *nm, const uint8_t *a, const uint8_t *b, uint32_t n, uint32_t base)
{
    static char bb[200];
    if (!memcmp(a, b, n)) return nullptr;
    uint32_t i = 0; while (a[i] == b[i]) i++;
    snprintf(g_cls, sizeof g_cls, "memory %s differs", nm);
    snprintf(bb, sizeof bb, "memory %s byte %08x: oracle=%02x jit=%02x", nm, base + i, a[i], b[i]);
    return bb;
}


/* ---- device log comparison ----
 * Strict (-strictdev): same entries in the same order. Default: reads are compared exactly (order, count, address, mask, value), but the
 * WRITES of one instruction (all accesses with the same icount stamp, i.e. one run of consecutive entries) are compared as sorted lists of
 * (byte address, byte value) events: the oracle (Musashi's exact handlers) may split a long -(An) store into two 16-bit bus writes where the
 * production interpreter and the JIT do one 32-bit write; the bytes reaching the bus are the same. A missing, extra or wrong-valued byte is
 * still a mismatch. With -noic the stamps are unusable: the whole case is one group. */
static char g_logmsg[400];
static const char *fmt_ent(const LogEnt &e)
{
    static char b[2][100]; static int k;
    char *o = b[k ^= 1];
    snprintf(o, 100, "%s addr=%08x mask=%08x data=%08x ic=%d", e.dir ? "wr" : "rd", e.addr, e.mask, e.data, (int)e.ic);
    return o;
}
static size_t group_end(const LogEnt *l, size_t i, size_t n)
{
    size_t e = i + 1;
    if (cfg.noic) return n;
    while (e < n && l[e].ic == l[i].ic) e++;
    return e;
}
static int collect_writes(const LogEnt *l, size_t i, size_t e, uint64_t *out)
{
    int k = 0;
    for (; i < e; i++) {
        if (!l[i].dir) continue;
        for (int lane = 0; lane < 4; lane++) {
            const uint32_t sh = 24 - 8 * lane;
            if (!((l[i].mask >> sh) & 0xff)) continue;
            out[k++] = (uint64_t)(l[i].addr + lane) << 8 | ((l[i].data >> sh) & 0xff);
        }
    }
    std::sort(out, out + k);
    return k;
}
static const char *cmp_log(const Side *o, const Side *f)
{
    const bool ovf = o->nlog > LOGMAX || f->nlog > LOGMAX;
    if (o->nlog == f->nlog && (o->nlog > LOGMAX ? 0 : 1)) {
        bool same = true;
        if (cfg.noic) { for (uint32_t i = 0; i < o->nlog && same; i++) { LogEnt a = o->log[i], b = f->log[i]; a.ic = b.ic = 0; same = !memcmp(&a, &b, sizeof a); } }
        else same = !memcmp(o->log, f->log, o->nlog * sizeof(LogEnt));
        if (same) return nullptr;
    }
    if (cfg.strictdev || ovf) {
        if (o->nlog != f->nlog) { snprintf(g_cls, sizeof g_cls, "log: access count differs"); snprintf(g_logmsg, sizeof g_logmsg, "device log: oracle %u accesses, jit %u", o->nlog, f->nlog); return g_logmsg; }
        const uint32_t n = o->nlog < LOGMAX ? o->nlog : LOGMAX;
        for (uint32_t i = 0; i < n; i++) {
            LogEnt a = o->log[i], b = f->log[i];
            if (cfg.noic) a.ic = b.ic = 0;
            if (memcmp(&a, &b, sizeof a)) { snprintf(g_cls, sizeof g_cls, "log: entry differs"); snprintf(g_logmsg, sizeof g_logmsg, "device log #%u: oracle %s | jit %s", i, fmt_ent(o->log[i]), fmt_ent(f->log[i])); return g_logmsg; }
        }
        return nullptr;
    }
    static uint64_t wo[LOGMAX * 4], wf[LOGMAX * 4];
    const size_t no = o->nlog, nf = f->nlog;
    size_t i = 0, j = 0;
    int grp = 0;
    while (i < no || j < nf) {
        if (i >= no || j >= nf) {
            snprintf(g_cls, sizeof g_cls, "log: %s has extra accesses", i >= no ? "jit" : "oracle"); snprintf(g_logmsg, sizeof g_logmsg, "device log: %s has extra accesses after group %d (oracle %zu entries, jit %zu): first extra %s", i >= no ? "jit" : "oracle", grp, no, nf, i >= no ? fmt_ent(f->log[j]) : fmt_ent(o->log[i]));
            return g_logmsg;
        }
        const size_t ie = group_end(o->log, i, no), je = group_end(f->log, j, nf);
        if (!cfg.noic && o->log[i].ic != f->log[j].ic) {
            snprintf(g_cls, sizeof g_cls, "log: access stamped with a different icount"); snprintf(g_logmsg, sizeof g_logmsg, "device log group %d: oracle starts at icount %d (%s), jit at icount %d (%s)", grp, (int)o->log[i].ic, fmt_ent(o->log[i]), (int)f->log[j].ic, fmt_ent(f->log[j]));
            return g_logmsg;
        }
        /* reads: exact, in order */
        size_t a = i, b = j;
        for (;;) {
            while (a < ie && o->log[a].dir) a++;
            while (b < je && f->log[b].dir) b++;
            if (a >= ie || b >= je) break;
            LogEnt x = o->log[a], y = f->log[b];
            if (cfg.noic) x.ic = y.ic = 0;
            if (memcmp(&x, &y, sizeof x)) { snprintf(g_cls, sizeof g_cls, "log: read differs (%s)", o->log[a].addr != f->log[b].addr ? "address" : o->log[a].mask != f->log[b].mask ? "mask/size" : "value/icount"); snprintf(g_logmsg, sizeof g_logmsg, "device log group %d (icount %d) read: oracle %s | jit %s", grp, (int)o->log[i].ic, fmt_ent(o->log[a]), fmt_ent(f->log[b])); return g_logmsg; }
            a++; b++;
        }
        if (a < ie || b < je) {
            snprintf(g_cls, sizeof g_cls, "log: %s has an extra read", a < ie ? "oracle" : "jit"); snprintf(g_logmsg, sizeof g_logmsg, "device log group %d (icount %d): %s has an extra read %s", grp, (int)o->log[i].ic, a < ie ? "oracle" : "jit", a < ie ? fmt_ent(o->log[a]) : fmt_ent(f->log[b]));
            return g_logmsg;
        }
        /* writes: sorted byte events */
        const int ko = collect_writes(o->log, i, ie, wo), kf = collect_writes(f->log, j, je, wf);
        if (ko != kf) { snprintf(g_cls, sizeof g_cls, "log: write byte count differs (jit %+d)", kf - ko); snprintf(g_logmsg, sizeof g_logmsg, "device log group %d (icount %d): oracle writes %d bytes, jit %d bytes", grp, (int)o->log[i].ic, ko, kf); return g_logmsg; }
        for (int k = 0; k < ko; k++)
            if (wo[k] != wf[k]) {
                snprintf(g_cls, sizeof g_cls, "log: write %s differs", (wo[k] >> 8) != (wf[k] >> 8) ? "address" : "value"); snprintf(g_logmsg, sizeof g_logmsg, "device log group %d (icount %d): write byte events differ: oracle [%08x]=%02x, jit [%08x]=%02x", grp, (int)o->log[i].ic,
                    (uint32_t)(wo[k] >> 8), (unsigned)(wo[k] & 0xff), (uint32_t)(wf[k] >> 8), (unsigned)(wf[k] & 0xff));
                return g_logmsg;
            }
        i = ie; j = je; grp++;
    }
    return nullptr;
}

static int run_case(long idx, Case &c, bool dump)
{
    Gen gtmp; (void)gtmp;
    Rng mr(mix64(cfg.seed ^ 0x5eed, (uint64_t)idx));
    /* memory images (identical on both sides) */
    {
        const uint32_t o0 = mr.below(TABSZ - W0_SIZE), o2 = mr.below(TABSZ - W2_SIZE);
        memcpy(O->ram, g_tab + o0, W0_SIZE); memcpy(F->ram, g_tab + o0, W0_SIZE);
        memcpy(O->cram, g_tab + o2, W2_SIZE); memcpy(F->cram, g_tab + o2, W2_SIZE);
    }
    side_prepare(O, c, mr); side_prepare(F, c, mr);
    if (cfg.dstat) {                       /* what the real decoder makes of the program (static count, one per generated instruction) */
        for (int i = 0; i < c.p.n; i++) {
            uint32_t pc = c.p.addr[i];
            while (pc < c.p.addr[i + 1]) {
                m68k_ir_insn_t b[1];
                m68k_decode_block(ST, pc, b, 1);
                g_dstat[b[0].op]++;
                if (b[0].op == IR_FALLBACK || b[0].next_pc <= pc) break;
                pc = b[0].next_pc;
            }
        }
    }
    Snap os[MAXSLICE], js[MAXSLICE];
    int no = 0, nj = 0, res = RES_OK;
    g_msg[0] = 0; g_cls[0] = 0;
    if (run_oracle(O, c, os, no)) { restore_rom(O, c); restore_rom(F, c); return RES_SKIP; }

    /* ---- JIT side ---- */
    m68k_jit_state_t *st = ST;
    memcpy(st->d, c.d, 32); memcpy(st->a, c.a, 32);
    st->pc = c.p.start;
    st->x_flag = (c.ccr >> 4) & 1;
    st->flags = ((c.ccr & 8) ? M68K_JF_N : 0) | ((c.ccr & 4) ? M68K_JF_Z : 0) | ((c.ccr & 2) ? M68K_JF_V : 0) | ((c.ccr & 1) ? M68K_JF_C : 0);
    if (cfg.junk) st->flags |= c.junkbits & ~(M68K_JF_N | M68K_JF_Z | M68K_JF_V | M68K_JF_C);
    st->jit_flush_req = 0;
    F->st = st;
    core_sys_reset(F);
    m68k_jit_flush(J, st);
    const char *why = nullptr;
    for (int s = 0; s < no; s++) {
        st->icount = c.slice[s];
        const int rr = m68k_jit_run(J, st);
        if (rr == M68K_JIT_TAIL) { while (st->icount > 0) { if (cb_fallback(F, st)) break; } }
        else if (rr != M68K_JIT_DONE && rr != M68K_JIT_STOP) { snprintf(g_cls, sizeof g_cls, "bad return code"); snprintf(g_msg, sizeof g_msg, "slice %d: m68k_jit_run returned %d", s, rr); why = g_msg; }
        snap_st(st, js[nj++]);
        if (F->bad) { snprintf(g_cls, sizeof g_cls, "JIT went wild (fallback saw bad pc/exception)"); snprintf(g_msg, sizeof g_msg, "slice %d: JIT side left the program / raised an exception (pc=%08x)", s, st->pc); why = g_msg; break; }
        if (st->pc == F->halt_pc) break;
    }
    if (cfg.inject) { snprintf(g_cls, sizeof g_cls, "injected"); }
    if (cfg.inject) corrupt_inject(idx, js, nj > 0 ? nj : (nj = 1), c);
    if (!why && nj != no) { snprintf(g_cls, sizeof g_cls, "slice count differs"); snprintf(g_msg, sizeof g_msg, "JIT ran %d slices, oracle %d", nj, no); why = g_msg; }
    for (int s = 0; !why && s < nj && s < no; s++) {
        why = cmp_snap(os[s], js[s], s);
        if (why) { memmove(g_msg, why, strlen(why) + 1); why = g_msg; }
    }
    if (!why) { why = cmp_mem("RAM(W0)", O->ram, F->ram, W0_SIZE, W0_BASE); }
    if (!why) { why = cmp_mem("ROM(W1)", O->rom, F->rom, W1_SIZE, W1_BASE); }
    if (!why) { why = cmp_mem("codeRAM(W2)", O->cram, F->cram, W2_SIZE, W2_BASE); }
    if (!why) why = cmp_log(O, F);
    g_st_dev += O->nlog != 0; g_st_logs += O->nlog; g_st_halt += O->core.m_pc == O->halt_pc;
    if (why) { memcpy(g_os, os, sizeof os); memcpy(g_js, js, sizeof js); g_no = no; g_nj = nj; }
    if (why) res = RES_MISMATCH;
    if (why && why != g_msg) { snprintf(g_msg, sizeof g_msg, "%s", why); }
    if (dump && !why) snprintf(g_msg, sizeof g_msg, "(match)");
    restore_rom(O, c); restore_rom(F, c);
    return res;
}

static void print_logs()
{
    for (int w = 0; w < 2; w++) {
        const Side *q = w == 0 ? O : F;
        fprintf(stderr, "  bus log %s (%u):\n", w == 0 ? "oracle" : "jit", q->nlog);
        for (uint32_t i = 0; i < q->nlog && i < LOGMAX && i < 80; i++) fprintf(stderr, "    %2u %s addr=%08x mask=%08x data=%08x ic=%d\n", i, q->log[i].dir ? "wr" : "rd", q->log[i].addr, q->log[i].mask, q->log[i].data, (int)q->log[i].ic);
    }
}
static void print_snaps()
{
    for (int s = 0; s < g_no || s < g_nj; s++) {
        for (int w = 0; w < 2; w++) {
            if (w == 0 ? s >= g_no : s >= g_nj) continue;
            const Snap &n = w == 0 ? g_os[s] : g_js[s];
            fprintf(stderr, "  slice %d %-6s pc=%08x ccr=%02x icount=%-6d D:", s, w == 0 ? "oracle" : "jit", n.pc, n.ccr, n.ic);
            for (int i = 0; i < 8; i++) fprintf(stderr, " %08x", n.d[i]);
            fprintf(stderr, "\n %*s A:", 51, "");
            for (int i = 0; i < 8; i++) fprintf(stderr, " %08x", n.a[i]);
            fprintf(stderr, "\n");
        }
    }
}

static void print_case(long idx, const Case &c)
{
    static const char *const wn[3] = { "ROM(W1)", "RAM(W0)", "codeRAM(W2)" };
    fprintf(stderr, "---- case %ld (seed %llu) program at %08x in %s, %d items, %d slice(s):", idx, (unsigned long long)cfg.seed, c.p.start, wn[c.where], c.p.n, c.nslices);
    for (int i = 0; i < c.nslices; i++) fprintf(stderr, " %d", c.slice[i]);
    fprintf(stderr, " cycles\n  D:"); for (int i = 0; i < 8; i++) fprintf(stderr, " %08x", c.d[i]);
    fprintf(stderr, "\n  A:"); for (int i = 0; i < 8; i++) fprintf(stderr, " %08x", c.a[i]);
    fprintf(stderr, "\n  CCR(XNZVC)=%02x%s", c.ccr, cfg.junk ? "" : "\n");
    if (cfg.junk) fprintf(stderr, "  junk bits in st->flags before the first slice: %08x\n", c.junkbits & ~(M68K_JF_N | M68K_JF_Z | M68K_JF_V | M68K_JF_C));
    for (int i = 0; i < c.p.n; i++) {
        fprintf(stderr, "  %08x [%2d] %-18s", c.p.addr[i], i, c.p.it[i].tag ? c.p.it[i].tag : "?");
        for (int k = 0; k < c.p.it[i].nw; k++) fprintf(stderr, " %04x", c.p.it[i].w[k]);
        for (int k = 0; k < c.p.it[i].nfx; k++) { const Fix &f = c.p.it[i].fx[k]; if (f.type == FX_PCD || f.type == FX_PCX) fprintf(stderr, "%s(pc-rel %s ea @w%d)", k ? "," : "   ", f.type == FX_PCD ? "d16" : "d8,Xn", f.pos); else fprintf(stderr, "%s->[%d]", k ? "," : "   ", f.tgt); }
        fprintf(stderr, "\n");
    }
}

/* ======================================================================================================= main */

/* ---- -classes: mismatch triage ---- */
struct Cls { char key[200]; long n, ex; int exn; char tags[240]; };
static Cls g_classes[1024];
static int g_ncls;
static void add_class(long idx, const Case &c)
{
    char key[200];
    snprintf(key, sizeof key, "%-18s | %s", c.p.n == 2 ? (c.p.it[0].tag ? c.p.it[0].tag : "?") : "(several insns)", g_cls[0] ? g_cls : "?");
    int k = 0;
    for (; k < g_ncls; k++) if (!strcmp(g_classes[k].key, key)) break;
    if (k == g_ncls) { if (g_ncls == 1024) return; g_ncls++; memset(&g_classes[k], 0, sizeof g_classes[k]); memcpy(g_classes[k].key, key, sizeof key); g_classes[k].exn = 1 << 30; }
    Cls &q = g_classes[k];
    q.n++;
    if (c.p.n < q.exn) {
        q.exn = c.p.n; q.ex = idx; q.tags[0] = 0;
        for (int i = 0; i + 1 < c.p.n; i++) { size_t l = strlen(q.tags); snprintf(q.tags + l, sizeof q.tags - l, "%s%s", i ? "," : "", c.p.it[i].tag ? c.p.it[i].tag : "?"); }
    }
}
static void print_classes()
{
    std::sort(g_classes, g_classes + g_ncls, [](const Cls &a, const Cls &b) { return a.n > b.n; });
    for (int i = 0; i < g_ncls; i++) printf("  %7ld  %s   e.g. -case %ld (%d insn: %s)\n", g_classes[i].n, g_classes[i].key, g_classes[i].ex, g_classes[i].exn - 1, g_classes[i].tags);
}

static void usage()
{
    fprintf(stderr, "usage: jit_fuzz [-n cases] [-seed s] [-len maxgroups] [-only fam,fam,...] [-slice|-noslice] [-smc] [-dev] [-junk] [-noic] [-strictdev] [-classes] [-flatfb] [-dstat] [-v] [-q]\n"
                    "                [-case N] [-inject] [-k maxmismatches]\n  families:");
    for (int i = 0; i < FM_N; i++) fprintf(stderr, " %s", famname[i]);
    fprintf(stderr, "\n");
}

uint8_t g_jit_codepg[1u << 20];   /* the host's interpreter-store hook (m68kshim.h CODECHK_STORE): the harness models flushes itself */
void jit_code_store(void) {}

int main(int argc, char **argv)
{
    std::string cmd;
    for (int i = 1; i < argc; i++) { cmd += argv[i]; cmd += ' '; }
    for (int i = 1; i < argc; i++) {
        const char *a = argv[i];
        auto need = [&](void) -> const char * { if (i + 1 >= argc) { usage(); exit(2); } return argv[++i]; };
        if (!strcmp(a, "-n")) cfg.ncases = atol(need());
        else if (!strcmp(a, "-seed")) cfg.seed = strtoull(need(), nullptr, 0);
        else if (!strcmp(a, "-len")) { cfg.len = atoi(need()); cfg.len_set = true; }
        else if (!strcmp(a, "-only")) {
            std::string l = need(); cfg.only = 0;
            size_t p = 0;
            while (p <= l.size()) {
                size_t q = l.find(',', p); if (q == std::string::npos) q = l.size();
                std::string t = l.substr(p, q - p); int f;
                for (f = 0; f < FM_N; f++) if (t == famname[f]) { cfg.only |= 1u << f; break; }
                if (f == FM_N && !t.empty()) { fprintf(stderr, "unknown family '%s'\n", t.c_str()); usage(); return 2; }
                p = q + 1;
            }
        }
        else if (!strcmp(a, "-slice")) cfg.slice_mode = 2;
        else if (!strcmp(a, "-noslice")) cfg.slice_mode = 0;
        else if (!strcmp(a, "-smc")) cfg.smc = true;
        else if (!strcmp(a, "-dev")) cfg.dev = true;
        else if (!strcmp(a, "-junk")) cfg.junk = true;
        else if (!strcmp(a, "-junkbits")) { cfg.junk = true; cfg.junkfixed = true; cfg.junkmask = (uint32_t)strtoul(need(), nullptr, 0); }
        else if (!strcmp(a, "-noic")) cfg.noic = true;
        else if (!strcmp(a, "-strictdev")) cfg.strictdev = true;
        else if (!strcmp(a, "-classes")) cfg.classes = true;
        else if (!strcmp(a, "-flatfb")) cfg.flatfb = true;
        else if (!strcmp(a, "-trace")) g_trace = true;
        else if (!strcmp(a, "-hostdirty")) cfg.hostdirty = true;
        else if (!strcmp(a, "-nohostdirty")) cfg.hostdirty = false;
        else if (!strcmp(a, "-rawcorners")) cfg.rawcorners = true;
        else if (!strcmp(a, "-v")) cfg.verbose = true;
        else if (!strcmp(a, "-q")) cfg.quiet = true;
        else if (!strcmp(a, "-dstat")) cfg.dstat = true;
        else if (!strcmp(a, "-case")) cfg.only_case = atol(need());
        else if (!strcmp(a, "-inject")) cfg.inject = true;
        else if (!strcmp(a, "-k")) cfg.keep = atoi(need());
        else { usage(); return 2; }
    }
    g_fztrace = getenv("FZ_TRACE") != nullptr;
    g_fzslice = getenv("FZ_SLICE") ? atoi(getenv("FZ_SLICE")) : 0;
    if (cfg.len < 1) cfg.len = 1;
    if (cfg.len > 36) cfg.len = 36;
    if (!cfg.only) { usage(); return 2; }

    /* machines */
    O = new Side(); F = new Side();
    side_init(O); side_init(F);
    if (cfg.hostdirty && !cfg.flatfb) { F->hostwin = 1; F->bus.win[0].wr = false; F->bus.win[2].wr = false; }
    g_tab = (uint8_t *)malloc(TABSZ);
    {
        Rng tr(mix64(cfg.seed, 0x7ab1e));
        for (uint32_t i = 0; i < TABSZ; i += 4) {
            uint32_t v = tr.pct(40) ? kInt[tr.below(NINT)] : tr.u32();
            if (tr.pct(10)) v = (v >> 8) | (v << 24);
            g_tab[i] = (uint8_t)(v >> 24); g_tab[i + 1] = (uint8_t)(v >> 16); g_tab[i + 2] = (uint8_t)(v >> 8); g_tab[i + 3] = (uint8_t)v;
        }
        for (uint32_t i = 0; i < W1_SIZE; i++) g_rom0[i] = g_tab[(i * 7 + 12345) % TABSZ] ^ (uint8_t)(i >> 3);
        memcpy(O->rom, g_rom0, W1_SIZE); memcpy(F->rom, g_rom0, W1_SIZE);
    }
    for (int i = 0; i < 65536; i++) g_cyc[i] = O->core.m_cyc_instruction[i];
    alignas(64) static m68k_jit_state_t st;
    ST = &st;
    memset(&st, 0, sizeof st);
    st.host_ctx = F;
    st.rd8 = cb_rd8; st.rd16 = cb_rd16; st.rd32 = cb_rd32; st.wr8 = cb_wr8; st.wr16 = cb_wr16; st.wr32 = cb_wr32;
    st.exec_fallback_1 = cb_fallback;
    st.addr_mask = 0xffffffffu; st.mode68000 = 0;
    st.win[0] = { F->ram, W0_BASE, W0_SIZE, 1 };
    st.win[1] = { F->rom, W1_BASE, W1_SIZE, 0 };
    st.win[2] = { F->cram, W2_BASE, W2_SIZE, 1 };
    st.cyc_base = g_cyc;
    st.cyc_bcc_notake_b = (int32_t)O->core.m_cyc_bcc_notake_b; st.cyc_bcc_notake_w = (int32_t)O->core.m_cyc_bcc_notake_w;
    st.cyc_dbcc_exp = (int32_t)O->core.m_cyc_dbcc_f_exp; st.cyc_dbcc_noexp = (int32_t)O->core.m_cyc_dbcc_f_noexp;
    st.cyc_scc_true = (int32_t)O->core.m_cyc_scc_r_true; st.cyc_shift = (int32_t)O->core.m_cyc_shift;
    st.cyc_movem_w = (int32_t)O->core.m_cyc_movem_w; st.cyc_movem_l = (int32_t)O->core.m_cyc_movem_l;
    J = m68k_jit_create();
    if (!J) { fprintf(stderr, "jit_fuzz: m68k_jit_create failed (the host cannot run the JIT)\n"); return 2; }

    long ncomp = 0, nmis = 0, nskip = 0;
    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    if (cfg.flatfb) {                    /* the flat pages of the JIT side's memory (what machine68k.cpp's page_rebuild sets up) */
        for (uint32_t pg = 0; pg < W0_SIZE >> 12; pg++) g_fast_rd[(W0_BASE >> 12) + pg] = g_fast_wr[(W0_BASE >> 12) + pg] = F->ram + (pg << 12);
        for (uint32_t pg = 0; pg < W1_SIZE >> 12; pg++) g_fast_rd[(W1_BASE >> 12) + pg] = F->rom + (pg << 12);
        for (uint32_t pg = 0; pg < W2_SIZE >> 12; pg++) g_fast_rd[(W2_BASE >> 12) + pg] = g_fast_wr[(W2_BASE >> 12) + pg] = F->cram + (pg << 12);
    }
    static Case c;
    long first = 0, last = 0;
    if (cfg.only_case >= 0) first = last = cfg.only_case;
    if (cfg.ncases <= 0) return 0;
    for (long idx = first; cfg.only_case >= 0 ? idx <= last : ncomp < cfg.ncases; idx++) {
        gen_case(cfg.seed, idx, c);
        const bool dump = cfg.only_case >= 0;
        const int res = run_case(idx, c, dump);
        if (res == RES_SKIP) {
            nskip++;
            if (cfg.verbose || dump) { print_case(idx, c); fprintf(stderr, "  skipped: %s\n", g_skip_why); }
            continue;
        }
        ncomp++;
        if (dump) { print_case(idx, c); if (res != RES_OK) { print_snaps(); if (g_trace) print_logs(); } fprintf(stderr, "  result: %s\n", res == RES_OK ? "match" : g_msg); }
        if (res == RES_MISMATCH && cfg.classes && !dump) { nmis++; add_class(idx, c); continue; }
        if (res == RES_MISMATCH && !dump) {
            nmis++;
            if (!cfg.inject && (!cfg.quiet || nmis == 1)) {
                print_case(idx, c);
                print_snaps();
                fprintf(stderr, "  MISMATCH: %s\n  reproduce: %s %s-case %ld\n", g_msg, argv[0], cmd.c_str(), idx);
            }
            if (!cfg.inject && nmis >= cfg.keep) break;
        } else if (res == RES_MISMATCH) nmis++;
        else if (cfg.inject) { fprintf(stderr, "  inject: case %ld NOT detected\n", idx); }
        if (!cfg.quiet && cfg.ncases >= 100000 && ncomp % 500000 == 0) fprintf(stderr, "  ... %ld cases\n", ncomp);
    }
    clock_gettime(CLOCK_MONOTONIC, &t1);
    const double sec = (t1.tv_sec - t0.tv_sec) + (t1.tv_nsec - t0.tv_nsec) * 1e-9;
    printf("jit_fuzz: %ld cases, %ld mismatches\n", ncomp, nmis);
    printf("  skipped %ld invalid cases (oracle exception / wild pc / clobbered program); %.2fs, %.0f cases/s; seed %llu%s\n", nskip, sec, sec > 0 ? (ncomp + nskip) / sec : 0.0,
        (unsigned long long)cfg.seed, cfg.inject ? "; INJECT self-check" : "");
    if (!cfg.quiet && ncomp)
        printf("  coverage: %.1f insns executed/case, %.1f%% of cases reach the halt, %.1f%% touch the device (%.1f bus accesses/case)\n", (double)g_st_steps / ncomp,
            100.0 * g_st_halt / ncomp, 100.0 * g_st_dev / ncomp, (double)g_st_logs / ncomp);
    if (cfg.classes && g_ncls) { printf("  mismatch classes (count, program tag | difference):\n"); print_classes(); }
    if (cfg.dstat) {
        long tot = 0; for (int i = 0; i <= IR_FALLBACK; i++) tot += g_dstat[i];
        printf("  decoder view of the generated instructions (%ld):", tot);
        for (int i = 0; i <= IR_FALLBACK; i++) if (g_dstat[i]) printf(" %s=%.1f%%", m68k_ir_opname(i), 100.0 * g_dstat[i] / tot);
        printf("\n");
    }
    if (cfg.inject) {
        const bool ok = ncomp > 0 && nmis == ncomp;
        printf("  inject self-check: %s (%ld of %ld corruptions detected)\n", ok ? "PASS" : "FAIL", nmis, ncomp);
        return ok ? 0 : 1;
    }
    return nmis ? 1 : 0;
}
