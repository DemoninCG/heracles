/* m68k_emit.c: the x86-64 code generator, code cache, block dispatch and run loop of the shared 68k JIT (see m68k_jit.h and README.md).
 *
 * Host register map inside translated code (enter saves rbx rbp r12-r15, plus rsi rdi on Win64):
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
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <sys/mman.h>
#include <signal.h>
#include <sys/time.h>
#include <ucontext.h>
#endif
#include "m68k_jit.h"
#include "x64_emit.h"

/* C boundaries only. Internal block and cold routine conventions are shared.
 * At entry and in nested cold routines align RSP to 16 before C calls,
 * reserving Win64's four home slots even when passing fewer arguments. */
#ifdef _WIN32
enum { ARG1 = RCX, ARG2 = RDX, ARG3 = R8, CALL_FRAME = 8 + 32 };
#else
enum { ARG1 = RDI, ARG2 = RSI, ARG3 = RDX, CALL_FRAME = 8 };
#endif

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
#define OFF_SCR(i)   ((int32_t)(offsetof(m68k_jit_state_t, scratch) + 8 * (i)))
#define OFF_SRHI     ((int32_t)offsetof(m68k_jit_state_t, sr_hi))
#define OFF_IPLPTR   ((int32_t)offsetof(m68k_jit_state_t, ipl_ptr))
#define OFF_CODEBMP  ((int32_t)offsetof(m68k_jit_state_t, code_bmp))
#define OFF_JBUF     ((int32_t)offsetof(m68k_jit_state_t, jbuf))
#define OFF_CCRLUT   ((int32_t)offsetof(m68k_jit_state_t, ccr_to_jf))
#define OFF_AHLUT    ((int32_t)offsetof(m68k_jit_state_t, ah_to_nzc))
#define POISON_VALUE 0x40000000

_Static_assert(offsetof(m68k_jit_state_t, a) == 0x20, "a");
_Static_assert(offsetof(m68k_jit_state_t, pc) == 0x40, "pc");
_Static_assert(offsetof(m68k_jit_state_t, icount) == 0x4c, "icount");
_Static_assert(offsetof(m68k_jit_state_t, host_ctx) == 0x50, "ctx");
_Static_assert(offsetof(m68k_jit_state_t, rd8) == 0x58 && offsetof(m68k_jit_state_t, wr8) == 0x70, "cb");
_Static_assert(offsetof(m68k_jit_state_t, exec_fallback_1) == 0x88, "fb");
_Static_assert(offsetof(m68k_jit_state_t, win) == 0xa0, "win");
_Static_assert(sizeof(m68k_jit_win_t) == 24, "win size");

#define BUF_BYTES     (32u << 20)
#define FLAT_JT_BYTES (64u << 20)        /* uint32_t[1<<24] flat 24-bit jump table at j->buf + BUF_BYTES */
#define COLD_BYTES    (8u << 20)
#define SLOW_BYTES    (4u << 20)
#define STUB_BYTES  (64u << 10)
#define SLACK       (256u << 10)         /* a block is never started with less than this left in either area */
#define PT_ENTRIES  4096                 /* one page table = one entry per byte offset of a 4 KB guest page (odd offsets stay unused) */
#define JT_PAGES    (1u << 20)
#define PATCH_HASH  4096

typedef struct patch { uint8_t *end; uint32_t pc; int next; } patch_t;   /* next: index into the pool (the pool is realloc'ed), -1 = end */

struct m68k_jit {
    uint8_t *buf;
    uint32_t *flat_jt;                   /* at buf + BUF_BYTES: 1<<24 uint32_t offsets from buf (0 == j->miss) */
    x64_t hot, cold, slow;               /* write pointers */
    uint8_t *hot_start, *cold_start, *slow_start;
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
#ifndef _WIN32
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
    g_prof_j = NULL;
    struct itimerval it; memset(&it, 0, sizeof it); setitimer(ITIMER_PROF, &it, NULL);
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
#endif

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
#define RC_SLOTS 7
static const int rc_host[RC_SLOTS] = { R8, R9, R10, R11, R13, R12, RBP };

typedef struct {
    x64_label Lhot;
    uint32_t  cyc;               /* deferred cycle charge when relax_slice && !entry_live (0 = already charged) */
    uint8_t   need_save;
    uint8_t   entry_live;
    uint8_t   dirty_mask;
    uint8_t   z_fix;             /* 0=none, 1=clear Z (BNE), 2=set Z (BEQ) for fused BTST+Bcc */
    uint8_t   defer_sz;          /* 0=none, else 1/2/4: compute N,V=0,C=0 from defer_hreg/defer_greg before z_fix */
    uint8_t   defer_greg;
    int8_t    defer_hreg;
} self_back_t;

typedef struct {
    x64_label Lhot;
    uint32_t  target;
    uint8_t   need_spill;
    uint8_t   dirty_mask;
    uint8_t   z_fix;             /* 0=none, 1=clear Z (BNE), 2=set Z (BEQ) for fused BTST+Bcc */
    uint8_t   defer_sz;
    uint8_t   defer_greg;
    int8_t    defer_hreg;
} hot_tramp_t;

typedef struct {
    m68k_jit_t *j;
    m68k_jit_state_t *st;
    x64_t *a;                    /* the active writer (hot unless inside a cold excursion) */
    int fl_reg, fl_mem;          /* the CCR NZVC is valid in EFLAGS / in st->flags */
    uint32_t pend;               /* cycles of the instructions retired before the current one, not yet subtracted from r15d */
    uint32_t amask;
    int m68000;
    int chk_align;               /* 1: enforce 68000 odd-address checks on flat RAM/ROM */
    int relax_slice;             /* 1: Tier 2 relaxed slice boundaries (test r15d,r15d instead of cmp S) */
    int static_cyc;              /* 1: Tier 2 static average cycles (skip runtime MUL/SHIFT/BIT/SCC deltas) */
    int fast_smc;                /* 1: Tier 2 omit inline dirty[] store probes */
    int contig_01;               /* 1: win[0] at base 0 and win[1] immediately contiguous in guest+host RAM */
    uint32_t stamp_extra;        /* the current instruction's base cost when the host's bus stamps include it (st->stamp_precharge) */
    uint32_t block_pc;
    uint32_t block_S;
    uint8_t *loop_body;          /* entry after register-cache preload, for zero-reload self-loop backedges */
    uint8_t  entry_live_nzvc;    /* NZVC bits live at block entry */
    int      rc_n;               /* number of cached guest regs (0..RC_SLOTS) */
    uint8_t  rc_uses_r12;        /* 1: slot 5 borrows R12 (j->buf); restore from OFF_JBUF on block exit */
    uint8_t  rc_uses_rbp;        /* 1: slot 6 borrows RBP (A7); saved in AREG(7), restore on block exit */
    uint8_t  rc_greg[RC_SLOTS];  /* guest reg index 0..14 (15 = A7 is permanently pinned in RBP) */
    uint8_t  rc_loaded[RC_SLOTS];
    uint8_t  rc_dirty[RC_SLOTS];
    self_back_t self_backs[16];
    int      n_self;
    hot_tramp_t tramps[32];
    int      n_tramp;
    x64_label merge_lbl[M68K_JIT_MAXINSN];
    uint8_t  merge_target[M68K_JIT_MAXINSN];
    uint8_t  merge_spill[M68K_JIT_MAXINSN];
    int8_t   bcc_merge_idx[M68K_JIT_MAXINSN];
    int      cur_idx;
    uint8_t  hoist_fixed_mask;   /* bit r (0..6): EA_IND/EA_D16 on Ar proven in win[0], aligned & non-dirty */
    uint8_t  hoist_d8ix_mask;    /* bit r (0..6): byte EA_D8IX (!idx_long, scale==0) on Ar proven in win[0] */
    uint64_t hoist_d8ix_src;     /* bit i (0..63): instruction i's EA_D8IX src (via Ar or LEA d16(Ar) alias) proven in win[0] */
    uint8_t  hoist_a7;           /* 1: all A7 stack accesses in block proven aligned non-dirty RAM in win[0] */
    int      a7_proven;          /* 1 inside stack-pure subop==2 leaf call: [RBP+a7_lo, RBP+a7_hi) proven aligned non-dirty RAM */
    int      a7_lo, a7_hi;
    uint8_t  defer_fl_sz;        /* deferred MOVE->BTST+Bcc logic-flag source (0=none, else 1/2/4) */
    uint8_t  defer_fl_greg;
} E_t;

#define DREG(n) XM(RBX, OFF_REG(n))
#define AREG(n) XM(RBX, OFF_REG(8 + (n)))
#define GREG(i) XM(RBX, OFF_REG(i))

static int rc_slot(const E_t *E, int g)
{
    for (int s = 0; s < E->rc_n; s++) if (E->rc_loaded[s] && E->rc_greg[s] == g) return s;
    return -1;
}
static int rc_hreg(const E_t *E, int g)
{
    if (g == 15) return E->rc_uses_rbp ? -1 : RBP;
    int s = rc_slot(E, g);
    return s >= 0 ? rc_host[s] : -1;
}
static void rc_mark_dirty(E_t *E, int g)
{
    if (g == 15) return;
    int s = rc_slot(E, g);
    if (s >= 0) E->rc_dirty[s] = 1;
}
static int rc_any_dirty(const E_t *E)
{
    for (int s = 0; s < E->rc_n; s++) if (E->rc_loaded[s] && E->rc_dirty[s]) return 1;
    return 0;
}
static int rc_all_loaded(const E_t *E)
{
    for (int s = 0; s < E->rc_n; s++) if (!E->rc_loaded[s]) return 0;
    return 1;
}
/* Write back dirty cached regs without clearing flags or rc state (preserves EFLAGS) */
static void rc_flush_keep(E_t *E)
{
    for (int s = 0; s < E->rc_n; s++) {
        if (E->rc_loaded[s] && E->rc_dirty[s]) {
            x_mov_mr(E->a, 4, GREG(E->rc_greg[s]), rc_host[s]);
        }
    }
}
static void rc_restore_pinned_buf(const E_t *E, x64_t *b)
{
    if (E->rc_uses_r12) x_mov_rm(b, 8, R12, XM(RBX, OFF_JBUF));
    if (E->rc_uses_rbp) x_mov_rm(b, 4, RBP, AREG(7));
}
/* Flush dirty cached regs and release all slots (before instructions that clobber R8-R10 or read st->d/a directly) */
static void rc_drop_all(E_t *E)
{
    for (int s = 0; s < E->rc_n; s++) {
        if (E->rc_loaded[s] && E->rc_dirty[s]) {
            x_mov_mr(E->a, 4, GREG(E->rc_greg[s]), rc_host[s]);
        }
        E->rc_loaded[s] = 0;
        E->rc_dirty[s] = 0;
    }
    rc_restore_pinned_buf(E, E->a);
    E->rc_uses_r12 = 0;
    E->rc_uses_rbp = 0;
}

static void reg_load(E_t *E, int sz, int dst, int g)
{
    int hr = rc_hreg(E, g);
    if (hr >= 0) { if (dst != hr) x_mov_rr(E->a, sz, dst, hr); }
    else x_mov_rm(E->a, sz, dst, GREG(g));
}
static void reg_store(E_t *E, int sz, int g, int src)
{
    int hr = rc_hreg(E, g);
    if (hr >= 0) { if (hr != src) x_mov_rr(E->a, sz, hr, src); rc_mark_dirty(E, g); }
    else x_mov_mr(E->a, sz, GREG(g), src);
}
static void reg_store_imm(E_t *E, int sz, int g, int32_t imm)
{
    int hr = rc_hreg(E, g);
    if (hr >= 0) { x_mov_ri(E->a, sz, hr, (uint32_t)imm); rc_mark_dirty(E, g); }
    else x_mov_mi(E->a, sz, GREG(g), imm);
}
static void reg_add_imm(E_t *E, int g, int32_t disp)
{
    int hr = rc_hreg(E, g);
    if (hr >= 0) { x_lea(E->a, 4, hr, XM(hr, disp)); rc_mark_dirty(E, g); }
    else x_alu_mi(E->a, X_ADD, 4, GREG(g), disp);
}
static void reg_alu_r(E_t *E, int xk, int sz, int g, int src)
{
    int hr = rc_hreg(E, g);
    if (hr >= 0) { x_alu_rr(E->a, xk, sz, hr, src); if (xk != X_CMP) rc_mark_dirty(E, g); }
    else x_alu_mr(E->a, xk, sz, GREG(g), src);
}
static void reg_alu_i(E_t *E, int xk, int sz, int g, int32_t imm)
{
    int hr = rc_hreg(E, g);
    if (hr >= 0) { x_alu_ri(E->a, xk, sz, hr, imm); if (xk != X_CMP) rc_mark_dirty(E, g); }
    else x_alu_mi(E->a, xk, sz, GREG(g), imm);
}
static void reg_unary(E_t *E, int xk, int sz, int g)
{
    int hr = rc_hreg(E, g);
    if (hr >= 0) { x_unary_r(E->a, xk, sz, hr); rc_mark_dirty(E, g); }
    else x_unary_m(E->a, xk, sz, GREG(g));
}
static void reg_test_zero(E_t *E, int sz, int g)
{
    int hr = rc_hreg(E, g);
    if (hr >= 0) x_test_rr(E->a, sz, hr, hr);
    else x_alu_mi(E->a, X_CMP, sz, GREG(g), 0);
}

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
    if (pc == E->block_pc && E->loop_body && rc_all_loaded(E)) {
        x64_t *a = E->a;
        int need_save = (E->fl_reg && !E->fl_mem);
        if (E->relax_slice) {
            if (need_save) {
                x_setcc(a, CC_O, RAX);
                x_lahf(a);
                if (E->entry_live_nzvc) x_mov_mr(a, 2, XM(RBX, OFF_FLAGS), RAX);
            }
            if ((int32_t)cyc > 0) x_alu_ri(a, X_SUB, 4, R15, (int32_t)cyc);
            else if ((int32_t)cyc < 0) x_alu_ri(a, X_ADD, 4, R15, -(int32_t)cyc);
            else x_test_rr(a, 4, R15, R15);
            x_jcc_abs(a, CC_G, E->loop_body);
        } else {
            emit_charge(E, cyc);
            if (need_save) {
                x_setcc(a, CC_O, RAX);
                x_lahf(a);
                if (E->entry_live_nzvc) x_mov_mr(a, 2, XM(RBX, OFF_FLAGS), RAX);
            }
            x_alu_ri(a, X_CMP, 4, R15, (int32_t)E->block_S);
            x_jcc_abs(a, CC_G, E->loop_body);
        }
        if (need_save && !E->entry_live_nzvc) x_mov_mr(a, 2, XM(RBX, OFF_FLAGS), RAX);
        rc_flush_keep(E);
        rc_restore_pinned_buf(E, a);
        x_mov_mi(a, 4, XM(RBX, OFF_PC), (int32_t)E->block_pc);
        x_mov_ri(a, 4, RAX, 1);
        x_jmp_abs(a, E->j->exit_common);
        return;
    }
    fl_spill(E);
    rc_flush_keep(E);
    rc_restore_pinned_buf(E, E->a);
    emit_charge(E, cyc);
    emit_goto_pc(E, pc);
}
static void emit_dispatch_inline(E_t *E)
{
    x64_t *a = E->a;
    if (E->amask == 0x00FFFFFFu) {
        /* 3-instruction 1-level flat 24-bit jump table at R12 + BUF_BYTES (0 == j->miss at R12 + 0) */
        x_mov_rm(a, 4, RCX, XMX(R12, RAX, 2, (int32_t)BUF_BYTES));
        x_alu_rr(a, X_ADD, 8, RCX, R12);
        x_jmp_r(a, RCX);
        return;
    }
    x_jmp_abs(a, E->j->dispatch);
}
static void emit_exit_dynamic(E_t *E, uint32_t cyc)      /* target pc in eax (masked) */
{
    fl_spill(E);
    rc_flush_keep(E);
    rc_restore_pinned_buf(E, E->a);
    emit_charge(E, cyc);
    emit_dispatch_inline(E);
}

/* ============================================================================================================ memory access */
enum { OP_DN, OP_AN, OP_IMM, OP_MEM, OP_CMEM, OP_FAST_RAM };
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
/* memory operand [window base + index + disp]; window 0 (RAM) is pinned in r14, windows 1/2 load base into rdx */
static x64_mem win_mem(E_t *E, int w, int index_reg, int32_t disp)
{
    if (w == 0) return XMX(R14, index_reg, 0, disp);
    x_mov_rm(E->a, 8, RDX, XM(RBX, OFF_WINPTR(w)));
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

/* call a cold memory routine: ecx = address, edx = value (writes), r11d = pending cycles; preserves r11 as well */
static void emit_cold_call(E_t *E, uint8_t *rt)
{
    x_mov_mr(E->a, 8, XM(RBX, OFF_SCR(9)), R11);
    x_mov_ri(E->a, 4, R11, E->pend + E->stamp_extra);
    x_call_abs(E->a, rt);
    x_mov_rm(E->a, 8, R11, XM(RBX, OFF_SCR(9)));
}

/* Read sz bytes at the guest address in register ar (already masked) into dst. Preserves rsi rdi r8-r10; clobbers rcx rdx and, on the cold path,
 * rax (so rax must be dead unless it is dst). */
static void order_windows(int *ws, int nw, int hint)      /* the hinted window first */
{
    for (int i = 1; hint >= 0 && i < nw; i++)
        if (ws[i] == hint) { for (int k = i; k > 0; k--) ws[k] = ws[k - 1]; ws[0] = hint; break; }
}
static void emit_read_ex(E_t *E, int sz, int ar, int dst, int hint, int sext8)
{
    const m68k_jit_state_t *st = E->st;
    x64_t *a = E->a;
    int ws[M68K_JIT_NWIN], nw = 0;
    for (int w = 0; w < M68K_JIT_NWIN; w++) if (st->win[w].size >= (uint32_t)sz) ws[nw++] = w;
    order_windows(ws, nw, hint);
    x64_label Ldone, Lslow, Lgen, Lc[M68K_JIT_NWIN + 1];
    x_label_init(&Ldone); x_label_init(&Lslow); x_label_init(&Lgen);
    for (int i = 0; i <= M68K_JIT_NWIN; i++) x_label_init(&Lc[i]);
    if (nw) {
        const m68k_jit_win_t *m0 = &st->win[ws[0]];
        int use_contig = E->contig_01 && (ws[0] == 0 || ws[0] == 1) && (!E->chk_align || sz == 1 || ws[0] == 1);
        int fused2 = (!use_contig && E->chk_align && sz == 2 && m0->base == 0 && (m0->size & (m0->size - 1)) == 0 && E->amask == 0x00FFFFFFu);
        if (use_contig) {
            uint32_t csize = st->win[0].size + st->win[1].size;
            x_alu_ri(a, X_CMP, 4, ar, (int32_t)(csize - (uint32_t)sz + 1));
            x_jcc_l(a, CC_AE, &Lslow, 0);
            if (E->chk_align && sz > 1) { x_test_ri(a, 1, ar, 1); x_jcc_l(a, CC_NE, &Lslow, 0); }
            if (sz == 1 && sext8) x_movsx_rm(a, 4, 1, dst, XMX(R14, ar, 0, 0));
            else mem_load(E, sz, dst, XMX(R14, ar, 0, 0));
        } else if (fused2) {
            uint32_t bad = (~(m0->size - 1)) | 1u; /* tests bits 31..22 AND odd bit 0 in one uop! */
            x_test_ri(a, 4, ar, (int32_t)bad);
            x_jcc_l(a, CC_NE, &Lslow, 0);
            mem_load(E, 2, dst, win_mem(E, ws[0], ar, 0));
        } else if (m0->base == 0) {
            x_alu_ri(a, X_CMP, 4, ar, (int32_t)(m0->size - (uint32_t)sz + 1));
            x_jcc_l(a, CC_AE, &Lslow, 0);
            if (E->chk_align && sz > 1) { x_test_ri(a, 1, ar, 1); x_jcc_l(a, CC_NE, &Lslow, 0); }
            if (sz == 1 && sext8) x_movsx_rm(a, 4, 1, dst, win_mem(E, ws[0], ar, 0));
            else mem_load(E, sz, dst, win_mem(E, ws[0], ar, 0));
        } else {
            x_lea(a, 4, RCX, XM(ar, -(int32_t)m0->base));
            x_alu_ri(a, X_CMP, 4, RCX, (int32_t)(m0->size - (uint32_t)sz + 1));
            x_jcc_l(a, CC_AE, &Lslow, 0);
            if (E->chk_align && sz > 1) { x_test_ri(a, 1, RCX, 1); x_jcc_l(a, CC_NE, &Lslow, 0); }
            if (sz == 1 && sext8) x_movsx_rm(a, 4, 1, dst, win_mem(E, ws[0], RCX, 0));
            else mem_load(E, sz, dst, win_mem(E, ws[0], RCX, 0));
        }
    } else {
        x_jmp_l(a, &Lslow, 0);
    }
    x_label_bind(a, &Ldone);
    x64_t *sv = cold_begin(E);
    x64_t *c = E->a;
    x_label_bind(c, &Lslow);
    x_mov_rr(c, 4, RCX, ar);
    if (E->m68000) x_alu_ri(c, X_AND, 4, RCX, (int32_t)E->amask);
    if (E->chk_align && sz > 1) { x_test_ri(c, 1, RCX, 1); x_jcc_l(c, CC_NE, &Lgen, 0); }
    for (int k = 0; k < nw; k++) {
        x_label_bind(c, &Lc[k]);
        const m68k_jit_win_t *mw = &st->win[ws[k]];
        if (mw->base) x_lea(c, 4, RDX, XM(RCX, -(int32_t)mw->base)); else x_mov_rr(c, 4, RDX, RCX);
        x_alu_ri(c, X_CMP, 4, RDX, (int32_t)(mw->size - (uint32_t)sz + 1));
        x_jcc_l(c, CC_AE, k + 1 < nw ? &Lc[k + 1] : &Lgen, 0);
        int ireg = RDX;
        if (ws[k] >= 1) { x_mov_rr(c, 4, RCX, RDX); ireg = RCX; }
        if (sz == 1 && sext8) x_movsx_rm(c, 4, 1, dst, win_mem(E, ws[k], ireg, 0));
        else mem_load(E, sz, dst, win_mem(E, ws[k], ireg, 0));
        x_jmp_l(c, &Ldone, 0);
    }
    x_label_bind(c, &Lgen);
    emit_cold_call(E, E->j->rd_rt[szidx(sz)]);
    if (sz == 1 && sext8) x_movsx_rr(c, 4, 1, dst, RAX);
    else if (dst != RAX) x_mov_rr(c, 4, dst, RAX);
    x_jmp_l(c, &Ldone, 0);
    cold_end(E, sv);
}
static void emit_read(E_t *E, int sz, int ar, int dst, int hint) { emit_read_ex(E, sz, ar, dst, hint, 0); }

/* Write the low sz bytes of vreg (rax r8-r11) to the unmasked guest address in read-only ar. */
static void emit_write(E_t *E, int sz, int ar, int vreg, int hint)
{
    const m68k_jit_state_t *st = E->st;
    x64_t *a = E->a;
    int ws[M68K_JIT_NWIN], nw = 0;
    for (int w = 0; w < M68K_JIT_NWIN; w++) if (st->win[w].size >= (uint32_t)sz && st->win[w].wr) ws[nw++] = w;
    order_windows(ws, nw, hint);
    x64_label Ldone, Lslow, Lgen, Lsmc0, Lsmc_real, Lc[M68K_JIT_NWIN + 1];
    x_label_init(&Ldone); x_label_init(&Lslow); x_label_init(&Lgen); x_label_init(&Lsmc0); x_label_init(&Lsmc_real);
    for (int i = 0; i <= M68K_JIT_NWIN; i++) x_label_init(&Lc[i]);
    if (nw) {
        const m68k_jit_win_t *m0 = &st->win[ws[0]];
        int fused2 = (E->chk_align && sz == 2 && m0->base == 0 && (m0->size & (m0->size - 1)) == 0 && E->amask == 0x00FFFFFFu);
        int idx0 = m0->base ? RCX : ar;
        if (fused2) {
            uint32_t bad = (~(m0->size - 1)) | 1u;
            x_test_ri(a, 4, ar, (int32_t)bad);
            x_jcc_l(a, CC_NE, &Lslow, 0);
        } else if (m0->base == 0) {
            x_alu_ri(a, X_CMP, 4, ar, (int32_t)(m0->size - (uint32_t)sz + 1));
            x_jcc_l(a, CC_AE, &Lslow, 0);
            if (E->chk_align && sz > 1) { x_test_ri(a, 1, ar, 1); x_jcc_l(a, CC_NE, &Lslow, 0); }
        } else {
            x_lea(a, 4, RCX, XM(ar, -(int32_t)m0->base));
            x_alu_ri(a, X_CMP, 4, RCX, (int32_t)(m0->size - (uint32_t)sz + 1));
            x_jcc_l(a, CC_AE, &Lslow, 0);
            if (E->chk_align && sz > 1) { x_test_ri(a, 1, RCX, 1); x_jcc_l(a, CC_NE, &Lslow, 0); }
        }
        if (E->j->win_has_code[ws[0]] && !E->fast_smc) {
            x_mov_rr(a, 4, RDX, idx0);
            x_shift_ri(a, X_SHR, 4, RDX, 12);
            x_alu_mi(a, X_CMP, 1, XMX(RBX, RDX, 0, OFF_DIRTY(ws[0])), 0);
            x_jcc_l(a, CC_NE, &Lsmc0, 0);
        }
        mem_store(E, sz, win_mem(E, ws[0], idx0, 0), vreg);
    } else {
        x_jmp_l(a, &Lslow, 0);
    }
    x_label_bind(a, &Ldone);
    x64_t *sv = cold_begin(E);
    x64_t *c = E->a;
    x_label_bind(c, &Lslow);
    x_mov_rr(c, 4, RCX, ar);
    if (E->m68000) x_alu_ri(c, X_AND, 4, RCX, (int32_t)E->amask);
    if (E->chk_align && sz > 1) { x_test_ri(c, 1, RCX, 1); x_jcc_l(c, CC_NE, &Lgen, 0); }
    int any_smc = 0;
    for (int k = 0; k < nw; k++) {
        x_label_bind(c, &Lc[k]);
        const m68k_jit_win_t *mw = &st->win[ws[k]];
        if (mw->base) x_lea(c, 4, RDX, XM(RCX, -(int32_t)mw->base)); else x_mov_rr(c, 4, RDX, RCX);
        x_alu_ri(c, X_CMP, 4, RDX, (int32_t)(mw->size - (uint32_t)sz + 1));
        x_jcc_l(c, CC_AE, k + 1 < nw ? &Lc[k + 1] : &Lgen, 0);
        if (E->j->win_has_code[ws[k]] && !E->fast_smc) {
            any_smc = 1;
            x_mov_rr(c, 4, RDX, RDX);
            x_shift_ri(c, X_SHR, 4, RDX, 12);
            x_alu_mi(c, X_CMP, 1, XMX(RBX, RDX, 0, OFF_DIRTY(ws[k])), 0);
            x_jcc_l(c, CC_NE, &Lsmc_real, 0);
            if (mw->base) x_lea(c, 4, RDX, XM(RCX, -(int32_t)mw->base)); else x_mov_rr(c, 4, RDX, RCX);
        }
        int ireg = RDX;
        if (ws[k] >= 1) { x_mov_rr(c, 4, RCX, RDX); ireg = RCX; }
        mem_store(E, sz, win_mem(E, ws[k], ireg, 0), vreg);
        x_jmp_l(c, &Ldone, 0);
    }
    x_label_bind(c, &Lgen);
    x_mov_rr(c, 4, RDX, vreg);
    emit_cold_call(E, E->j->wr_rt[szidx(sz)]);
    x_jmp_l(c, &Ldone, 0);
    if (nw && E->j->win_has_code[ws[0]] && !E->fast_smc) {
        any_smc = 1;
        x_label_bind(c, &Lsmc0);
        /* 2-level inline exact code_bmp check on hot-path RAM store (ar already bounds-checked! Read ar before clobbering R11!) */
        x_mov_rr(c, 4, RDX, ar);
        if (!E->m68000) x_alu_ri(c, X_AND, 4, RDX, 0x00FFFFFF);
        x_shift_ri(c, X_SHR, 4, RDX, 4);
        x_mov_mr(c, 8, XM(RBX, OFF_SCR(10)), R11);
        x_mov_rm(c, 8, R11, XM(RBX, OFF_CODEBMP));
        x_movzx_rm(c, 4, 2, RDX, XMX(R11, RDX, 0, 0));
        x_mov_rm(c, 8, R11, XM(RBX, OFF_SCR(10)));
        x_mov_rr(c, 4, RCX, ar);
        x_shift_ri(c, X_SHR, 4, RCX, 1);
        x_alu_ri(c, X_AND, 4, RCX, 7);
        x_shift_cl(c, X_SHR, 4, RDX);
        int bmask = E->m68000 ? (sz == 4 ? 3 : 1) : (sz == 1 ? 1 : sz == 2 ? 3 : 7);
        x_test_ri(c, 4, RDX, bmask);
        x_mov_rr(c, 4, RCX, ar); /* prepare RCX for Lsmc_real (mov preserves EFLAGS!) */
        x_jcc_l(c, CC_NE, &Lsmc_real, 0);
        if (st->win[ws[0]].base) x_lea(c, 4, RCX, XM(ar, -(int32_t)st->win[ws[0]].base));
        mem_store(E, sz, win_mem(E, ws[0], st->win[ws[0]].base ? RCX : ar, 0), vreg);
        x_jmp_l(c, &Ldone, 0);
    }
    if (any_smc) {
        x_label_bind(c, &Lsmc_real);
        /* RCX already holds masked address! */
        x_mov_rr(c, 4, RDX, vreg);
        emit_cold_call(E, E->j->wrsmc_rt[szidx(sz)]);
        x_jmp_l(c, &Ldone, 0);
    }
    cold_end(E, sv);
}

/* constant guest address (already masked): the window is known now, no probing */
static void emit_read_c_ex(E_t *E, int sz, uint32_t addr, int dst, int sext8)
{
    int w = win_find(E->st, addr, sz);
    if (w >= 0 && !(E->chk_align && sz > 1 && (addr & 1))) {
        if (E->contig_01 && w == 1) {
            if (sz == 1 && sext8) x_movsx_rm(E->a, 4, 1, dst, XM(R14, (int32_t)addr));
            else mem_load(E, sz, dst, XM(R14, (int32_t)addr));
            return;
        }
        if (sz == 1 && sext8) x_movsx_rm(E->a, 4, 1, dst, win_mem(E, w, -1, (int32_t)(addr - E->st->win[w].base)));
        else mem_load(E, sz, dst, win_mem(E, w, -1, (int32_t)(addr - E->st->win[w].base)));
        return;
    }
    x64_t *a = E->a;
    x_mov_ri(a, 4, RCX, addr);
    emit_cold_call(E, E->j->rd_rt[szidx(sz)]);
    if (sz == 1 && sext8) x_movsx_rr(a, 4, 1, dst, RAX);
    else if (dst != RAX) x_mov_rr(a, 4, dst, RAX);
}
static void emit_read_c(E_t *E, int sz, uint32_t addr, int dst) { emit_read_c_ex(E, sz, addr, dst, 0); }
static void emit_write_c(E_t *E, int sz, uint32_t addr, int vreg)
{
    x64_t *a = E->a;
    int w = win_find(E->st, addr, sz);
    if (w >= 0 && E->st->win[w].wr && !(E->chk_align && sz > 1 && (addr & 1))) {
        if (!E->j->win_has_code[w] || E->fast_smc) {
            mem_store(E, sz, win_mem(E, w, -1, (int32_t)(addr - E->st->win[w].base)), vreg);
            return;
        }
        x64_label Ldone, Lsmc, Lsmc_real; x_label_init(&Ldone); x_label_init(&Lsmc); x_label_init(&Lsmc_real);
        x_alu_mi(a, X_CMP, 1, XM(RBX, OFF_DIRTY(w) + (int32_t)((addr - E->st->win[w].base) >> 12)), 0);
        x_jcc_l(a, CC_NE, &Lsmc, 0);
        mem_store(E, sz, win_mem(E, w, -1, (int32_t)(addr - E->st->win[w].base)), vreg);
        x_label_bind(a, &Ldone);
        x64_t *sv = cold_begin(E);
        x64_t *c = E->a;
        x_label_bind(c, &Lsmc);
        int bmask = E->m68000 ? (sz == 4 ? 3 : 1) : (sz == 1 ? 1 : sz == 2 ? 3 : 7);
        x_mov_mr(c, 8, XM(RBX, OFF_SCR(10)), R11);
        x_mov_rm(c, 8, R11, XM(RBX, OFF_CODEBMP));
        x_test_mi(c, 2, XM(R11, (int32_t)((addr & 0x00FFFFFFu) >> 4)), (int32_t)(bmask << ((addr >> 1) & 7)));
        x_mov_rm(c, 8, R11, XM(RBX, OFF_SCR(10)));
        x_jcc_l(c, CC_NE, &Lsmc_real, 0);
        mem_store(E, sz, win_mem(E, w, -1, (int32_t)(addr - E->st->win[w].base)), vreg);
        x_jmp_l(c, &Ldone, 0);
        x_label_bind(c, &Lsmc_real);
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
    case EA_IND: {
        int hr = rc_hreg(E, 8 + ea->reg);
        if (for_access == 1 && ((ea->reg < 7 && (E->hoist_fixed_mask & (1u << ea->reg))) || (ea->reg == 7 && E->hoist_a7))) {
            if (hr >= 0) { o->kind = OP_FAST_RAM; o->reg = hr; o->imm = 0; return; }
            x_mov_rm(a, 4, ar, AREG(ea->reg));
            o->kind = OP_FAST_RAM; o->reg = ar; o->imm = 0; return;
        }
        if (for_access && hr >= 0) {
            o->kind = OP_MEM; o->reg = hr;
            o->hint = win_find(E->st, E->st->a[ea->reg] & E->amask, 1);
            return;
        }
        reg_load(E, 4, ar, 8 + ea->reg);
        break;
    }
    case EA_PI: {
        int inc = (int)szinc((uint32_t)sz, ea->reg);
        if (for_access == 1 && ea->reg == 7 && (E->hoist_a7 || (E->a7_proven && 0 >= E->a7_lo && sz <= E->a7_hi))) {
            x_lea(a, 4, RBP, XM(RBP, inc));
            if (E->a7_proven) { E->a7_lo -= inc; E->a7_hi -= inc; }
            o->kind = OP_FAST_RAM; o->reg = RBP; o->imm = -inc;
            return;
        }
        reg_load(E, 4, ar, 8 + ea->reg);
        reg_add_imm(E, 8 + ea->reg, inc);
        if (ea->reg == 7 && E->a7_proven) { E->a7_lo -= inc; E->a7_hi -= inc; }
        break;
    }
    case EA_PD: {
        int inc = (int)szinc((uint32_t)sz, ea->reg);
        if (for_access == 1 && ea->reg == 7 && (E->hoist_a7 || E->a7_proven)) {
            x_lea(a, 4, RBP, XM(RBP, -inc));
            if (E->a7_proven) { E->a7_lo += inc; E->a7_hi += inc; }
            if (E->hoist_a7 || (0 >= E->a7_lo && sz <= E->a7_hi)) {
                o->kind = OP_FAST_RAM; o->reg = RBP; o->imm = 0;
                return;
            }
            x_mov_rr(a, 4, ar, RBP);
            break;
        }
        reg_add_imm(E, 8 + ea->reg, -inc);
        reg_load(E, 4, ar, 8 + ea->reg);
        break;
    }
    case EA_D16: {
        int hr = rc_hreg(E, 8 + ea->reg);
        if (for_access == 1 && ((ea->reg < 7 && (E->hoist_fixed_mask & (1u << ea->reg))) || (ea->reg == 7 && E->hoist_a7))) {
            if (hr >= 0) { o->kind = OP_FAST_RAM; o->reg = hr; o->imm = ea->disp; return; }
            x_mov_rm(a, 4, ar, AREG(ea->reg));
            o->kind = OP_FAST_RAM; o->reg = ar; o->imm = ea->disp; return;
        }
        if (hr >= 0) {
            if (ea->disp) x_lea(a, 4, ar, XM(hr, ea->disp)); else x_mov_rr(a, 4, ar, hr);
        } else {
            x_mov_rm(a, 4, ar, AREG(ea->reg));
            if (ea->disp) x_lea(a, 4, ar, XM(ar, ea->disp));
        }
        break;
    }
    case EA_D8IX: {
        int hrb = rc_hreg(E, 8 + ea->reg);
        int hri = rc_hreg(E, ea->idx);
        if (hri >= 0 && ea->idx_long) {
            if (hrb >= 0) {
                x_lea(a, 4, ar, XMX(hrb, hri, ea->scale, ea->disp));
            } else {
                x_mov_rm(a, 4, ar, AREG(ea->reg));
                x_lea(a, 4, ar, XMX(ar, hri, ea->scale, ea->disp));
            }
        } else {
            if (hri >= 0) {
                if (ea->idx_long) x_mov_rr(a, 4, RDX, hri); else x_movsx_rr(a, 4, 2, RDX, hri);
            } else {
                if (ea->idx_long) x_mov_rm(a, 4, RDX, GREG(ea->idx)); else x_movsx_rm(a, 4, 2, RDX, GREG(ea->idx));
            }
            if (hrb >= 0) {
                x_lea(a, 4, ar, XMX(hrb, RDX, ea->scale, ea->disp));
            } else {
                x_mov_rm(a, 4, ar, AREG(ea->reg));
                x_lea(a, 4, ar, XMX(ar, RDX, ea->scale, ea->disp));
            }
        }
        if (for_access == 1 && (sz == 1 || !E->chk_align) &&
            ((!ea->idx_long && ea->scale == 0 && ea->reg < 7 && (E->hoist_d8ix_mask & (1u << ea->reg))) ||
             (ar == RSI && (E->hoist_d8ix_src & (1ULL << E->cur_idx))))) {
            o->kind = OP_FAST_RAM; o->reg = ar; o->imm = 0;
            return;
        }
        break;
    }
    case EA_PCIX: {
        int hri = rc_hreg(E, ea->idx);
        x_mov_ri(a, 4, ar, (uint32_t)ea->disp);
        if (hri >= 0 && ea->idx_long) {
            x_lea(a, 4, ar, XMX(ar, hri, ea->scale, 0));
        } else {
            if (hri >= 0) {
                if (ea->idx_long) x_mov_rr(a, 4, RDX, hri); else x_movsx_rr(a, 4, 2, RDX, hri);
            } else {
                if (ea->idx_long) x_mov_rm(a, 4, RDX, GREG(ea->idx)); else x_movsx_rm(a, 4, 2, RDX, GREG(ea->idx));
            }
            x_lea(a, 4, ar, XMX(ar, RDX, ea->scale, 0));
        }
        break;
    }
    default: break;
    }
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
    case OP_DN: reg_load(E, sz, dst, o->reg); break;
    case OP_AN: reg_load(E, sz, dst, 8 + o->reg); break;
    case OP_IMM: x_mov_ri(a, 4, dst, (uint32_t)o->imm); break;
    case OP_MEM: emit_read(E, sz, o->reg, dst, o->hint); break;
    case OP_FAST_RAM: mem_load(E, sz, dst, XMX(R14, o->reg, 0, o->imm)); break;
    default: emit_read_c(E, sz, o->addr, dst); break;
    }
}
static void write_opnd(E_t *E, const opnd_t *o, int sz, int src)
{
    switch (o->kind) {
    case OP_DN: reg_store(E, sz, o->reg, src); break;
    case OP_AN: reg_store(E, 4, 8 + o->reg, src); break;
    case OP_MEM: emit_write(E, sz, o->reg, src, o->hint); break;
    case OP_FAST_RAM: mem_store(E, sz, XMX(R14, o->reg, 0, o->imm), src); break;
    case OP_CMEM: emit_write_c(E, sz, o->addr, src); break;
    default: break;
    }
}

/* push a 32-bit value (in vreg: rax r8-r11 r13) on A7 (pinned in rbp) */
static void emit_push32(E_t *E, int vreg)
{
    x_lea(E->a, 4, RBP, XM(RBP, -4));
    if (E->hoist_a7) { mem_store(E, 4, XMX(R14, RBP, 0, 0), vreg); return; }
    emit_write(E, 4, RBP, vreg, win_find(E->st, E->st->a[7] & E->amask, 1));
}
static void emit_push32_imm(E_t *E, uint32_t v)
{
    x_mov_ri(E->a, 4, RAX, v);
    emit_push32(E, RAX);
}
static void emit_push16(E_t *E, int vreg)
{
    x_lea(E->a, 4, RBP, XM(RBP, -2));
    if (E->hoist_a7) { mem_store(E, 2, XMX(R14, RBP, 0, 0), vreg); return; }
    emit_write(E, 2, RBP, vreg, win_find(E->st, E->st->a[7] & E->amask, 1));
}
/* pop a 32-bit value into eax */
static void emit_pop32(E_t *E)
{
    if (E->hoist_a7) {
        mem_load(E, 4, RAX, XMX(R14, RBP, 0, 0));
        x_lea(E->a, 4, RBP, XM(RBP, 4));
        return;
    }
    emit_read(E, 4, RBP, RAX, win_find(E->st, E->st->a[7] & E->amask, 1));
    x_lea(E->a, 4, RBP, XM(RBP, 4));
}

/* Stack-pure inlined BSR/JSR (subop == 2): if RBP is aligned RAM with headroom `in->imm` and not on a dirty code page,
 * stores return PC and falls through into the inlined callee (proving [R14+RBP] == ret_pc for the matching RTS);
 * otherwise finishes the push via wrsmc_rt and exits to the callee block! */
static void emit_push32_bsr_pure(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    const m68k_jit_win_t *w0 = &E->st->win[0];
    const uint32_t pad = in->imm;
    if (E->hoist_a7) {
        x_mov_ri(a, 4, RAX, in->next_pc);
        x_lea(a, 4, RBP, XM(RBP, -4));
        mem_store(E, 4, XMX(R14, RBP, 0, 0), RAX);
        E->a7_proven = 1;
        E->a7_lo = -(int)pad;
        E->a7_hi = 4;
        return;
    }
    fl_clobbered(E);
    x_mov_ri(a, 4, RAX, in->next_pc);
    x_lea(a, 4, RBP, XM(RBP, -4));
    x64_label Lslow; x_label_init(&Lslow);
    if (pad == 0) {
        x_alu_ri(a, X_CMP, 4, RBP, (int32_t)(w0->size - 3));
        x_jcc_l(a, CC_AE, &Lslow, 0);
    } else {
        x_lea(a, 4, RCX, XM(RBP, -(int32_t)pad));
        x_alu_ri(a, X_CMP, 4, RCX, (int32_t)(w0->size - 3 - pad));
        x_jcc_l(a, CC_AE, &Lslow, 0);
    }
    if (E->chk_align) {
        x_test_ri(a, 1, RBP, 1);
        x_jcc_l(a, CC_NE, &Lslow, 0);
    }
    if (E->j->win_has_code[0] && !E->fast_smc) {
        x_mov_rr(a, 4, RDX, RBP);
        x_shift_ri(a, X_SHR, 4, RDX, 12);
        x_alu_mi(a, X_CMP, 1, XMX(RBX, RDX, 0, OFF_DIRTY(0)), 0);
        x_jcc_l(a, CC_NE, &Lslow, 0);
        if (pad > 0) {
            x_lea(a, 4, RDX, XM(RBP, -(int32_t)pad));
            x_shift_ri(a, X_SHR, 4, RDX, 12);
            x_alu_mi(a, X_CMP, 1, XMX(RBX, RDX, 0, OFF_DIRTY(0)), 0);
            x_jcc_l(a, CC_NE, &Lslow, 0);
        }
    }
    mem_store(E, 4, win_mem(E, 0, RBP, 0), RAX);
    E->a7_proven = 1;
    E->a7_lo = -(int)pad;
    E->a7_hi = 4;
    x64_t *sv = cold_begin(E);
    x64_t *c = E->a;
    x_label_bind(c, &Lslow);
    x_mov_rr(c, 4, RCX, RBP);
    if (E->m68000) x_alu_ri(c, X_AND, 4, RCX, (int32_t)E->amask);
    x_mov_rr(c, 4, RDX, RAX);
    emit_cold_call(E, E->j->wrsmc_rt[2]);
    rc_flush_keep(E);
    rc_restore_pinned_buf(E, c);
    emit_charge(E, E->pend + in->base_cycles);
    emit_goto_pc(E, in->target);
    cold_end(E, sv);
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
    resolve(E, &in->dst, sz, RDI, 1, &d);
    if (d.kind == OP_DN) {
        if (simm) {
            reg_alu_i(E, xk, sz, d.reg, s.imm);
        } else if ((s.kind == OP_DN || s.kind == OP_AN) && rc_hreg(E, (s.kind == OP_AN ? 8 : 0) + s.reg) >= 0) {
            reg_alu_r(E, xk, sz, d.reg, rc_hreg(E, (s.kind == OP_AN ? 8 : 0) + s.reg));
        } else {
            read_opnd(E, &s, sz, RAX);
            reg_alu_r(E, xk, sz, d.reg, RAX);
        }
        fl_after_write(E);
    } else {
        const int keep = xk != X_CMP;
        const int flags = (in->need_nzvc || in->need_x);
        int hrs = (!simm && (s.kind == OP_DN || s.kind == OP_AN)) ? rc_hreg(E, (s.kind == OP_AN ? 8 : 0) + s.reg) : -1;
        read_opnd(E, &d, sz, RAX);
        if (keep && flags) x_mov_mr(a, 4, XM(RBX, OFF_SCR(11)), RAX);
#define SRC_OP_MEMDST(dstreg) do { \
            if (simm) x_alu_ri(a, xk, sz, (dstreg), s.imm); \
            else if (hrs >= 0) x_alu_rr(a, xk, sz, (dstreg), hrs); \
            else x_alu_rm(a, xk, sz, (dstreg), GREG((s.kind == OP_AN ? 8 : 0) + s.reg)); \
        } while (0)
        SRC_OP_MEMDST(RAX);
        if (keep) {
            write_opnd(E, &d, sz, RAX);
            if (flags) {
                x_mov_rm(a, 4, RDX, XM(RBX, OFF_SCR(11)));
                SRC_OP_MEMDST(RDX);
                fl_after_write(E);
            } else fl_dead(E);
        } else fl_after_write(E);
#undef SRC_OP_MEMDST
    }
    if (xk == X_ADD || xk == X_SUB) emit_flagx(E, in);
}

static void emit_logic_flags(E_t *E, int sz, int reg, const m68k_ir_insn_t *in)   /* N Z from the value in reg, V = C = 0 */
{
    if (in->need_nzvc) { x_test_rr(E->a, sz, reg, reg); fl_after_write(E); } else fl_dead(E);
}

static void emit_move_ext(E_t *E, const m68k_ir_insn_t *mv, const m68k_ir_insn_t *ex)
{
    x64_t *a = E->a;
    opnd_t s;
    const int dreg = mv->dst.reg;
    const int hrd = rc_hreg(E, dreg);
    resolve(E, &mv->src, mv->sz, RSI, 1, &s);
    if ((s.kind == OP_DN || s.kind == OP_AN) && rc_hreg(E, (s.kind == OP_AN ? 8 : 0) + s.reg) >= 0) {
        int hrs = rc_hreg(E, (s.kind == OP_AN ? 8 : 0) + s.reg);
        if (ex->sz == 4 && hrd >= 0) {
            x_movsx_rr(a, 4, mv->sz, hrd, hrs);
            rc_mark_dirty(E, dreg);
            emit_logic_flags(E, 4, hrd, ex);
            return;
        }
        x_movsx_rr(a, 4, mv->sz, RAX, hrs);
        reg_store(E, ex->sz, dreg, RAX);
        emit_logic_flags(E, ex->sz, RAX, ex);
        return;
    }
    if (mv->sz == 1 && (s.kind == OP_MEM || s.kind == OP_CMEM || s.kind == OP_FAST_RAM)) {
        if (s.kind == OP_FAST_RAM && (ex->sz == 2 || ex->sz == 4) && hrd >= 0) {
            x_movsx_rm(a, ex->sz, 1, hrd, XMX(R14, s.reg, 0, s.imm));
            rc_mark_dirty(E, dreg);
            emit_logic_flags(E, ex->sz, hrd, ex);
            return;
        }
        if (s.kind == OP_FAST_RAM) x_movsx_rm(a, 4, 1, RAX, XMX(R14, s.reg, 0, s.imm));
        else if (s.kind == OP_MEM) emit_read_ex(E, 1, s.reg, RAX, s.hint, 1);
        else emit_read_c_ex(E, 1, s.addr, RAX, 1);
        reg_store(E, ex->sz, dreg, RAX);
        emit_logic_flags(E, ex->sz, RAX, ex);
        return;
    }
    read_opnd(E, &s, mv->sz, RAX);
    if (ex->sz == 4 && hrd >= 0) {
        x_movsx_rr(a, 4, mv->sz, hrd, RAX);
        rc_mark_dirty(E, dreg);
        emit_logic_flags(E, 4, hrd, ex);
        return;
    }
    x_movsx_rr(a, 4, mv->sz, RAX, RAX);
    reg_store(E, ex->sz, dreg, RAX);
    emit_logic_flags(E, ex->sz, RAX, ex);
}

static void emit_move_flags(E_t *E, int sz, int reg, const m68k_ir_insn_t *in, int defer)
{
    if (defer) {
        E->defer_fl_sz = (uint8_t)sz;
        E->defer_fl_greg = (uint8_t)in->dst.reg;
        fl_dead(E);
        return;
    }
    emit_logic_flags(E, sz, reg, in);
}

static void emit_move(E_t *E, const m68k_ir_insn_t *in, int defer_flags)
{
    const int sz = in->sz;
    opnd_t s, d;
    resolve(E, &in->src, sz, RSI, 1, &s);
    if (in->dst.mode == EA_DN) {
        int hrd = rc_hreg(E, in->dst.reg);
        if (s.kind == OP_IMM) {
            if (hrd >= 0) {
                if (sz == 4 && s.imm == 0 && !defer_flags) { x_xor_zero(E->a, hrd); rc_mark_dirty(E, in->dst.reg); if (in->need_nzvc) fl_after_write(E); else fl_dead(E); return; }
                x_mov_ri(E->a, sz, hrd, (uint32_t)s.imm);
                rc_mark_dirty(E, in->dst.reg);
                emit_move_flags(E, sz, hrd, in, defer_flags);
                return;
            }
        } else if (s.kind == OP_DN || s.kind == OP_AN) {
            int hrs = rc_hreg(E, (s.kind == OP_AN ? 8 : 0) + s.reg);
            if (hrs >= 0 && hrd >= 0) {
                if (hrd != hrs) x_mov_rr(E->a, sz, hrd, hrs);
                rc_mark_dirty(E, in->dst.reg);
                emit_move_flags(E, sz, hrd, in, defer_flags);
                return;
            }
        } else if (sz == 4 && hrd >= 0) {
            read_opnd(E, &s, 4, hrd);
            rc_mark_dirty(E, in->dst.reg);
            emit_move_flags(E, 4, hrd, in, defer_flags);
            return;
        } else if (s.kind == OP_FAST_RAM && hrd >= 0) {
            if (sz == 1) x_mov_rm(E->a, 1, hrd, XMX(R14, s.reg, 0, s.imm));
            else mem_load(E, sz, hrd, XMX(R14, s.reg, 0, s.imm));
            rc_mark_dirty(E, in->dst.reg);
            emit_move_flags(E, sz, hrd, in, defer_flags);
            return;
        }
    }
    if ((s.kind == OP_DN || s.kind == OP_AN) && in->dst.mode != EA_DN && in->dst.mode != EA_AN) {
        int g = (s.kind == OP_AN ? 8 : 0) + s.reg;
        int hrs = rc_hreg(E, g);
        int clobbers_src = (s.kind == OP_AN && (in->dst.mode == EA_PI || in->dst.mode == EA_PD) && in->dst.reg == s.reg);
        if (hrs >= 0 && !clobbers_src) {
            resolve(E, &in->dst, sz, RDI, 1, &d);
            write_opnd(E, &d, sz, hrs);
            emit_logic_flags(E, sz, hrs, in);
            return;
        }
    }
    read_opnd(E, &s, sz, RAX);
    resolve(E, &in->dst, sz, RDI, 1, &d);
    write_opnd(E, &d, sz, RAX);
    emit_move_flags(E, sz, RAX, in, defer_flags);
}

static void emit_movea(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    opnd_t s;
    const int dreg = 8 + in->dst.reg;
    const int hrd = rc_hreg(E, dreg);
    /* Fast EFLAGS-preserving check: reg, imm, hoisted/proven RAM, or in-window aligned constant address never clobbers EFLAGS */
    int keeps_fl = (in->src.mode == EA_DN || in->src.mode == EA_AN || in->src.mode == EA_IMM);
    if (in->src.mode == EA_ABS) {
        uint32_t addr = (uint32_t)in->src.disp & E->amask;
        if (win_find(E->st, addr, in->sz) >= 0 && !(E->chk_align && (addr & 1))) keeps_fl = 1;
    } else if ((in->src.mode == EA_IND || in->src.mode == EA_D16) && ((in->src.reg < 7 && (E->hoist_fixed_mask & (1u << in->src.reg))) || (in->src.reg == 7 && E->hoist_a7))) {
        keeps_fl = 1;
    } else if (in->src.mode == EA_PI && in->src.reg == 7 && (E->hoist_a7 || (E->a7_proven && 0 >= E->a7_lo && in->sz <= E->a7_hi))) {
        keeps_fl = 1;
    }
    if (!keeps_fl) { if (in->live_nzvc) fl_clobbered(E); else fl_dead(E); }
    resolve(E, &in->src, in->sz, RSI, 1, &s);
    if (in->sz == 4 && hrd >= 0) {
        read_opnd(E, &s, 4, hrd);
        rc_mark_dirty(E, dreg);
        return;
    }
    read_opnd(E, &s, in->sz, RAX);
    if (in->sz == 2) x_movsx_rr(a, 4, 2, RAX, RAX);
    reg_store(E, 4, dreg, RAX);
}

static void emit_moveq(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    int hr = rc_hreg(E, in->dst.reg);
    if (hr >= 0) {
        if (in->src.disp == 0) {
            x_xor_zero(a, hr);
            rc_mark_dirty(E, in->dst.reg);
            if (in->need_nzvc) fl_after_write(E); else fl_dead(E);
            return;
        }
        x_mov_ri(a, 4, hr, (uint32_t)in->src.disp);
        rc_mark_dirty(E, in->dst.reg);
        emit_logic_flags(E, 4, hr, in);
        return;
    }
    x_mov_mi(a, 4, DREG(in->dst.reg), in->src.disp);
    if (in->need_nzvc) { x_mov_ri(a, 4, RAX, (uint32_t)in->src.disp); x_test_rr(a, 4, RAX, RAX); fl_after_write(E); } else fl_dead(E);
}

static void emit_adda(E_t *E, const m68k_ir_insn_t *in)           /* ADDA SUBA CMPA */
{
    x64_t *a = E->a;
    opnd_t s;
    const int cmp = in->op == IR_CMPA;
    const int dreg = 8 + in->dst.reg;
    const int hrd = rc_hreg(E, dreg);
    const int k = in->op == IR_ADDA ? X_ADD : in->op == IR_SUBA ? X_SUB : X_CMP;
    /* EFLAGS-preserving LEA fast paths when dst is cached */
    if (!cmp && hrd >= 0 && in->src.mode == EA_IMM) {
        int32_t imm = in->sz == 2 ? (int32_t)(int16_t)in->src.disp : in->src.disp;
        if (k == X_SUB) imm = -imm;
        if (imm) x_lea(a, 4, hrd, XM(hrd, imm));
        rc_mark_dirty(E, dreg);
        return;
    }
    if (k == X_ADD && hrd >= 0 && (in->src.mode == EA_DN || in->src.mode == EA_AN)) {
        int sg = (in->src.mode == EA_AN ? 8 : 0) + in->src.reg;
        int hrs = rc_hreg(E, sg);
        if (in->sz == 4 && hrs >= 0) {
            x_lea(a, 4, hrd, XMX(hrd, hrs, 0, 0));
        } else {
            if (in->sz == 2) {
                if (hrs >= 0) x_movsx_rr(a, 4, 2, RAX, hrs); else x_movsx_rm(a, 4, 2, RAX, GREG(sg));
            } else {
                x_mov_rm(a, 4, RAX, GREG(sg));
            }
            x_lea(a, 4, hrd, XMX(hrd, RAX, 0, 0));
        }
        rc_mark_dirty(E, dreg);
        return;
    }
    if (!cmp) { if (in->live_nzvc) fl_clobbered(E); else fl_dead(E); }
    resolve(E, &in->src, in->sz, RSI, 1, &s);
    if (s.kind == OP_IMM) {
        int32_t imm = in->sz == 2 ? (int32_t)(int16_t)s.imm : s.imm;
        reg_alu_i(E, k, 4, dreg, imm);
    } else {
        read_opnd(E, &s, in->sz, RAX);
        if (in->sz == 2) x_movsx_rr(a, 4, 2, RAX, RAX);
        reg_alu_r(E, k, 4, dreg, RAX);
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
        if (d.kind == OP_DN) reg_test_zero(E, sz, d.reg);
        else { read_opnd(E, &d, sz, RAX); x_test_rr(a, sz, RAX, RAX); }
        fl_after_write(E);
        return;
    case IR_CLR:
        if (d.kind == OP_DN) {
            int hr = rc_hreg(E, d.reg);
            if (hr >= 0 && sz == 4) {
                x_xor_zero(a, hr);
                rc_mark_dirty(E, d.reg);
                if (in->need_nzvc) fl_after_write(E); else fl_dead(E);
                return;
            }
            reg_store_imm(E, sz, d.reg, 0);
        } else { x_xor_zero(a, RAX); write_opnd(E, &d, sz, RAX); }
        if (in->need_nzvc) { x_xor_zero(a, RAX); fl_after_write(E); } else fl_dead(E);
        return;
    case IR_NEG:
        if (d.kind == OP_DN) { reg_unary(E, X_NEG, sz, d.reg); fl_after_write(E); }
        else {
            const int flags = in->need_nzvc || in->need_x;
            read_opnd(E, &d, sz, RAX);
            if (flags) x_mov_mr(a, 4, XM(RBX, OFF_SCR(11)), RAX);
            x_unary_r(a, X_NEG, sz, RAX);
            write_opnd(E, &d, sz, RAX);
            if (flags) { x_mov_rm(a, 4, RDX, XM(RBX, OFF_SCR(11))); x_unary_r(a, X_NEG, sz, RDX); fl_after_write(E); } else fl_dead(E);
        }
        emit_flagx(E, in);
        return;
    default:                                                       /* NOT */
        if (d.kind == OP_DN) {
            reg_unary(E, X_NOT, sz, d.reg);
            if (in->need_nzvc) { reg_test_zero(E, sz, d.reg); fl_after_write(E); } else fl_dead(E);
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
    int hr = rc_hreg(E, r);
    if (in->op == IR_SWAP) {
        if (hr >= 0) {
            x_shift_ri(a, X_ROL, 4, hr, 16);
            rc_mark_dirty(E, r);
            emit_logic_flags(E, 4, hr, in);
        } else {
            x_mov_rm(a, 4, RAX, DREG(r));
            x_shift_ri(a, X_ROL, 4, RAX, 16);
            x_mov_mr(a, 4, DREG(r), RAX);
            emit_logic_flags(E, 4, RAX, in);
        }
    } else if (in->sz == 2) {
        if (hr >= 0) {
            x_movsx_rr(a, 4, 1, RAX, hr);
            x_mov_rr(a, 2, hr, RAX);
            rc_mark_dirty(E, r);
            emit_logic_flags(E, 2, RAX, in);
        } else {
            x_movsx_rm(a, 4, 1, RAX, DREG(r));
            x_mov_mr(a, 2, DREG(r), RAX);
            emit_logic_flags(E, 2, RAX, in);
        }
    } else {
        if (hr >= 0) {
            x_movsx_rr(a, 4, 2, hr, hr);
            rc_mark_dirty(E, r);
            emit_logic_flags(E, 4, hr, in);
        } else {
            x_movsx_rm(a, 4, 2, RAX, DREG(r));
            x_mov_mr(a, 4, DREG(r), RAX);
            emit_logic_flags(E, 4, RAX, in);
        }
    }
}

static void emit_exg(E_t *E, const m68k_ir_insn_t *in)
{
    const int r1 = (in->src.mode == EA_AN ? 8 : 0) + in->src.reg, r2 = (in->dst.mode == EA_AN ? 8 : 0) + in->dst.reg;
    if (r1 == r2) return;
    reg_load(E, 4, RAX, r1);
    reg_load(E, 4, RDX, r2);
    reg_store(E, 4, r1, RDX);
    reg_store(E, 4, r2, RAX);
}

static void emit_lea_pea(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    opnd_t s;
    /* IR_LEA only uses mov/movsx/lea (for_access=0), so it never clobbers EFLAGS! */
    if (in->op == IR_PEA) { if (in->live_nzvc) fl_clobbered(E); else fl_dead(E); }
    resolve(E, &in->src, 4, RSI, 0, &s);
    if (in->op == IR_LEA) {
        if (s.kind == OP_CMEM) reg_store_imm(E, 4, 8 + in->dst.reg, (int32_t)s.addr);
        else reg_store(E, 4, 8 + in->dst.reg, RSI);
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
    rc_drop_all(E);
    resolve(E, &in->dst, in->sz, RDI, 1, &d);
    read_opnd(E, &d, in->sz, R8);
    /* helper(st, desc, value, count): the call clobbers the caller-saved registers, so the memory address waits in the state's scratch area */
    if (d.kind == OP_MEM || d.kind == OP_FAST_RAM) x_mov_mr(a, 8, XM(RBX, OFF_SCR(8)), RDI);
    if (regcount) {
        x_mov_rm(a, 4, RCX, GREG(in->src.reg));
        x_alu_ri(a, X_AND, 4, RCX, 63);
        if (!E->static_cyc) {
            x_imul_rri(a, 4, R9, RCX, E->st->cyc_shift);    /* the dynamic cycles: count * cyc_shift (a translation-time count is part of pend) */
            x_alu_rr(a, X_SUB, 4, R15, R9);
        }
    } else x_mov_ri(a, 4, RCX, (uint32_t)in->src.disp);
#ifdef _WIN32
    x_mov_rr(a, 4, R9, RCX);       /* value already in R8; move count before replacing RCX */
#else
    x_mov_rr(a, 4, RDX, R8);
#endif
    x_mov_rr(a, 8, ARG1, RBX);
    x_mov_ri(a, 4, ARG2, desc);
    x_mov_ri(a, 8, RAX, (uint64_t)(uintptr_t)jit_shift_helper);
    x_call_r(a, RAX);
    if (d.kind == OP_MEM || d.kind == OP_FAST_RAM) x_mov_rm(a, 8, RDI, XM(RBX, OFF_SCR(8)));
    write_opnd(E, &d, in->sz, RAX);
    E->fl_reg = 0; E->fl_mem = 1;                       /* the helper wrote the CCR into the state */
    *extra_cyc = (regcount && E->static_cyc) ? (uint32_t)(3 * E->st->cyc_shift)
               : (regcount || in->dst.mode != EA_DN) ? 0
               : (uint32_t)in->src.disp * (uint32_t)E->st->cyc_shift;   /* the memory form (count 1) has no per-bit cycles */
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
    const int need_nzvc = in->need_nzvc != 0;
    const int need_x = (kind != SH_RO) && (in->need_x != 0);
    int hr = rc_hreg(E, in->dst.reg);
    int vreg = hr >= 0 ? hr : RAX;
    if (hr < 0) x_mov_rm(a, sz, RAX, DREG(in->dst.reg));
    x_shift_ri(a, k, sz, vreg, n);
    if (need_nzvc) {
        x_setcc(a, CC_B, RCX);                      /* the carry, before anything else touches EFLAGS */
        if (hr >= 0) rc_mark_dirty(E, in->dst.reg);
        else x_mov_mr(a, sz, DREG(in->dst.reg), RAX);
        x_test_rr(a, sz, vreg, vreg);
        x_lahf(a);
        x_mov_m_ah(a, XM(RBX, OFF_FLAGS + 1));            /* N and Z (bits 15 and 14), C = 0 for now */
        x_alu_mr(a, X_OR, 1, XM(RBX, OFF_FLAGS + 1), RCX);   /* C: bit 8 */
        x_mov_mi(a, 1, XM(RBX, OFF_FLAGS), 0);            /* V = 0 */
        if (need_x) x_mov_mr(a, 1, XM(RBX, OFF_X), RCX);
        E->fl_reg = 0; E->fl_mem = 1;
    } else {
        if (need_x) x_setcc_m(a, CC_B, XM(RBX, OFF_X));
        if (hr >= 0) rc_mark_dirty(E, in->dst.reg);
        else x_mov_mr(a, sz, DREG(in->dst.reg), RAX);
        fl_dead(E);
    }
    *extra_cyc = (uint32_t)n * (uint32_t)E->st->cyc_shift;
}

/* TAS (byte): the old byte is read once (r9), bit 7 is set and written back once (r8); the flags come last, from the old byte: `test r9b,r9b`
 * gives N Z and clears V and C, X is not touched. */
static void emit_tas(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    opnd_t d;
    rc_drop_all(E);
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
    if (op != 0 && !mem && s.kind == OP_DN && E->st->cyc_bitdn_hi && !E->static_cyc) {      /* BCHG/BCLR/BSET Dn,Dn: more cycles for a bit number >= 16 */
        reg_load(E, 4, RAX, s.reg);
        x_shift_ri(a, X_SHR, 4, RAX, 4);
        x_alu_ri(a, X_AND, 4, RAX, 1);
        x_imul_rri(a, 4, RAX, RAX, E->st->cyc_bitdn_hi);
        x_alu_rr(a, X_SUB, 4, R15, RAX);
    }
    if (op == 0 && !mem && !in->need_nzvc) return;
    int bt_op = op == 0 ? X_BT : op == 1 ? X_BTC : op == 2 ? X_BTR : X_BTS;
    if (!mem) {
        int hr = rc_hreg(E, d.reg);
        int vreg = hr >= 0 ? hr : RAX;
        if (hr < 0) x_mov_rm(a, 4, RAX, DREG(d.reg));
        if (s.kind == OP_IMM) {
            x_bt_ri(a, bt_op, 4, vreg, s.imm & 31);
        } else {
            reg_load(E, 4, RDX, s.reg);
            x_bt_rr(a, bt_op, 4, vreg, RDX);
        }
        if (in->need_nzvc) x_setcc(a, CC_AE, RCX);           /* Z = !bit */
        if (op != 0) {
            if (hr >= 0) rc_mark_dirty(E, d.reg);
            else x_mov_mr(a, 4, DREG(d.reg), RAX);
        }
    } else {
        read_opnd(E, &d, 1, RAX);
        if (s.kind == OP_IMM) {
            x_bt_ri(a, bt_op, 4, RAX, s.imm & 7);
        } else {
            reg_load(E, 4, RDX, s.reg);
            x_alu_ri(a, X_AND, 4, RDX, 7);
            x_bt_rr(a, bt_op, 4, RAX, RDX);
        }
        if (in->need_nzvc) x_setcc(a, CC_AE, RCX);           /* Z = !bit */
        if (op != 0) {
            if (in->need_nzvc) x_mov_mr(a, 1, XM(RBX, OFF_SCR(11)), RCX);
            write_opnd(E, &d, 1, RAX);
            if (in->need_nzvc) x_mov_rm(a, 1, RCX, XM(RBX, OFF_SCR(11)));
        }
    }
    if (in->need_nzvc) {
        x_shift_ri(a, X_SHL, 1, RCX, 6);
        x_alu_mi(a, X_AND, 1, XM(RBX, OFF_FLAGS + 1), (int32_t)(int8_t)0xBF);
        x_alu_mr(a, X_OR, 1, XM(RBX, OFF_FLAGS + 1), RCX);
    }
    if (in->live_nzvc) { E->fl_reg = 0; E->fl_mem = 1; } else fl_dead(E);
}

static void emit_bit_bcc(E_t *E, const m68k_ir_insn_t *bt, const m68k_ir_insn_t *bcc)
{
    x64_t *a = E->a;
    uint8_t dsz = E->defer_fl_sz;
    uint8_t dgreg = E->defer_fl_greg;
    int8_t dhreg = dsz ? (int8_t)rc_hreg(E, dgreg) : -1;
    E->defer_fl_sz = 0;
    if (!dsz) fl_spill(E); /* preserve incoming N, V, C in st->flags for taken target */
    if (bt->dst.mode == EA_DN) {
        int hr = rc_hreg(E, bt->dst.reg);
        uint32_t mask = 1u << (bt->src.disp & 31);
        if (hr >= 0) x_test_ri(a, 4, hr, (int32_t)mask);
        else x_test_mi(a, 4, DREG(bt->dst.reg), (int32_t)mask);
    } else {
        opnd_t d;
        resolve(E, &bt->dst, 1, RDI, 1, &d);
        read_opnd(E, &d, 1, RAX);
        x_test_ri(a, 1, RAX, (int32_t)(1u << (bt->src.disp & 7)));
    }
    uint8_t zfix = (bcc->cc == 6) ? 1 : 2; /* 6=BNE (taken=>Z=0), 7=BEQ (taken=>Z=1) */
    if (bcc->target == E->block_pc && E->loop_body && rc_all_loaded(E) && E->n_self < 16) {
        self_back_t *sb = &E->self_backs[E->n_self++];
        x_label_init(&sb->Lhot);
        sb->need_save = 0;
        sb->entry_live = E->entry_live_nzvc;
        sb->dirty_mask = 0;
        for (int s = 0; s < E->rc_n; s++) if (E->rc_loaded[s] && E->rc_dirty[s]) sb->dirty_mask |= (uint8_t)(1u << s);
        if (E->relax_slice && !E->entry_live_nzvc) {
            sb->cyc = E->pend + bt->base_cycles + bcc->base_cycles;
            sb->z_fix = 0;
            sb->defer_sz = 0;
            x_jcc_l(a, cc_x86[bcc->cc], &sb->Lhot, 0);
            E->fl_reg = 0; E->fl_mem = 0;
            E->pend += bt->base_cycles + bcc->alt_cycles;
            return;
        }
        emit_charge(E, E->pend + bt->base_cycles + bcc->base_cycles);
        sb->cyc = 0;
        sb->z_fix = zfix;
        sb->defer_sz = dsz;
        sb->defer_greg = dgreg;
        sb->defer_hreg = dhreg;
        x_jcc_l(a, cc_x86[bcc->cc], &sb->Lhot, 0);
    } else if (!dsz && E->bcc_merge_idx[E->cur_idx + 1] >= 0 && !E->merge_spill[E->bcc_merge_idx[E->cur_idx + 1]]) {
        emit_charge(E, E->pend + bt->base_cycles + bcc->base_cycles);
        x_jcc_l(a, cc_x86[bcc->cc], &E->merge_lbl[E->bcc_merge_idx[E->cur_idx + 1]], 0);
    } else if (E->n_tramp < 32) {
        emit_charge(E, E->pend + bt->base_cycles + bcc->base_cycles);
        hot_tramp_t *ht = &E->tramps[E->n_tramp++];
        x_label_init(&ht->Lhot);
        ht->target = bcc->target;
        ht->need_spill = 0;
        ht->dirty_mask = 0;
        for (int s = 0; s < E->rc_n; s++) if (E->rc_loaded[s] && E->rc_dirty[s]) ht->dirty_mask |= (uint8_t)(1u << s);
        ht->z_fix = zfix;
        ht->defer_sz = dsz;
        ht->defer_greg = dgreg;
        ht->defer_hreg = dhreg;
        x_jcc_l(a, cc_x86[bcc->cc], &ht->Lhot, 0);
    } else {
        emit_charge(E, E->pend + bt->base_cycles + bcc->base_cycles);
        x64_t *sv = cold_begin(E);
        uint8_t *taken = E->a->p;
        if (dsz) {
            if (dhreg >= 0) x_test_rr(E->a, dsz, dhreg, dhreg);
            else x_alu_mi(E->a, X_CMP, dsz, DREG(dgreg), 0);
            emit_spill_raw(E->a);
        }
        if (zfix == 1) x_alu_mi(E->a, X_AND, 1, XM(RBX, OFF_FLAGS + 1), (int32_t)(int8_t)0xBF);
        else x_alu_mi(E->a, X_OR, 1, XM(RBX, OFF_FLAGS + 1), 0x40);
        rc_flush_keep(E);
        rc_restore_pinned_buf(E, E->a);
        emit_goto_pc(E, bcc->target);
        cold_end(E, sv);
        x_jcc_abs(a, cc_x86[bcc->cc], taken);
    }
    E->fl_reg = 0; E->fl_mem = 0;
    E->pend = (uint32_t)((int32_t)bcc->alt_cycles - (int32_t)bcc->base_cycles);
}

static void emit_mul(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    opnd_t s;
    const int sg = in->subop;
    resolve(E, &in->src, 2, RSI, 1, &s);
    read_opnd(E, &s, 2, RAX);
    if (E->st->cyc_mul_data) {                           /* 68000: MULU +2 per one bit of the source word, MULS +2 per bit transition of (source << 1) */
        if (E->static_cyc) {
            E->pend += 6; /* calibrated average for 68000 small-integer multiplies */
        } else {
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
    }
    int hrd = rc_hreg(E, in->dst.reg);
    if (sg) {
        x_movsx_rr(a, 4, 2, RAX, RAX);
        if (hrd >= 0) x_movsx_rr(a, 4, 2, RDX, hrd); else x_movsx_rm(a, 4, 2, RDX, DREG(in->dst.reg));
    } else {
        x_movzx_rr(a, 4, 2, RAX, RAX);
        if (hrd >= 0) x_movzx_rr(a, 4, 2, RDX, hrd); else x_movzx_rm(a, 4, 2, RDX, DREG(in->dst.reg));
    }
    x_imul_rr(a, 4, RAX, RDX);
    reg_store(E, 4, in->dst.reg, RAX);
    emit_logic_flags(E, 4, RAX, in);
}

static void emit_movem(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    const int sz = in->sz, tomem = in->subop == 0;
    const uint32_t list = in->imm & 0xffff;
    const int nregs = __builtin_popcount(list);
    opnd_t o;
    if (in->live_nzvc) fl_clobbered(E); else fl_dead(E);
    const m68k_ea_t *ea = tomem ? &in->dst : &in->src;
    const int hint = ea->mode == EA_PD || ea->mode == EA_PI || ea->mode == EA_IND || ea->mode == EA_D16 || ea->mode == EA_D8IX ? win_find(E->st, E->st->a[ea->reg] & E->amask, 1) : -1;

    /* Fast hoisted-check RAM bulk path for -(An) stores and (An)+ loads when nregs >= 2 (preserves register cache!) */
    const m68k_jit_win_t *w0 = &E->st->win[0];
    if (nregs >= 2 && E->m68000 && w0->base == 0 && w0->size >= 0x1000 && (!tomem || w0->wr) &&
        ((tomem && ea->mode == EA_PD) || (!tomem && ea->mode == EA_PI))) {
        const uint32_t bytes = (uint32_t)nregs * (uint32_t)sz;
        if (ea->reg == 7 && E->hoist_a7) {
            if (tomem) {
                x_lea(a, 4, RBP, XM(RBP, -(int32_t)bytes));
                int32_t off = (int32_t)bytes;
                for (int i = 0; i < 16; i++) {
                    if (!(list & (1u << i))) continue;
                    off -= sz;
                    int g = 15 - i;
                    int hr = rc_hreg(E, g);
                    if (hr >= 0) {
                        mem_store(E, sz, XMX(R14, RBP, 0, off), hr);
                    } else {
                        x_mov_rm(a, 4, RAX, GREG(g));
                        mem_store(E, sz, XMX(R14, RBP, 0, off), RAX);
                    }
                }
            } else {
                int32_t off = 0;
                for (int i = 0; i < 16; i++) {
                    if (!(list & (1u << i))) continue;
                    int hr = rc_hreg(E, i);
                    if (hr >= 0 && sz == 4) {
                        mem_load(E, 4, hr, XMX(R14, RBP, 0, off));
                        rc_mark_dirty(E, i);
                    } else {
                        mem_load(E, sz, RAX, XMX(R14, RBP, 0, off));
                        if (sz == 2) x_movsx_rr(a, 4, 2, RAX, RAX);
                        reg_store(E, 4, i, RAX);
                    }
                    off += sz;
                }
                x_lea(a, 4, RBP, XM(RBP, (int32_t)bytes));
            }
            return;
        }
        x64_label Ldone, Lslow;
        x_label_init(&Ldone); x_label_init(&Lslow);
        reg_load(E, 4, RDI, 8 + ea->reg);
        if (tomem) {
            x_alu_ri(a, X_SUB, 4, RDI, (int32_t)bytes);
            x_jcc_l(a, CC_B, &Lslow, 0);
        }
        if (E->chk_align) {
            x_test_ri(a, 1, RDI, 1);
            x_jcc_l(a, CC_NE, &Lslow, 0);
        }
        x_alu_ri(a, X_CMP, 4, RDI, (int32_t)(w0->size - bytes + 1));
        x_jcc_l(a, CC_AE, &Lslow, 0);
        if (tomem && E->j->win_has_code[0] && !E->fast_smc) {
            x_mov_rr(a, 4, RDX, RDI);
            x_shift_ri(a, X_SHR, 4, RDX, 12);
            x_alu_mi(a, X_CMP, 1, XMX(RBX, RDX, 0, OFF_DIRTY(0)), 0);
            x_jcc_l(a, CC_NE, &Lslow, 0);
            x_lea(a, 4, RDX, XM(RDI, (int32_t)(bytes - 1)));
            x_shift_ri(a, X_SHR, 4, RDX, 12);
            x_alu_mi(a, X_CMP, 1, XMX(RBX, RDX, 0, OFF_DIRTY(0)), 0);
            x_jcc_l(a, CC_NE, &Lslow, 0);
        }
        if (tomem) {
            int32_t off = (int32_t)bytes;
            for (int i = 0; i < 16; i++) {
                if (!(list & (1u << i))) continue;
                off -= sz;
                int g = 15 - i;
                int hr = rc_hreg(E, g);
                if (hr >= 0) {
                    mem_store(E, sz, XMX(R14, RDI, 0, off), hr);
                } else {
                    x_mov_rm(a, 4, RAX, GREG(g));
                    mem_store(E, sz, XMX(R14, RDI, 0, off), RAX);
                }
            }
            reg_add_imm(E, 8 + ea->reg, -(int32_t)bytes);
        } else {
            int32_t off = 0;
            for (int i = 0; i < 16; i++) {
                if (!(list & (1u << i))) continue;
                int hr = rc_hreg(E, i);
                if (hr >= 0 && sz == 4) {
                    mem_load(E, 4, hr, XMX(R14, RDI, 0, off));
                    rc_mark_dirty(E, i);
                } else {
                    mem_load(E, sz, RAX, XMX(R14, RDI, 0, off));
                    if (sz == 2) x_movsx_rr(a, 4, 2, RAX, RAX);
                    reg_store(E, 4, i, RAX);
                }
                off += sz;
            }
            reg_add_imm(E, 8 + ea->reg, (int32_t)bytes);
        }
        x_label_bind(a, &Ldone);
        /* Cold per-register fallback (odd addr, wraps RAM, or hits a dirty code page): call cold memory routines directly (no nested cold_begin!) */
        x64_t *sv = cold_begin(E);
        x64_t *c = E->a;
        x_label_bind(c, &Lslow);
        reg_load(E, 4, RSI, 8 + ea->reg);
        if (tomem) {
            for (int i = 0; i < 16; i++) {
                if (!(list & (1u << i))) continue;
                x_lea(c, 4, RSI, XM(RSI, -sz));
                x_mov_rr(c, 4, RCX, RSI); x_alu_ri(c, X_AND, 4, RCX, (int32_t)E->amask);
                reg_load(E, 4, RDX, 15 - i);
                emit_cold_call(E, E->j->wrsmc_rt[szidx(sz)]);
            }
            reg_store(E, 4, 8 + ea->reg, RSI);
        } else {
            for (int i = 0; i < 16; i++) {
                if (!(list & (1u << i))) continue;
                x_mov_rr(c, 4, RCX, RSI); x_alu_ri(c, X_AND, 4, RCX, (int32_t)E->amask);
                emit_cold_call(E, E->j->rd_rt[szidx(sz)]);
                if (sz == 2) x_movsx_rr(c, 4, 2, RAX, RAX);
                reg_store(E, 4, i, RAX);
                x_lea(c, 4, RSI, XM(RSI, sz));
            }
            reg_store(E, 4, 8 + ea->reg, RSI);
        }
        x_jmp_l(c, &Ldone, 0);
        cold_end(E, sv);
        return;
    }
    if (ea->mode == EA_PD) {                                         /* -(An): descending, bit 0 = A7; An is written after the stores */
        reg_load(E, 4, RSI, 8 + ea->reg);
        for (int i = 0; i < 16; i++) {
            if (!(list & (1u << i))) continue;
            x_lea(a, 4, RSI, XM(RSI, -sz));
            reg_load(E, 4, RAX, 15 - i);
            emit_write(E, sz, RSI, RAX, hint);
        }
        reg_store(E, 4, 8 + ea->reg, RSI);
        return;
    }
    if (ea->mode == EA_PI) {
        reg_load(E, 4, RSI, 8 + ea->reg);
    } else {
        resolve(E, ea, sz, RSI, 2, &o);
        if (o.kind == OP_CMEM) x_mov_ri(a, 4, RSI, o.addr);
        else if (o.kind == OP_MEM && o.reg != RSI) x_mov_rr(a, 4, RSI, o.reg);
    }
    for (int i = 0; i < 16; i++) {
        if (!(list & (1u << i))) continue;
        if (tomem) {
            reg_load(E, 4, RAX, i);
            emit_write(E, sz, RSI, RAX, hint);
        } else {
            emit_read(E, sz, RSI, RAX, hint);
            if (sz == 2) x_movsx_rr(a, 4, 2, RAX, RAX);
            reg_store(E, 4, i, RAX);
        }
        x_lea(a, 4, RSI, XM(RSI, sz));
    }
    if (ea->mode == EA_PI) {
        reg_store(E, 4, 8 + ea->reg, RSI);
    }
}

static void emit_link_unlk(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    const int r = in->src.reg;
    if (in->live_nzvc) fl_clobbered(E); else fl_dead(E);
    if (in->op == IR_LINK) {
        reg_load(E, 4, RAX, 8 + r);
        emit_push32(E, RAX);
        if (r != 7) reg_store(E, 4, 8 + r, RBP);
        if (in->dst.disp) x_lea(a, 4, RBP, XM(RBP, in->dst.disp));
    } else {
        if (r != 7) reg_load(E, 4, RBP, 8 + r);
        emit_pop32(E);
        reg_store(E, 4, 8 + r, RAX);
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
        reg_store(E, 1, in->dst.reg, RAX);
        const int32_t dx = (int32_t)in->alt_cycles - (int32_t)in->base_cycles;     /* the interpreter charges alt instead of base when a register Scc is true */
        if (cond && dx) {
            if (E->static_cyc) {
                E->pend += (uint32_t)(dx / 2);
            } else {
                x_movzx_rr(a, 4, 1, RAX, RAX);                                          /* 0 or 0xff */
                x_alu_ri(a, X_AND, 4, RAX, 1);
                x_imul_rri(a, 4, RAX, RAX, dx);
                x_alu_rr(a, X_SUB, 4, R15, RAX);
            }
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
    int mj = E->bcc_merge_idx[E->cur_idx];
    if (mj >= 0) {
        /* Intra-block forward diamond merge: skip directly to merge_lbl[mj] in hot code! */
        if (E->merge_spill[mj]) fl_spill(E);
        emit_charge(E, E->pend + in->base_cycles);
        x_jcc_l(E->a, cc_x86[in->cc], &E->merge_lbl[mj], 0);
        if (!in->live_nzvc && !E->fl_mem) { E->fl_reg = 0; E->fl_mem = 0; }
        E->pend = (uint32_t)((int32_t)in->alt_cycles - (int32_t)in->base_cycles);
        return;
    }
    if (in->target == E->block_pc && E->loop_body && rc_all_loaded(E) && E->n_self < 16) {
        /* Self-loop backedge emitted in hot area at end of block (same L1i/iTLB page!) */
        self_back_t *sb = &E->self_backs[E->n_self++];
        x_label_init(&sb->Lhot);
        sb->entry_live = E->entry_live_nzvc;
        sb->dirty_mask = 0;
        for (int s = 0; s < E->rc_n; s++) if (E->rc_loaded[s] && E->rc_dirty[s]) sb->dirty_mask |= (uint8_t)(1u << s);
        sb->z_fix = 0;
        sb->defer_sz = 0;
        if (E->relax_slice && !E->entry_live_nzvc) {
            /* Zero lea on fallthrough, zero seto/lahf on backedge, macro-fused sub+jg in Lhot! */
            sb->cyc = E->pend + in->base_cycles;
            sb->need_save = 0;
            x_jcc_l(E->a, cc_x86[in->cc], &sb->Lhot, 0);
            if (!in->live_nzvc && !E->fl_mem) { E->fl_reg = 0; E->fl_mem = 0; }
            E->pend += in->alt_cycles;
            return;
        }
        emit_charge(E, E->pend + in->base_cycles);
        sb->cyc = 0;
        sb->need_save = (uint8_t)(!E->fl_mem);
        x_jcc_l(E->a, cc_x86[in->cc], &sb->Lhot, 0);
        if (!in->live_nzvc && !E->fl_mem) { E->fl_reg = 0; E->fl_mem = 0; }
        E->pend = (uint32_t)((int32_t)in->alt_cycles - (int32_t)in->base_cycles);
        return;
    }
    int has_dirty = rc_any_dirty(E);
    if (has_dirty || E->rc_uses_r12 || E->rc_uses_rbp || (!in->live_nzvc && !E->fl_mem)) {
        /* Keep cached regs live & skip fallthrough flag spill; flush on hot end-of-block trampoline! */
        emit_charge(E, E->pend + in->base_cycles);
        if (E->n_tramp < 32) {
            hot_tramp_t *ht = &E->tramps[E->n_tramp++];
            x_label_init(&ht->Lhot);
            ht->target = in->target;
            ht->need_spill = (uint8_t)(!E->fl_mem);
            ht->dirty_mask = 0;
            for (int s = 0; s < E->rc_n; s++) if (E->rc_loaded[s] && E->rc_dirty[s]) ht->dirty_mask |= (uint8_t)(1u << s);
            ht->z_fix = 0;
            ht->defer_sz = 0;
            x_jcc_l(E->a, cc_x86[in->cc], &ht->Lhot, 0);
        } else {
            x64_t *sv = cold_begin(E);
            uint8_t *taken = E->a->p;
            rc_flush_keep(E);
            rc_restore_pinned_buf(E, E->a);
            if (!E->fl_mem) emit_spill_raw(E->a);
            emit_goto_pc(E, in->target);
            cold_end(E, sv);
            x_jcc_abs(E->a, cc_x86[in->cc], taken);
        }
        if (!in->live_nzvc && !E->fl_mem) { E->fl_reg = 0; E->fl_mem = 0; }
        E->pend = (uint32_t)((int32_t)in->alt_cycles - (int32_t)in->base_cycles);
        return;
    }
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
    x64_label Lcond, Lexp;
    x_label_init(&Lcond); x_label_init(&Lexp);
    if (cc != 1) {                                       /* condition true: fall out to the next instruction, counter untouched */
        if (cc == 0) { emit_exit_const(E, in->next_pc, E->pend + in->alt_cycles); return; }
        fl_need(E); fl_spill(E);
        x_jcc_l(a, cc_x86[cc], &Lcond, 0);
    } else fl_spill(E);
    reg_alu_i(E, X_SUB, 2, in->dst.reg, 1);              /* CF set when the counter was 0 (it wraps to 0xffff: expired) */
    x_jcc_l(a, CC_B, &Lexp, 0);                          /* expired (rare): jump forward; fall through into hot loop backedge! */
    if (in->target == E->block_pc && E->loop_body && rc_all_loaded(E)) {
        uint32_t dcyc = E->pend + in->base_cycles + (uint32_t)st->cyc_dbcc_noexp;
        if (E->relax_slice) {
            if ((int32_t)dcyc > 0) x_alu_ri(a, X_SUB, 4, R15, (int32_t)dcyc);
            else if ((int32_t)dcyc < 0) x_alu_ri(a, X_ADD, 4, R15, -(int32_t)dcyc);
            else x_test_rr(a, 4, R15, R15);
            x_jcc_abs(a, CC_G, E->loop_body);
        } else {
            emit_charge(E, dcyc);
            x_alu_ri(a, X_CMP, 4, R15, (int32_t)E->block_S);
            x_jcc_abs(a, CC_G, E->loop_body);
        }
        x64_t *sv = cold_begin(E);
        uint8_t *Ltail = E->a->p;
        rc_flush_keep(E);
        rc_restore_pinned_buf(E, E->a);
        x_mov_mi(E->a, 4, XM(RBX, OFF_PC), (int32_t)E->block_pc);
        x_mov_ri(E->a, 4, RAX, 1);
        x_jmp_abs(E->a, E->j->exit_common);
        cold_end(E, sv);
        x_jmp_abs(a, Ltail);
    } else {
        emit_charge(E, E->pend + in->base_cycles + (uint32_t)st->cyc_dbcc_noexp);
        rc_flush_keep(E);
        rc_restore_pinned_buf(E, a);
        emit_goto_pc(E, in->target);
    }
    x_label_bind(a, &Lexp);
    E->fl_reg = 0; E->fl_mem = 1;
    emit_exit_const(E, in->next_pc, E->pend + in->base_cycles + (uint32_t)st->cyc_dbcc_exp);
    if (cc != 1) {
        x_label_bind(a, &Lcond);
        rc_flush_keep(E);
        rc_restore_pinned_buf(E, a);
        emit_charge(E, E->pend + in->alt_cycles);
        emit_goto_pc(E, in->next_pc);
    }
}

/* compute a JMP/JSR target into eax (the EA of a control mode); returns 1 if constant (target in in->target) */
static int emit_target(E_t *E, const m68k_ir_insn_t *in)
{
    opnd_t s;
    resolve(E, &in->src, 4, RAX, 0, &s);
    if (s.kind == OP_CMEM) return 1;
    if (E->m68000) x_alu_ri(E->a, X_AND, 4, RAX, (int32_t)E->amask);
    return 0;
}

static void emit_fallback(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    fl_spill(E);
    rc_drop_all(E);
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
    x_mov_mr(a, 4, AREG(7), RBP);
    x_mov_rm(a, 8, ARG1, XM(RBX, OFF_CTX));
    x_mov_rr(a, 8, ARG2, RBX);
    x_call_m(a, XM(RBX, OFF_FALLBACK));
    x_mov_rm(a, 4, RBP, AREG(7));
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

/* ---- 68000 fast Supervisor system instructions (A-line, SR/CCR ops, RTE) ---- */
static uint8_t *emit_cold_fb(E_t *E, const m68k_ir_insn_t *in)
{
    uint32_t sv_pend = E->pend;
    int sv_fr = E->fl_reg, sv_fm = E->fl_mem;
    x64_t *sv = cold_begin(E);
    uint8_t *fb = E->a->p;
    emit_fallback(E, in);
    cold_end(E, sv);
    E->pend = sv_pend; E->fl_reg = sv_fr; E->fl_mem = sv_fm;
    return fb;
}

static void emit_load_ccr(E_t *E, int dst)
{
    x64_t *a = E->a;
    x_movzx_rm(a, 4, 1, RAX, XM(RBX, OFF_FLAGS + 1));
    x_movzx_rm(a, 4, 1, RAX, XMX(RBX, RAX, 0, OFF_AHLUT));
    x_movzx_rm(a, 4, 1, RDX, XM(RBX, OFF_FLAGS));
    x_lea(a, 4, RAX, XMX(RAX, RDX, 1, 0));
    x_mov_rm(a, 4, RDX, XM(RBX, OFF_X));
    x_shift_ri(a, X_SHL, 4, RDX, 4);
    x_alu_rr(a, X_OR, 4, RAX, RDX);
    if (dst != RAX) x_mov_rr(a, 4, dst, RAX);
}

static void emit_load_sr(E_t *E, int dst)
{
    emit_load_ccr(E, dst);
    x_alu_rm(E->a, X_OR, 4, dst, XM(RBX, OFF_SRHI));
}

static void emit_store_ccr(E_t *E, int src) /* src != RAX */
{
    x64_t *a = E->a;
    x_mov_rr(a, 4, RAX, src);
    x_alu_ri(a, X_AND, 4, RAX, 15);
    x_movzx_rm(a, 4, 2, RAX, XMX(RBX, RAX, 1, OFF_CCRLUT));
    x_mov_mr(a, 4, XM(RBX, OFF_FLAGS), RAX);
    x_mov_rr(a, 4, RAX, src);
    x_shift_ri(a, X_SHR, 4, RAX, 4);
    x_alu_ri(a, X_AND, 4, RAX, 1);
    x_mov_mr(a, 4, XM(RBX, OFF_X), RAX);
    E->fl_reg = 0; E->fl_mem = 1;
}

static void emit_check_ipl_exit(E_t *E, int new_sr_reg, int const_imask, uint32_t next_pc, int dyn_pc_reg, uint32_t cyc)
{
    x64_t *a = E->a;
    x_mov_rm(a, 8, RCX, XM(RBX, OFF_IPLPTR));
    x_movzx_rm(a, 4, 1, RCX, XM(RCX, 0));
    x64_t *sv = cold_begin(E);
    uint8_t *Lirq = E->a->p;
    emit_charge(E, cyc);
    if (dyn_pc_reg >= 0) x_mov_mr(E->a, 4, XM(RBX, OFF_PC), dyn_pc_reg);
    else x_mov_mi(E->a, 4, XM(RBX, OFF_PC), (int32_t)next_pc);
    x_mov_ri(E->a, 4, RAX, 2);
    x_jmp_abs(E->a, E->j->exit_common);
    cold_end(E, sv);
    if (const_imask == 7) {
        x_alu_ri(a, X_CMP, 4, RCX, 7);
        x_jcc_abs(a, CC_E, Lirq);
    } else {
        x_mov_rr(a, 4, RDX, new_sr_reg);
        x_shift_ri(a, X_SHR, 4, RDX, 8);
        x_alu_ri(a, X_AND, 4, RDX, 7);
        x_alu_rr(a, X_CMP, 4, RCX, RDX);
        x_jcc_abs(a, CC_A, Lirq);
        x_alu_ri(a, X_CMP, 4, RCX, 7);
        x_jcc_abs(a, CC_E, Lirq);
    }
}

static void emit_linea(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    const m68k_jit_win_t *w0 = &E->st->win[0];
    fl_spill(E);
    rc_drop_all(E);
    uint8_t *fb = emit_cold_fb(E, in);
    x_test_mi(a, 1, XM(RBX, OFF_SRHI + 1), 0x20);
    x_jcc_abs(a, CC_E, fb);
    emit_load_sr(E, R9);
    if (E->hoist_a7) {
        x_lea(a, 4, RBP, XM(RBP, -6));
        x_mov_ri(a, 4, RCX, in->pc);
        mem_store(E, 2, XMX(R14, RBP, 0, 0), R9);
        mem_store(E, 4, XMX(R14, RBP, 0, 2), RCX);
    } else if (E->m68000 && w0->base == 0 && w0->wr && w0->size >= 0x1000) {
        /* Combined 6-byte exception frame push: single bounds/align check! */
        x64_label Ldone, Lslow; x_label_init(&Ldone); x_label_init(&Lslow);
        x_lea(a, 4, RBP, XM(RBP, -6));
        x_alu_ri(a, X_CMP, 4, RBP, (int32_t)(w0->size - 5));
        x_jcc_l(a, CC_AE, &Lslow, 0);
        if (E->chk_align) {
            x_test_ri(a, 1, RBP, 1);
            x_jcc_l(a, CC_NE, &Lslow, 0);
        }
        if (E->j->win_has_code[0] && !E->fast_smc) {
            x_mov_rr(a, 4, RDX, RBP);
            x_shift_ri(a, X_SHR, 4, RDX, 12);
            x_alu_mi(a, X_CMP, 1, XMX(RBX, RDX, 0, OFF_DIRTY(0)), 0);
            x_jcc_l(a, CC_NE, &Lslow, 0);
            x_lea(a, 4, RDX, XM(RBP, 2));
            x_shift_ri(a, X_SHR, 4, RDX, 12);
            x_alu_mi(a, X_CMP, 1, XMX(RBX, RDX, 0, OFF_DIRTY(0)), 0);
            x_jcc_l(a, CC_NE, &Lslow, 0);
        }
        x_mov_ri(a, 4, RCX, in->pc);
        mem_store(E, 2, XMX(R14, RBP, 0, 0), R9);
        mem_store(E, 4, XMX(R14, RBP, 0, 2), RCX);
        x_label_bind(a, &Ldone);
        x64_t *sv = cold_begin(E);
        x64_t *c = E->a;
        x_label_bind(c, &Lslow);
        x_lea(c, 4, RCX, XM(RBP, 2));
        x_alu_ri(c, X_AND, 4, RCX, (int32_t)E->amask);
        x_mov_ri(c, 4, RDX, in->pc);
        emit_cold_call(E, E->j->wrsmc_rt[2]);
        x_mov_rr(c, 4, RCX, RBP);
        x_alu_ri(c, X_AND, 4, RCX, (int32_t)E->amask);
        x_mov_rr(c, 4, RDX, R9);
        emit_cold_call(E, E->j->wrsmc_rt[1]);
        x_jmp_l(c, &Ldone, 0);
        cold_end(E, sv);
    } else {
        emit_push32_imm(E, in->pc);
        emit_push16(E, R9);
    }
    emit_read_c(E, 4, 0x28u, RAX);
    if (E->m68000) x_alu_ri(a, X_AND, 4, RAX, (int32_t)E->amask);
    E->fl_reg = 0; E->fl_mem = 1;
    emit_charge(E, E->pend + in->base_cycles);
    uint32_t hint_pc = 0;
    if (win_has(E->st, 0, 0x28u, 4)) {
        const uint8_t *p = E->st->win[0].ptr + (0x28u - E->st->win[0].base);
        hint_pc = (((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3]) & E->amask;
    }
    if (hint_pc && !(hint_pc & 1)) {
        x_alu_ri(a, X_CMP, 4, RAX, (int32_t)hint_pc);
        emit_jcc_pc(E, CC_E, hint_pc);
    }
    emit_dispatch_inline(E);
}

static void emit_move_from_sr(E_t *E, const m68k_ir_insn_t *in)
{
    opnd_t d;
    fl_spill(E);
    rc_drop_all(E);
    emit_load_sr(E, R8);
    resolve(E, &in->dst, 2, RDI, 1, &d);
    write_opnd(E, &d, 2, R8);
    E->fl_reg = 0; E->fl_mem = 1;
}

static void emit_ccr_op(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    if (in->subop == 0 && in->src.mode == EA_IMM) {
        uint32_t c = (uint32_t)in->src.disp;
        uint32_t jf = ((c & 1) ? M68K_JF_C : 0) | ((c & 2) ? M68K_JF_V : 0)
                    | ((c & 4) ? M68K_JF_Z : 0) | ((c & 8) ? M68K_JF_N : 0);
        x_mov_mi(a, 4, XM(RBX, OFF_FLAGS), (int32_t)jf);
        x_mov_mi(a, 4, XM(RBX, OFF_X), (int32_t)((c >> 4) & 1));
        E->fl_reg = 0; E->fl_mem = 1;
        return;
    }
    if (in->subop == 0) {
        opnd_t s;
        resolve(E, &in->src, 2, RSI, 1, &s);
        read_opnd(E, &s, 2, RAX);
    } else {
        fl_spill(E);
        emit_load_ccr(E, RAX);
        int xk = in->subop == 1 ? X_OR : in->subop == 2 ? X_AND : X_XOR;
        x_alu_ri(a, xk, 4, RAX, in->src.disp & 0x1f);
    }
    x_mov_rr(a, 4, RDX, RAX);
    x_alu_ri(a, X_AND, 4, RDX, 15);
    x_movzx_rm(a, 4, 2, RDX, XMX(RBX, RDX, 1, OFF_CCRLUT));
    x_mov_mr(a, 4, XM(RBX, OFF_FLAGS), RDX);
    x_shift_ri(a, X_SHR, 4, RAX, 4);
    x_alu_ri(a, X_AND, 4, RAX, 1);
    x_mov_mr(a, 4, XM(RBX, OFF_X), RAX);
    E->fl_reg = 0; E->fl_mem = 1;
}

static void emit_sr_op(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    fl_spill(E);
    rc_drop_all(E);
    uint8_t *fb = emit_cold_fb(E, in);
    x_test_mi(a, 1, XM(RBX, OFF_SRHI + 1), 0x20);
    x_jcc_abs(a, CC_E, fb);
    if (in->subop == 1 && ((uint32_t)in->src.disp & 0xA01Fu) == 0) {
        /* Common fast path: ORI.W #0x0700, SR (does not touch T1, S, or CCR) */
        uint32_t mask = (uint32_t)in->src.disp & 0x0700u;
        if (mask) x_alu_mi(a, X_OR, 4, XM(RBX, OFF_SRHI), (int32_t)mask);
        E->fl_reg = 0; E->fl_mem = 1;
        if (mask == 0x0700u) {
            emit_check_ipl_exit(E, -1, 7, in->next_pc, -1, E->pend + in->base_cycles);
        } else {
            x_mov_rm(a, 4, R8, XM(RBX, OFF_SRHI));
            emit_check_ipl_exit(E, R8, -1, in->next_pc, -1, E->pend + in->base_cycles);
        }
        return;
    }
    int deferred_inc = 0, deferred_reg = 0;
    if (in->subop == 0) {
        if (in->src.mode == EA_PI || in->src.mode == EA_PD) {
            deferred_reg = in->src.reg;
            deferred_inc = in->src.mode == EA_PI ? 2 : -2;
            if (deferred_reg == 7 && E->hoist_a7) {
                mem_load(E, 2, R8, XMX(R14, RBP, 0, deferred_inc < 0 ? -2 : 0));
                x_movzx_rr(a, 4, 2, R8, R8);
            } else {
                int hint = win_find(E->st, E->st->a[deferred_reg] & E->amask, 1);
                if (deferred_reg == 7) x_mov_rr(a, 4, RSI, RBP); else x_mov_rm(a, 4, RSI, AREG(deferred_reg));
                if (deferred_inc < 0) x_lea(a, 4, RSI, XM(RSI, -2));
                emit_read(E, 2, RSI, R8, hint);
                x_movzx_rr(a, 4, 2, R8, R8);
            }
        } else {
            opnd_t s;
            resolve(E, &in->src, 2, RSI, 1, &s);
            read_opnd(E, &s, 2, R8);
            x_movzx_rr(a, 4, 2, R8, R8);
        }
    } else {
        emit_load_sr(E, R8);
        int xk = in->subop == 1 ? X_OR : in->subop == 2 ? X_AND : X_XOR;
        x_alu_ri(a, xk, 4, R8, in->src.disp & 0xffff);
    }
    x_mov_rr(a, 4, RAX, R8);
    x_alu_ri(a, X_AND, 4, RAX, 0xA000);
    x_alu_ri(a, X_CMP, 4, RAX, 0x2000);
    x_jcc_abs(a, CC_NE, fb);
    if (deferred_inc) {
        if (deferred_reg == 7) x_lea(a, 4, RBP, XM(RBP, deferred_inc));
        else x_alu_mi(a, X_ADD, 4, AREG(deferred_reg), deferred_inc);
    }
    x_mov_rr(a, 4, RAX, R8);
    x_alu_ri(a, X_AND, 4, RAX, 0xA700);
    x_mov_mr(a, 4, XM(RBX, OFF_SRHI), RAX);
    emit_store_ccr(E, R8);
    emit_check_ipl_exit(E, R8, -1, in->next_pc, -1, E->pend + in->base_cycles);
}

static void emit_rte(E_t *E, const m68k_ir_insn_t *in)
{
    x64_t *a = E->a;
    const m68k_jit_win_t *w0 = &E->st->win[0];
    fl_spill(E);
    rc_drop_all(E);
    uint8_t *fb = emit_cold_fb(E, in);
    x_test_mi(a, 1, XM(RBX, OFF_SRHI + 1), 0x20);
    x_jcc_abs(a, CC_E, fb);
    if (E->hoist_a7) {
        mem_load(E, 2, R9, XMX(R14, RBP, 0, 0));
        x_movzx_rr(a, 4, 2, R9, R9);
        x_mov_rr(a, 4, RAX, R9);
        x_alu_ri(a, X_AND, 4, RAX, 0xA000);
        x_alu_ri(a, X_CMP, 4, RAX, 0x2000);
        x_jcc_abs(a, CC_NE, fb);
        mem_load(E, 4, R8, XMX(R14, RBP, 0, 2));
    } else if (E->m68000 && w0->base == 0 && w0->size >= 0x1000) {
        /* Combined 6-byte exception frame pop: single bounds/align check! */
        x64_label Ldone, Lslow; x_label_init(&Ldone); x_label_init(&Lslow);
        x_alu_ri(a, X_CMP, 4, RBP, (int32_t)(w0->size - 5));
        x_jcc_l(a, CC_AE, &Lslow, 0);
        if (E->chk_align) {
            x_test_ri(a, 1, RBP, 1);
            x_jcc_l(a, CC_NE, &Lslow, 0);
        }
        mem_load(E, 2, R9, XMX(R14, RBP, 0, 0));
        x_movzx_rr(a, 4, 2, R9, R9);
        x_mov_rr(a, 4, RAX, R9);
        x_alu_ri(a, X_AND, 4, RAX, 0xA000);
        x_alu_ri(a, X_CMP, 4, RAX, 0x2000);
        x_jcc_abs(a, CC_NE, fb);
        mem_load(E, 4, R8, XMX(R14, RBP, 0, 2));
        x_label_bind(a, &Ldone);
        x64_t *sv = cold_begin(E);
        x64_t *c = E->a;
        x_label_bind(c, &Lslow);
        x_mov_rr(c, 4, RCX, RBP);
        x_alu_ri(c, X_AND, 4, RCX, (int32_t)E->amask);
        emit_cold_call(E, E->j->rd_rt[1]);
        x_movzx_rr(c, 4, 2, R9, RAX);
        x_alu_ri(c, X_AND, 4, RAX, 0xA000);
        x_alu_ri(c, X_CMP, 4, RAX, 0x2000);
        x_jcc_abs(c, CC_NE, fb);
        x_lea(c, 4, RCX, XM(RBP, 2));
        x_alu_ri(c, X_AND, 4, RCX, (int32_t)E->amask);
        emit_cold_call(E, E->j->rd_rt[2]);
        x_mov_rr(c, 4, R8, RAX);
        x_jmp_l(c, &Ldone, 0);
        cold_end(E, sv);
    } else {
        int hint = win_find(E->st, E->st->a[7] & E->amask, 1);
        emit_read(E, 2, RBP, R9, hint);
        x_movzx_rr(a, 4, 2, R9, R9);
        x_mov_rr(a, 4, RAX, R9);
        x_alu_ri(a, X_AND, 4, RAX, 0xA000);
        x_alu_ri(a, X_CMP, 4, RAX, 0x2000);
        x_jcc_abs(a, CC_NE, fb);
        x_lea(a, 4, RDI, XM(RBP, 2));
        emit_read(E, 4, RDI, R8, hint);
    }
    if (E->m68000) x_alu_ri(a, X_AND, 4, R8, (int32_t)E->amask);
    x_lea(a, 4, RBP, XM(RBP, 6));
    x_mov_rr(a, 4, RAX, R9);
    x_alu_ri(a, X_AND, 4, RAX, 0xA700);
    x_mov_mr(a, 4, XM(RBX, OFF_SRHI), RAX);
    emit_store_ccr(E, R9);
    emit_check_ipl_exit(E, R9, -1, 0, R8, E->pend + in->base_cycles);
    x_mov_rr(a, 4, RAX, R8);
    emit_exit_dynamic(E, E->pend + in->base_cycles);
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
                if (m->wr && !j->win_has_code[w]) {
                    j->win_has_code[w] = 1;
                    if (!(st->tier2_flags & M68K_JIT_T2_FAST_SMC)) promoted = 1;
                }
                break;
            }
        }
        if (p + 0x1000 < p) break;
    }
    for (uint32_t a = from & ~1u; a < to; a += 2) {
        uint32_t word = (a & 0x00FFFFFFu) >> 1;
        j->code_bmp[word >> 3] |= (uint8_t)(1u << (word & 7));
    }
    return promoted;
}

static int is_rc_drop_insn(const m68k_ir_insn_t *in)
{
    switch (in->op) {
    case IR_TAS: case IR_LINEA: case IR_RTE:
    case IR_MOVE_FROM_SR: case IR_SR_OP: case IR_FALLBACK:
        return 1;
    case IR_SHIFT:
        return !shift_inline_ok(in);
    default:
        return 0;
    }
}

static void score_ea(const m68k_ea_t *ea, int *sc, uint8_t *wr, int is_dst_wr)
{
    switch (ea->mode) {
    case EA_DN: sc[ea->reg] += 2; if (is_dst_wr) wr[ea->reg] = 1; break;
    case EA_AN: sc[8 + ea->reg] += 2; if (is_dst_wr) wr[8 + ea->reg] = 1; break;
    case EA_IND: case EA_D16: sc[8 + ea->reg] += 2; break;
    case EA_PI: case EA_PD: sc[8 + ea->reg] += 3; wr[8 + ea->reg] = 1; break;
    case EA_D8IX: sc[8 + ea->reg] += 2; if (ea->idx < 16) sc[ea->idx] += 2; break;
    case EA_PCIX: if (ea->idx < 16) sc[ea->idx] += 2; break;
    default: break;
    }
}

static void emit_block_body(m68k_jit_t *j, m68k_jit_state_t *st, uint32_t pc,
                            const m68k_ir_insn_t *ir, int n, uint32_t S, x64_t *dst_buf,
                            uint8_t hoist_fixed_mask, uint8_t hoist_d8ix_mask, uint64_t hoist_d8ix_src,
                            uint8_t hoist_a7, int count_stats)
{
    E_t E;
    memset(&E, 0, sizeof E);
    E.j = j; E.st = st; E.a = dst_buf; E.fl_mem = 1; E.fl_reg = 0;
    E.amask = st->addr_mask; E.m68000 = st->mode68000 != 0;
    E.chk_align = E.m68000 && !(st->tier2_flags & M68K_JIT_T2_NO_ALIGN);
    E.relax_slice = (st->tier2_flags & M68K_JIT_T2_RELAX_SLICE) != 0;
    E.static_cyc = (st->tier2_flags & M68K_JIT_T2_STATIC_CYC) != 0;
    E.fast_smc = (st->tier2_flags & M68K_JIT_T2_FAST_SMC) != 0;
    E.contig_01 = (st->win[0].base == 0 && st->win[0].size > 0 && st->win[1].size > 0 &&
                   st->win[1].base == st->win[0].size && st->win[1].ptr == st->win[0].ptr + st->win[0].size);
    E.block_pc = pc;
    E.block_S = S;
    E.hoist_fixed_mask = hoist_fixed_mask;
    E.hoist_d8ix_mask = hoist_d8ix_mask;
    E.hoist_d8ix_src = hoist_d8ix_src;
    E.hoist_a7 = hoist_a7;
    E.entry_live_nzvc = (uint8_t)((ir[0].live_nzvc & ~ir[0].wr_flags) | ir[0].rd_flags);
    x64_t *a = E.a;

    /* Intra-block forward Bcc (diamond merge) analysis */
    for (int i = 0; i < n; i++) {
        E.bcc_merge_idx[i] = -1;
        x_label_init(&E.merge_lbl[i]);
    }
    for (int i = 0; i < n; i++) {
        if (ir[i].op != IR_BCC) continue;
        int tgt = -1;
        for (int k = i + 1; k < n; k++) if (ir[k].pc == ir[i].target) { tgt = k; break; }
        if (tgt < 0) continue;
        int ok = 1, bal = 0;
        uint32_t min_skip = ir[i].alt_cycles;
        for (int k = i + 1; k < tgt; k++) {
            const m68k_ir_insn_t *mk = &ir[k];
            if (is_rc_drop_insn(mk)) { ok = 0; break; }
            if ((mk->op == IR_BSR || mk->op == IR_JSR) && mk->subop) bal++;
            else if (mk->op == IR_RTS && mk->subop) { bal--; if (bal < 0) { ok = 0; break; } }
            if ((mk->src.mode == EA_PI || mk->src.mode == EA_PD) && mk->src.reg == 7) { ok = 0; break; }
            if ((mk->dst.mode == EA_PI || mk->dst.mode == EA_PD) && mk->dst.reg == 7) { ok = 0; break; }
            if (mk->dst.mode == EA_AN && mk->dst.reg == 7 && mk->op != IR_CMPA) { ok = 0; break; }
            if (mk->op == IR_PEA || mk->op == IR_LINK || mk->op == IR_UNLK) { ok = 0; break; }
            if (mk->op == IR_EXG && ((mk->src.mode == EA_AN && mk->src.reg == 7) || (mk->dst.mode == EA_AN && mk->dst.reg == 7))) { ok = 0; break; }
            min_skip += mk->base_cycles;
        }
        if (!ok || bal != 0 || ir[i].base_cycles > min_skip) continue;
        E.bcc_merge_idx[i] = (int8_t)tgt;
        E.merge_target[tgt] = 1;
        uint8_t live_in = (uint8_t)((ir[tgt].live_nzvc & ~ir[tgt].wr_flags) | ir[tgt].rd_flags);
        if (live_in) E.merge_spill[tgt] = 1;
    }

    /* Per-block register cache selection (up to RC_SLOTS hot Dn/An != A7 before first drop op) */
    {
        int sc[16] = { 0 };
        uint8_t wr[16] = { 0 }, seen_use[16] = { 0 }, dead_init[16] = { 0 };
        int has_self = 0, has_drop = 0, uses_a7 = 0, pre_branch = 1;
        for (int i = 0; i < n; i++) {
            const m68k_ir_insn_t *in = &ir[i];
            if (is_rc_drop_insn(in)) { has_drop = 1; break; }
            if (in->op == IR_BSR || in->op == IR_JSR || in->op == IR_RTS || in->op == IR_PEA ||
                in->op == IR_LINK || in->op == IR_UNLK || in->op == IR_LINEA || in->op == IR_RTE) uses_a7 = 1;
            if ((in->src.mode >= EA_AN && in->src.mode <= EA_D8IX && in->src.reg == 7) ||
                ((in->src.mode == EA_D8IX || in->src.mode == EA_PCIX) && in->src.idx == 15)) uses_a7 = 1;
            if ((in->dst.mode >= EA_AN && in->dst.mode <= EA_D8IX && in->dst.reg == 7) ||
                ((in->dst.mode == EA_D8IX || in->dst.mode == EA_PCIX) && in->dst.idx == 15)) uses_a7 = 1;
            if (in->op == IR_MOVEM) {
                int bit = (in->subop == 0 && in->dst.mode == EA_PD) ? 0 : 15;
                if (in->imm & (1u << bit)) uses_a7 = 1;
            }
            if (E.merge_target[i]) pre_branch = 0;
            if (pre_branch) {
                int full_dst = -1;
                if (in->op == IR_MOVE && in->sz == 4 && in->dst.mode == EA_DN) full_dst = in->dst.reg;
                else if (in->op == IR_MOVEA && in->dst.mode == EA_AN) full_dst = 8 + in->dst.reg;
                else if (in->op == IR_MOVEQ && in->dst.mode == EA_DN) full_dst = in->dst.reg;
                else if (in->op == IR_LEA && in->dst.mode == EA_AN) full_dst = 8 + in->dst.reg;
                int src_uses[16] = { 0 };
                uint8_t dummy[16] = { 0 };
                score_ea(&in->src, src_uses, dummy, 0);
                for (int g = 0; g < 15; g++) if (src_uses[g]) seen_use[g] = 1;
                if (full_dst >= 0 && full_dst < 15 && !seen_use[full_dst]) {
                    dead_init[full_dst] = 1;
                    seen_use[full_dst] = 1;
                } else {
                    int dst_uses[16] = { 0 };
                    score_ea(&in->dst, dst_uses, dummy, 0);
                    for (int g = 0; g < 15; g++) if (dst_uses[g]) seen_use[g] = 1;
                }
                if (in->op == IR_MOVEM) {
                    const int tomem = in->subop == 0;
                    const uint32_t list = in->imm & 0xffff;
                    for (int k = 0; k < 15; k++) {
                        int bit = tomem && in->dst.mode == EA_PD ? (15 - k) : k;
                        if (list & (1u << bit)) seen_use[k] = 1;
                    }
                    int ea_uses[16] = { 0 }; uint8_t dummy2[16] = { 0 };
                    score_ea(tomem ? &in->dst : &in->src, ea_uses, dummy2, 0);
                    for (int g = 0; g < 15; g++) if (ea_uses[g]) seen_use[g] = 1;
                }
                if (in->op == IR_BCC || in->op == IR_DBCC) pre_branch = 0;
            }
            if (in->op == IR_MOVE && i + 1 < n && !E.merge_target[i + 1] && in->dst.mode == EA_DN && !in->need_nzvc &&
                ir[i + 1].op == IR_EXT && ir[i + 1].dst.mode == EA_DN && ir[i + 1].dst.reg == in->dst.reg &&
                ((in->sz == 1 && ir[i + 1].sz == 2) || (in->sz == 2 && ir[i + 1].sz == 4))) {
                score_ea(&in->src, sc, wr, 0);
                score_ea(&in->dst, sc, wr, 1);
                if (in->sz == 1 && i + 2 < n && !E.merge_target[i + 2] && !ir[i + 1].need_nzvc &&
                    ir[i + 2].op == IR_EXT && ir[i + 2].sz == 4 && ir[i + 2].dst.mode == EA_DN && ir[i + 2].dst.reg == in->dst.reg) {
                    i += 2;
                } else {
                    i++;
                }
                continue;
            }
            int dst_wr = (in->op != IR_CMP && in->op != IR_CMPA && in->op != IR_TST);
            if (in->op == IR_EXG) {
                score_ea(&in->src, sc, wr, 1);
                score_ea(&in->dst, sc, wr, 1);
            } else if (in->op == IR_LINK || in->op == IR_UNLK) {
                sc[8 + in->src.reg] += 2;
                wr[8 + in->src.reg] = 1;
            } else if (in->op == IR_MOVEM) {
                const int tomem = in->subop == 0;
                const uint32_t list = in->imm & 0xffff;
                score_ea(tomem ? &in->dst : &in->src, sc, wr, 0);
                for (int k = 0; k < 15; k++) {
                    int bit = tomem && in->dst.mode == EA_PD ? (15 - k) : k;
                    if (list & (1u << bit)) { sc[k] += 1; if (!tomem) wr[k] = 1; }
                }
            } else if (in->op == IR_DBCC) {
                sc[in->dst.reg] += 3;
                wr[in->dst.reg] = 1;
                if (in->target == pc) has_self = 1;
            } else {
                score_ea(&in->src, sc, wr, 0);
                score_ea(&in->dst, sc, wr, dst_wr);
                if ((in->op == IR_BCC || in->op == IR_BRA) && in->target == pc) has_self = 1;
            }
        }
        int min_sc = has_self ? 2 : 3;
        int max_rc = !has_drop ? (has_self ? (uses_a7 ? 6 : 7) : 6) : 5;
        for (int s = 0; s < max_rc; s++) {
            int need = (!has_self && s >= 5) ? 4 : min_sc;
            int best = -1;
            for (int g = 0; g < 15; g++) {
                if (sc[g] >= need && (best < 0 || sc[g] > sc[best])) best = g;
            }
            if (best < 0) break;
            if (s == 5) E.rc_uses_r12 = 1;
            if (s == 6) {
                E.rc_uses_rbp = 1;
                x_mov_mr(a, 4, AREG(7), RBP);
            }
            E.rc_greg[s] = (uint8_t)best;
            E.rc_loaded[s] = 1;
            E.rc_dirty[s] = (has_self && wr[best]) ? 1 : 0;
            if (has_self || !dead_init[best]) x_mov_rm(a, 4, rc_host[s], GREG(best));
            sc[best] = 0;
            E.rc_n++;
        }
        if (has_self) E.loop_body = dst_buf->p;
    }
    int terminated = 0;
    for (int i = 0; i < n && !terminated; i++) {
        E.cur_idx = i;
        if (E.merge_target[i]) {
            if (E.merge_spill[i]) fl_spill(&E);
            emit_charge(&E, E.pend);
            E.pend = 0;
            x_label_bind(dst_buf, &E.merge_lbl[i]);
            E.fl_reg = 0;
            E.fl_mem = E.merge_spill[i] ? 1 : 0;
        }
        const m68k_ir_insn_t *in = &ir[i];
        uint32_t extra = 0;
        E.stamp_extra = st->stamp_precharge ? in->base_cycles : 0;
        if (count_stats) { if (in->op != IR_FALLBACK) j->stat[ST_INSNS]++; else j->stat[ST_FALLBACKS]++; }
        switch (in->op) {
        case IR_NOP: break;
        case IR_MOVE: {
            if (i + 1 < n && !E.merge_target[i + 1] && in->dst.mode == EA_DN && !in->need_nzvc &&
                ir[i + 1].op == IR_EXT && ir[i + 1].dst.mode == EA_DN && ir[i + 1].dst.reg == in->dst.reg &&
                ((in->sz == 1 && ir[i + 1].sz == 2) || (in->sz == 2 && ir[i + 1].sz == 4))) {
                if (in->sz == 1 && i + 2 < n && !E.merge_target[i + 2] && !ir[i + 1].need_nzvc &&
                    ir[i + 2].op == IR_EXT && ir[i + 2].sz == 4 && ir[i + 2].dst.mode == EA_DN && ir[i + 2].dst.reg == in->dst.reg) {
                    emit_move_ext(&E, in, &ir[i + 2]);
                    E.pend += in->base_cycles + ir[i + 1].base_cycles + ir[i + 2].base_cycles;
                    if (count_stats) j->stat[ST_INSNS] += 2;
                    i += 2;
                    continue;
                }
                emit_move_ext(&E, in, &ir[i + 1]);
                E.pend += in->base_cycles + ir[i + 1].base_cycles;
                if (count_stats) j->stat[ST_INSNS]++;
                i++;
                continue;
            }
            int defer_fl = 0;
            if (in->dst.mode == EA_DN && in->need_nzvc) {
                int k = i + 1;
                if (k < n && !E.merge_target[k] && ir[k].op == IR_RTS && ir[k].subop == 2) k++;
                if (k + 1 < n && !E.merge_target[k] && !E.merge_target[k + 1] &&
                    ir[k].op == IR_BIT && ir[k].subop == 0 && ir[k].src.mode == EA_IMM &&
                    ir[k + 1].op == IR_BCC && (ir[k + 1].cc == 6 || ir[k + 1].cc == 7) &&
                    !ir[k + 1].live_nzvc) {
                    defer_fl = 1;
                }
            }
            emit_move(&E, in, defer_fl);
            break;
        }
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
        case IR_BIT:
            if (i + 1 < n && !E.merge_target[i + 1] && in->subop == 0 && in->src.mode == EA_IMM &&
                ir[i + 1].op == IR_BCC && (ir[i + 1].cc == 6 || ir[i + 1].cc == 7) &&
                !ir[i + 1].live_nzvc) {
                emit_bit_bcc(&E, in, &ir[i + 1]);
                if (count_stats) j->stat[ST_INSNS]++;
                i++;
                continue;
            }
            emit_bit(&E, in);
            break;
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
        case IR_BRA:
            if (in->subop == 1) break; /* inlined unconditional jump */
            emit_exit_const(&E, in->target, E.pend + in->base_cycles);
            terminated = 1;
            break;
        case IR_BSR:
            if (in->subop == 2) { emit_push32_bsr_pure(&E, in); break; }
            if (in->subop == 1) {
                if (in->live_nzvc) fl_clobbered(&E); else fl_dead(&E);
                emit_push32_imm(&E, in->next_pc);
                break;
            }
            fl_clobbered(&E);
            emit_push32_imm(&E, in->next_pc);
            emit_exit_const(&E, in->target, E.pend + in->base_cycles);
            terminated = 1;
            break;
        case IR_DBCC: emit_dbcc(&E, in); terminated = 1; break;
        case IR_JMP: case IR_JSR: {
            if (in->op == IR_JMP && in->subop == 1) break; /* inlined constant JMP */
            if (in->op == IR_JSR && in->subop == 2) { emit_push32_bsr_pure(&E, in); break; }
            if (in->op == IR_JSR && in->subop == 1) {
                if (in->live_nzvc) fl_clobbered(&E); else fl_dead(&E);
                emit_push32_imm(&E, in->next_pc);
                break;
            }
            fl_clobbered(&E);
            if (in->op == IR_JSR && in->src.mode != EA_ABS) {
                int uses_a7 = ((in->src.mode == EA_IND || in->src.mode == EA_D16 || in->src.mode == EA_D8IX) && in->src.reg == 7) ||
                              ((in->src.mode == EA_D8IX || in->src.mode == EA_PCIX) && in->src.idx == 15);
                if (!uses_a7) {
                    emit_push32_imm(&E, in->next_pc);
                    emit_target(&E, in);
                    emit_exit_dynamic(&E, E.pend + in->base_cycles);
                    terminated = 1;
                    break;
                }
            }
            const int cst = emit_target(&E, in);
            if (in->op == IR_JSR) {
                if (!cst) x_mov_mr(E.a, 4, XM(RBX, OFF_SCR(11)), RAX);
                emit_push32_imm(&E, in->next_pc);
                if (!cst) x_mov_rm(E.a, 4, RAX, XM(RBX, OFF_SCR(11)));
            }
            if (cst) emit_exit_const(&E, in->target, E.pend + in->base_cycles); else emit_exit_dynamic(&E, E.pend + in->base_cycles);
            terminated = 1;
            break;
        }
        case IR_RTS:
            if (in->subop == 2) {
                /* Proven stack-pure leaf RTS: [R14+RBP] == ret_pc guaranteed; preserves EFLAGS! */
                x_lea(E.a, 4, RBP, XM(RBP, 4));
                E.a7_proven = 0;
                break;
            }
            fl_clobbered(&E);
            emit_pop32(&E);
            if (E.m68000) x_alu_ri(E.a, X_AND, 4, RAX, (int32_t)E.amask);
            if (in->subop == 1) {
                /* Inlined leaf RTS: guard against expected return PC and continue straight into caller! */
                x_alu_ri(E.a, X_CMP, 4, RAX, (int32_t)in->target);
                x64_t *sv = cold_begin(&E);
                uint8_t *Lmiss = E.a->p;
                rc_flush_keep(&E);
                rc_restore_pinned_buf(&E, E.a);
                emit_charge(&E, E.pend + in->base_cycles);
                emit_dispatch_inline(&E);
                cold_end(&E, sv);
                x_jcc_abs(E.a, CC_NE, Lmiss);
                break;
            }
            emit_exit_dynamic(&E, E.pend + in->base_cycles);
            terminated = 1;
            break;
        case IR_LINEA: emit_linea(&E, in); terminated = 1; break;
        case IR_RTE: emit_rte(&E, in); terminated = 1; break;
        case IR_MOVE_FROM_SR: emit_move_from_sr(&E, in); break;
        case IR_SR_OP: emit_sr_op(&E, in); break;
        case IR_CCR_OP: emit_ccr_op(&E, in); break;
        case IR_FALLBACK: emit_fallback(&E, in); terminated = 1; break;
        default: emit_fallback(&E, in); terminated = 1; break;
        }
        if (!terminated) E.pend += in->base_cycles + extra;
    }
    if (!terminated) {
        uint32_t fall_pc = (ir[n - 1].op == IR_RTS && ir[n - 1].subop) ? ir[n - 1].target : ir[n - 1].next_pc;
        emit_exit_const(&E, fall_pc, E.pend);
    }
    /* Emit hot self-loop backedge stubs inline at end of block (same L1i/iTLB page!) */
    for (int k = 0; k < E.n_self; k++) {
        self_back_t *sb = &E.self_backs[k];
        x_label_bind(dst_buf, &sb->Lhot);
        if (E.relax_slice && !sb->entry_live && !sb->z_fix && sb->cyc) {
            /* Ultra-tight Tier 2 self-loop backedge: macro-fused sub+jg, zero seto/lahf! */
            if ((int32_t)sb->cyc > 0) x_alu_ri(dst_buf, X_SUB, 4, R15, (int32_t)sb->cyc);
            else if ((int32_t)sb->cyc < 0) x_alu_ri(dst_buf, X_ADD, 4, R15, -(int32_t)sb->cyc);
            else x_test_rr(dst_buf, 4, R15, R15);
            x_jcc_abs(dst_buf, CC_G, E.loop_body);
        } else {
            if (sb->need_save) {
                x_setcc(dst_buf, CC_O, RAX);
                x_lahf(dst_buf);
                if (sb->entry_live) x_mov_mr(dst_buf, 2, XM(RBX, OFF_FLAGS), RAX);
            } else if (sb->z_fix && sb->entry_live) {
                if (sb->defer_sz) {
                    if (sb->defer_hreg >= 0) x_test_rr(dst_buf, sb->defer_sz, sb->defer_hreg, sb->defer_hreg);
                    else x_alu_mi(dst_buf, X_CMP, sb->defer_sz, DREG(sb->defer_greg), 0);
                    emit_spill_raw(dst_buf);
                }
                if (sb->z_fix == 1) x_alu_mi(dst_buf, X_AND, 1, XM(RBX, OFF_FLAGS + 1), (int32_t)(int8_t)0xBF);
                else x_alu_mi(dst_buf, X_OR, 1, XM(RBX, OFF_FLAGS + 1), 0x40);
            }
            if (E.relax_slice) x_test_rr(dst_buf, 4, R15, R15);
            else x_alu_ri(dst_buf, X_CMP, 4, R15, (int32_t)E.block_S);
            x_jcc_abs(dst_buf, CC_G, E.loop_body);
        }
        x64_t *sv = cold_begin(&E);
        uint8_t *Ltail = E.a->p;
        if (sb->need_save && !sb->entry_live) x_mov_mr(E.a, 2, XM(RBX, OFF_FLAGS), RAX);
        else if (sb->z_fix && !sb->entry_live) {
            if (sb->defer_sz) {
                if (sb->defer_hreg >= 0) x_test_rr(E.a, sb->defer_sz, sb->defer_hreg, sb->defer_hreg);
                else x_alu_mi(E.a, X_CMP, sb->defer_sz, DREG(sb->defer_greg), 0);
                emit_spill_raw(E.a);
            }
            if (sb->z_fix == 1) x_alu_mi(E.a, X_AND, 1, XM(RBX, OFF_FLAGS + 1), (int32_t)(int8_t)0xBF);
            else x_alu_mi(E.a, X_OR, 1, XM(RBX, OFF_FLAGS + 1), 0x40);
        }
        for (int s = 0; s < E.rc_n; s++) {
            if (sb->dirty_mask & (1u << s)) x_mov_mr(E.a, 4, GREG(E.rc_greg[s]), rc_host[s]);
        }
        rc_restore_pinned_buf(&E, E.a);
        x_mov_mi(E.a, 4, XM(RBX, OFF_PC), (int32_t)E.block_pc);
        x_mov_ri(E.a, 4, RAX, 1);
        x_jmp_abs(E.a, j->exit_common);
        cold_end(&E, sv);
        x_jmp_abs(dst_buf, Ltail);
    }
    /* Emit hot taken Bcc / BTST+Bcc trampolines inline at end of block (same L1i/iTLB page!) */
    for (int k = 0; k < E.n_tramp; k++) {
        hot_tramp_t *ht = &E.tramps[k];
        x_label_bind(dst_buf, &ht->Lhot);
        if (ht->defer_sz) {
            if (ht->defer_hreg >= 0) x_test_rr(dst_buf, ht->defer_sz, ht->defer_hreg, ht->defer_hreg);
            else x_alu_mi(dst_buf, X_CMP, ht->defer_sz, DREG(ht->defer_greg), 0);
            emit_spill_raw(dst_buf);
        }
        if (ht->z_fix == 1) x_alu_mi(dst_buf, X_AND, 1, XM(RBX, OFF_FLAGS + 1), (int32_t)(int8_t)0xBF);
        else if (ht->z_fix == 2) x_alu_mi(dst_buf, X_OR, 1, XM(RBX, OFF_FLAGS + 1), 0x40);
        if (ht->need_spill) emit_spill_raw(dst_buf);
        for (int s = 0; s < E.rc_n; s++) {
            if (ht->dirty_mask & (1u << s)) x_mov_mr(dst_buf, 4, GREG(E.rc_greg[s]), rc_host[s]);
        }
        rc_restore_pinned_buf(&E, dst_buf);
        emit_goto_pc(&E, ht->target);
    }
}

static uint8_t *compile_block(m68k_jit_t *j, m68k_jit_state_t *st, uint32_t pc)
{
    m68k_ir_insn_t ir[M68K_JIT_MAXINSN];
    const int n = m68k_decode_block(st, pc, ir, M68K_JIT_MAXINSN);
    m68k_ir_liveness(ir, n, NZVC_ALL, 1);

    x_nop(&j->hot, (int)((16 - ((uintptr_t)j->hot.p & 15)) & 15));        /* block entries on 16-byte boundaries */
    uint8_t *entry = j->hot.p;

    /* entry check: the block runs only if every instruction in it would also have started in the interpreter */
    uint32_t S = 0, run = 0;
    for (int i = 0; i < n; i++) {
        uint32_t dec;
        if (ir[i].op == IR_FALLBACK) {
            dec = 0; /* exec_fallback_1 itself checks decode cost before executing */
        } else if (st->cyc_decode) {
            dec = st->cyc_decode[ir[i].opcode];
            if (ir[i].op == IR_BCC) {
                uint32_t mx = ir[i].base_cycles > ir[i].alt_cycles ? ir[i].base_cycles : ir[i].alt_cycles;
                if (mx > dec) dec = mx;
            }
        } else {
            dec = (i + 1 == n) ? (uint32_t)st->entry_slack : 0u;
        }
        if (run + dec > S) S = run + dec;
        run += maxcyc(st, &ir[i]);
    }
    x64_t *a = &j->hot;
    const int relax_slice = (st->tier2_flags & M68K_JIT_T2_RELAX_SLICE) != 0;
    const int chk_align = (st->mode68000 != 0) && !(st->tier2_flags & M68K_JIT_T2_NO_ALIGN);
    const int fast_smc = (st->tier2_flags & M68K_JIT_T2_FAST_SMC) != 0;
    if (relax_slice) x_test_rr(a, 4, R15, R15);
    else x_alu_ri(a, X_CMP, 4, R15, (int32_t)S);
    {
        uint8_t *tail = j->cold.p;
        x_mov_mi(&j->cold, 4, XM(RBX, OFF_PC), (int32_t)pc);
        x_mov_ri(&j->cold, 4, RAX, 1);
        x_jmp_abs(&j->cold, j->exit_common);
        x_jcc_abs(a, CC_LE, tail);
    }

    /* An RAM/SMC guard hoisting (self-loops AND multi-access non-loops, incl. LEA d16(An) aliases!) & A7 stack hoisting */
    uint8_t hoist_fixed = 0, hoist_d8ix = 0, hoist_guard = 0, hoist_a7 = 0;
    uint64_t hoist_d8ix_src = 0;
    uint32_t h_lo_req[7] = { 0 }, h_hi_lim[7] = { 0 };
    uint8_t h_even[7] = { 0 }, h_wr[7] = { 0 };
    int32_t h_wr_lo[7] = { 0 }, h_wr_hi[7] = { 0 };
    uint32_t a7_lo_req = 0, a7_hi_lim = 0;
    uint8_t a7_even = 0, a7_wr = 0;
    int32_t a7_wr_lo = 0, a7_wr_hi = 0;
    {
        int has_self = 0, has_drop = 0;
        for (int i = 0; i < n; i++) {
            if (is_rc_drop_insn(&ir[i])) { has_drop = 1; break; }
            if ((ir[i].op == IR_BCC || ir[i].op == IR_BRA || ir[i].op == IR_DBCC) && ir[i].target == pc) has_self = 1;
        }
        const m68k_jit_win_t *w0 = &st->win[0];
        const int contig_01 = (w0->base == 0 && w0->size > 0 && st->win[1].size > 0 &&
                               st->win[1].base == w0->size && st->win[1].ptr == w0->ptr + w0->size);
        const uint32_t rd_size = contig_01 ? (w0->size + st->win[1].size) : w0->size;
        if (!has_drop && st->mode68000 && w0->base == 0 && w0->wr && w0->size >= 0x40000) {
            uint8_t an_mod[7] = { 0 };
            int32_t fix_lo[7], fix_hi[7], ix_lo[7], ix_hi[7], wr_lo[7], wr_hi[7];
            uint8_t fix_cnt[7] = { 0 }, fix_bad[7] = { 0 }, fix_even[7] = { 0 }, fix_wr[7] = { 0 };
            uint8_t ix_cnt[7] = { 0 }, ix_bad[7] = { 0 }, ix_alias_cnt[7] = { 0 };
            int8_t  alias_base[7];
            int32_t alias_off[7] = { 0 };
            int8_t  d8ix_src_base[M68K_JIT_MAXINSN];
            uint8_t dn_s16 = 0;
            uint8_t is_merge[M68K_JIT_MAXINSN] = { 0 };
            for (int r = 0; r < 7; r++) {
                fix_lo[r] = ix_lo[r] = wr_lo[r] = 0x7fffffff;
                fix_hi[r] = ix_hi[r] = wr_hi[r] = -0x7fffffff;
                alias_base[r] = -1;
            }
            for (int i = 0; i < n; i++) {
                d8ix_src_base[i] = -1;
                if (ir[i].op == IR_BCC) {
                    for (int k = i + 1; k < n; k++) if (ir[k].pc == ir[i].target) { is_merge[k] = 1; break; }
                }
            }
            /* Pass 1: find which An (0..6) are modified anywhere in the block */
            for (int i = 0; i < n; i++) {
                const m68k_ir_insn_t *in = &ir[i];
                if (in->op == IR_MOVEM) {
                    const int tomem = in->subop == 0;
                    const m68k_ea_t *ea = tomem ? &in->dst : &in->src;
                    if ((ea->mode == EA_PI || ea->mode == EA_PD) && ea->reg < 7) an_mod[ea->reg] = 1;
                    if (!tomem) {
                        for (int r = 0; r < 7; r++) if (in->imm & (1u << (8 + r))) an_mod[r] = 1;
                    }
                    continue;
                }
                if (in->op == IR_EXG) {
                    if (in->src.mode == EA_AN && in->src.reg < 7) an_mod[in->src.reg] = 1;
                    if (in->dst.mode == EA_AN && in->dst.reg < 7) an_mod[in->dst.reg] = 1;
                    continue;
                }
                if (in->op == IR_LINK || in->op == IR_UNLK) {
                    if (in->src.reg < 7) an_mod[in->src.reg] = 1;
                    continue;
                }
                if ((in->src.mode == EA_PI || in->src.mode == EA_PD) && in->src.reg < 7) an_mod[in->src.reg] = 1;
                if ((in->dst.mode == EA_PI || in->dst.mode == EA_PD) && in->dst.reg < 7) an_mod[in->dst.reg] = 1;
                if (in->dst.mode == EA_AN && in->dst.reg < 7 && in->op != IR_CMPA) an_mod[in->dst.reg] = 1;
            }
            /* Pass 2: collect accesses on unmodified An + LEA d16(An) aliases + signed-16 Dn indices */
            for (int i = 0; i < n; i++) {
                const m68k_ir_insn_t *in = &ir[i];
                if (is_merge[i]) {
                    for (int r = 0; r < 7; r++) alias_base[r] = -1;
                    dn_s16 = 0;
                }
                if (in->op == IR_LEA) {
                    if (in->dst.mode == EA_AN && in->dst.reg < 7) {
                        int m = in->dst.reg;
                        if (in->src.mode == EA_D16 && in->src.reg < 7 && !an_mod[in->src.reg]) {
                            alias_base[m] = (int8_t)in->src.reg;
                            alias_off[m] = in->src.disp;
                        } else if (in->src.mode == EA_IND && in->src.reg < 7 && !an_mod[in->src.reg]) {
                            alias_base[m] = (int8_t)in->src.reg;
                            alias_off[m] = 0;
                        } else {
                            alias_base[m] = -1;
                        }
                    }
                    continue;
                }
                if (in->op == IR_MOVEM) {
                    const int tomem = in->subop == 0;
                    const m68k_ea_t *ea = tomem ? &in->dst : &in->src;
                    if ((ea->mode == EA_PI || ea->mode == EA_PD) && ea->reg < 7) alias_base[ea->reg] = -1;
                    if (!tomem) {
                        for (int r = 0; r < 7; r++) if (in->imm & (1u << (8 + r))) alias_base[r] = -1;
                        dn_s16 &= (uint8_t)~(in->imm & 0xffu);
                    }
                    continue;
                }
                if (in->op == IR_EXG) {
                    if (in->src.mode == EA_AN && in->src.reg < 7) alias_base[in->src.reg] = -1;
                    if (in->dst.mode == EA_AN && in->dst.reg < 7) alias_base[in->dst.reg] = -1;
                    if (in->src.mode == EA_DN) dn_s16 &= (uint8_t)~(1u << in->src.reg);
                    if (in->dst.mode == EA_DN) dn_s16 &= (uint8_t)~(1u << in->dst.reg);
                    continue;
                }
                if (in->op == IR_LINK || in->op == IR_UNLK) {
                    if (in->src.reg < 7) alias_base[in->src.reg] = -1;
                    continue;
                }
                if (in->op == IR_PEA || in->op == IR_JMP || in->op == IR_JSR ||
                    in->op == IR_BRA || in->op == IR_BSR || in->op == IR_BCC || in->op == IR_DBCC ||
                    in->op == IR_RTS || in->op == IR_NOP) {
                    if (in->op == IR_DBCC && in->dst.mode == EA_DN) dn_s16 &= (uint8_t)~(1u << in->dst.reg);
                    continue;
                }
                int src_sz = (in->op == IR_BIT ? 4 : in->op == IR_MUL ? 2 : in->op == IR_CCR_OP ? 2 : (int)in->sz);
                int dst_sz = (in->op == IR_BIT ? 1 : in->op == IR_SCC ? 1 : in->op == IR_MOVE_FROM_SR ? 2 : (int)in->sz);
                int dst_wr = (in->op != IR_CMP && in->op != IR_CMPA && in->op != IR_TST && !(in->op == IR_BIT && in->subop == 0));
                for (int side = 0; side < 2; side++) {
                    const m68k_ea_t *ea = side == 0 ? &in->src : &in->dst;
                    int esz = side == 0 ? src_sz : dst_sz;
                    int is_wr = side == 0 ? 0 : dst_wr;
                    if (ea->reg >= 7) continue;
                    int r = ea->reg;
                    if ((ea->mode == EA_IND || ea->mode == EA_D16) && !an_mod[r]) {
                        int32_t d = (ea->mode == EA_D16) ? ea->disp : 0;
                        if (d < fix_lo[r]) fix_lo[r] = d;
                        if (d + esz > fix_hi[r]) fix_hi[r] = d + esz;
                        if (esz > 1 && chk_align) { if (d & 1) fix_bad[r] = 1; else fix_even[r] = 1; }
                        if (is_wr) {
                            fix_wr[r] = 1;
                            if (d < wr_lo[r]) wr_lo[r] = d;
                            if (d + esz > wr_hi[r]) wr_hi[r] = d + esz;
                        }
                        fix_cnt[r]++;
                    } else if (ea->mode == EA_D8IX && (esz == 1 || !chk_align) && ea->scale == 0) {
                        int idx_s16 = !ea->idx_long || (ea->idx < 8 && (dn_s16 & (1u << ea->idx)));
                        if (!an_mod[r] && !ea->idx_long) {
                            if (is_wr) { ix_bad[r] = 1; }
                            else {
                                int32_t lo = ea->disp - 32768, hi = ea->disp + 32767 + esz;
                                if (lo < ix_lo[r]) ix_lo[r] = lo;
                                if (hi > ix_hi[r]) ix_hi[r] = hi;
                                ix_cnt[r]++;
                            }
                        } else if (side == 0 && !is_wr && idx_s16) {
                            int base_r = !an_mod[r] ? r : (int)alias_base[r];
                            int32_t boff = !an_mod[r] ? 0 : alias_off[r];
                            if (base_r >= 0 && !an_mod[base_r]) {
                                int32_t lo = boff + ea->disp - 32768;
                                int32_t hi = boff + ea->disp + 32767 + esz;
                                if (lo < ix_lo[base_r]) ix_lo[base_r] = lo;
                                if (hi > ix_hi[base_r]) ix_hi[base_r] = hi;
                                ix_alias_cnt[base_r]++;
                                d8ix_src_base[i] = (int8_t)base_r;
                            }
                        }
                    }
                }
                /* Update post-instruction register tracking */
                if ((in->src.mode == EA_PI || in->src.mode == EA_PD) && in->src.reg < 7) alias_base[in->src.reg] = -1;
                if ((in->dst.mode == EA_PI || in->dst.mode == EA_PD) && in->dst.reg < 7) alias_base[in->dst.reg] = -1;
                if (in->dst.mode == EA_AN && in->dst.reg < 7 && in->op != IR_CMPA) alias_base[in->dst.reg] = -1;
                if (in->dst.mode == EA_DN && dst_wr) {
                    if (in->op == IR_MOVEQ || (in->op == IR_EXT && in->sz == 4)) dn_s16 |= (uint8_t)(1u << in->dst.reg);
                    else dn_s16 &= (uint8_t)~(1u << in->dst.reg);
                }
            }
            for (int r = 0; r < 7; r++) {
                if (an_mod[r]) continue;
                int fok = (!fix_bad[r] && fix_cnt[r] > 0 && (!fix_wr[r] || fast_smc || (wr_hi[r] - wr_lo[r]) <= 4096));
                int iok = (!ix_bad[r] && ix_cnt[r] > 0);
                int aok = (ix_alias_cnt[r] > 0);
                if (!fok && !iok && !aok) continue;
                uint32_t cur_a = st->a[r] & st->addr_mask;
                uint32_t lo_req = 0, hi_lim = 0;
                /* Try with ix/alias first; if live st->a[r] doesn't fit, retry with fok alone */
                int ok = 0;
                for (int attempt = 0; attempt < 2 && !ok; attempt++) {
                    if (attempt == 1) { iok = 0; aok = 0; }
                    int tot = (fok ? fix_cnt[r] : 0) + (iok ? ix_cnt[r] : 0) + (aok ? ix_alias_cnt[r] : 0);
                    if ((!has_self && tot < 2) || (!fok && !iok && !aok)) break;
                    int32_t lo = 0x7fffffff;
                    uint32_t lim = 0xffffffffu;
                    if (fok) {
                        if (fix_lo[r] < lo) lo = fix_lo[r];
                        uint32_t base_lim = fix_wr[r] ? w0->size : rd_size;
                        uint32_t flim = (fix_hi[r] > 0 && (uint32_t)fix_hi[r] < base_lim) ? (base_lim - (uint32_t)fix_hi[r]) : (fix_hi[r] <= 0 ? base_lim : 0u);
                        if (flim < lim) lim = flim;
                    }
                    if (iok || aok) {
                        if (ix_lo[r] < lo) lo = ix_lo[r];
                        uint32_t ilim = (ix_hi[r] > 0 && (uint32_t)ix_hi[r] < rd_size) ? (rd_size - (uint32_t)ix_hi[r]) : (ix_hi[r] <= 0 ? rd_size : 0u);
                        if (ilim < lim) lim = ilim;
                    }
                    if (lo < -0x100000) continue;
                    uint32_t lreq = lo < 0 ? (uint32_t)(-lo) : 0u;
                    if (lreq >= lim) continue;
                    /* Only hoist if live An at compile time actually satisfies the guard (prevents cold j->slow storms!) */
                    if (cur_a < lreq || cur_a >= lim) continue;
                    lo_req = lreq; hi_lim = lim; ok = 1;
                }
                if (!ok) continue;
                if (fok) { hoist_fixed |= (uint8_t)(1u << r); hoist_guard |= (uint8_t)(1u << r); }
                if (iok) { hoist_d8ix |= (uint8_t)(1u << r); hoist_guard |= (uint8_t)(1u << r); }
                if (aok) {
                    for (int i = 0; i < n; i++) if (d8ix_src_base[i] == r) hoist_d8ix_src |= (1ULL << i);
                    hoist_guard |= (uint8_t)(1u << r);
                }
                h_lo_req[r] = lo_req; h_hi_lim[r] = hi_lim;
                h_even[r] = fok ? fix_even[r] : 0;
                h_wr[r] = fok ? fix_wr[r] : 0;
                h_wr_lo[r] = wr_lo[r]; h_wr_hi[r] = wr_hi[r];
            }
        }
        /* General A7 (RBP) stack-frame guard hoisting: proves all stack accesses in [RBP+sp_min, RBP+sp_max) once at entry! */
        if (st->mode68000 && w0->base == 0 && w0->wr && w0->size >= 0x10000) {
            int last_self = -1;
            for (int i = 0; i < n; i++) {
                if ((ir[i].op == IR_BCC || ir[i].op == IR_BRA || ir[i].op == IR_DBCC) && ir[i].target == pc) last_self = i;
            }
            int32_t sp_d = 0, sp_min = 0x7fffffff, sp_max = -0x7fffffff;
            int32_t sw_min = 0x7fffffff, sw_max = -0x7fffffff;
            int sp_acc = 0, sp_acc_loop = 0, sp_bad = 0, sp_ev = 0, sp_wr = 0;
#define SP_ACC(lo_v, hi_v, is_w, need_ev) do { \
                int32_t _l = (lo_v), _h = (hi_v); \
                if (_l < sp_min) sp_min = _l; \
                if (_h > sp_max) sp_max = _h; \
                if ((need_ev) && chk_align) { if (_l & 1) sp_bad = 1; else sp_ev = 1; } \
                if (is_w) { sp_wr = 1; if (_l < sw_min) sw_min = _l; if (_h > sw_max) sw_max = _h; } \
                sp_acc++; \
                if (i <= last_self) sp_acc_loop++; \
            } while (0)
            for (int i = 0; i < n && !sp_bad; i++) {
                const m68k_ir_insn_t *in = &ir[i];
                if (in->op == IR_FALLBACK || in->op == IR_TAS || in->op == IR_UNLK) { sp_bad = 1; break; }
                if (in->op == IR_LINK) {
                    if (in->src.reg == 7) { sp_bad = 1; break; }
                    sp_d -= 4;
                    SP_ACC(sp_d, sp_d + 4, 1, 1);
                    sp_d += in->dst.disp;
                    if (chk_align && (sp_d & 1)) { sp_bad = 1; break; }
                    continue;
                }
                if (in->op == IR_SHIFT && !shift_inline_ok(in)) { sp_bad = 1; break; }
                if ((in->op == IR_BCC || in->op == IR_BRA || in->op == IR_DBCC) && in->target == pc && sp_d != 0) { sp_bad = 1; break; }
                if (in->op == IR_ADDA || in->op == IR_SUBA) {
                    if (in->dst.mode == EA_AN && in->dst.reg == 7) {
                        if (in->src.mode == EA_IMM) {
                            int32_t v = in->sz == 2 ? (int32_t)(int16_t)in->src.disp : in->src.disp;
                            sp_d += (in->op == IR_ADDA ? v : -v);
                            if (sp_d & 1) sp_bad = 1;
                            continue;
                        }
                        sp_bad = 1; break;
                    }
                }
                if (in->op == IR_EXG) {
                    if ((in->src.mode == EA_AN && in->src.reg == 7) || (in->dst.mode == EA_AN && in->dst.reg == 7)) { sp_bad = 1; break; }
                    continue;
                }
                if (in->op == IR_MOVEM) {
                    const int tomem = in->subop == 0;
                    const m68k_ea_t *ea = tomem ? &in->dst : &in->src;
                    if (!tomem && (in->imm & (1u << 15))) { sp_bad = 1; break; }
                    if (ea->reg == 7) {
                        int nr = __builtin_popcount(in->imm & 0xffff);
                        int32_t bytes = nr * (int32_t)in->sz;
                        if (tomem && ea->mode == EA_PD && nr >= 2) {
                            sp_d -= bytes;
                            SP_ACC(sp_d, sp_d + bytes, 1, 1);
                        } else if (!tomem && ea->mode == EA_PI && nr >= 2) {
                            SP_ACC(sp_d, sp_d + bytes, 0, 1);
                            sp_d += bytes;
                        } else {
                            sp_bad = 1; break;
                        }
                    }
                    continue;
                }
                if (in->op == IR_BSR || in->op == IR_JSR) {
                    sp_d -= 4;
                    SP_ACC(sp_d, sp_d + 4, 1, 1);
                    continue;
                }
                if (in->op == IR_RTS) {
                    if (in->subop != 2) SP_ACC(sp_d, sp_d + 4, 0, 1);
                    sp_d += 4;
                    continue;
                }
                if (in->op == IR_LINEA) {
                    sp_d -= 6;
                    SP_ACC(sp_d, sp_d + 6, 1, 1);
                    continue;
                }
                if (in->op == IR_RTE) {
                    SP_ACC(sp_d, sp_d + 6, 0, 1);
                    sp_d += 6;
                    continue;
                }
                if (in->op == IR_PEA) {
                    sp_d -= 4;
                    SP_ACC(sp_d, sp_d + 4, 1, 1);
                    continue;
                }
                if (in->op == IR_SR_OP) {
                    if (in->subop == 0 && in->src.reg == 7) {
                        if (in->src.mode == EA_PI) { SP_ACC(sp_d, sp_d + 2, 0, 1); sp_d += 2; }
                        else if (in->src.mode == EA_PD) { sp_d -= 2; SP_ACC(sp_d, sp_d + 2, 0, 1); }
                        else if (in->src.mode == EA_IND) { SP_ACC(sp_d, sp_d + 2, 0, 1); }
                        else if (in->src.mode == EA_D16) { SP_ACC(sp_d + in->src.disp, sp_d + in->src.disp + 2, 0, 1); }
                        else { sp_bad = 1; break; }
                    }
                    continue;
                }
                if (in->dst.mode == EA_AN && in->dst.reg == 7 && in->op != IR_CMPA) { sp_bad = 1; break; }
                if (in->op == IR_LEA || in->op == IR_JMP || in->op == IR_BRA || in->op == IR_BCC || in->op == IR_DBCC || in->op == IR_NOP) continue;
                int src_sz = (in->op == IR_BIT ? 4 : in->op == IR_MUL ? 2 : in->op == IR_CCR_OP ? 2 : (int)in->sz);
                int dst_sz = (in->op == IR_BIT ? 1 : in->op == IR_SCC ? 1 : in->op == IR_MOVE_FROM_SR ? 2 : (int)in->sz);
                int dst_wr = (in->op != IR_CMP && in->op != IR_CMPA && in->op != IR_TST && !(in->op == IR_BIT && in->subop == 0));
                for (int side = 0; side < 2 && !sp_bad; side++) {
                    const m68k_ea_t *ea = side == 0 ? &in->src : &in->dst;
                    int esz = side == 0 ? src_sz : dst_sz;
                    int is_w = side == 0 ? 0 : dst_wr;
                    if (ea->mode == EA_DN || ea->mode == EA_AN || ea->mode == EA_IMM || ea->mode == EA_ABS || ea->mode == EA_PCIX) continue;
                    if (ea->reg != 7) continue;
                    int inc = (int)szinc((uint32_t)esz, 7);
                    if (ea->mode == EA_IND) {
                        SP_ACC(sp_d, sp_d + esz, is_w, esz > 1);
                    } else if (ea->mode == EA_D16) {
                        SP_ACC(sp_d + ea->disp, sp_d + ea->disp + esz, is_w, esz > 1);
                    } else if (ea->mode == EA_PI) {
                        SP_ACC(sp_d, sp_d + esz, is_w, esz > 1);
                        sp_d += inc;
                    } else if (ea->mode == EA_PD) {
                        sp_d -= inc;
                        SP_ACC(sp_d, sp_d + esz, is_w, esz > 1);
                    } else {
                        sp_bad = 1;
                    }
                }
            }
#undef SP_ACC
            if (!sp_bad && (sp_acc >= 3 || (sp_acc >= 2 && !sp_wr) || sp_acc_loop > 0) &&
                sp_min >= -1024 && sp_max <= 1024 && sp_max > sp_min &&
                (!sp_wr || fast_smc || (sw_max - sw_min) <= 4096)) {
                uint32_t lo_req = sp_min < 0 ? (uint32_t)(-sp_min) : 0u;
                uint32_t hi_lim = w0->size - (sp_max > 0 ? (uint32_t)sp_max : 0u);
                if (lo_req < hi_lim) {
                    hoist_a7 = 1;
                    a7_lo_req = lo_req; a7_hi_lim = hi_lim;
                    a7_even = (uint8_t)sp_ev; a7_wr = (uint8_t)sp_wr;
                    a7_wr_lo = sw_min; a7_wr_hi = sw_max;
                }
            }
        }
    }

    if (hoist_guard || hoist_a7) {
        /* Emit unhoisted fallback body in dedicated j->slow region (keeps j->hot 100% dense for L1i/iTLB!) */
        uint8_t *Lgeneric = j->slow.p;
        emit_block_body(j, st, pc, ir, n, S, &j->slow, 0, 0, 0, 0, 0);
        for (int r = 0; r < 7; r++) {
            if (!(hoist_guard & (1u << r))) continue;
            x_mov_rm(a, 4, RAX, AREG(r));
            if (h_lo_req[r] == 0) {
                x_alu_ri(a, X_CMP, 4, RAX, (int32_t)h_hi_lim[r]);
                x_jcc_abs(a, CC_AE, Lgeneric);
            } else {
                x_lea(a, 4, RCX, XM(RAX, -(int32_t)h_lo_req[r]));
                x_alu_ri(a, X_CMP, 4, RCX, (int32_t)(h_hi_lim[r] - h_lo_req[r]));
                x_jcc_abs(a, CC_AE, Lgeneric);
            }
            if (h_even[r] && chk_align) {
                x_test_ri(a, 1, RAX, 1);
                x_jcc_abs(a, CC_NE, Lgeneric);
            }
            if (h_wr[r] && j->win_has_code[0] && !fast_smc) {
                if (h_wr_lo[r]) x_lea(a, 4, RDX, XM(RAX, h_wr_lo[r])); else x_mov_rr(a, 4, RDX, RAX);
                x_shift_ri(a, X_SHR, 4, RDX, 12);
                x_alu_mi(a, X_CMP, 1, XMX(RBX, RDX, 0, OFF_DIRTY(0)), 0);
                x_jcc_abs(a, CC_NE, Lgeneric);
                if (h_wr_hi[r] - 1 > h_wr_lo[r]) {
                    x_lea(a, 4, RDX, XM(RAX, h_wr_hi[r] - 1));
                    x_shift_ri(a, X_SHR, 4, RDX, 12);
                    x_alu_mi(a, X_CMP, 1, XMX(RBX, RDX, 0, OFF_DIRTY(0)), 0);
                    x_jcc_abs(a, CC_NE, Lgeneric);
                }
            }
        }
        if (hoist_a7) {
            if (a7_lo_req == 0) {
                x_alu_ri(a, X_CMP, 4, RBP, (int32_t)a7_hi_lim);
                x_jcc_abs(a, CC_AE, Lgeneric);
            } else {
                x_lea(a, 4, RCX, XM(RBP, -(int32_t)a7_lo_req));
                x_alu_ri(a, X_CMP, 4, RCX, (int32_t)(a7_hi_lim - a7_lo_req));
                x_jcc_abs(a, CC_AE, Lgeneric);
            }
            if (a7_even && chk_align) {
                x_test_ri(a, 1, RBP, 1);
                x_jcc_abs(a, CC_NE, Lgeneric);
            }
            if (a7_wr && j->win_has_code[0] && !fast_smc) {
                if (a7_wr_lo) x_lea(a, 4, RDX, XM(RBP, a7_wr_lo)); else x_mov_rr(a, 4, RDX, RBP);
                x_shift_ri(a, X_SHR, 4, RDX, 12);
                x_alu_mi(a, X_CMP, 1, XMX(RBX, RDX, 0, OFF_DIRTY(0)), 0);
                x_jcc_abs(a, CC_NE, Lgeneric);
                if (a7_wr_hi - 1 > a7_wr_lo) {
                    x_lea(a, 4, RDX, XM(RBP, a7_wr_hi - 1));
                    x_shift_ri(a, X_SHR, 4, RDX, 12);
                    x_alu_mi(a, X_CMP, 1, XMX(RBX, RDX, 0, OFF_DIRTY(0)), 0);
                    x_jcc_abs(a, CC_NE, Lgeneric);
                }
            }
        }
        emit_block_body(j, st, pc, ir, n, S, &j->hot, hoist_fixed, hoist_d8ix, hoist_d8ix_src, hoist_a7, 1);
    } else {
        emit_block_body(j, st, pc, ir, n, S, &j->hot, 0, 0, 0, 0, 1);
    }
    /* Mark all translated code spans dirty (handles non-contiguous spans from inlined BRA/JMP) */
    {
        int promoted = 0;
        uint32_t span_lo = 0, span_hi = 0;
        for (int i = 0; i < n; i++) {
            if (ir[i].op == IR_FALLBACK || ir[i].next_pc <= ir[i].pc) continue;
            if (span_hi == ir[i].pc && span_hi > span_lo) {
                span_hi = ir[i].next_pc;
            } else {
                if (span_hi > span_lo && mark_dirty(j, st, span_lo, span_hi)) promoted = 1;
                span_lo = ir[i].pc;
                span_hi = ir[i].next_pc;
            }
        }
        if (span_hi > span_lo && mark_dirty(j, st, span_lo, span_hi)) promoted = 1;
        if (promoted) return NULL;   /* a writable window just gained code: caller flushes and recompiles with SMC checks */
    }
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
    if (pc <= 0x00FFFFFFu) j->flat_jt[pc] = (uint32_t)(entry - j->buf);
    for (int i = j->phash[(pc >> 1) & (PATCH_HASH - 1)]; i >= 0; i = j->ppool[i].next)
        if (j->ppool[i].pc == pc) { x_patch_rel32(j->ppool[i].end, entry); j->stat[ST_PATCHES]++; }
}

/* ============================================================================================================ stubs, create, flush, run */
static void emit_stubs(m68k_jit_t *j, m68k_jit_state_t *unused)
{
    (void)unused;
    x64_t *a = &j->hot;
    /* miss MUST be at j->buf + 0 so zero entries in flat_jt resolve directly to j->miss! */
    j->miss = a->p;
    x_mov_mr(a, 4, XM(RBX, OFF_PC), RAX);
    x_mov_ri(a, 4, RAX, 0);
    x64_label Lexit_c; x_label_init(&Lexit_c);
    x_jmp_l(a, &Lexit_c, 0);
    /* enter(st, target): save, load the pinned registers, jump */
    j->enter = a->p;
    x_push_r(a, RBX); x_push_r(a, RBP); x_push_r(a, R12); x_push_r(a, R13); x_push_r(a, R14); x_push_r(a, R15);
#ifdef _WIN32
    x_push_r(a, RSI); x_push_r(a, RDI);
#endif
    x_alu_ri(a, X_SUB, 8, RSP, CALL_FRAME);
    x_mov_rr(a, 8, RBX, ARG1);
    x_mov_rm(a, 4, RBP, AREG(7));
    x_mov_rm(a, 4, R15, XM(RBX, OFF_ICOUNT));
    x_mov_rm(a, 8, R14, XM(RBX, OFF_WINPTR(0)));
    x_mov_ri(a, 8, R12, (uint64_t)(uintptr_t)j->buf);
    x_jmp_r(a, ARG2);
    /* exit_common: eax = reason */
    j->exit_common = a->p;
    x_label_bind(a, &Lexit_c);
    x_mov_mr(a, 4, AREG(7), RBP);
    x_mov_mr(a, 4, XM(RBX, OFF_ICOUNT), R15);
    x_alu_ri(a, X_ADD, 8, RSP, CALL_FRAME);
#ifdef _WIN32
    x_pop_r(a, RDI); x_pop_r(a, RSI);
#endif
    x_pop_r(a, R15); x_pop_r(a, R14); x_pop_r(a, R13); x_pop_r(a, R12); x_pop_r(a, RBP); x_pop_r(a, RBX);
    x_ret(a);
    /* dispatch: eax = guest pc (masked); jump to its block or leave for C (used by fallback & 32-bit mode) */
    j->dispatch = a->p;
    x_mov_rr(a, 4, RCX, RAX);
    x_shift_ri(a, X_SHR, 4, RCX, 12);
    x_mov_ri(a, 8, RDX, (uint64_t)(uintptr_t)j->jtab);
    x_mov_rm(a, 8, RCX, XMX(RDX, RCX, 3, 0));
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
            x_alu_ri(a, X_SUB, 8, RSP, CALL_FRAME);
            /* Win64: consume EDX (value) before ECX (address) before loading ctx. */
            if (wr) {
                if (smc) x_mov_mr(a, 8, XM(RBX, OFF_SCR(7)), RCX);
                if (k < 2) x_movzx_rr(a, 4, 1 << k, ARG3, RDX);
#ifdef _WIN32
                else x_mov_rr(a, 4, ARG3, RDX);
#endif
            }
            x_mov_rr(a, 4, ARG2, RCX);
            x_mov_rm(a, 8, ARG1, XM(RBX, OFF_CTX));
            x_call_m(a, XM(RBX, wr ? OFF_WR(k) : OFF_RD(k)));
            x_alu_ri(a, X_ADD, 8, RSP, CALL_FRAME);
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
                x_alu_ri(a, X_SUB, 8, RSP, CALL_FRAME);
                x_mov_ri(a, 8, ARG1, (uint64_t)(uintptr_t)j);
                x_mov_rm(a, 4, ARG2, XM(RBX, OFF_SCR(7)));
                x_mov_ri(a, 4, ARG3, (uint32_t)(1u << k));
                x_mov_ri(a, 8, RAX, (uint64_t)(uintptr_t)jit_smc_overlap);
                x_call_r(a, RAX);
                x_alu_ri(a, X_ADD, 8, RSP, CALL_FRAME);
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

/* Keep the flat jump table contiguous with, but never executable like, the code cache. */
static void *map_cache(size_t size, size_t code_size)
{
#ifdef _WIN32
    DWORD old;
    void *p = VirtualAlloc(NULL, size, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    if (p && code_size && !VirtualProtect(p, code_size, PAGE_EXECUTE_READWRITE, &old)) {
        VirtualFree(p, 0, MEM_RELEASE);
        return NULL;
    }
#else
    void *p = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
    if (p == MAP_FAILED) return NULL;
    if (code_size && mprotect(p, code_size, PROT_READ | PROT_WRITE | PROT_EXEC) != 0) {
        munmap(p, size);
        return NULL;
    }
#endif
    return p;
}

static void unmap_cache(void *p, size_t size)
{
    if (!p) return;
#ifdef _WIN32
    (void)size;
    VirtualFree(p, 0, MEM_RELEASE);
#else
    munmap(p, size);
#endif
}

m68k_jit_t *m68k_jit_create(void)
{
#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
    __builtin_cpu_init();
    if (!__builtin_cpu_supports("movbe") || !__builtin_cpu_supports("popcnt")) return NULL;
#endif
    m68k_jit_t *j = calloc(1, sizeof *j);
    if (!j) return NULL;
    j->buf = map_cache(BUF_BYTES + FLAT_JT_BYTES, BUF_BYTES);
    j->jtab = map_cache((size_t)JT_PAGES * sizeof *j->jtab, 0);
    j->code_bmp = calloc((1u << 20) + 4, 1);
    if (!j->buf || !j->jtab || !j->code_bmp) { m68k_jit_destroy(j); return NULL; }
    j->flat_jt = (uint32_t *)(void *)(j->buf + BUF_BYTES);
    j->hot.p = j->buf; j->hot.end = j->buf + BUF_BYTES - COLD_BYTES - SLOW_BYTES;
    j->cold.p = j->hot.end; j->cold.end = j->cold.p + COLD_BYTES;
    j->slow.p = j->cold.end; j->slow.end = j->buf + BUF_BYTES;
    j->cold_start = j->cold.p;
    j->slow_start = j->slow.p;
    if (getenv("JIT_TEST_HOT_KB")) {                      /* test hook: a tiny code cache, so cache-full flushes happen all the time */
        size_t kb = (size_t)atoi(getenv("JIT_TEST_HOT_KB"));
        j->hot.end = j->buf + STUB_BYTES + SLACK + kb * 1024;
        j->cold.end = j->cold.p + SLACK + kb * 1024;
        j->slow.end = j->slow.p + SLACK + kb * 1024;
    }
    memset(j->phash, 0xff, sizeof j->phash);
    emit_stubs(j, NULL);
#ifdef _WIN32
    if (getenv("JIT_PROF")) fprintf(stderr, "JIT_PROF requires Linux SIGPROF; use JIT_STATS on Windows\n");
#else
    if (getenv("JIT_PROF")) prof_start(j);
#endif
    return j;
}

void m68k_jit_destroy(m68k_jit_t *j)
{
    if (!j) return;
#ifndef _WIN32
    if (g_prof_j == j) prof_dump();
#endif
    for (int i = 0; i < j->npt; i++) free(j->pt_list[i]);
    free(j->pt_list); free(j->pt_page); free(j->ppool); free(j->code_bmp);
    unmap_cache(j->jtab, (size_t)JT_PAGES * sizeof *j->jtab);
    unmap_cache(j->buf, BUF_BYTES + FLAT_JT_BYTES);
    free(j);
}

static void jit_flush_internal(m68k_jit_t *j, m68k_jit_state_t *st, int reset_whc)
{
    for (int i = 0; i < j->npt; i++) {
        uint32_t pg = j->pt_page[i];
        j->jtab[pg] = NULL;
        free(j->pt_list[i]);
        if (pg < 4096) memset(&j->flat_jt[pg << 12], 0, 4096 * sizeof(uint32_t));
    }   /* only the tables in use: a flush is cheap */
    j->npt = 0;
    j->nblk = 0;
    memset(j->phash, 0xff, sizeof j->phash);
    j->pn = 0;
    j->hot.p = j->hot_start; j->cold.p = j->cold_start; j->slow.p = j->slow_start;
    for (int w = 0; w < M68K_JIT_NWIN; w++) {
        for (uint32_t i = 0; i < M68K_JIT_DIRTY_PG; i++) {
            if (st->dirty[w][i]) {
                uint32_t pg = ((st->win[w].base >> 12) + i) & 0xfffff;
                if (st->page_dirty) st->page_dirty[pg] = 0;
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
    st->code_bmp = j->code_bmp;
    st->jbuf = j->buf;
    if (st->ccr_to_jf[1] == 0) {
        for (unsigned c = 0; c < 16; c++) {
            st->ccr_to_jf[c] = (uint16_t)(((c & 1) ? M68K_JF_C : 0) | ((c & 2) ? M68K_JF_V : 0)
                                        | ((c & 4) ? M68K_JF_Z : 0) | ((c & 8) ? M68K_JF_N : 0));
        }
        for (unsigned ah = 0; ah < 256; ah++) {
            st->ah_to_nzc[ah] = (uint8_t)(((ah & 0x80) >> 4) | ((ah & 0x40) >> 4) | (ah & 1));
        }
    }
    int32_t excess = 0;
    if (st->icount > 0x3fffffff) { excess = st->icount - 0x3fffffff; st->icount = 0x3fffffff; }   /* room for the SMC poison */
    st->poisoned = 0;
    int ret = M68K_JIT_DONE;
    for (;;) {
        if (st->jit_flush_req || (size_t)(j->hot.end - j->hot.p) < SLACK || (size_t)(j->cold.end - j->cold.p) < SLACK || (size_t)(j->slow.end - j->slow.p) < SLACK) {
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
        uint8_t *entry;
        if (st->addr_mask == 0x00FFFFFFu) {
            uint32_t off = j->flat_jt[pc];
            entry = off ? j->buf + off : NULL;
        } else {
            entry = jt_lookup(j, pc);
        }
        if (!entry) {
            entry = compile_block(j, st, pc);
            if (!entry) {                                     /* a writable window just gained code: flush old blocks without SMC checks and recompile */
                jit_flush_internal(j, st, 0);
                entry = compile_block(j, st, pc);
            }
            publish(j, pc, entry);
#ifdef _WIN32
            /* Includes the stubs on first use and any rel32 patches to older blocks. */
            FlushInstructionCache(GetCurrentProcess(), j->buf, BUF_BYTES);
#endif
        }
        j->stat[ST_ENTRIES]++;
        int reason = ((enter_fn)(void *)j->enter)(st, entry);
        if (st->poisoned) { st->icount += POISON_VALUE; st->poisoned = 0; }
        if (reason == 2) { j->stat[ST_STOPS]++; ret = M68K_JIT_STOP; break; }
        if (reason == 1) {
            if (st->jit_flush_req) continue;
            if (st->icount > 0) { j->stat[ST_TAILS]++; ret = M68K_JIT_TAIL; }
            else ret = M68K_JIT_DONE;
            break;
        }
    }
    st->icount += excess;
    return ret;
}
