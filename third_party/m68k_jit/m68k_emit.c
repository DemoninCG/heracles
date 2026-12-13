/* m68k_emit.c: the x86-64 code generator, code cache, block dispatch and run loop of the shared 68k JIT (see m68k_jit.h and README.md).
 *
 * Host register map inside translated code (SysV; the enter stub saves rbx rbp r12-r15):
 *   rbx  m68k_jit_state_t *st            r15d  icount (cycles left; the TRUE icount at any point is r15d - E.pend, E.pend a translation-time constant)
 *   r14  win[0].ptr   r13  win[1].ptr    r12   page table of block entries (jtab)
 *   rax  value / read result   rcx rdx  probe temps and call arguments   rsi  EA address 1   rdi  EA address 2
 *   r8 r9 r10  value temps (preserved by the cold memory routines)   r11d  cycles pending (argument of the cold routines)
 * Guest registers live in the state (d[] a[] contiguous: index 0..15), so sized x86 instructions on [rbx+off] give the 68k partial-register
 * semantics for free. The 68k CCR lives in the host EFLAGS between a flag producer and its consumers inside a block (SF ZF OF CF = N Z V C:
 * the 68k conditions map one to one) and in st->flags / st->x_flag between blocks; E.fl_reg / E.fl_mem track which copy is valid.
 * Discipline: a store sequence clobbers EFLAGS, so every flag-producing instruction computes its flags AFTER its last memory access
 * (read-modify-write operations redo the ALU operation on a copy of the old value). */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <signal.h>
#include <sys/time.h>
#include <ucontext.h>
#include "m68k_jit.h"
#include "x64_emit.h"

/* ---- state offsets ---- */
#define OFF_REG(i)   ((int32_t)(4 * (i)))
#define OFF_PC       ((int32_t)offsetof(m68k_jit_state_t, pc))
#define OFF_FLAGS    ((int32_t)offsetof(m68k_jit_state_t, flags))
#define OFF_X        ((int32_t)offsetof(m68k_jit_state_t, x_flag))
#define OFF_ICOUNT   ((int32_t)offsetof(m68k_jit_state_t, icount))
#define OFF_CTX      ((int32_t)offsetof(m68k_jit_state_t, host_ctx))
#define OFF_RD(k)    ((int32_t)(offsetof(m68k_jit_state_t, rd8) + 8 * (k)))      /* k = 0 8-bit, 1 16, 2 32 */
#define OFF_WR(k)    ((int32_t)(offsetof(m68k_jit_state_t, wr8) + 8 * (k)))
#define OFF_FALLBACK ((int32_t)offsetof(m68k_jit_state_t, exec_fallback_1))
#define OFF_FLUSHREQ ((int32_t)offsetof(m68k_jit_state_t, jit_flush_req))
#define OFF_POISON   ((int32_t)offsetof(m68k_jit_state_t, poisoned))
#define OFF_WINPTR(w) ((int32_t)(offsetof(m68k_jit_state_t, win) + (w) * sizeof(m68k_jit_win_t) + offsetof(m68k_jit_win_t, ptr)))
#define OFF_DIRTY(w)   ((int32_t)(offsetof(m68k_jit_state_t, dirty) + (w) * M68K_JIT_DIRTY_PG))
#define OFF_DIRTY16(w) ((int32_t)(offsetof(m68k_jit_state_t, dirty16) + (w) * M68K_JIT_SMC_LINES))
#define OFF_SCR(i)   ((int32_t)(offsetof(m68k_jit_state_t, scratch) + 8 * (i)))
#define POISON_VALUE 0x40000000

_Static_assert(offsetof(m68k_jit_state_t, a) == 0x20, "a");
_Static_assert(offsetof(m68k_jit_state_t, pc) == 0x40, "pc");
_Static_assert(offsetof(m68k_jit_state_t, icount) == 0x4c, "icount");
_Static_assert(offsetof(m68k_jit_state_t, host_ctx) == 0x50, "ctx");
_Static_assert(offsetof(m68k_jit_state_t, rd8) == 0x58 && offsetof(m68k_jit_state_t, wr8) == 0x70, "cb");
_Static_assert(offsetof(m68k_jit_state_t, exec_fallback_1) == 0x88, "fb");
_Static_assert(offsetof(m68k_jit_state_t, win) == 0xa0, "win");
_Static_assert(sizeof(m68k_jit_win_t) == 24, "win size");

#define BUF_BYTES   (32u << 20)
#define COLD_BYTES  (8u << 20)
#define STUB_BYTES  (64u << 10)
#define SLACK       (256u << 10)         /* a block is never started with less than this left in either area */
#define PT_ENTRIES  4096                 /* one page table = one entry per byte offset of a 4 KB guest page (odd offsets stay unused) */
#define JT_PAGES    (1u << 20)
#define PATCH_HASH  4096

typedef struct patch { uint8_t *end; uint32_t pc; int next; } patch_t;   /* next: index into the pool (the pool is realloc'ed), -1 = end */

struct m68k_jit {
    uint8_t *buf;
    x64_t hot, cold;                     /* write pointers */
    uint8_t *hot_start, *cold_start;
    uint8_t *enter, *exit_common, *miss, *dispatch;
    uint8_t *rd_rt[3], *wr_rt[3], *wrsmc_rt[3];
    uint64_t **jtab;                     /* JT_PAGES pointers to PT_ENTRIES-entry tables (NULL = none yet) */
    uint64_t **pt_list; uint32_t *pt_page; int npt, pt_cap;      /* the allocated page tables and the guest page each belongs to */
    int phash[PATCH_HASH];               /* head index per hash bucket, -1 = empty (0 after calloc means index 0: see init) */
    patch_t *ppool; int pn, pcap;
    uint64_t stat[16];
    uint8_t win_has_code[M68K_JIT_NWIN]; /* 1 if any block has been translated from writable window w (0 => omit inline SMC dirty-page check) */
    uint8_t *code_bmp;                   /* 1 bit per 2-byte guest word in 24-bit space (1 MB): exact SMC overlap check */
    struct { uint8_t *entry; uint32_t pc; uint16_t n; } *blk; int nblk, blkcap;   /* the profiler's view of the translated blocks */
};

static int jit_smc_overlap(const m68k_jit_t *j, uint32_t addr, uint32_t sz)
{
    uint32_t a0 = (addr & 0x00FFFFFFu) >> 1;
    uint32_t a1 = ((addr + sz - 1) & 0x00FFFFFFu) >> 1;
    for (uint32_t w = a0; w <= a1; w++) {
        if (j->code_bmp[w >> 3] & (uint8_t)(1u << (w & 7))) return 1;
    }
    return 0;
}

/* ---- JIT_PROF=1: a SIGPROF sampler over the host rip: where does the time go (translated blocks / cold code / stubs / the host) ---- */
static m68k_jit_t *g_prof_j;
static uintptr_t *g_prof_rip; static volatile unsigned g_prof_n;
#define PROF_MAX (1u << 21)
static void prof_handler(int sig, siginfo_t *si, void *uc_)
{
    (void)sig; (void)si;
    if (g_prof_n < PROF_MAX) g_prof_rip[g_prof_n++] = (uintptr_t)((ucontext_t *)uc_)->uc_mcontext.gregs[REG_RIP];
}
static int prof_cmp(const void *a, const void *b) { uintptr_t x = *(const uintptr_t *)a, y = *(const uintptr_t *)b; return x < y ? -1 : x > y; }
static void prof_dump(void)
{
    m68k_jit_t *j = g_prof_j;
    unsigned n = g_prof_n, hot = 0, cold = 0, stub = 0, host = 0;
    if (!j || !n) return;
    uintptr_t lo = (uintptr_t)j->buf, st_end = (uintptr_t)j->hot_start, hot_end = (uintptr_t)j->hot.end, cold_lo = (uintptr_t)j->cold_start;
    for (unsigned i = 0; i < n; i++) {
        uintptr_t r = g_prof_rip[i];
        if (r >= lo && r < st_end) stub++; else if (r >= st_end && r < hot_end) hot++; else if (r >= cold_lo && r < lo + BUF_BYTES) cold++; else host++;
    }
    fprintf(stderr, "JIT_PROF: %u samples: translated blocks %.1f%%, stubs/dispatch/cold routines %.1f%%, cold paths %.1f%%, host (C, interpreter tails, callbacks) %.1f%%\n",
            n, 100.0 * hot / n, 100.0 * stub / n, 100.0 * cold / n, 100.0 * host / n);
    /* per block: attribute each hot sample to the block whose entry is the greatest below the rip */
    qsort(g_prof_rip, n, sizeof *g_prof_rip, prof_cmp);
    unsigned *cnt = calloc((size_t)j->nblk + 1, sizeof *cnt);
    int *ord = malloc((size_t)(j->nblk + 1) * sizeof *ord);
    for (int b = 0; b < j->nblk; b++) ord[b] = b;
    /* blocks are appended in address order within the hot area (flushes restart it: addresses repeat, so match the latest block first) */
    for (unsigned i = 0; i < n; i++) {
        uintptr_t r = g_prof_rip[i];
        if (!(r >= st_end && r < hot_end)) continue;
        int bl = -1;
        for (int b = j->nblk - 1; b >= 0; b--) if ((uintptr_t)j->blk[b].entry <= r) { if (bl < 0 || j->blk[b].entry > j->blk[bl].entry) bl = b; if (bl >= 0 && (uintptr_t)j->blk[bl].entry + 4096 < r) break; }
        if (bl >= 0) cnt[bl]++;
    }
    if (getenv("JIT_PROF_HOST")) {                       /* the hottest host addresses (resolve with nm -n / addr2line) */
        unsigned run = 0;
        for (unsigned i = 0; i < n; i++) {
            uintptr_t r = g_prof_rip[i];
            if (r >= lo && r < lo + BUF_BYTES) continue;
            /* the array is sorted: count samples per 64-byte bucket */
            unsigned k = i; uintptr_t b = r & ~(uintptr_t)63;
            while (k < n && (g_prof_rip[k] & ~(uintptr_t)63) == b) k++;
            run = k - i;
            if (run * 5000 >= n) fprintf(stderr, "  host %lx %5.2f%%\n", (unsigned long)b, 100.0 * run / n);
            i = k - 1;
        }
    }
    for (int k = 0; k < 25; k++) {
        int best = -1;
        for (int b = 0; b < j->nblk; b++) if (cnt[b] && (best < 0 || cnt[b] > cnt[best])) best = b;
        if (best < 0) break;
        fprintf(stderr, "  block pc=%08x (%d insns)  %5.2f%%\n", j->blk[best].pc, j->blk[best].n, 100.0 * cnt[best] / n);
        cnt[best] = 0;
    }
}
static void prof_start(m68k_jit_t *j)
{
    struct sigaction sa; struct itimerval it;
    g_prof_j = j; g_prof_rip = malloc(PROF_MAX * sizeof *g_prof_rip);
    memset(&sa, 0, sizeof sa); sa.sa_sigaction = prof_handler; sa.sa_flags = SA_SIGINFO | SA_RESTART;
    sigaction(SIGPROF, &sa, NULL);
    it.it_interval.tv_sec = 0; it.it_interval.tv_usec = 1000; it.it_value = it.it_interval;
    setitimer(ITIMER_PROF, &it, NULL);
    atexit(prof_dump);
}

enum { ST_BLOCKS, ST_INSNS, ST_FALLBACKS, ST_FLUSHES, ST_TAILS, ST_ENTRIES, ST_STOPS, ST_PATCHES, ST_SMC, ST_ODD };
static const char *const stat_names[] = { "blocks", "insns_translated", "fallback_insns_translated", "flushes", "tail_exits", "c_entries", "stops", "patches", "smc_flushes", "odd_pc" };

const char *m68k_jit_stat_name(int i) { return (unsigned)i < sizeof stat_names / sizeof stat_names[0] ? stat_names[i] : ""; }

void m68k_jit_print_stats(const m68k_jit_t *j, const m68k_jit_state_t *st, void *file)
{
    FILE *f = (FILE *)file;
    (void)st;
    fprintf(f, "m68k_jit:");
    for (unsigned i = 0; i < sizeof stat_names / sizeof stat_names[0]; i++) fprintf(f, " %s=%llu", stat_names[i], (unsigned long long)j->stat[i]);
    fprintf(f, " hot_used=%zu cold_used=%zu\n", (size_t)(j->hot.p - j->hot_start), (size_t)(j->cold.p - j->cold_start));
}

/* ============================================================================================================ emission context */
typedef struct {
    m68k_jit_t *j;
    m68k_jit_state_t *st;
    x64_t *a;                    /* the active writer (hot unless inside a cold excursion) */
    int fl_reg, fl_mem;          /* the CCR NZVC is valid in EFLAGS / in st->flags */
    uint32_t pend;               /* cycles of the instructions retired before the current one, not yet subtracted from r15d */
    uint32_t amask;
    int m68000;
    uint32_t stamp_extra;        /* the current instruction's base cost when the host's bus stamps include it (st->stamp_precharge) */
} E_t;

#define DREG(n) XM(RBX, OFF_REG(n))
#define AREG(n) XM(RBX, OFF_REG(8 + (n)))
#define GREG(i) XM(RBX, OFF_REG(i))

static x64_t *cold_begin(E_t *E) { x64_t *s = E->a; E->a = &E->j->cold; return s; }
static void cold_end(E_t *E, x64_t *s) { E->a = s; }

static void emit_charge(E_t *E, uint32_t cyc)            /* r15d -= cyc (flags untouched) */
{
    if (cyc) x_lea(E->a, 4, R15, XM(R15, -(int32_t)cyc));
}

/* ---- CCR transfer. spill: EFLAGS -> st->flags (canonical); need: st->flags -> EFLAGS. Both use rax only. ---- */
static void emit_spill_raw(x64_t *a)
{
    x_setcc(a, CC_O, RAX);
    x_lahf(a);
    x_mov_mr(a, 2, XM(RBX, OFF_FLAGS), RAX);
}
static void fl_spill(E_t *E)
{
    if (E->fl_reg && !E->fl_mem) { emit_spill_raw(E->a); E->fl_mem = 1; }
}
static void fl_need(E_t *E)                              /* make EFLAGS hold the CCR */
{
    if (!E->fl_reg) {
        x64_t *a = E->a;
        x_movzx_rm(a, 4, 2, RAX, XM(RBX, OFF_FLAGS));
        x_alu_ri(a, X_AND, 1, RAX, 1);                   /* only bit 0 (V) is defined in the low byte */
        x_alu_ri(a, X_ADD, 1, RAX, 0x7f);                /* al is 0 or 1: OF = (al == 1) */
        x_sahf(a);
        E->fl_reg = 1;
    }
}
static void fl_after_write(E_t *E) { E->fl_reg = 1; E->fl_mem = 0; }
static void fl_dead(E_t *E) { E->fl_reg = 0; E->fl_mem = 0; }                    /* the flags are neither needed nor kept */
static void fl_clobbered(E_t *E) { fl_spill(E); E->fl_reg = 0; E->fl_mem = 1; }   /* the instruction keeps the CCR but clobbers EFLAGS */

/* ---- jumps to a guest pc ---- */
static void patch_add(m68k_jit_t *j, uint8_t *end, uint32_t pc)
{
    if (j->pn == j->pcap) { j->pcap = j->pcap ? j->pcap * 2 : 4096; j->ppool = realloc(j->ppool, (size_t)j->pcap * sizeof(patch_t)); }
    patch_t *p = &j->ppool[j->pn];
    p->end = end; p->pc = pc;
    p->next = j->phash[(pc >> 1) & (PATCH_HASH - 1)]; j->phash[(pc >> 1) & (PATCH_HASH - 1)] = j->pn++;
}
static uint8_t *jt_lookup(m68k_jit_t *j, uint32_t pc)
{
    uint64_t *t = j->jtab[pc >> 12];
    if (!t) return NULL;
    uint64_t e = t[pc & 0xfff];
    return e == (uint64_t)(uintptr_t)j->miss ? NULL : (uint8_t *)(uintptr_t)e;
}

/* jump to a constant guest pc (cycles already charged): straight to the block when it exists, else to a stub that leaves for C; the jump is
 * patched when the block is translated */
static void emit_goto_pc(E_t *E, uint32_t pc)
{
    m68k_jit_t *j = E->j;
    x64_t *a = E->a;
    uint8_t *t = (pc & 1) ? NULL : jt_lookup(j, pc);
    if (t) { x_jmp_abs(a, t); return; }
    if (a == &j->cold) {
        /* already emitting cold code: the stub follows the patchable jump inline (the jump initially falls through into it) */
        x_jmp_abs(a, a->p + 5);
        if (!(pc & 1)) patch_add(j, a->p, pc);
        x_mov_mi(a, 4, XM(RBX, OFF_PC), (int32_t)pc);
        x_mov_ri(a, 4, RAX, 0);
        x_jmp_abs(a, j->exit_common);
        return;
    }
    x64_t *sv = cold_begin(E);
    uint8_t *stub = j->cold.p;
    x_mov_mi(&j->cold, 4, XM(RBX, OFF_PC), (int32_t)pc);
    x_mov_ri(&j->cold, 4, RAX, 0);
    x_jmp_abs(&j->cold, j->exit_common);
    cold_end(E, sv);
    x_jmp_abs(a, stub);
    if (!(pc & 1)) patch_add(j, a->p, pc);
}
static void emit_exit_const(E_t *E, uint32_t pc, uint32_t cyc)
{
    fl_spill(E);
    emit_charge(E, cyc);
    emit_goto_pc(E, pc);
}
static void emit_exit_dynamic(E_t *E, uint32_t cyc)      /* target pc in eax (masked) */
{
    fl_spill(E);
    emit_charge(E, cyc);
    x_jmp_abs(E->a, E->j->dispatch);
}

/* ============================================================================================================ memory access */
enum { OP_DN, OP_AN, OP_IMM, OP_MEM, OP_CMEM };
typedef struct { int kind; int reg; uint32_t addr; int32_t imm; int hint; } opnd_t;   /* hint: the window the access most likely hits (-1: none) */

static int szidx(int sz) { return sz == 1 ? 0 : sz == 2 ? 1 : 2; }

static int win_has(const m68k_jit_state_t *st, int w, uint32_t addr, int sz)
{
    const m68k_jit_win_t *m = &st->win[w];
    return m->size && addr - m->base < m->size && addr - m->base + (uint32_t)sz <= m->size;
}
static int win_find(const m68k_jit_state_t *st, uint32_t addr, int sz)
{
    for (int w = 0; w < M68K_JIT_NWIN; w++) if (win_has(st, w, addr, sz)) return w;
    return -1;
}
/* memory operand [window base + index + disp]; window 2's pointer is loaded into rdx first (windows 0 and 1 are pinned) */
static x64_mem win_mem(E_t *E, int w, int index_reg, int32_t disp)
{
    if (w == 0) return XMX(R14, index_reg, 0, disp);
    if (w == 1) return XMX(R13, index_reg, 0, disp);
    x_mov_rm(E->a, 8, RDX, XM(RBX, OFF_WINPTR(2)));
    return XMX(RDX, index_reg, 0, disp);
}
/* big-endian load/store between a register and memory (movbe is one uop on Zen 2; bytes need no swap). Byte loads zero-extend; 16-bit loads
 * fill only the low word of the destination. */
static void mem_load(E_t *E, int sz, int dst, x64_mem m)
{
    if (sz == 1) x_movzx_rm(E->a, 4, 1, dst, m); else x_movbe_rm(E->a, sz, dst, m);
}
static void mem_store(E_t *E, int sz, x64_mem m, int src)
{
    if (sz == 1) x_mov_mr(E->a, 1, m, src); else x_movbe_mr(E->a, sz, m, src);
}

/* call a cold memory routine: ecx = address, edx = value (writes), r11d = pending cycles */
static void emit_cold_call(E_t *E, uint8_t *rt)
{
    x_mov_ri(E->a, 4, R11, E->pend + E->stamp_extra);
    x_call_abs(E->a, rt);
}

/* probe: rcx = ar - base, compare against the window size (access of sz bytes must fit); the caller emits the jae */
static void emit_probe(E_t *E, int w, int ar, int sz)
{
    x64_t *a = E->a;
    const m68k_jit_win_t *m = &E->st->win[w];
    if (m->base) x_lea(a, 4, RCX, XM(ar, -(int32_t)m->base)); else x_mov_rr(a, 4, RCX, ar);
    x_alu_ri(a, X_CMP, 4, RCX, (int32_t)(m->size - (uint32_t)sz + 1));
}

/* Read sz bytes at the guest address in register ar (already masked) into dst. Preserves rsi rdi r8-r10; clobbers rcx rdx and, on the cold path,
 * rax (so rax must be dead unless it is dst). */
static void order_windows(int *ws, int nw, int hint)      /* the hinted window first */
{
    for (int i = 1; hint >= 0 && i < nw; i++)
        if (ws[i] == hint) { for (int k = i; k > 0; k--) ws[k] = ws[k - 1]; ws[0] = hint; break; }
}
static void emit_read(E_t *E, int sz, int ar, int dst, int hint)
{
    const m68k_jit_state_t *st = E->st;
    x64_t *a = E->a;
    int ws[M68K_JIT_NWIN], nw = 0;
    for (int w = 0; w < M68K_JIT_NWIN; w++) if (st->win[w].size >= (uint32_t)sz) ws[nw++] = w;
    order_windows(ws, nw, hint);
    x64_label Ldone, Lgen, Lc[M68K_JIT_NWIN + 1];
    x_label_init(&Ldone); x_label_init(&Lgen);
    for (int i = 0; i <= M68K_JIT_NWIN; i++) x_label_init(&Lc[i]);
    if (E->m68000 && sz > 1) { x_test_ri(a, 1, ar, 1); x_jcc_l(a, CC_NE, &Lgen, 0); }
    if (nw) {
        emit_probe(E, ws[0], ar, sz);
        x_jcc_l(a, CC_AE, nw > 1 ? &Lc[1] : &Lgen, 0);
        mem_load(E, sz, dst, win_mem(E, ws[0], RCX, 0));
    } else x_jmp_l(a, &Lgen, 0);
    x_label_bind(a, &Ldone);
    x64_t *sv = cold_begin(E);
    x64_t *c = E->a;
    for (int k = 1; k < nw; k++) {
        x_label_bind(c, &Lc[k]);
        emit_probe(E, ws[k], ar, sz);
        x_jcc_l(c, CC_AE, k + 1 < nw ? &Lc[k + 1] : &Lgen, 0);
        mem_load(E, sz, dst, win_mem(E, ws[k], RCX, 0));
        x_jmp_l(c, &Ldone, 0);
    }
    x_label_bind(c, &Lgen);
    x_mov_rr(c, 4, RCX, ar);
    emit_cold_call(E, E->j->rd_rt[szidx(sz)]);
    if (dst != RAX) x_mov_rr(c, 4, dst, RAX);
    x_jmp_l(c, &Ldone, 0);
    cold_end(E, sv);
}

/* Write the low sz bytes of vreg (rax r8 r9 r10) to the guest address in ar (masked). Same register rules; also preserves rax. */
static void emit_write(E_t *E, int sz, int ar, int vreg, int hint)
{
    const m68k_jit_state_t *st = E->st;
    x64_t *a = E->a;
    int ws[M68K_JIT_NWIN], nw = 0;
    for (int w = 0; w < M68K_JIT_NWIN; w++) if (st->win[w].size >= (uint32_t)sz && st->win[w].wr) ws[nw++] = w;
    order_windows(ws, nw, hint);
    x64_label Ldone, Lgen, Lsmc, Lc[M68K_JIT_NWIN + 1];
    x_label_init(&Ldone); x_label_init(&Lgen); x_label_init(&Lsmc);
    for (int i = 0; i <= M68K_JIT_NWIN; i++) x_label_init(&Lc[i]);
    if (E->m68000 && sz > 1) { x_test_ri(a, 1, ar, 1); x_jcc_l(a, CC_NE, &Lgen, 0); }
    if (nw) {
        emit_probe(E, ws[0], ar, sz);
        x_jcc_l(a, CC_AE, nw > 1 ? &Lc[1] : &Lgen, 0);
        if (E->j->win_has_code[ws[0]]) {
            x_mov_rr(a, 4, RDX, RCX);
            x_shift_ri(a, X_SHR, 4, RDX, M68K_JIT_SMC_SH);
            x_alu_mi(a, X_CMP, 1, XMX(RBX, RDX, 0, OFF_DIRTY16(ws[0])), 0);
            x_jcc_l(a, CC_NE, &Lsmc, 0);
        }
        mem_store(E, sz, win_mem(E, ws[0], RCX, 0), vreg);
    } else x_jmp_l(a, &Lgen, 0);
    x_label_bind(a, &Ldone);
    x64_t *sv = cold_begin(E);
    x64_t *c = E->a;
    for (int k = 1; k < nw; k++) {
        x_label_bind(c, &Lc[k]);
        emit_probe(E, ws[k], ar, sz);
        x_jcc_l(c, CC_AE, k + 1 < nw ? &Lc[k + 1] : &Lgen, 0);
        if (E->j->win_has_code[ws[k]]) {
            x_mov_rr(c, 4, RDX, RCX);
            x_shift_ri(c, X_SHR, 4, RDX, M68K_JIT_SMC_SH);
            x_alu_mi(c, X_CMP, 1, XMX(RBX, RDX, 0, OFF_DIRTY16(ws[k])), 0);
            x_jcc_l(c, CC_NE, &Lsmc, 0);
        }
        mem_store(E, sz, win_mem(E, ws[k], RCX, 0), vreg);
        x_jmp_l(c, &Ldone, 0);
    }
    x_label_bind(c, &Lgen);
    x_mov_rr(c, 4, RCX, ar); x_mov_rr(c, 4, RDX, vreg);
    emit_cold_call(E, E->j->wr_rt[szidx(sz)]);
    x_jmp_l(c, &Ldone, 0);
    int any_smc = 0;
    for (int k = 0; k < nw; k++) if (E->j->win_has_code[ws[k]]) any_smc = 1;
    if (any_smc) {
        x_label_bind(c, &Lsmc);
        x_mov_rr(c, 4, RCX, ar); x_mov_rr(c, 4, RDX, vreg);
        emit_cold_call(E, E->j->wrsmc_rt[szidx(sz)]);
        x_jmp_l(c, &Ldone, 0);
    }
    cold_end(E, sv);
}

/* constant guest address (already masked): the window is known now, no probing */
static void emit_read_c(E_t *E, int sz, uint32_t addr, int dst)
{
    int w = win_find(E->st, addr, sz);
    if (w >= 0) { mem_load(E, sz, dst, win_mem(E, w, -1, (int32_t)(addr - E->st->win[w].base))); return; }
    x64_t *a = E->a;
    x_mov_ri(a, 4, RCX, addr);
    emit_cold_call(E, E->j->rd_rt[szidx(sz)]);
    if (dst != RAX) x_mov_rr(a, 4, dst, RAX);
}
static void emit_write_c(E_t *E, int sz, uint32_t addr, int vreg)
{
    x64_t *a = E->a;
    int w = win_find(E->st, addr, sz);
    if (w >= 0 && E->st->win[w].wr) {
        if (!E->j->win_has_code[w]) {
            mem_store(E, sz, win_mem(E, w, -1, (int32_t)(addr - E->st->win[w].base)), vreg);
            return;
        }
        x64_label Ldone, Lsmc; x_label_init(&Ldone); x_label_init(&Lsmc);
        x_alu_mi(a, X_CMP, 1, XM(RBX, OFF_DIRTY16(w) + (int32_t)((addr - E->st->win[w].base) >> M68K_JIT_SMC_SH)), 0);
        x_jcc_l(a, CC_NE, &Lsmc, 0);
        mem_store(E, sz, win_mem(E, w, -1, (int32_t)(addr - E->st->win[w].base)), vreg);
        x_label_bind(a, &Ldone);
        x64_t *sv = cold_begin(E);
        x64_t *c = E->a;
        x_label_bind(c, &Lsmc);
        x_mov_ri(c, 4, RCX, addr); x_mov_rr(c, 4, RDX, vreg);
        emit_cold_call(E, E->j->wrsmc_rt[szidx(sz)]);
        x_jmp_l(c, &Ldone, 0);
        cold_end(E, sv);
        return;
    }
    x_mov_ri(a, 4, RCX, addr); x_mov_rr(a, 4, RDX, vreg);
    emit_cold_call(E, E->j->wr_rt[szidx(sz)]);
}

/* ============================================================================================================ effective addresses */
static uint32_t szinc(uint32_t sz, uint32_t reg) { return (sz == 1 && reg == 7) ? 2u : sz; }

/* Resolve an EA into an operand: register / immediate / constant address / address in `ar` (side effects applied, in the interpreter's order).
 * for_access: mask the address with amask (68000); LEA and PEA need the unmasked value. */
static void resolve(E_t *E, const m68k_ea_t *ea, int sz, int ar, int for_access, opnd_t *o)
{
    x64_t *a = E->a;
    memset(o, 0, sizeof *o);
    switch (ea->mode) {
    case EA_DN: o->kind = OP_DN; o->reg = ea->reg; return;
    case EA_AN: o->kind = OP_AN; o->reg = ea->reg; return;
    case EA_IMM: o->kind = OP_IMM; o->imm = ea->disp; return;
    case EA_ABS: o->kind = OP_CMEM; o->addr = for_access ? ((uint32_t)ea->disp & E->amask) : (uint32_t)ea->disp; return;
    case EA_IND: x_mov_rm(a, 4, ar, AREG(ea->reg)); break;
    case EA_PI:
        x_mov_rm(a, 4, ar, AREG(ea->reg));
        x_alu_mi(a, X_ADD, 4, AREG(ea->reg), (int32_t)szinc((uint32_t)sz, ea->reg));
        break;
    case EA_PD:
        x_mov_rm(a, 4, ar, AREG(ea->reg));
        x_alu_ri(a, X_SUB, 4, ar, (int32_t)szinc((uint32_t)sz, ea->reg));
        x_mov_mr(a, 4, AREG(ea->reg), ar);
        break;
    case EA_D16:
        x_mov_rm(a, 4, ar, AREG(ea->reg));
        if (ea->disp) x_lea(a, 4, ar, XM(ar, ea->disp));
        break;
    case EA_D8IX:
        x_mov_rm(a, 4, ar, AREG(ea->reg));
        x_mov_rm(a, 4, RDX, GREG(ea->idx));
        if (!ea->idx_long) x_movsx_rr(a, 4, 2, RDX, RDX);
        x_lea(a, 4, ar, XMX(ar, RDX, ea->scale, ea->disp));
        break;
    case EA_PCIX:
        x_mov_ri(a, 4, ar, (uint32_t)ea->disp);
        x_mov_rm(a, 4, RDX, GREG(ea->idx));
        if (!ea->idx_long) x_movsx_rr(a, 4, 2, RDX, RDX);
        x_lea(a, 4, ar, XMX(ar, RDX, ea->scale, 0));
        break;
    default: break;
    }
    if (for_access && E->m68000) x_alu_ri(a, X_AND, 4, ar, (int32_t)E->amask);
    o->kind = OP_MEM; o->reg = ar;
    o->hint = -1;                                               /* translation-time guess: the window the base register points into now */
    if (ea->mode == EA_IND || ea->mode == EA_PI || ea->mode == EA_PD || ea->mode == EA_D16 || ea->mode == EA_D8IX) {
        uint32_t base = E->st->a[ea->reg] + (ea->mode == EA_D16 || ea->mode == EA_D8IX ? (uint32_t)ea->disp : 0u);
        o->hint = win_find(E->st, base & E->amask, 1);
    }
}

static void read_opnd(E_t *E, const opnd_t *o, int sz, int dst)
{
    x64_t *a = E->a;
    switch (o->kind) {
    case OP_DN: x_mov_rm(a, sz, dst, DREG(o->reg)); break;
    case OP_AN: x_mov_rm(a, sz, dst, AREG(o->reg)); break;
    case OP_IMM: x_mov_ri(a, 4, dst, (uint32_t)o->imm); break;
    case OP_MEM: emit_read(E, sz, o->reg, dst, o->hint); break;
    default: emit_read_c(E, sz, o->addr, dst); break;
    }
}
static void write_opnd(E_t *E, const opnd_t *o, int sz, int src)
{
    x64_t *a = E->a;
    switch (o->kind) {
    case OP_DN: x_mov_mr(a, sz, DREG(o->reg), src); break;
    case OP_AN: x_mov_mr(a, 4, AREG(o->reg), src); break;
    case OP_MEM: emit_write(E, sz, o->reg, src, o->hint); break;
    case OP_CMEM: emit_write_c(E, sz, o->addr, src); break;
    default: break;
    }
}

/* push a 32-bit value (in vreg: rax r8 r9 r10) on A7 */
static void emit_push32(E_t *E, int vreg)
{
    x64_t *a = E->a;
    x_mov_rm(a, 4, RDI, AREG(7));
    x_lea(a, 4, RDI, XM(RDI, -4));
    x_mov_mr(a, 4, AREG(7), RDI);
    if (E->m68000) x_alu_ri(a, X_AND, 4, RDI, (int32_t)E->amask);
    emit_write(E, 4, RDI, vreg, win_find(E->st, E->st->a[7] & E->amask, 1));
}
static void emit_push32_imm(E_t *E, uint32_t v)
{
    x_mov_ri(E->a, 4, RAX, v);
    emit_push32(E, RAX);
}
/* pop a 32-bit value into eax */
static void emit_pop32(E_t *E)
{
    x64_t *a = E->a;
    x_mov_rm(a, 4, RSI, AREG(7));
    if (E->m68000) { x_mov_rr(a, 4, RDI, RSI); x_alu_ri(a, X_AND, 4, RDI, (int32_t)E->amask); emit_read(E, 4, RDI, RAX, win_find(E->st, E->st->a[7] & E->amask, 1)); }
    else emit_read(E, 4, RSI, RAX, win_find(E->st, E->st->a[7] & E->amask, 1));
    x_lea(a, 4, RSI, XM(RSI, 4));
    x_mov_mr(a, 4, AREG(7), RSI);
}

/* ============================================================================================================ shifts: C helper */
/* Musashi's (and fastcore's) shift and rotate formulas; the translated code calls it for every shift, the emitter keeps no flag logic of its own.
 * desc: bits 0-1 kind (SH_AS SH_LS SH_ROX SH_RO), bit 2 left, bits 4-7 size. Returns the result (low sz bytes valid); writes the CCR (N Z V C
 * canonical) and, when the shift changes X, x_flag into the state. ROX reads the incoming X from st->x_flag (the emitter stores X before it
 * whenever a later instruction needs it: insn_flags marks ROX as an X reader). */
static uint32_t jit_shift_helper(m68k_jit_state_t *st, uint32_t desc, uint32_t src, uint32_t s)
{
    const uint32_t type = desc & 3, left = (desc >> 2) & 1, sz = (desc >> 4) & 15;
    const uint32_t N = sz == 1 ? 8u : sz == 2 ? 16u : 32u, M = sz == 1 ? 0xffu : sz == 2 ? 0xffffu : 0xffffffffu;
    src &= M;
    const uint32_t msb = (src >> (N - 1)) & 1;
    const uint32_t xin = st->x_flag ? 1u : 0u;
    uint32_t res = 0, carry = 0, v = 0, setx = 1;
    if (s == 0) {                                              /* register count 0: C cleared (ROX: C = X), X unchanged */
        res = src; carry = type == SH_ROX ? xin : 0; v = 0; setx = 0;
    } else if (type == SH_AS || type == SH_LS) {
        if (left) {
            res = s >= N ? 0 : (src << s) & M;
            carry = s <= N ? (src >> (N - s)) & 1 : 0;
            if (type == SH_AS) {
                if (s >= N) v = src != 0;
                else { uint32_t top = M & ~((1u << (N - s - 1)) - 1); uint32_t x = src & top; v = !(x == 0 || x == top); }
            }
        } else if (type == SH_LS) {
            res = s >= N ? 0 : src >> s;
            carry = (s <= N) ? (src >> (s - 1)) & 1 : 0;
        } else {
            int32_t sv = (int32_t)(src << (32 - N)) >> (32 - N);
            uint32_t sh = s > 31 ? 31 : s;
            res = (uint32_t)(sv >> sh) & M;
            carry = s >= N ? msb : (src >> (s - 1)) & 1;
        }
    } else if (type == SH_RO) {                                /* RO: rotate, X unchanged */
        setx = 0;
        uint32_t sh = s % N;
        if (left) { res = sh ? ((src << sh) | (src >> (N - sh))) & M : src; carry = (src >> ((N - sh) % N)) & 1; }
        else      { res = sh ? ((src >> sh) | (src << (N - sh))) & M : src; carry = (src >> ((sh + N - 1) % N)) & 1; }
    } else {                                                   /* ROX: rotate the (N+1)-bit value {X, src} by s mod (N+1); the new X is the carry out */
        const uint32_t W = N + 1;
        const uint64_t wm = (1ull << W) - 1;
        const uint64_t val = (uint64_t)src | (uint64_t)xin << N;
        const uint32_t r = s % W;
        uint64_t rot;
        if (left) rot = r ? ((val << r) | (val >> (W - r))) & wm : val;
        else      rot = r ? ((val >> r) | (val << (W - r))) & wm : val;
        carry = (uint32_t)(rot >> N) & 1;
        res = (uint32_t)rot & M;
    }
    uint32_t f = 0;
    if ((res >> (N - 1)) & 1) f |= M68K_JF_N;
    if ((res & M) == 0) f |= M68K_JF_Z;
    if (v) f |= M68K_JF_V;
    if (carry) f |= M68K_JF_C;
    st->flags = f;
    if (setx) st->x_flag = carry ? 1u : 0u;
    return res;
}

/* ============================================================================================================ instructions */
static const uint8_t cc_x86[16] = { 0, 0, CC_A, CC_BE, CC_AE, CC_B, CC_NE, CC_E, CC_NO, CC_O, CC_NS, CC_S, CC_GE, CC_L, CC_G, CC_LE };

static uint32_t maxcyc(const m68k_jit_state_t *st, const m68k_ir_insn_t *in)   /* the most cycles the interpreter can charge for this instruction */
{
    int32_t c = in->base_cycles, extra = 0;
    switch (in->op) {
    case IR_BCC: case IR_SCC: extra = (int32_t)in->alt_cycles - c; break;
    case IR_DBCC: {
        int32_t e = st->cyc_dbcc_exp > st->cyc_dbcc_noexp ? st->cyc_dbcc_exp : st->cyc_dbcc_noexp;
        int32_t t = (int32_t)in->alt_cycles - c;
        extra = e > t ? e : t;
        break;
    }
    case IR_SHIFT:
        if (in->dst.mode != EA_DN) extra = 0;
        else if (in->src.mode == EA_DN) extra = 63 * st->cyc_shift; else extra = (int32_t)in->src.disp * st->cyc_shift;
        break;
    case IR_MOVEM: { int n = __builtin_popcount(in->imm & 0xffff); extra = n * (in->sz == 4 ? st->cyc_movem_l : st->cyc_movem_w); break; }
    case IR_MUL: if (st->cyc_mul_data) extra = 32; break;                                  /* 2 * 16 */
    case IR_BIT: if (st->cyc_bitdn_hi > 0) extra = st->cyc_bitdn_hi; break;
    default: break;
    }
    if (extra < 0) extra = 0;
    return (uint32_t)(c + extra);
}

static void emit_flagx(E_t *E, const m68k_ir_insn_t *in)          /* X = C right after the producing instruction */
{
    if (in->wr_x && in->need_x) x_setcc_m(E->a, CC_B, XM(RBX, OFF_X));
}

/* ADD SUB CMP AND OR EOR (+ immediate forms): dst = dst op src */
static void emit_alu(E_t *E, const m68k_ir_insn_t *in, int xk)
{
    x64_t *a = E->a;
    const int sz = in->sz;
    opnd_t s, d;
    const int simm = in->src.mode == EA_IMM;
    resolve(E, &in->src, sz, RSI, 1, &s);
    if (!simm) read_opnd(E, &s, sz, R10);
    resolve(E, &in->dst, sz, RDI, 1, &d);
#define SRC_OP_R(dstreg) do { if (simm) x_alu_ri(a, xk, sz, (dstreg), s.imm); else x_alu_rr(a, xk, sz, (dstreg), R10); } while (0)
    if (d.kind == OP_DN) {
        if (simm) x_alu_mi(a, xk, sz, DREG(d.reg), s.imm); else x_alu_mr(a, xk, sz, DREG(d.reg), R10);
        fl_after_write(E);
    } else {
        const int keep = xk != X_CMP;
        const int flags = (in->need_nzvc || in->need_x);
        read_opnd(E, &d, sz, RAX);
        if (keep && flags) x_mov_rr(a, 4, R9, RAX);
        SRC_OP_R(RAX);
        if (keep) {
            write_opnd(E, &d, sz, RAX);
            if (flags) { SRC_OP_R(R9); fl_after_write(E); } else fl_dead(E);
        } else fl_after_write(E);
    }
#undef SRC_OP_R
    if (xk == X_ADD || xk == X_SUB) emit_flagx(E, in);
}

static void emit_logic_flags(E_t *E, int sz, int reg, const m68k_ir_insn_t *in)   /* N Z from the value in reg, V = C = 0 */
{
    if (in->need_nzvc) { x_test_rr(E->a, sz, reg, reg); fl_after_write(E); } else fl_dead(E);
}

static void emit_move(E_t *E, const m68k_ir_insn_t *in)
{
    const int sz = in->sz;
    opnd_t s, d;
    resolve(E, &in->src, sz, RSI, 1, &s);
    read_opnd(E, &s, sz, RAX);
    resolve(E, &in->dst, sz, RDI, 1, &d);
    write_opnd(E, &d, sz, RAX);
    emit_logic_flags(E, sz, RAX, in);
}

static void emit_movea(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    opnd_t s;
    if (in->live_nzvc) fl_clobbered(E); else fl_dead(E);
    resolve(E, &in->src, in->sz, RSI, 1, &s);
    read_opnd(E, &s, in->sz, RAX);
    if (in->sz == 2) x_movsx_rr(a, 4, 2, RAX, RAX);
    x_mov_mr(a, 4, AREG(in->dst.reg), RAX);
}

static void emit_moveq(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    x_mov_mi(a, 4, DREG(in->dst.reg), in->src.disp);
    if (in->need_nzvc) { x_mov_ri(a, 4, RAX, (uint32_t)in->src.disp); x_test_rr(a, 4, RAX, RAX); fl_after_write(E); } else fl_dead(E);
}

static void emit_adda(E_t *E, const m68k_ir_insn_t *in)           /* ADDA SUBA CMPA */
{
    x64_t *a = E->a;
    opnd_t s;
    const int cmp = in->op == IR_CMPA;
    if (!cmp) { if (in->live_nzvc) fl_clobbered(E); else fl_dead(E); }
    resolve(E, &in->src, in->sz, RSI, 1, &s);
    const int k = in->op == IR_ADDA ? X_ADD : in->op == IR_SUBA ? X_SUB : X_CMP;
    if (s.kind == OP_IMM) { x_alu_mi(a, k, 4, AREG(in->dst.reg), in->sz == 2 ? (int32_t)(int16_t)s.imm : s.imm); }
    else {
        read_opnd(E, &s, in->sz, RAX);
        if (in->sz == 2) x_movsx_rr(a, 4, 2, RAX, RAX);
        x_alu_mr(a, k, 4, AREG(in->dst.reg), RAX);
    }
    if (cmp) fl_after_write(E);
}

static void emit_unary(E_t *E, const m68k_ir_insn_t *in)           /* CLR NEG NOT TST */
{
    x64_t *a = E->a;
    const int sz = in->sz;
    opnd_t d;
    resolve(E, &in->dst, sz, RDI, 1, &d);
    switch (in->op) {
    case IR_TST:
        if (d.kind == OP_DN) x_alu_mi(a, X_CMP, sz, DREG(d.reg), 0);
        else { read_opnd(E, &d, sz, RAX); x_test_rr(a, sz, RAX, RAX); }
        fl_after_write(E);
        return;
    case IR_CLR:
        if (d.kind == OP_DN) x_mov_mi(a, sz, DREG(d.reg), 0);
        else { x_xor_zero(a, RAX); write_opnd(E, &d, sz, RAX); }
        if (in->need_nzvc) { x_xor_zero(a, RAX); fl_after_write(E); } else fl_dead(E);
        return;
    case IR_NEG:
        if (d.kind == OP_DN) { x_unary_m(a, X_NEG, sz, DREG(d.reg)); fl_after_write(E); }
        else {
            const int flags = in->need_nzvc || in->need_x;
            read_opnd(E, &d, sz, RAX);
            if (flags) x_mov_rr(a, 4, R9, RAX);
            x_unary_r(a, X_NEG, sz, RAX);
            write_opnd(E, &d, sz, RAX);
            if (flags) { x_unary_r(a, X_NEG, sz, R9); fl_after_write(E); } else fl_dead(E);
        }
        emit_flagx(E, in);
        return;
    default:                                                       /* NOT */
        if (d.kind == OP_DN) {
            x_unary_m(a, X_NOT, sz, DREG(d.reg));
            if (in->need_nzvc) { x_alu_mi(a, X_CMP, sz, DREG(d.reg), 0); fl_after_write(E); } else fl_dead(E);
        } else {
            read_opnd(E, &d, sz, RAX);
            x_unary_r(a, X_NOT, sz, RAX);
            write_opnd(E, &d, sz, RAX);
            emit_logic_flags(E, sz, RAX, in);
        }
        return;
    }
}

static void emit_ext_swap(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    const int r = in->dst.reg;
    if (in->op == IR_SWAP) {
        x_mov_rm(a, 4, RAX, DREG(r));
        x_shift_ri(a, X_ROL, 4, RAX, 16);
        x_mov_mr(a, 4, DREG(r), RAX);
        emit_logic_flags(E, 4, RAX, in);
    } else if (in->sz == 2) {
        x_movsx_rm(a, 4, 1, RAX, DREG(r));
        x_mov_mr(a, 2, DREG(r), RAX);
        emit_logic_flags(E, 2, RAX, in);
    } else {
        x_movsx_rm(a, 4, 2, RAX, DREG(r));
        x_mov_mr(a, 4, DREG(r), RAX);
        emit_logic_flags(E, 4, RAX, in);
    }
}

static void emit_exg(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    const int r1 = (in->src.mode == EA_AN ? 8 : 0) + in->src.reg, r2 = (in->dst.mode == EA_AN ? 8 : 0) + in->dst.reg;
    x_mov_rm(a, 4, RAX, GREG(r1));
    x_mov_rm(a, 4, RDX, GREG(r2));
    x_mov_mr(a, 4, GREG(r1), RDX);
    x_mov_mr(a, 4, GREG(r2), RAX);
}

static void emit_lea_pea(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    opnd_t s;
    if (in->live_nzvc) fl_clobbered(E); else fl_dead(E);
    resolve(E, &in->src, 4, RSI, 0, &s);
    if (in->op == IR_LEA) {
        if (s.kind == OP_CMEM) x_mov_mi(a, 4, AREG(in->dst.reg), (int32_t)s.addr);
        else x_mov_mr(a, 4, AREG(in->dst.reg), RSI);
    } else {
        if (s.kind == OP_CMEM) x_mov_ri(a, 4, RAX, s.addr); else x_mov_rr(a, 4, RAX, RSI);
        emit_push32(E, RAX);
    }
}

static void emit_shift(E_t *E, const m68k_ir_insn_t *in, uint32_t *extra_cyc)
{
    x64_t *a = E->a;
    const uint32_t kind = in->subop & 3, left = (in->subop >> 3) & 1, regcount = (in->subop >> 4) & 1;
    const uint32_t desc = kind | (left << 2) | ((uint32_t)in->sz << 4);
    opnd_t d;
    fl_clobbered(E);
    resolve(E, &in->dst, in->sz, RDI, 1, &d);
    read_opnd(E, &d, in->sz, R8);
    /* helper(st, desc, value, count): the call clobbers the caller-saved registers, so the memory address waits in the state's scratch area */
    if (d.kind == OP_MEM) x_mov_mr(a, 8, XM(RBX, OFF_SCR(8)), RDI);
    if (regcount) {
        x_mov_rm(a, 4, RCX, GREG(in->src.reg));
        x_alu_ri(a, X_AND, 4, RCX, 63);
        x_imul_rri(a, 4, R9, RCX, E->st->cyc_shift);    /* the dynamic cycles: count * cyc_shift (a translation-time count is part of pend) */
        x_alu_rr(a, X_SUB, 4, R15, R9);
    } else x_mov_ri(a, 4, RCX, (uint32_t)in->src.disp);
    x_mov_rr(a, 8, RDI, RBX);
    x_mov_ri(a, 4, RSI, desc);
    x_mov_rr(a, 4, RDX, R8);
    x_mov_ri(a, 8, RAX, (uint64_t)(uintptr_t)jit_shift_helper);
    x_call_r(a, RAX);
    if (d.kind == OP_MEM) x_mov_rm(a, 8, RDI, XM(RBX, OFF_SCR(8)));
    write_opnd(E, &d, in->sz, RAX);
    E->fl_reg = 0; E->fl_mem = 1;                       /* the helper wrote the CCR into the state */
    *extra_cyc = (regcount || in->dst.mode != EA_DN) ? 0 : (uint32_t)in->src.disp * (uint32_t)E->st->cyc_shift;   /* the memory form (count 1) has no per-bit cycles */
}

/* Immediate-count LSL/LSR/ASR/ROL/ROR on a data register, inline (ASL needs the V computation and register counts need the 6-bit mask: the helper).
 * The result is stored first; the CCR is then built canonically in the state: N Z from a test of the result, C from the host carry captured
 * right after the shift (setc), V = 0, and X = C for the shifts (not the rotates). */
static int shift_inline_ok(const m68k_ir_insn_t *in)
{
    const uint32_t kind = in->subop & 3, left = (in->subop >> 3) & 1, regcount = (in->subop >> 4) & 1;
    if (regcount || in->dst.mode != EA_DN) return 0;
    if (kind == SH_ROX) return 0;                                        /* rotate through X: the helper (RCL/RCR would need the count mod N+1 fixed up) */
    if (kind == SH_AS && left && (in->need_nzvc & NZVC_V)) return 0;   /* ASL without V is identical to LSL (shl) */
    return 1;
}
static void emit_shift_inline(E_t *E, const m68k_ir_insn_t *in, uint32_t *extra_cyc)
{
    x64_t *a = E->a;
    const uint32_t kind = in->subop & 3, left = (in->subop >> 3) & 1;
    const int sz = in->sz, n = in->src.disp;
    const int k = kind == SH_RO ? (left ? X_ROL : X_ROR) : left ? X_SHL : (kind == SH_LS ? X_SHR : X_SAR);
    const int flags = in->need_nzvc || in->need_x;
    x_mov_rm(a, sz, RAX, DREG(in->dst.reg));
    x_shift_ri(a, k, sz, RAX, n);
    if (flags) x_setcc(a, CC_B, RCX);                      /* the carry, before anything else touches EFLAGS */
    x_mov_mr(a, sz, DREG(in->dst.reg), RAX);
    if (flags) {
        x_test_rr(a, sz, RAX, RAX);
        x_lahf(a);
        x_mov_m_ah(a, XM(RBX, OFF_FLAGS + 1));            /* N and Z (bits 15 and 14), C = 0 for now */
        x_alu_mr(a, X_OR, 1, XM(RBX, OFF_FLAGS + 1), RCX);   /* C: bit 8 */
        x_mov_mi(a, 1, XM(RBX, OFF_FLAGS), 0);            /* V = 0 */
        if (kind != SH_RO && in->need_x) x_mov_mr(a, 1, XM(RBX, OFF_X), RCX);
        E->fl_reg = 0; E->fl_mem = 1;
    } else fl_dead(E);
    *extra_cyc = (uint32_t)n * (uint32_t)E->st->cyc_shift;
}

/* TAS (byte): the old byte is read once (r9), bit 7 is set and written back once (r8); the flags come last, from the old byte: `test r9b,r9b`
 * gives N Z and clears V and C, X is not touched. */
static void emit_tas(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    opnd_t d;
    resolve(E, &in->dst, 1, RDI, 1, &d);
    read_opnd(E, &d, 1, R9);
    x_mov_rr(a, 4, R8, R9);
    x_alu_ri(a, X_OR, 4, R8, 0x80);
    write_opnd(E, &d, 1, R8);
    if (in->need_nzvc) { x_test_rr(a, 1, R9, R9); fl_after_write(E); } else fl_dead(E);
}

static void emit_bit(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    opnd_t s, d;
    const int mem = in->dst.mode != EA_DN;
    const int op = in->subop;                           /* 0 BTST 1 BCHG 2 BCLR 3 BSET */
    if (in->live_nzvc) fl_clobbered(E); else fl_dead(E); /* only Z changes: keep the old N V C in the state if live */
    resolve(E, &in->src, 4, RSI, 1, &s);
    resolve(E, &in->dst, mem ? 1 : 4, RDI, 1, &d);
    if (s.kind == OP_IMM) x_mov_ri(a, 4, R10, (uint32_t)s.imm);                       /* the bit number waits in r10: memory probes clobber rcx */
    else { x_mov_rm(a, 4, R10, DREG(s.reg)); if (mem) x_alu_ri(a, X_AND, 4, R10, 7); }
    if (op != 0 && !mem && s.kind == OP_DN && E->st->cyc_bitdn_hi) {      /* BCHG/BCLR/BSET Dn,Dn: more cycles for a bit number >= 16 */
        x_mov_rr(a, 4, RAX, R10);
        x_shift_ri(a, X_SHR, 4, RAX, 4);
        x_alu_ri(a, X_AND, 4, RAX, 1);
        x_imul_rri(a, 4, RAX, RAX, E->st->cyc_bitdn_hi);
        x_alu_rr(a, X_SUB, 4, R15, RAX);
    }
    if (op == 0 && !mem && !in->need_nzvc) return;
    if (!mem) x_mov_rm(a, 4, R8, DREG(d.reg)); else read_opnd(E, &d, 1, R8);
    if (op == 0) x_bt_rr(a, X_BT, 4, R8, R10);
    else x_bt_rr(a, op == 1 ? X_BTC : op == 2 ? X_BTR : X_BTS, 4, R8, R10);
    if (in->need_nzvc) x_setcc(a, CC_AE, R9);           /* Z = !bit */
    if (op != 0) {
        if (!mem) x_mov_mr(a, 4, DREG(d.reg), R8);
        else write_opnd(E, &d, 1, R8);
    }
    if (in->need_nzvc) {
        x_shift_ri(a, X_SHL, 1, R9, 6);
        x_alu_mi(a, X_AND, 1, XM(RBX, OFF_FLAGS + 1), (int32_t)(int8_t)0xBF);
        x_alu_mr(a, X_OR, 1, XM(RBX, OFF_FLAGS + 1), R9);
    }
    if (in->live_nzvc) { E->fl_reg = 0; E->fl_mem = 1; } else fl_dead(E);
}

static void emit_mul(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    opnd_t s;
    const int sg = in->subop;
    resolve(E, &in->src, 2, RSI, 1, &s);
    read_opnd(E, &s, 2, RAX);
    if (E->st->cyc_mul_data) {                           /* 68000: MULU +2 per one bit of the source word, MULS +2 per bit transition of (source << 1) */
        x_movzx_rr(a, 4, 2, RDX, RAX);
        if (sg) {
            x_alu_rr(a, X_ADD, 4, RDX, RDX);
            x_mov_rr(a, 4, RCX, RDX);
            x_shift_ri(a, X_SHR, 4, RCX, 1);
            x_alu_rr(a, X_XOR, 4, RDX, RCX);
            x_alu_ri(a, X_AND, 4, RDX, 0xffff);
        }
        x_popcnt_rr(a, 4, RDX, RDX);
        x_alu_rr(a, X_ADD, 4, RDX, RDX);
        x_alu_rr(a, X_SUB, 4, R15, RDX);
    }
    if (sg) { x_movsx_rr(a, 4, 2, RAX, RAX); x_movsx_rm(a, 4, 2, RDX, DREG(in->dst.reg)); }
    else { x_movzx_rr(a, 4, 2, RAX, RAX); x_movzx_rm(a, 4, 2, RDX, DREG(in->dst.reg)); }
    x_imul_rr(a, 4, RAX, RDX);
    x_mov_mr(a, 4, DREG(in->dst.reg), RAX);
    emit_logic_flags(E, 4, RAX, in);
}

static void emit_movem(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    const int sz = in->sz, tomem = in->subop == 0;
    const uint32_t list = in->imm & 0xffff;
    opnd_t o;
    if (in->live_nzvc) fl_clobbered(E); else fl_dead(E);
    const m68k_ea_t *ea = tomem ? &in->dst : &in->src;
    const int hint = ea->mode == EA_PD || ea->mode == EA_PI || ea->mode == EA_IND || ea->mode == EA_D16 || ea->mode == EA_D8IX ? win_find(E->st, E->st->a[ea->reg] & E->amask, 1) : -1;
    if (ea->mode == EA_PD) {                                         /* -(An): descending, bit 0 = A7; An is written after the stores */
        x_mov_rm(a, 4, RSI, AREG(ea->reg));
        for (int i = 0; i < 16; i++) {
            if (!(list & (1u << i))) continue;
            x_lea(a, 4, RSI, XM(RSI, -sz));
            if (E->m68000) { x_mov_rr(a, 4, RDI, RSI); x_alu_ri(a, X_AND, 4, RDI, (int32_t)E->amask); } else x_mov_rr(a, 4, RDI, RSI);
            x_mov_rm(a, 4, RAX, GREG(15 - i));
            emit_write(E, sz, RDI, RAX, hint);
        }
        x_mov_mr(a, 4, AREG(ea->reg), RSI);
        return;
    }
    if (ea->mode == EA_PI) {
        x_mov_rm(a, 4, RSI, AREG(ea->reg));
    } else {
        resolve(E, ea, sz, RSI, 1, &o);
        if (o.kind == OP_CMEM) x_mov_ri(a, 4, RSI, o.addr);
    }
    for (int i = 0; i < 16; i++) {
        if (!(list & (1u << i))) continue;
        if (E->m68000) { x_mov_rr(a, 4, RDI, RSI); x_alu_ri(a, X_AND, 4, RDI, (int32_t)E->amask); } else x_mov_rr(a, 4, RDI, RSI);
        if (tomem) { x_mov_rm(a, 4, RAX, GREG(i)); emit_write(E, sz, RDI, RAX, hint); }
        else {
            emit_read(E, sz, RDI, RAX, hint);
            if (sz == 2) x_movsx_rr(a, 4, 2, RAX, RAX);
            x_mov_mr(a, 4, GREG(i), RAX);
        }
        x_lea(a, 4, RSI, XM(RSI, sz));
    }
    if (ea->mode == EA_PI) x_mov_mr(a, 4, AREG(ea->reg), RSI);
}

static void emit_link_unlk(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    const int r = in->src.reg;
    if (in->live_nzvc) fl_clobbered(E); else fl_dead(E);
    if (in->op == IR_LINK) {
        x_mov_rm(a, 4, R8, AREG(r));
        emit_push32(E, R8);
        x_mov_rm(a, 4, RAX, AREG(7));
        x_mov_mr(a, 4, AREG(r), RAX);
        x_lea(a, 4, RAX, XM(RAX, in->dst.disp));
        x_mov_mr(a, 4, AREG(7), RAX);
    } else {
        x_mov_rm(a, 4, RAX, AREG(r));
        x_mov_mr(a, 4, AREG(7), RAX);
        emit_pop32(E);
        x_mov_mr(a, 4, AREG(r), RAX);
    }
}

static void emit_scc(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    opnd_t d;
    const int cc = in->cc;
    const int cond = cc >= 2;
    if (in->dst.mode == EA_DN) {
        if (cond) { fl_need(E); fl_spill(E); x_setcc(a, cc_x86[cc], RAX); x_unary_r(a, X_NEG, 1, RAX); }   /* neg clobbers EFLAGS: the CCR is in the state */
        else x_mov_ri(a, 4, RAX, cc == 0 ? 0xff : 0);
        x_mov_mr(a, 1, DREG(in->dst.reg), RAX);
        const int32_t dx = (int32_t)in->alt_cycles - (int32_t)in->base_cycles;     /* the interpreter charges alt instead of base when a register Scc is true */
        if (cond && dx) {
            x_movzx_rr(a, 4, 1, RAX, RAX);                                          /* 0 or 0xff */
            x_alu_ri(a, X_AND, 4, RAX, 1);
            x_imul_rri(a, 4, RAX, RAX, dx);
            x_alu_rr(a, X_SUB, 4, R15, RAX);
        } else if (cc == 0 && dx) emit_charge(E, (uint32_t)dx);
        if (cond) { E->fl_reg = 0; E->fl_mem = 1; }
        return;
    }
    if (cond) { fl_need(E); fl_spill(E); E->fl_reg = 0; } else fl_clobbered(E);      /* the EA computation clobbers EFLAGS */
    resolve(E, &in->dst, 1, RDI, 1, &d);
    if (cond) { fl_need(E); x_setcc(a, cc_x86[cc], RAX); x_unary_r(a, X_NEG, 1, RAX); }
    else x_mov_ri(a, 4, RAX, cc == 0 ? 0xff : 0);
    write_opnd(E, &d, 1, RAX);
    E->fl_reg = 0; E->fl_mem = 1;
}

/* ---- control flow ---- */

/* A Bcc inside the block: the CCR is spilled and the cycles of the TAKEN path are charged before the branch, so a taken branch is one jcc straight to
 * the target block (or to a stub patched later); the not-taken path continues with a (possibly negative) pending adjustment of alt - base. */
static void emit_jcc_pc(E_t *E, int cc, uint32_t pc)
{
    m68k_jit_t *j = E->j;
    x64_t *a = E->a;
    uint8_t *t = (pc & 1) ? NULL : jt_lookup(j, pc);
    if (t) { x_jcc_abs(a, cc, t); return; }
    x64_t *sv = cold_begin(E);
    uint8_t *stub = j->cold.p;
    x_mov_mi(&j->cold, 4, XM(RBX, OFF_PC), (int32_t)pc);
    x_mov_ri(&j->cold, 4, RAX, 0);
    x_jmp_abs(&j->cold, j->exit_common);
    cold_end(E, sv);
    x_jcc_abs(a, cc, stub);
    if (!(pc & 1)) patch_add(j, a->p, pc);
}

static void emit_bcc(E_t *E, const m68k_ir_insn_t *in)
{
    fl_need(E);
    fl_spill(E);
    emit_charge(E, E->pend + in->base_cycles);        /* lea: EFLAGS stay intact */
    emit_jcc_pc(E, cc_x86[in->cc], in->target);
    E->pend = (uint32_t)((int32_t)in->alt_cycles - (int32_t)in->base_cycles);
}

static void emit_dbcc(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    const int cc = in->cc;
    const m68k_jit_state_t *st = E->st;
    uint8_t *Lcond = NULL;
    if (cc != 1) {                                       /* condition true: fall out to the next instruction, counter untouched */
        if (cc == 0) { emit_exit_const(E, in->next_pc, E->pend + in->alt_cycles); return; }
        fl_need(E); fl_spill(E);
        x64_t *sv = cold_begin(E);
        Lcond = E->j->cold.p;
        emit_charge(E, E->pend + in->alt_cycles);
        emit_goto_pc(E, in->next_pc);
        cold_end(E, sv);
        x_jcc_abs(a, cc_x86[cc], Lcond);
    } else fl_spill(E);
    x_alu_mi(a, X_SUB, 2, DREG(in->dst.reg), 1);          /* CF set when the counter was 0 (it wraps to 0xffff: expired) */
    x64_t *sv = cold_begin(E);
    uint8_t *Lloop = E->j->cold.p;
    emit_charge(E, E->pend + in->base_cycles + (uint32_t)st->cyc_dbcc_noexp);
    emit_goto_pc(E, in->target);
    cold_end(E, sv);
    x_jcc_abs(a, CC_AE, Lloop);
    E->fl_reg = 0; E->fl_mem = 1;
    emit_exit_const(E, in->next_pc, E->pend + in->base_cycles + (uint32_t)st->cyc_dbcc_exp);
}

/* compute a JMP/JSR target into eax (the EA of a control mode); returns 1 if constant (target in in->target) */
static int emit_target(E_t *E, const m68k_ir_insn_t *in)
{
    opnd_t s;
    resolve(E, &in->src, 4, RSI, 0, &s);
    if (s.kind == OP_CMEM) return 1;
    x_mov_rr(E->a, 4, RAX, RSI);
    if (E->m68000) x_alu_ri(E->a, X_AND, 4, RAX, (int32_t)E->amask);
    return 0;
}

static void emit_fallback(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    fl_spill(E);
    emit_charge(E, E->pend);
    E->pend = 0;
    x_mov_mi(a, 4, XM(RBX, OFF_PC), (int32_t)in->pc);
    x_mov_rr(a, 4, RAX, R15);
    {                                                   /* an SMC poison in r15d is not part of the icount the host sees */
        x64_label Lq; x_label_init(&Lq);
        x_alu_mi(a, X_CMP, 4, XM(RBX, OFF_POISON), 0);
        x_jcc_l(a, CC_E, &Lq, 0);
        x_alu_ri(a, X_ADD, 4, RAX, POISON_VALUE);
        x_label_bind(a, &Lq);
    }
    x_mov_mr(a, 4, XM(RBX, OFF_ICOUNT), RAX);
    x_mov_rm(a, 8, RDI, XM(RBX, OFF_CTX));
    x_mov_rr(a, 8, RSI, RBX);
    x_call_m(a, XM(RBX, OFF_FALLBACK));
    x_mov_rm(a, 4, R15, XM(RBX, OFF_ICOUNT));
    {
        x64_label Lq; x_label_init(&Lq);
        x_alu_mi(a, X_CMP, 4, XM(RBX, OFF_POISON), 0);
        x_jcc_l(a, CC_E, &Lq, 0);
        x_alu_ri(a, X_SUB, 4, R15, POISON_VALUE);
        x_label_bind(a, &Lq);
    }
    x64_label Lstop; x_label_init(&Lstop);
    x_test_rr(a, 4, RAX, RAX);
    x_jcc_l(a, CC_NE, &Lstop, 0);
    x_mov_rm(a, 4, RAX, XM(RBX, OFF_PC));
    x_alu_mi(a, X_CMP, 4, XM(RBX, OFF_FLUSHREQ), 0);       /* the host instruction stored into translated code: leave for C, which flushes */
    x_jcc_abs(a, CC_NE, E->j->miss);
    x_jmp_abs(a, E->j->dispatch);
    x64_t *sv = cold_begin(E);
    x_label_bind(E->a, &Lstop);
    x_mov_ri(E->a, 4, RAX, 2);
    x_jmp_abs(E->a, E->j->exit_common);
    cold_end(E, sv);
}

/* ============================================================================================================ block translation */
static int mark_dirty(m68k_jit_t *j, m68k_jit_state_t *st, uint32_t from, uint32_t to) /* bytes [from, to) hold translated code; returns 1 if a writable window gained code for the first time */
{
    int promoted = 0;
    uint32_t lo = (from >= 3) ? (from - 3) : 0;
    for (uint32_t p = lo & ~0xfffu; p < to; p += 0x1000) {
        for (int w = 0; w < M68K_JIT_NWIN; w++) {
            const m68k_jit_win_t *m = &st->win[w];
            uint32_t off = (p & st->addr_mask) - m->base;
            if (m->size && off < m->size) {
                st->dirty[w][off >> 12] = 1;
                if (st->page_dirty) st->page_dirty[(p & st->addr_mask) >> 12] = 1;
                if (m->wr && !j->win_has_code[w]) { j->win_has_code[w] = 1; promoted = 1; }
                break;
            }
        }
        if (p + 0x1000 < p) break;
    }
    uint32_t ln_step = 1u << M68K_JIT_SMC_SH;
    for (uint32_t p = lo & ~(ln_step - 1); p < to; p += ln_step) {
        for (int w = 0; w < M68K_JIT_NWIN; w++) {
            const m68k_jit_win_t *m = &st->win[w];
            uint32_t off = (p & st->addr_mask) - m->base;
            if (m->size && off < m->size) {
                st->dirty16[w][off >> M68K_JIT_SMC_SH] = 1;
                break;
            }
        }
        if (p + ln_step < p) break;
    }
    for (uint32_t a = from & ~1u; a < to; a += 2) {
        uint32_t word = (a & 0x00FFFFFFu) >> 1;
        j->code_bmp[word >> 3] |= (uint8_t)(1u << (word & 7));
    }
    return promoted;
}

static uint8_t *compile_block(m68k_jit_t *j, m68k_jit_state_t *st, uint32_t pc)
{
    m68k_ir_insn_t ir[M68K_JIT_MAXINSN];
    const int n = m68k_decode_block(st, pc, ir, M68K_JIT_MAXINSN);
    m68k_ir_liveness(ir, n, NZVC_ALL, 1);

    E_t E;
    memset(&E, 0, sizeof E);
    E.j = j; E.st = st; E.a = &j->hot; E.fl_mem = 1; E.fl_reg = 0;
    E.amask = st->addr_mask; E.m68000 = st->mode68000 != 0;
    x_nop(&j->hot, (int)((16 - ((uintptr_t)j->hot.p & 15)) & 15));        /* block entries on 16-byte boundaries */
    uint8_t *entry = j->hot.p;

    /* entry check: the block runs only if every instruction in it would also have started in the interpreter */
    uint32_t S = 0;
    for (int i = 0; i + 1 < n; i++) S += maxcyc(st, &ir[i]);
    S += (uint32_t)st->entry_slack;
    x64_t *a = E.a;
    x_alu_ri(a, X_CMP, 4, R15, (int32_t)S);
    {
        x64_t *sv = cold_begin(&E);
        uint8_t *tail = j->cold.p;
        x_mov_mi(&j->cold, 4, XM(RBX, OFF_PC), (int32_t)pc);
        x_mov_ri(&j->cold, 4, RAX, 1);
        x_jmp_abs(&j->cold, j->exit_common);
        cold_end(&E, sv);
        x_jcc_abs(a, CC_LE, tail);
    }
    uint32_t last_end = pc;
    int terminated = 0;
    for (int i = 0; i < n && !terminated; i++) {
        const m68k_ir_insn_t *in = &ir[i];
        uint32_t extra = 0;
        E.stamp_extra = st->stamp_precharge ? in->base_cycles : 0;
        last_end = in->next_pc > last_end ? in->next_pc : last_end;
        if (in->op != IR_FALLBACK) j->stat[ST_INSNS]++; else j->stat[ST_FALLBACKS]++;
        switch (in->op) {
        case IR_NOP: break;
        case IR_MOVE: emit_move(&E, in); break;
        case IR_MOVEA: emit_movea(&E, in); break;
        case IR_MOVEQ: emit_moveq(&E, in); break;
        case IR_ADD: emit_alu(&E, in, X_ADD); break;
        case IR_SUB: emit_alu(&E, in, X_SUB); break;
        case IR_CMP: emit_alu(&E, in, X_CMP); break;
        case IR_AND: emit_alu(&E, in, X_AND); break;
        case IR_OR:  emit_alu(&E, in, X_OR); break;
        case IR_EOR: emit_alu(&E, in, X_XOR); break;
        case IR_ADDA: case IR_SUBA: case IR_CMPA: emit_adda(&E, in); break;
        case IR_TST: case IR_CLR: case IR_NEG: case IR_NOT: emit_unary(&E, in); break;
        case IR_TAS: emit_tas(&E, in); break;
        case IR_EXT: case IR_SWAP: emit_ext_swap(&E, in); break;
        case IR_LEA: case IR_PEA: emit_lea_pea(&E, in); break;
        case IR_EXG: emit_exg(&E, in); break;
        case IR_SHIFT: if (shift_inline_ok(in)) emit_shift_inline(&E, in, &extra); else emit_shift(&E, in, &extra); break;
        case IR_BIT: emit_bit(&E, in); break;
        case IR_MUL: emit_mul(&E, in); break;
        case IR_MOVEM: {
            emit_movem(&E, in);
            extra = (uint32_t)__builtin_popcount(in->imm & 0xffff) * (uint32_t)(in->sz == 4 ? st->cyc_movem_l : st->cyc_movem_w);
            break;
        }
        case IR_LINK: case IR_UNLK: emit_link_unlk(&E, in); break;
        case IR_SCC: emit_scc(&E, in); break;
        case IR_BCC: {
            emit_bcc(&E, in);                                                            /* the not-taken path continues (pend already adjusted) */
            continue;
        }
        case IR_BRA: emit_exit_const(&E, in->target, E.pend + in->base_cycles); terminated = 1; break;
        case IR_BSR:
            fl_clobbered(&E);
            emit_push32_imm(&E, in->next_pc);
            emit_exit_const(&E, in->target, E.pend + in->base_cycles);
            terminated = 1;
            break;
        case IR_DBCC: emit_dbcc(&E, in); terminated = 1; break;
        case IR_JMP: case IR_JSR: {
            fl_clobbered(&E);
            const int cst = emit_target(&E, in);
            if (in->op == IR_JSR) {
                if (!cst) x_mov_rr(E.a, 4, R8, RAX);
                emit_push32_imm(&E, in->next_pc);
                if (!cst) x_mov_rr(E.a, 4, RAX, R8);
            }
            if (cst) emit_exit_const(&E, in->target, E.pend + in->base_cycles); else emit_exit_dynamic(&E, E.pend + in->base_cycles);
            terminated = 1;
            break;
        }
        case IR_RTS:
            fl_clobbered(&E);
            emit_pop32(&E);
            if (E.m68000) x_alu_ri(E.a, X_AND, 4, RAX, (int32_t)E.amask);
            emit_exit_dynamic(&E, E.pend + in->base_cycles);
            terminated = 1;
            break;
        case IR_FALLBACK: emit_fallback(&E, in); terminated = 1; break;
        default: emit_fallback(&E, in); terminated = 1; break;
        }
        if (!terminated) E.pend += in->base_cycles + extra;
    }
    if (!terminated) emit_exit_const(&E, ir[n - 1].next_pc, E.pend);
    if (mark_dirty(j, st, pc, last_end)) return NULL;   /* a writable window just gained code: caller flushes and recompiles with SMC checks */
    j->stat[ST_BLOCKS]++;
    if (getenv("JIT_DUMP") && strtoul(getenv("JIT_DUMP"), NULL, 16) == pc) {            /* debugging: the block's hot code to JIT_DUMP_FILE (objdump -D -b binary -mi386:x86-64 -M intel) */
        FILE *f = fopen(getenv("JIT_DUMP_FILE") ? getenv("JIT_DUMP_FILE") : "/tmp/jit_dump.bin", "wb");
        if (f) { fwrite(entry, 1, (size_t)(j->hot.p - entry), f); fclose(f); }
        fprintf(stderr, "JIT_DUMP: block %08x, %d insns:", pc, n);
        for (int i = 0; i < n; i++) fprintf(stderr, " %s(%04x)", m68k_ir_opname(ir[i].op), ir[i].opcode);
        fprintf(stderr, "\n");
    }
    if (g_prof_j) {
        if (j->nblk == j->blkcap) { j->blkcap = j->blkcap ? j->blkcap * 2 : 4096; j->blk = realloc(j->blk, (size_t)j->blkcap * sizeof *j->blk); }
        j->blk[j->nblk].entry = entry; j->blk[j->nblk].pc = pc; j->blk[j->nblk].n = (uint16_t)n; j->nblk++;
    }
    return entry;
}

/* publish the block's entry in the page tables and patch the jumps that were waiting for it */
static uint64_t *jt_page(m68k_jit_t *j, uint32_t page)
{
    uint64_t *t = j->jtab[page];
    if (t) return t;
    t = malloc(PT_ENTRIES * sizeof *t);
    for (int i = 0; i < PT_ENTRIES; i++) t[i] = (uint64_t)(uintptr_t)j->miss;
    j->jtab[page] = t;
    if (j->npt == j->pt_cap) {
        j->pt_cap = j->pt_cap ? j->pt_cap * 2 : 256;
        j->pt_list = realloc(j->pt_list, (size_t)j->pt_cap * sizeof *j->pt_list);
        j->pt_page = realloc(j->pt_page, (size_t)j->pt_cap * sizeof *j->pt_page);
    }
    j->pt_page[j->npt] = page;
    j->pt_list[j->npt++] = t;
    return t;
}
static void publish(m68k_jit_t *j, uint32_t pc, uint8_t *entry)
{
    jt_page(j, pc >> 12)[pc & 0xfff] = (uint64_t)(uintptr_t)entry;
    for (int i = j->phash[(pc >> 1) & (PATCH_HASH - 1)]; i >= 0; i = j->ppool[i].next)
        if (j->ppool[i].pc == pc) { x_patch_rel32(j->ppool[i].end, entry); j->stat[ST_PATCHES]++; }
}

/* ============================================================================================================ stubs, create, flush, run */
static void emit_stubs(m68k_jit_t *j, m68k_jit_state_t *unused)
{
    (void)unused;
    x64_t *a = &j->hot;
    /* enter(st, target): save, load the pinned registers, jump */
    j->enter = a->p;
    x_push_r(a, RBX); x_push_r(a, RBP); x_push_r(a, R12); x_push_r(a, R13); x_push_r(a, R14); x_push_r(a, R15);
    x_alu_ri(a, X_SUB, 8, RSP, 8);
    x_mov_rr(a, 8, RBX, RDI);
    x_mov_rm(a, 4, R15, XM(RBX, OFF_ICOUNT));
    x_mov_rm(a, 8, R14, XM(RBX, OFF_WINPTR(0)));
    x_mov_rm(a, 8, R13, XM(RBX, OFF_WINPTR(1)));
    x_mov_ri(a, 8, R12, (uint64_t)(uintptr_t)j->jtab);
    x_jmp_r(a, RSI);
    /* exit_common: eax = reason */
    j->exit_common = a->p;
    x_mov_mr(a, 4, XM(RBX, OFF_ICOUNT), R15);
    x_alu_ri(a, X_ADD, 8, RSP, 8);
    x_pop_r(a, R15); x_pop_r(a, R14); x_pop_r(a, R13); x_pop_r(a, R12); x_pop_r(a, RBP); x_pop_r(a, RBX);
    x_ret(a);
    /* miss: eax = guest pc without a block */
    j->miss = a->p;
    x_mov_mr(a, 4, XM(RBX, OFF_PC), RAX);
    x_mov_ri(a, 4, RAX, 0);
    x_jmp_abs(a, j->exit_common);
    /* dispatch: eax = guest pc (masked); jump to its block or leave for C */
    j->dispatch = a->p;
    x_mov_rr(a, 4, RCX, RAX);
    x_shift_ri(a, X_SHR, 4, RCX, 12);
    x_mov_rm(a, 8, RCX, XMX(R12, RCX, 3, 0));
    x_test_rr(a, 8, RCX, RCX);
    x64_label Lm; x_label_init(&Lm);
    x_jcc_l(a, CC_E, &Lm, 0);
    x_mov_rr(a, 4, RDX, RAX);
    x_alu_ri(a, X_AND, 4, RDX, 0xfff);
    x_jmp_m(a, XMX(RCX, RDX, 3, 0));
    x_label_bind(a, &Lm);
    x_jmp_abs(a, j->miss);
    /* cold memory routines: ecx = address, edx = value (writes), r11d = pending cycles; preserve all but rax (reads) rcx rdx r11 */
    for (int smc = 0; smc < 2; smc++)
    for (int wr = 0; wr < 2; wr++) {
        if (smc && !wr) continue;
        for (int k = 0; k < 3; k++) {
            uint8_t *start = a->p;
            x_mov_mr(a, 8, XM(RBX, OFF_SCR(0)), RSI);
            x_mov_mr(a, 8, XM(RBX, OFF_SCR(1)), RDI);
            x_mov_mr(a, 8, XM(RBX, OFF_SCR(2)), R8);
            x_mov_mr(a, 8, XM(RBX, OFF_SCR(3)), R9);
            x_mov_mr(a, 8, XM(RBX, OFF_SCR(4)), R10);
            x_mov_mr(a, 8, XM(RBX, OFF_SCR(5)), R11);
            if (wr) x_mov_mr(a, 8, XM(RBX, OFF_SCR(6)), RAX);
            x_mov_rr(a, 4, RAX, R15);
            x_alu_rr(a, X_SUB, 4, RAX, R11);
            {                                                   /* the true icount at the access (an SMC poison in r15d is not part of it) */
                x64_label Lq; x_label_init(&Lq);
                x_alu_mi(a, X_CMP, 4, XM(RBX, OFF_POISON), 0);
                x_jcc_l(a, CC_E, &Lq, 0);
                x_alu_ri(a, X_ADD, 4, RAX, POISON_VALUE);
                x_label_bind(a, &Lq);
            }
            x_mov_mr(a, 4, XM(RBX, OFF_ICOUNT), RAX);
            x_alu_ri(a, X_SUB, 8, RSP, 8);
            x_mov_rm(a, 8, RDI, XM(RBX, OFF_CTX));
            x_mov_rr(a, 4, RSI, RCX);
            if (wr) {
                if (smc) x_mov_mr(a, 8, XM(RBX, OFF_SCR(7)), RCX);
                if (k == 0) x_movzx_rr(a, 4, 1, RDX, RDX); else if (k == 1) x_movzx_rr(a, 4, 2, RDX, RDX);
                x_call_m(a, XM(RBX, OFF_WR(k)));
            } else x_call_m(a, XM(RBX, OFF_RD(k)));
            x_alu_ri(a, X_ADD, 8, RSP, 8);
            if (!wr) { if (k == 0) x_movzx_rr(a, 4, 1, RAX, RAX); else if (k == 1) x_movzx_rr(a, 4, 2, RAX, RAX); }
            x_mov_rm(a, 8, R11, XM(RBX, OFF_SCR(5)));
            x_mov_rm(a, 4, RCX, XM(RBX, OFF_ICOUNT));          /* the callback may have changed it (a device write aborting the slice sets 0) */
            x_alu_rr(a, X_ADD, 4, RCX, R11);
            {
                x64_label Lq; x_label_init(&Lq);
                x_alu_mi(a, X_CMP, 4, XM(RBX, OFF_POISON), 0);
                x_jcc_l(a, CC_E, &Lq, 0);
                x_alu_ri(a, X_SUB, 4, RCX, POISON_VALUE);
                x_label_bind(a, &Lq);
            }
            x_mov_rr(a, 4, R15, RCX);
            if (smc) {                                          /* exact 2-byte word SMC check */
                x64_label Lp; x_label_init(&Lp);
                x_alu_ri(a, X_SUB, 8, RSP, 8);
                x_mov_ri(a, 8, RDI, (uint64_t)(uintptr_t)j);
                x_mov_rm(a, 4, RSI, XM(RBX, OFF_SCR(7)));
                x_mov_ri(a, 4, RDX, (uint32_t)(1u << k));
                x_mov_ri(a, 8, RAX, (uint64_t)(uintptr_t)jit_smc_overlap);
                x_call_r(a, RAX);
                x_alu_ri(a, X_ADD, 8, RSP, 8);
                x_test_rr(a, 4, RAX, RAX);
                x_jcc_l(a, CC_E, &Lp, 0);
                x_mov_mi(a, 4, XM(RBX, OFF_FLUSHREQ), 1);
                x_alu_mi(a, X_CMP, 4, XM(RBX, OFF_POISON), 0);
                x_jcc_l(a, CC_NE, &Lp, 0);
                x_mov_mi(a, 4, XM(RBX, OFF_POISON), 1);
                x_alu_ri(a, X_SUB, 4, R15, POISON_VALUE);
                x_label_bind(a, &Lp);
            }
            x_mov_rm(a, 8, RSI, XM(RBX, OFF_SCR(0)));
            x_mov_rm(a, 8, RDI, XM(RBX, OFF_SCR(1)));
            x_mov_rm(a, 8, R8, XM(RBX, OFF_SCR(2)));
            x_mov_rm(a, 8, R9, XM(RBX, OFF_SCR(3)));
            x_mov_rm(a, 8, R10, XM(RBX, OFF_SCR(4)));
            if (wr) x_mov_rm(a, 8, RAX, XM(RBX, OFF_SCR(6)));
            x_ret(a);
            if (wr) { if (smc) j->wrsmc_rt[k] = start; else j->wr_rt[k] = start; } else j->rd_rt[k] = start;
        }
    }
    j->hot_start = a->p;
}

m68k_jit_t *m68k_jit_create(void)
{
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
    __builtin_cpu_init();
    if (!__builtin_cpu_supports("movbe") || !__builtin_cpu_supports("popcnt")) return NULL;
#endif
    m68k_jit_t *j = calloc(1, sizeof *j);
    if (!j) return NULL;
    j->buf = mmap(NULL, BUF_BYTES, PROT_READ | PROT_WRITE | PROT_EXEC, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (j->buf == MAP_FAILED) { free(j); return NULL; }
    j->jtab = mmap(NULL, (size_t)JT_PAGES * sizeof(uint64_t *), PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
    if (j->jtab == MAP_FAILED) { munmap(j->buf, BUF_BYTES); free(j); return NULL; }
    j->code_bmp = calloc(1u << 20, 1);
    if (!j->code_bmp) { munmap(j->jtab, (size_t)JT_PAGES * sizeof(uint64_t *)); munmap(j->buf, BUF_BYTES); free(j); return NULL; }
    j->hot.p = j->buf; j->hot.end = j->buf + BUF_BYTES - COLD_BYTES;
    j->cold.p = j->buf + BUF_BYTES - COLD_BYTES; j->cold.end = j->buf + BUF_BYTES;
    j->cold_start = j->cold.p;
    if (getenv("JIT_TEST_HOT_KB")) {                      /* test hook: a tiny code cache, so cache-full flushes happen all the time */
        size_t kb = (size_t)atoi(getenv("JIT_TEST_HOT_KB"));
        j->hot.end = j->buf + STUB_BYTES + SLACK + kb * 1024;
        j->cold.end = j->cold.p + SLACK + kb * 1024;
    }
    memset(j->phash, 0xff, sizeof j->phash);
    emit_stubs(j, NULL);
    if (getenv("JIT_PROF")) prof_start(j);
    return j;
}

void m68k_jit_destroy(m68k_jit_t *j)
{
    if (!j) return;
    for (int i = 0; i < j->npt; i++) free(j->pt_list[i]);
    free(j->pt_list); free(j->pt_page); free(j->ppool); free(j->code_bmp);
    munmap(j->jtab, (size_t)JT_PAGES * sizeof(uint64_t *));
    munmap(j->buf, BUF_BYTES);
    free(j);
}

static void jit_flush_internal(m68k_jit_t *j, m68k_jit_state_t *st, int reset_whc)
{
    for (int i = 0; i < j->npt; i++) { j->jtab[j->pt_page[i]] = NULL; free(j->pt_list[i]); }   /* only the tables in use: a flush is cheap */
    j->npt = 0;
    j->nblk = 0;
    memset(j->phash, 0xff, sizeof j->phash);
    j->pn = 0;
    j->hot.p = j->hot_start; j->cold.p = j->cold_start;
    for (int w = 0; w < M68K_JIT_NWIN; w++) {
        for (uint32_t i = 0; i < M68K_JIT_DIRTY_PG; i++) {
            if (st->dirty[w][i]) {
                uint32_t pg = ((st->win[w].base >> 12) + i) & 0xfffff;
                if (st->page_dirty) st->page_dirty[pg] = 0;
                memset(&st->dirty16[w][i << (12 - M68K_JIT_SMC_SH)], 0, 1u << (12 - M68K_JIT_SMC_SH));
                memset(&j->code_bmp[(pg & 0xfff) << 8], 0, 256);
            }
        }
    }
    memset(st->dirty, 0, sizeof st->dirty);
    if (reset_whc) memset(j->win_has_code, 0, sizeof j->win_has_code);
    st->jit_flush_req = 0;
    j->stat[ST_FLUSHES]++;
}

void m68k_jit_flush(m68k_jit_t *j, m68k_jit_state_t *st)
{
    jit_flush_internal(j, st, 1);
}

typedef int (*enter_fn)(m68k_jit_state_t *, void *);

int m68k_jit_run(m68k_jit_t *j, m68k_jit_state_t *st)
{
    int32_t excess = 0;
    if (st->icount > 0x3fffffff) { excess = st->icount - 0x3fffffff; st->icount = 0x3fffffff; }   /* room for the SMC poison */
    st->poisoned = 0;
    int ret = M68K_JIT_DONE;
    for (;;) {
        if (st->jit_flush_req || (size_t)(j->hot.end - j->hot.p) < SLACK || (size_t)(j->cold.end - j->cold.p) < SLACK) {
            if (st->jit_flush_req) j->stat[ST_SMC]++;
            jit_flush_internal(j, st, 0);
        }
        if (st->icount <= 0) { ret = M68K_JIT_DONE; break; }
        uint32_t pc = st->pc & st->addr_mask;
        if (pc & 1) {                                         /* the host raises the address error */
            j->stat[ST_ODD]++;
            if (st->exec_fallback_1(st->host_ctx, st)) { ret = M68K_JIT_STOP; break; }
            continue;
        }
        uint8_t *entry = jt_lookup(j, pc);
        if (!entry) {
            entry = compile_block(j, st, pc);
            if (!entry) {                                     /* a writable window just gained code: flush old blocks without SMC checks and recompile */
                jit_flush_internal(j, st, 0);
                entry = compile_block(j, st, pc);
            }
            publish(j, pc, entry);
        }
        j->stat[ST_ENTRIES]++;
        int reason = ((enter_fn)(void *)j->enter)(st, entry);
        if (st->poisoned) { st->icount += POISON_VALUE; st->poisoned = 0; }
        if (reason == 2) { j->stat[ST_STOPS]++; ret = M68K_JIT_STOP; break; }
        if (reason == 1) {
            if (st->jit_flush_req) continue;
            j->stat[ST_TAILS]++;
            ret = st->icount <= 0 ? M68K_JIT_DONE : M68K_JIT_TAIL;
            break;
        }
    }
    st->icount += excess;
    return ret;
}
