#include "maxplus.h"
#include "via.h"
#include "rtc.h"
#include "kbd.h"
#include "scc.h"
#include "sony.h"

#include "PICOMMON.h"
#include "MINEM68K.h"
#include "cycle_table.h"
#include "m68k_jit.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

/* Required by third_party/minem/cfg/CNFUDPIC.h */
double HdlMultD = 1.0;

struct macplus {
    macplus_core_t core;
    macplus_opts_t opts;
    uint8_t       *mem;           /* contiguous 4 MB RAM + 128 KB ROM */
    uint8_t       *ram;           /* 4 MB (mem + 0) */
    uint8_t       *rom;           /* 128 KB (mem + 4 MB) */
    bool           rom_loaded;
    bool           overlay;

    macplus_via_t  via;
    macplus_rtc_t  rtc;
    macplus_kbd_t  kbd;
    macplus_scc_t  scc;
    macplus_sony_t sony;
    uint8_t        iwm_mode;

    /* Mouse state (injected into Mac OS low-mem globals on VBL, plus VIA button) */
    bool           mouse_pos_pending;
    bool           mouse_delta_pending;
    int            mouse_x, mouse_y;
    int            mouse_dx, mouse_dy;

    /* Scheduler / clock state */
    uint64_t       cycles_per_tick;
    uint64_t       cycles_per_sec;
    uint64_t       total_cycles;  /* exact cycle count at start of current slice */
    uint64_t       slice_start_cyc;
    int64_t        slice_budget;  /* cycles given to current CPU slice */
    bool           in_slice;
    uint64_t       total_ticks;
    uint64_t       next_vbl_cyc;
    uint64_t       next_rtc_cyc;
    bool           resync_req;

    /* Tier 2 idle-skip & HLE state */
    uint64_t       idle_poll_tick;
    uint64_t       idle_poll_cyc;
    uint32_t       idle_poll_cnt;
    uint32_t       idle_streak;
    bool           idle_skipped_this_tick;
    uint64_t       idle_wake_until;
    uint64_t       stat_idle_skips;
    uint64_t       stat_hle_blockmv;

    /* MINEM68K interface */
    ui3b           ipl_byte;
    ATTer          att[8];

    /* x86-64 JIT interface */
    m68k_jit_t      *jit;
    m68k_jit_state_t jst;
    int32_t          jst_stolen;
    uint16_t         cyc_base[65536];
    uint16_t         cyc_alt[65536];
    uint16_t         cyc_decode[65536];
    int              max_decode;
    bool             in_sony;
    uint8_t          page_dirty[4096];
    int              jit_stats_level;
    uint64_t         jit_hooks, jit_ran, jit_fallbacks, jit_cold;
    uint64_t         fb_op[65536];

    /* Debug tracking */
    uint32_t       last_mmio_addr;
    bool           last_mmio_wr;
    uint32_t       last_mmio_val;
    uint64_t       mmio_count;
};

/* Active machine pointer (MINEM68K is single-instance) */
static macplus_t *G = NULL;

/* ---- Forward declarations ---- */
static void rebuild_att_and_jit(macplus_t *m);
static int  jit_hook_fn(void);

/* ---- MINEM68K required external callbacks ---- */
void customreset(void)
{
    if (!G) return;
    via_init(&G->via);
    scc_init(&G->scc);
    kbd_init(&G->kbd);
    G->overlay = true;
    rebuild_att_and_jit(G);
}

blnr MemAccessNtfy(ATTep p)
{
    (void)p;
    return falseblnr;
}

void mm_irq_ack(int level)
{
    (void)level; /* Mac Plus VIA/SCC interrupts are level-triggered */
}

/* ---- Exact current cycle inside or outside a slice ---- */
uint64_t macplus_now_cycles(const macplus_t *m)
{
    if (!m->in_slice) return m->total_cycles;
    int64_t rem = (int64_t)(CM_jit_get_budget() / kCycleScale);
    int64_t elapsed = m->slice_budget - rem;
    if (elapsed < 0) elapsed = 0;
    return m->slice_start_cyc + (uint64_t)elapsed;
}

void macplus_schedule_resync(macplus_t *m)
{
    m->resync_req = true;
}

void macplus_update_ipl(macplus_t *m)
{
    uint8_t lvl = 0;
    if (m->scc.irq_out) lvl = 2;
    else if (m->via.irq_out) lvl = 1;
    m->ipl_byte = lvl;
}

void macplus_set_overlay(macplus_t *m, bool on)
{
    if (m->overlay == on) return;
    m->overlay = on;
    rebuild_att_and_jit(m);
}

/* ---- Hardware bus dispatch (MMDV_Access) ---- */
ui5b MMDV_Access(ATTep p, ui5b Data, blnr WriteMem, blnr ByteSize, CPTR addr)
{
    (void)p;
    macplus_t *m = G;
    addr &= 0x00FFFFFFu;
    m->last_mmio_addr = addr;
    m->last_mmio_wr = WriteMem != 0;
    m->last_mmio_val = Data;
    m->mmio_count++;

    /* 0xE80000 - 0xEFFFFF: 6522 VIA (even addresses, reg = (addr >> 9) & 0xF) */
    if (addr >= 0xE80000u && addr < 0xF00000u) {
        if (ByteSize && ((addr & 1u) == 0)) {
            unsigned reg = (addr >> 9) & 0x0Fu;
            if (WriteMem) {
                via_write(&m->via, m, &m->rtc, &m->kbd, reg, (uint8_t)(Data & 0xFFu));
                return 0;
            }
            return via_read(&m->via, m, &m->rtc, &m->kbd, reg);
        }
        return 0xFFu;
    }

    /* 0xF40000 - 0xF4FFFF: .Sony extension trap block (16-bit writes) */
    if (addr >= MACPLUS_EXTN_BASE && addr < MACPLUS_EXTN_BASE + 0x10000u) {
        if (!ByteSize && WriteMem && ((addr & 1u) == 0)) {
            m->in_sony = true;
            sony_extn_write16(&m->sony, m, (addr >> 1) & 0x0Fu, (uint16_t)(Data & 0xFFFFu));
            m->in_sony = false;
        }
        return 0;
    }

    /* 0x800000 - 0xBFFFFF: Zilog 8530 SCC (Read at 0x800000..9FFFFF even, Write at 0xA00000..BFFFFF odd) */
    if (addr >= 0x800000u && addr < 0xC00000u) {
        if (ByteSize) {
            unsigned reg = (addr >> 1) & 0x03u;
            if (WriteMem) {
                scc_write(&m->scc, reg, (uint8_t)(Data & 0xFFu));
                return 0;
            }
            return scc_read(&m->scc, reg);
        }
        return 0;
    }

    /* 0xC00000 - 0xDFFFFF: IWM (minimal register stub for ROM boot while using .Sony HLE) */
    if (addr >= 0xC00000u && addr < 0xE00000u) {
        unsigned reg = (addr >> 9) & 0x0Fu;
        if (WriteMem && reg == 15) {
            m->iwm_mode = (uint8_t)(Data & 0x1Fu);
            return 0;
        }
        return m->iwm_mode & 0x1Fu;
    }

    /* 0x580000 - 0x5FFFFF: NCR 5380 SCSI (stubbed) */
    if (addr >= 0x580000u && addr < 0x600000u) {
        return 0x00u;
    }

    /* ROM writes or unmapped open bus */
    return 0;
}

/* ---- Direct guest memory helpers for devices (.Sony, Mouse) ---- */
uint8_t macplus_vm_rd8(macplus_t *m, uint32_t addr)
{
    addr &= 0x00FFFFFFu;
    if (!m->overlay && addr < MACPLUS_RAM_SIZE) return m->ram[addr];
    if (addr >= 0x400000u && addr < 0x500000u) return m->rom[addr & (MACPLUS_ROM_SIZE - 1)];
    if (m->overlay && addr < 0x200000u) return m->rom[addr & (MACPLUS_ROM_SIZE - 1)];
    if (m->overlay && addr >= 0x600000u && addr < 0x800000u) return m->ram[addr - 0x600000u];
    return 0;
}

uint16_t macplus_vm_rd16(macplus_t *m, uint32_t addr)
{
    return (uint16_t)(((uint16_t)macplus_vm_rd8(m, addr) << 8) | macplus_vm_rd8(m, addr + 1));
}

uint32_t macplus_vm_rd32(macplus_t *m, uint32_t addr)
{
    return ((uint32_t)macplus_vm_rd16(m, addr) << 16) | macplus_vm_rd16(m, addr + 2);
}

void macplus_vm_wr8(macplus_t *m, uint32_t addr, uint8_t v)
{
    addr &= 0x00FFFFFFu;
    if (!m->overlay && addr < MACPLUS_RAM_SIZE) {
        m->ram[addr] = v;
        if (m->in_sony && m->page_dirty[addr >> 12]) {
            m->jst.jit_flush_req = 1;
        }
    } else if (m->overlay && addr >= 0x600000u && addr < 0x800000u) {
        m->ram[addr - 0x600000u] = v;
    }
}

void macplus_vm_wr16(macplus_t *m, uint32_t addr, uint16_t v)
{
    macplus_vm_wr8(m, addr, (uint8_t)(v >> 8));
    macplus_vm_wr8(m, addr + 1, (uint8_t)(v & 0xFFu));
}

void macplus_vm_wr32(macplus_t *m, uint32_t addr, uint32_t v)
{
    macplus_vm_wr16(m, addr, (uint16_t)(v >> 16));
    macplus_vm_wr16(m, addr + 2, (uint16_t)(v & 0xFFFFu));
}

/* ---- JIT Bridge (wrapping third_party/m68k_jit) ---- */
static void ccr_to_st(unsigned ccr, m68k_jit_state_t *st)
{
    st->flags = ((ccr & 2) ? M68K_JF_V : 0) | ((ccr & 1) ? M68K_JF_C : 0)
              | ((ccr & 4) ? M68K_JF_Z : 0) | ((ccr & 8) ? M68K_JF_N : 0);
    st->x_flag = (ccr >> 4) & 1;
}

static unsigned st_to_ccr(const m68k_jit_state_t *st)
{
    return ((st->flags & M68K_JF_V) ? 2u : 0u) | ((st->flags & M68K_JF_C) ? 1u : 0u)
         | ((st->flags & M68K_JF_Z) ? 4u : 0u) | ((st->flags & M68K_JF_N) ? 8u : 0u)
         | (st->x_flag ? 16u : 0u);
}

static void jb_enter(macplus_t *m)
{
    CM_jit_set_sr_hi(m->jst.sr_hi);
    CM_jit_set_budget((si5r)(((int64_t)m->jst.icount + m->jst_stolen) * kCycleScale));
}

static void jb_leave(macplus_t *m)
{
    int32_t real = (int32_t)(CM_jit_get_budget() / kCycleScale);
    m->jst.icount = real - m->jst_stolen;
    if (CM_jit_must_look()) {
        m->jst_stolen += m->jst.icount;
        m->jst.icount = 0;
    } else if (m->jst.jit_flush_req && !m->jst.poisoned) {
        m->jst.poisoned = 1;
        m->jst.icount -= 0x40000000;
    }
}

static uint32_t cb_rd8(void *c, uint32_t a)
{
    macplus_t *m = (macplus_t *)c;
    m->jit_cold++;
    if (!m->overlay && a >= 0xE80000u && a < 0xF00000u && (a & 1u) == 0) {
        m->mmio_count++;
        jb_enter(m);
        uint32_t v = via_read(&m->via, m, &m->rtc, &m->kbd, (a >> 9) & 0x0Fu);
        jb_leave(m);
        return v;
    }
    jb_enter(m);
    uint32_t v = get_vm_byte(a);
    jb_leave(m);
    return v;
}
static uint32_t cb_rd16(void *c, uint32_t a) { macplus_t *m = (macplus_t *)c; m->jit_cold++; jb_enter(m); uint32_t v = get_vm_word(a); jb_leave(m); return v; }
static uint32_t cb_rd32(void *c, uint32_t a) { macplus_t *m = (macplus_t *)c; m->jit_cold++; jb_enter(m); uint32_t v = get_vm_long(a); jb_leave(m); return v; }
static void cb_wr8(void *c, uint32_t a, uint32_t v)
{
    macplus_t *m = (macplus_t *)c;
    m->jit_cold++;
    if (!m->overlay && a >= 0xE80000u && a < 0xF00000u && (a & 1u) == 0) {
        m->mmio_count++;
        jb_enter(m);
        via_write(&m->via, m, &m->rtc, &m->kbd, (a >> 9) & 0x0Fu, (uint8_t)(v & 0xFFu));
        jb_leave(m);
        return;
    }
    jb_enter(m);
    put_vm_byte(a, (ui3r)v);
    jb_leave(m);
}
static void cb_wr16(void *c, uint32_t a, uint32_t v) { macplus_t *m = (macplus_t *)c; m->jit_cold++; jb_enter(m); put_vm_word(a, (ui4r)v); jb_leave(m); }
static void cb_wr32(void *c, uint32_t a, uint32_t v) { macplus_t *m = (macplus_t *)c; m->jit_cold++; jb_enter(m); put_vm_long(a, (ui5r)v); jb_leave(m); }

static void invalidate_ram_range(macplus_t *m, uint32_t addr, uint32_t len)
{
    if (!m->jit || len == 0) return;
    uint32_t start = addr & 0x00FFFFFFu;
    if (start >= MACPLUS_RAM_SIZE) return;
    uint32_t end = start + len;
    if (end > MACPLUS_RAM_SIZE) end = MACPLUS_RAM_SIZE;
    uint32_t p0 = start >> 12;
    uint32_t p1 = (end - 1) >> 12;
    for (uint32_t pg = p0; pg <= p1; pg++) {
        if (m->page_dirty[pg]) {
            m->jst.jit_flush_req = 1;
            return;
        }
    }
}

static int cb_fallback(void *c, m68k_jit_state_t *st)
{
    macplus_t *m = (macplus_t *)c;
    ui5r pc, ccr;
    m->jit_fallbacks++;
    uint16_t op = (m->jit_stats_level >= 2 || m->opts.fast_smc || m->opts.hle || m->opts.idle_skip)
                  ? macplus_vm_rd16(m, st->pc) : 0;
    if (m->jit_stats_level >= 2) m->fb_op[op]++;

    /* Tier 2 HLE: native _BlockMove (0xA02E / 0xA22E) when trap vector points to ROM */
    if (m->opts.hle && (op == 0xA02Eu || op == 0xA22Eu) && (st->sr_hi & 0x2000u) && !(st->sr_hi & 0x8000u)) {
        uint32_t vec = macplus_vm_rd32(m, 0x0400u + 0x2Eu * 4u) & 0x00FFFFFFu;
        if (vec >= 0x400000u && vec < 0x420000u) {
            int32_t cnt = (int32_t)st->d[0];
            uint32_t src = st->a[0] & 0x00FFFFFFu;
            uint32_t dst = st->a[1] & 0x00FFFFFFu;
            if (cnt <= 0) {
                st->d[0] = 0;
                st->flags = M68K_JF_Z;
                st->pc = (st->pc + 2u) & 0x00FFFFFFu;
                st->icount -= 40;
                m->stat_hle_blockmv++;
                return st->icount <= 0 || CM_jit_must_look();
            }
            uint32_t ucnt = (uint32_t)cnt;
            bool src_ok = (src + ucnt <= MACPLUS_RAM_SIZE + MACPLUS_ROM_SIZE);
            bool dst_ok = (dst + ucnt <= MACPLUS_RAM_SIZE);
            if (src_ok && dst_ok && ucnt <= MACPLUS_RAM_SIZE) {
                memmove(m->ram + dst, m->mem + src, ucnt);
                invalidate_ram_range(m, dst, ucnt);
                st->d[0] = 0;
                st->flags = M68K_JF_Z;
                st->pc = (st->pc + 2u) & 0x00FFFFFFu;
                /* Approximate 68000 _BlockMove timing (~7 cycles/byte + 48 overhead) */
                int32_t cost = 48 + (int32_t)(ucnt * 7u);
                st->icount -= cost;
                m->stat_hle_blockmv++;
                return st->icount <= 0 || CM_jit_must_look();
            }
        }
    }

    /* Tier 2 fast-smc safety: flush JIT when OS moves/loads/patches code via traps */
    if (m->opts.fast_smc) {
        if (op == 0xA02Eu || op == 0xA22Eu) {
            int32_t cnt = (int32_t)st->d[0];
            if (cnt > 0) invalidate_ram_range(m, st->a[1], (uint32_t)cnt);
        } else if (op == 0xA9F0u || op == 0xA9F1u || op == 0xA047u || op == 0xA247u || op == 0xA647u) {
            st->jit_flush_req = 1;
        }
    }

    /* Tier 2 idle-skip: detect tight OS GetNextEvent/EventAvail/WaitNextEvent spin within one VBL tick */
    if (m->opts.idle_skip && (op == 0xA970u || op == 0xA971u || op == 0xA860u)) {
        uint64_t now = m->slice_start_cyc + (uint64_t)(m->slice_budget - ((int64_t)st->icount + m->jst_stolen));
        if (m->idle_poll_tick == m->total_ticks && now >= m->idle_poll_cyc && (now - m->idle_poll_cyc) < 16000ULL) {
            m->idle_poll_cnt++;
        } else {
            m->idle_poll_tick = m->total_ticks;
            m->idle_poll_cnt = 1;
        }
        m->idle_poll_cyc = now;
        bool input_idle = (m->total_ticks >= m->idle_wake_until)
                       && (m->kbd.q_head == m->kbd.q_tail)
                       && !m->kbd.have_result
                       && !m->kbd.timer_expire
                       && !m->mouse_pos_pending
                       && !m->mouse_delta_pending
                       && (m->via.mouse_btn_up == 1);
        /* Once in a proven idle streak (>=2 consecutive idle ticks) with empty OS EventQueue (0x014C),
         * allow 1 full GetNextEvent + app idle tick to execute, then skip immediately on the 2nd poll! */
        uint32_t need_polls = 3;
        if (m->idle_streak >= 2 && (op == 0xA970u || op == 0xA860u) &&
            macplus_vm_rd32(m, 0x014Cu) == 0) {
            need_polls = 2;
        }
        if (m->idle_poll_cnt >= need_polls && input_idle && !CM_jit_must_look() && st->icount > 2000 && m->jst_stolen == 0) {
            /* Fast-forward straight to end of slice (next VBL / timer event)! */
            st->icount = 0;
            CM_jit_set_budget(0);
            m->idle_skipped_this_tick = true;
            m->stat_idle_skips++;
            return 1;
        }
    }

    CM_jit_set_state(st->d, st->a, st->pc, st_to_ccr(st));
    jb_enter(m);
    int rc = CM_jit_step();
    CM_jit_get_state(st->d, st->a, &pc, &ccr);
    st->pc = pc & 0x00FFFFFFu;
    st->sr_hi = CM_jit_get_sr_hi();
    ccr_to_st(ccr, st);
    if (rc < 0) {
        jb_leave(m);
        return 1;
    }
    jb_leave(m);
    return rc != 0 || CM_jit_must_look();
}

static int jit_hook_fn(void)
{
    macplus_t *m = G;
    if (!m || !m->jit || m->overlay) return 0; /* run boot overlay in interpreter */
    si5r v = CM_jit_get_budget();
    m->jit_hooks++;
    if (m->opts.relax_slice) {
        if (v <= 0 || (v % kCycleScale) != 0) return 0;
    } else {
        if (v <= 32 * kCycleScale || (v % kCycleScale) != 0) return 0;
    }

    ui5r pc, ccr;
    CM_jit_get_state(m->jst.d, m->jst.a, &pc, &ccr);
    m->jst.pc = pc & 0x00FFFFFFu;
    m->jst.sr_hi = CM_jit_get_sr_hi();
    ccr_to_st(ccr, &m->jst);
    m->jst.icount = v / kCycleScale;
    m->jst_stolen = 0;

    uint32_t pc0 = m->jst.pc;
    int32_t  ic0 = m->jst.icount;
    (void)m68k_jit_run(m->jit, &m->jst);

    if (m->jst.pc == pc0 && m->jst.icount == ic0 && m->jst_stolen == 0) return 0;
    m->jit_ran++;
    CM_jit_set_sr_hi(m->jst.sr_hi);
    CM_jit_set_state(m->jst.d, m->jst.a, m->jst.pc, st_to_ccr(&m->jst));
    CM_jit_set_budget((si5r)(((int64_t)m->jst.icount + m->jst_stolen) * kCycleScale));
    return 1;
}

static void init_jit_cycle_table(macplus_t *m)
{
    m->max_decode = 0;
    for (int op = 0; op < 65536; op++) {
        unsigned fam = CM_FAM[op];
        int dec = CM_jit_decode_cost((unsigned)op);
        int base = CM_BASE[op], alt = CM_ALT[op];
        if (dec > m->max_decode) m->max_decode = dec;
        if (fam == 255) base = alt = dec;
        else if (fam == 2) { /* Bcc */ }
        else if (fam == 3 || fam == 7) {
            int cc = (op >> 8) & 15;
            if (cc == 0) base = alt;
            else if (cc == 1) alt = base;
        } else {
            alt = base;
        }
        m->cyc_base[op] = (uint16_t)base;
        m->cyc_alt[op] = (uint16_t)alt;
        m->cyc_decode[op] = (uint16_t)dec;
    }
}

/* ---- Build MINEM68K ATT and JIT memory windows ---- */
static void rebuild_att_and_jit(macplus_t *m)
{
    int n = 0;
    if (m->overlay) {
        /* 0x000000 - 0x1FFFFF -> ROM (128 KB mirrored) */
        ATTep e = &m->att[n++];
        memset(e, 0, sizeof(*e));
        e->cmpmask = 0x00E00000u;
        e->cmpvalu = 0x00000000u;
        e->usemask = MACPLUS_ROM_SIZE - 1;
        e->usebase = m->rom;
        e->Access  = kATTA_readreadymask | kATTA_mmdvmask;

        /* 0x400000 - 0x4FFFFF -> ROM (128 KB mirrored) */
        e = &m->att[n++];
        memset(e, 0, sizeof(*e));
        e->cmpmask = 0x00F00000u;
        e->cmpvalu = 0x00400000u;
        e->usemask = MACPLUS_ROM_SIZE - 1;
        e->usebase = m->rom;
        e->Access  = kATTA_readreadymask | kATTA_mmdvmask;

        /* 0x600000 - 0x7FFFFF -> RAM (first 2 MB during overlay) */
        e = &m->att[n++];
        memset(e, 0, sizeof(*e));
        e->cmpmask = 0x00E00000u;
        e->cmpvalu = 0x00600000u;
        e->usemask = 0x001FFFFFu;
        e->usebase = m->ram;
        e->Access  = kATTA_readreadymask | kATTA_writereadymask;
    } else {
        /* 0x000000 - 0x3FFFFF -> 4 MB RAM */
        ATTep e = &m->att[n++];
        memset(e, 0, sizeof(*e));
        e->cmpmask = 0x00C00000u;
        e->cmpvalu = 0x00000000u;
        e->usemask = MACPLUS_RAM_SIZE - 1;
        e->usebase = m->ram;
        e->Access  = kATTA_readreadymask | kATTA_writereadymask;

        /* 0x400000 - 0x4FFFFF -> 128 KB ROM (mirrored) */
        e = &m->att[n++];
        memset(e, 0, sizeof(*e));
        e->cmpmask = 0x00F00000u;
        e->cmpvalu = 0x00400000u;
        e->usemask = MACPLUS_ROM_SIZE - 1;
        e->usebase = m->rom;
        e->Access  = kATTA_readreadymask | kATTA_mmdvmask;
    }

    /* Catch-all MMIO device handler */
    ATTep dev = &m->att[n++];
    memset(dev, 0, sizeof(*dev));
    dev->cmpmask = 0;
    dev->cmpvalu = 0;
    dev->Access  = kATTA_mmdvmask;
    dev->MMDV    = 1;
    dev->Next    = NULL;

    for (int i = n - 2; i >= 0; i--) m->att[i].Next = &m->att[i + 1];
    SetHeadATTel(&m->att[0]);

    /* Update JIT flat windows (used whenever overlay == false) */
    if (m->jit) {
        memset(m->jst.win, 0, sizeof(m->jst.win));
        m->jst.win[0].ptr  = m->ram;
        m->jst.win[0].base = 0x000000u;
        m->jst.win[0].size = MACPLUS_RAM_SIZE;
        m->jst.win[0].wr   = 1;

        m->jst.win[1].ptr  = m->rom;
        m->jst.win[1].base = 0x400000u;
        m->jst.win[1].size = MACPLUS_ROM_SIZE;
        m->jst.win[1].wr   = 0;

        m68k_jit_flush(m->jit, &m->jst);
    }
}

/* ---- Keyboard callbacks for VIA ---- */
static uint8_t kbd_cb_shift_in(void *ctx)  { macplus_t *m = (macplus_t *)ctx; return via_kbd_shift_in(&m->via, m); }
static void    kbd_cb_shift_out(void *ctx, uint8_t v) { macplus_t *m = (macplus_t *)ctx; via_kbd_shift_out(&m->via, m, v); }
static void    kbd_cb_set_cb2(void *ctx, uint8_t v)   { macplus_t *m = (macplus_t *)ctx; m->via.cb2 = v; }

/* ---- VBL tick processing (60.15 Hz) ---- */
static void handle_vbl_tick(macplus_t *m)
{
    if (m->idle_skipped_this_tick) {
        if (m->idle_streak < 1000) m->idle_streak++;
        m->idle_skipped_this_tick = false;
    } else {
        m->idle_streak = 0;
    }
    m->total_ticks++;
    via_set_irq_flag(&m->via, m, VIA_INT_CA1);

    /* Apply pending mouse movement to Mac OS low-memory globals (once SCC/MIE enabled) */
    if (m->scc.mie) {
        if (m->mouse_pos_pending) {
            uint32_t pos = (((uint32_t)(uint16_t)m->mouse_y) << 16) | (uint16_t)m->mouse_x;
            if (macplus_vm_rd32(m, 0x0828) != pos) {
                macplus_vm_wr32(m, 0x0828, pos);
                macplus_vm_wr32(m, 0x082C, pos);
                macplus_vm_wr8(m, 0x08CE, macplus_vm_rd8(m, 0x08CF));
            }
            m->mouse_pos_pending = false;
        } else if (m->mouse_delta_pending) {
            if (m->mouse_dx != 0 || m->mouse_dy != 0) {
                uint16_t y = (uint16_t)(macplus_vm_rd16(m, 0x0828) + m->mouse_dy);
                uint16_t x = (uint16_t)(macplus_vm_rd16(m, 0x082A) + m->mouse_dx);
                macplus_vm_wr16(m, 0x0828, y);
                macplus_vm_wr16(m, 0x082A, x);
                macplus_vm_wr8(m, 0x08CE, macplus_vm_rd8(m, 0x08CF));
                m->mouse_dx = m->mouse_dy = 0;
            }
            m->mouse_delta_pending = false;
        }
    }

    /* Keyboard inquiry timeout */
    kbd_tick_vbl(&m->kbd, kbd_cb_shift_out, kbd_cb_set_cb2, m);

    /* Pending .Sony disk mount */
    uint32_t mount_pc = 0, mount_data = 0;
    if (sony_poll_mount(&m->sony, &mount_pc, &mount_data)) {
        DiskInsertedPsuedoException(mount_pc, mount_data);
    }
}

/* ---- Machine Lifecycle ---- */
macplus_t *macplus_create(macplus_core_t core)
{
    return macplus_create_opts(core, NULL);
}

macplus_t *macplus_create_opts(macplus_core_t core, const macplus_opts_t *opts)
{
    macplus_t *m = (macplus_t *)calloc(1, sizeof(*m));
    if (!m) return NULL;
    m->core = core;
    if (opts) {
        m->opts = *opts;
    } else {
        m->opts.clock_scale = 1.0;
    }
    if (m->opts.clock_scale <= 0.0) m->opts.clock_scale = 1.0;
    m->cycles_per_tick = (uint64_t)llround((double)MACPLUS_CYCLES_PER_TICK * m->opts.clock_scale);
    if (m->cycles_per_tick < 1000ULL) m->cycles_per_tick = 1000ULL;
    m->cycles_per_sec  = (uint64_t)llround((double)MACPLUS_CLOCK_HZ * m->opts.clock_scale);
    if (m->cycles_per_sec < 60000ULL) m->cycles_per_sec = 60000ULL;

    /* Allocate RAM + ROM contiguously so r14+addr serves both RAM (0..4MB) and ROM (4MB..4MB+128KB)! */
    m->mem = (uint8_t *)calloc(1, MACPLUS_RAM_SIZE + MACPLUS_ROM_SIZE);
    if (!m->mem) {
        macplus_destroy(m);
        return NULL;
    }
    m->ram = m->mem;
    m->rom = m->mem + MACPLUS_RAM_SIZE;

    G = m;
    CM_init_add();
    CM_set_fIPL(&m->ipl_byte);
    MINEM68K_Init(&m->ipl_byte);
    CM_fold_static();

    via_init(&m->via);
    rtc_init(&m->rtc, 3000000000u);
    kbd_init(&m->kbd);
    scc_init(&m->scc);
    sony_init(&m->sony);

    if (core == CORE_JIT) {
        m->jit = m68k_jit_create();
        if (m->jit) {
            memset(&m->jst, 0, sizeof(m->jst));
            init_jit_cycle_table(m);
            m->jst.host_ctx        = m;
            m->jst.rd8             = cb_rd8;
            m->jst.rd16            = cb_rd16;
            m->jst.rd32            = cb_rd32;
            m->jst.wr8             = cb_wr8;
            m->jst.wr16            = cb_wr16;
            m->jst.wr32            = cb_wr32;
            m->jst.exec_fallback_1 = cb_fallback;
            m->jst.addr_mask       = 0x00FFFFFFu;
            m->jst.mode68000       = 1;
            m->jst.cyc_base        = m->cyc_base;
            m->jst.cyc_alt         = m->cyc_alt;
            m->jst.cyc_dbcc_exp    = 4;
            m->jst.cyc_shift       = 2;
            m->jst.cyc_movem_w     = 4;
            m->jst.cyc_movem_l     = 8;
            m->jst.cyc_mul_data    = 1;
            m->jst.cyc_bitdn_hi    = 2;
            m->jst.entry_slack     = m->max_decode;
            m->jst.cyc_decode      = m->cyc_decode;
            m->jst.stamp_precharge = 1;
            m->jst.fast_sys        = 1;
            m->jst.tier2_flags     = (m->opts.relax_slice   ? M68K_JIT_T2_RELAX_SLICE : 0u)
                                   | (m->opts.no_align      ? M68K_JIT_T2_NO_ALIGN    : 0u)
                                   | (m->opts.static_cycles ? M68K_JIT_T2_STATIC_CYC  : 0u)
                                   | (m->opts.fast_smc      ? M68K_JIT_T2_FAST_SMC    : 0u)
                                   | (m->opts.hle           ? M68K_JIT_T2_HLE_BLOCKMV : 0u)
                                   | (m->opts.idle_skip     ? M68K_JIT_T2_IDLE_HOOK   : 0u);
            m->jst.ipl_ptr         = &m->ipl_byte;
            m->jst.page_dirty      = m->page_dirty;
            CM_jit_hook            = jit_hook_fn;
            const char *js = getenv("JIT_STATS");
            if (js && *js && *js != '0') m->jit_stats_level = atoi(js);
        }
    } else {
        CM_jit_hook = NULL;
    }

    m->overlay = true;
    rebuild_att_and_jit(m);
    return m;
}

void macplus_destroy(macplus_t *m)
{
    if (!m) return;
    if (m->jit && m->jit_stats_level > 0) {
        ui5r pc, ccr;
        CM_jit_get_state(m->jst.d, m->jst.a, &pc, &ccr);
        fprintf(stderr, "maxplus dbg: pc=%06X overlay=%d ipl=%d via_ifr=%02X via_ier=%02X mmio_cnt=%llu last_mmio=%06X(%s %04X)\n",
                (unsigned)pc, m->overlay, m->ipl_byte, m->via.ifr, m->via.ier,
                (unsigned long long)m->mmio_count, m->last_mmio_addr,
                m->last_mmio_wr ? "W" : "R", m->last_mmio_val);
        fprintf(stderr, "maxplus jit: hooks=%llu ran=%llu fallbacks=%llu cold=%llu interp_insns=%lld idle_skips=%llu hle_bm=%llu\n",
                (unsigned long long)m->jit_hooks, (unsigned long long)m->jit_ran,
                (unsigned long long)m->jit_fallbacks, (unsigned long long)m->jit_cold,
                CM_insn_count(),
                (unsigned long long)m->stat_idle_skips,
                (unsigned long long)m->stat_hle_blockmv);
        m68k_jit_print_stats(m->jit, &m->jst, stderr);
        if (m->jit_stats_level >= 2) {
            uint64_t aline = 0, fline = 0, rte = 0, sr_ops = 0, other = 0;
            for (int op = 0; op < 65536; op++) {
                uint64_t cnt = m->fb_op[op];
                if (!cnt) continue;
                if ((op & 0xF000) == 0xA000) aline += cnt;
                else if ((op & 0xF000) == 0xF000) fline += cnt;
                else if (op == 0x4E73) rte += cnt;
                else if ((op & 0xFFC0) == 0x40C0 || (op & 0xFFC0) == 0x46C0 || op == 0x007C || op == 0x027C || op == 0x0A7C) sr_ops += cnt;
                else other += cnt;
            }
            fprintf(stderr, "  fallback classes: A-line=%llu RTE=%llu SR-ops=%llu F-line=%llu other=%llu\n",
                    (unsigned long long)aline, (unsigned long long)rte, (unsigned long long)sr_ops,
                    (unsigned long long)fline, (unsigned long long)other);
            for (int k = 0; k < 12; k++) {
                int best = 0;
                for (int op = 1; op < 65536; op++)
                    if (m->fb_op[op] > m->fb_op[best]) best = op;
                if (!m->fb_op[best]) break;
                fprintf(stderr, "  top fallback %04X: %llu\n", best, (unsigned long long)m->fb_op[best]);
                m->fb_op[best] = 0;
            }
        }
    }
    CM_jit_hook = NULL;
    if (m->jit) m68k_jit_destroy(m->jit);
    sony_destroy(&m->sony);
    free(m->mem);
    if (G == m) G = NULL;
    free(m);
}

int macplus_load_rom(macplus_t *m, const char *path)
{
    FILE *f = fopen(path, "rb");
    if (!f) return -1;
    size_t got = fread(m->rom, 1, MACPLUS_ROM_SIZE, f);
    fclose(f);
    if (got != MACPLUS_ROM_SIZE) return -1;
    sony_patch_rom(&m->sony, m->rom);
    m->rom_loaded = true;
    return 0;
}

int macplus_insert_disk(macplus_t *m, const char *path, bool read_only)
{
    return sony_insert_disk(&m->sony, path, read_only);
}

void macplus_reset(macplus_t *m)
{
    memset(m->ram, 0, MACPLUS_RAM_SIZE);
    via_init(&m->via);
    rtc_init(&m->rtc, 3000000000u);
    kbd_init(&m->kbd);
    scc_init(&m->scc);
    sony_reset(&m->sony);

    m->overlay = true;
    m->ipl_byte = 0;
    m->total_cycles = 0;
    m->total_ticks = 0;
    m->next_vbl_cyc = m->cycles_per_tick;
    m->next_rtc_cyc = m->cycles_per_sec;
    m->resync_req = false;
    m->in_slice = false;
    m->idle_poll_tick = 0;
    m->idle_poll_cyc = 0;
    m->idle_poll_cnt = 0;
    m->idle_streak = 0;
    m->idle_skipped_this_tick = false;
    m->idle_wake_until = 0;

    rebuild_att_and_jit(m);
    m68k_reset();
}

/* ---- Event-Driven Execution Loop ---- */
void macplus_run_cycles(macplus_t *m, uint64_t cycles)
{
    uint64_t target = m->total_cycles + cycles;

    while (m->total_cycles < target) {
        /* Compute earliest upcoming hardware event */
        uint64_t next_evt = target;
        if (m->next_vbl_cyc < next_evt) next_evt = m->next_vbl_cyc;
        if (m->next_rtc_cyc < next_evt) next_evt = m->next_rtc_cyc;
        if (m->via.t1_expire_cyc && m->via.t1_expire_cyc < next_evt) next_evt = m->via.t1_expire_cyc;
        if (m->via.t2_expire_cyc && m->via.t2_expire_cyc < next_evt) next_evt = m->via.t2_expire_cyc;
        if (m->kbd.timer_expire  && m->kbd.timer_expire  < next_evt) next_evt = m->kbd.timer_expire;

        if (next_evt > m->total_cycles) {
            uint64_t delta = next_evt - m->total_cycles;
            if (delta > 0x00100000ULL) delta = 0x00100000ULL;

            m->slice_start_cyc = m->total_cycles;
            m->slice_budget    = (int64_t)delta;
            m->resync_req      = false;
            m->in_slice        = true;

            m68k_go_nCycles((ui5b)(delta * kCycleScale));

            int64_t rem = (int64_t)(CM_jit_get_budget() / kCycleScale);
            int64_t ran = m->slice_budget - rem;
            if (ran <= 0) ran = (int64_t)delta;
            m->in_slice = false;
            m->total_cycles += (uint64_t)ran;
        }

        /* Service due hardware events */
        via_check_timers(&m->via, m, m->total_cycles);

        if (m->kbd.timer_expire && m->total_cycles >= m->kbd.timer_expire) {
            kbd_on_timer(&m->kbd, kbd_cb_shift_in, kbd_cb_shift_out, kbd_cb_set_cb2, m);
        }

        while (m->total_cycles >= m->next_vbl_cyc) {
            m->next_vbl_cyc += m->cycles_per_tick;
            handle_vbl_tick(m);
        }

        while (m->total_cycles >= m->next_rtc_cyc) {
            m->next_rtc_cyc += m->cycles_per_sec;
            rtc_tick_second(&m->rtc);
            via_set_irq_flag(&m->via, m, VIA_INT_CA2);
        }
    }
}

void macplus_run_ticks(macplus_t *m, uint32_t ticks)
{
    macplus_run_cycles(m, (uint64_t)ticks * m->cycles_per_tick);
}

/* ---- Inspection & Input ---- */
uint8_t macplus_peek8(const macplus_t *m, uint32_t addr)
{
    addr &= 0x00FFFFFFu;
    if (addr < MACPLUS_RAM_SIZE) return m->ram[addr];
    if (addr >= 0x400000u && addr < 0x500000u) return m->rom[addr & (MACPLUS_ROM_SIZE - 1)];
    return 0;
}

void macplus_poke8(macplus_t *m, uint32_t addr, uint8_t val)
{
    addr &= 0x00FFFFFFu;
    if (addr < MACPLUS_RAM_SIZE) {
        m->ram[addr] = val;
        if (m->jit && m->page_dirty[addr >> 12]) {
            m68k_jit_flush(m->jit, &m->jst);
        }
    }
}

const uint8_t *macplus_framebuffer(const macplus_t *m)
{
    uint32_t off = m->via.video_page2 ? MACPLUS_SCREEN_MAIN : MACPLUS_SCREEN_ALT;
    return m->ram + off;
}

uint64_t macplus_cycles(const macplus_t *m) { return m->total_cycles; }
uint64_t macplus_ticks(const macplus_t *m)  { return m->total_ticks; }
double   macplus_time_sec(const macplus_t *m) { return (double)m->total_cycles / (double)m->cycles_per_sec; }
uint32_t macplus_pc(const macplus_t *m) { return m->core == CORE_JIT ? m->jst.pc : 0u; }

void macplus_key_event(macplus_t *m, int mac_keycode, bool down)
{
    m->idle_wake_until = m->total_ticks + 4;
    m->idle_streak = 0;
    kbd_push_event(&m->kbd, mac_keycode, down);
}

void macplus_mouse_pos(macplus_t *m, int x, int y)
{
    m->idle_wake_until = m->total_ticks + 4;
    m->idle_streak = 0;
    m->mouse_x = x;
    m->mouse_y = y;
    m->mouse_pos_pending = true;
}

void macplus_mouse_delta(macplus_t *m, int dx, int dy)
{
    m->idle_wake_until = m->total_ticks + 4;
    m->idle_streak = 0;
    m->mouse_dx += dx;
    m->mouse_dy += dy;
    m->mouse_delta_pending = true;
}

void macplus_mouse_button(macplus_t *m, bool down)
{
    m->idle_wake_until = m->total_ticks + 4;
    m->idle_streak = 0;
    m->via.mouse_btn_up = down ? 0 : 1;
}

int macplus_save_pbm(const macplus_t *m, const char *path)
{
    FILE *f = fopen(path, "wb");
    if (!f) return -1;
    fprintf(f, "P4\n%d %d\n", MACPLUS_SCREEN_W, MACPLUS_SCREEN_H);
    const uint8_t *fb = macplus_framebuffer(m);
    size_t written = fwrite(fb, 1, MACPLUS_SCREEN_BYTES, f);
    fclose(f);
    return (written == MACPLUS_SCREEN_BYTES) ? 0 : -1;
}

/* ---- Instant In-Memory Save-States (<1 ms) ---- */
struct macplus_snap {
    uint8_t       *ram;
    bool           overlay;
    macplus_via_t  via;
    macplus_rtc_t  rtc;
    macplus_kbd_t  kbd;
    macplus_scc_t  scc;
    uint8_t        iwm_mode;
    uint32_t       sony_mount_cb;
    uint32_t       sony_tag_buf;
    uint16_t       sony_param_hi;
    int            sony_delay;
    bool           sony_mounted[MACPLUS_MAX_DRIVES];
    bool           mouse_pos_pending;
    bool           mouse_delta_pending;
    int            mouse_x, mouse_y, mouse_dx, mouse_dy;
    uint64_t       total_cycles;
    uint64_t       total_ticks;
    uint64_t       next_vbl_cyc;
    uint64_t       next_rtc_cyc;
    ui3b           ipl_byte;
    ui5r           cpu_regs[22];
};

macplus_snap_t *macplus_snap_create(const macplus_t *m)
{
    macplus_snap_t *s = (macplus_snap_t *)calloc(1, sizeof(*s));
    if (!s) return NULL;
    s->ram = (uint8_t *)malloc(MACPLUS_RAM_SIZE);
    if (!s->ram) { free(s); return NULL; }
    memcpy(s->ram, m->ram, MACPLUS_RAM_SIZE);
    s->overlay             = m->overlay;
    s->via                 = m->via;
    s->rtc                 = m->rtc;
    s->kbd                 = m->kbd;
    s->scc                 = m->scc;
    s->iwm_mode            = m->iwm_mode;
    s->sony_mount_cb       = m->sony.mount_callback;
    s->sony_tag_buf        = m->sony.tag_buffer;
    s->sony_param_hi       = m->sony.param_addr_hi;
    s->sony_delay          = m->sony.delay_until_next_insert;
    for (int i = 0; i < MACPLUS_MAX_DRIVES; i++) s->sony_mounted[i] = m->sony.drives[i].mounted;
    s->mouse_pos_pending   = m->mouse_pos_pending;
    s->mouse_delta_pending = m->mouse_delta_pending;
    s->mouse_x             = m->mouse_x;
    s->mouse_y             = m->mouse_y;
    s->mouse_dx            = m->mouse_dx;
    s->mouse_dy            = m->mouse_dy;
    s->total_cycles        = m->total_cycles;
    s->total_ticks         = m->total_ticks;
    s->next_vbl_cyc        = m->next_vbl_cyc;
    s->next_rtc_cyc        = m->next_rtc_cyc;
    s->ipl_byte            = m->ipl_byte;
    CM_snap_save(s->cpu_regs);
    return s;
}

int macplus_snap_restore(macplus_t *m, const macplus_snap_t *s)
{
    if (!m || !s) return -1;
    memcpy(m->ram, s->ram, MACPLUS_RAM_SIZE);
    m->overlay             = s->overlay;
    m->via                 = s->via;
    m->rtc                 = s->rtc;
    m->kbd                 = s->kbd;
    m->scc                 = s->scc;
    m->iwm_mode            = s->iwm_mode;
    m->sony.mount_callback = s->sony_mount_cb;
    m->sony.tag_buffer     = s->sony_tag_buf;
    m->sony.param_addr_hi  = s->sony_param_hi;
    m->sony.delay_until_next_insert = s->sony_delay;
    for (int i = 0; i < MACPLUS_MAX_DRIVES; i++) m->sony.drives[i].mounted = s->sony_mounted[i];
    m->mouse_pos_pending   = s->mouse_pos_pending;
    m->mouse_delta_pending = s->mouse_delta_pending;
    m->mouse_x             = s->mouse_x;
    m->mouse_y             = s->mouse_y;
    m->mouse_dx            = s->mouse_dx;
    m->mouse_dy            = s->mouse_dy;
    m->total_cycles        = s->total_cycles;
    m->total_ticks         = s->total_ticks;
    m->next_vbl_cyc        = s->next_vbl_cyc;
    m->next_rtc_cyc        = s->next_rtc_cyc;
    m->ipl_byte            = s->ipl_byte;
    m->resync_req          = false;
    m->in_slice            = false;
    m->idle_poll_tick      = 0;
    m->idle_poll_cyc       = 0;
    m->idle_poll_cnt       = 0;
    m->idle_streak         = 0;
    m->idle_skipped_this_tick = false;
    m->idle_wake_until     = 0;
    rebuild_att_and_jit(m);
    CM_snap_load(s->cpu_regs);
    return 0;
}

void macplus_snap_destroy(macplus_snap_t *s)
{
    if (!s) return;
    free(s->ram);
    free(s);
}
