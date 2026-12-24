/* Boot-time MC68000 machine-code synthesizer & SMC manager for Heracles 3.5.
 * Ultra-compact table-driven emitter (~1.5 KB in CODE 2, net smaller than 3.4!)
 * synthesizing 7 unrolled MOVEM-7/8 + Lazy-%a1 (K=2) neural kernels in RAM.
 */
#ifdef __m68k__
#pragma GCC optimize ("Os")
#include <Memory.h>
#include "../engine/nnue_config.h"
#else
#include <stdlib.h>
#ifndef NNUE_H
#define NNUE_H 112
#define NNUE_H2 56
#endif
#endif
#include <stdint.h>
#include <stddef.h>

void *g_ram_view_eval = NULL;
void *g_ram_view_q_wr = NULL;
void *g_ram_view_q_ro = NULL;
void *g_ram_view_c_wr = NULL;
void *g_ram_view_c_ro = NULL;
void *g_ram_upd_q     = NULL;
void *g_ram_upd_c     = NULL;
void *g_ram_code_buf  = NULL;
uint32_t g_ram_code_bytes = 0;

enum { VMODE_EVAL = 0, VMODE_Q_WR = 1, VMODE_Q_RO = 2, VMODE_C_WR = 3, VMODE_C_RO = 4 };

typedef struct { uint16_t *base, *p; } Emit;
typedef struct { uint32_t r[4], s[4]; uint8_t nr, ns; } PairFix;
typedef struct {
    PairFix  fix[3][NNUE_H2];
    uint32_t entry[3][NNUE_H2];
    uint32_t l0_flush[NNUE_H2];
} EmitScratch;

static uint32_t cpos(const Emit *e) { return (uint32_t)((uint8_t *)e->p - (uint8_t *)e->base); }

static void pw16(Emit *e, uint32_t disp_b, uint32_t tgt_b)
{
    e->base[disp_b >> 1] = (uint16_t)(int16_t)((int32_t)tgt_b - (int32_t)disp_b);
}

static void ps8(Emit *e, uint32_t op_b, uint32_t tgt_b)
{
    uint32_t wi = op_b >> 1;
    uint16_t d = (uint16_t)((int32_t)tgt_b - (int32_t)(op_b + 2u));
    e->base[wi] = (uint16_t)((e->base[wi] & 0xFF00u) | (d & 0x00FFu));
}

/* Mini-bytecode directives (top nibble 0xF never collides with our 68k opcodes):
 *   0xF000: cmp.w %d4, %dR
 *   0xF001: tst.w %dR
 *   0xF002: swap %dR
 *   0xF003: lea adv(%a1), %a1  (if adv != 0)
 *   0xF004: adda.w d_lo(%a1), %a3
 *   0xF005: adda.w d_hi(%a1), %a3
 *   0xF006: adda.w 508(%a1), %a3
 *   0xF007: adda.w 510(%a1), %a3
 *   0xF100|d8: adda.w d8(%a1, %dR.w), %a3
 *   0xF200|id: define label id (0..7)
 *   0xF300|id: forward Bcc.s to label id (opcode in next word!)
 *   0xF400|id: backward bra.s to label id
 *   0xF500|cc: SKIP exit (cc=0x6F ble / 0x60 bra; short-to-end if ft==2, else .w fixup)
 *   0xF600|0 : READ exit (bra.s to end if ft>=1, else bra.w fixup)
 *   0xF700   : READ exit at .one (omitted if ft>=1, else bra.w fixup)
 */
static const uint16_t PAIR_TMPL[] = {
    0xF300, 0x6A00, /* bpl.s L0(.upper) */
    0xF000,         /* cmp.w %d4, %dR */
    0xF301, 0x6300, /* bls.s L1(.one) */
    0xF56F,         /* ble -> next_skip */
    0xF004,         /* adda.w d_lo(%a1), %a3 */
    0xF560,         /* bra -> next_skip */

    0xF200,         /* L0 (.upper): */
    0xF001,         /* tst.w %dR */
    0xF302, 0x6A00, /* bpl.s L2(.chk2) */
    0xF002,         /* swap %dR */
    0xF000,         /* cmp.w %d4, %dR */
    0xF303, 0x6E00, /* bgt.s L3(.hiSat_only) */
    0xF003,         /* lea adv(%a1), %a1 */
    0xF103,         /* adda.w 3(%a1, %dR.w), %a3 */
    0xF600,         /* bra -> next_read */

    0xF202,         /* L2 (.chk2): */
    0xF003,         /* lea adv(%a1), %a1 */
    0xF000,         /* cmp.w %d4, %dR */
    0xF304, 0x6E00, /* bgt.s L4(.twoSat) */
    0xF100,         /* adda.w 0(%a1, %dR.w), %a3 */
    0xF205,         /* L5 (.both): */
    0xF002,         /* swap %dR */
    0xF000,         /* cmp.w %d4, %dR */
    0xF306, 0x6E00, /* bgt.s L6(.hiSat_sync) */
    0xF102,         /* adda.w 2(%a1, %dR.w), %a3 */
    0xF600,         /* bra -> next_read */

    0xF204,         /* L4 (.twoSat): */
    0xF006,         /* adda.w 508(%a1), %a3 */
    0xF405,         /* bra.s L5(.both) */

    0xF206,         /* L6 (.hiSat_sync): */
    0xF007,         /* adda.w 510(%a1), %a3 */
    0xF600,         /* bra -> next_read */

    0xF203,         /* L3 (.hiSat_only): */
    0xF005,         /* adda.w d_hi(%a1), %a3 */
    0xF560,         /* bra -> next_skip */

    0xF201,         /* L1 (.one): */
    0xF003,         /* lea adv(%a1), %a1 */
    0xF100,         /* adda.w 0(%a1, %dR.w), %a3 */
    0xF700          /* optional bra.w -> next_read */
};

static void emit_pair(Emit *e, int mode, int k, int reg, int lag, int ft, PairFix *fx)
{
    uint16_t R = (uint16_t)reg, R9 = (uint16_t)(R << 9), R12 = (uint16_t)(R << 12);
    uint16_t adv = (uint16_t)(512 * lag);
    uint32_t lbl[8], fwd[8], es[6];
    uint8_t has_fwd[8] = {0};
    int nes = 0, i;

    if (fx) { fx->nr = 0; fx->ns = 0; }

    /* Prefix */
    if (mode == VMODE_EVAL) {
        *e->p++ = 0x2018u;
    } else {
        if (k == 0) { *e->p++ = 0x4CD8u; *e->p++ = 0x00EFu; }
        *e->p++ = (uint16_t)(0x909Au | R9);
        *e->p++ = (uint16_t)(0xD09Eu | R9);
        if (mode == VMODE_C_WR) *e->p++ = (uint16_t)(0x909Du | R9);
        else if (mode == VMODE_C_RO) *e->p++ = (uint16_t)(0x909Cu | R9);
        if (mode == VMODE_Q_WR || mode == VMODE_C_WR) *e->p++ = (uint16_t)(0x28C0u | R);
    }

    for (i = 0; i < (int)(sizeof(PAIR_TMPL) / sizeof(PAIR_TMPL[0])); i++) {
        uint16_t t = PAIR_TMPL[i];
        uint16_t hi = t & 0xFF00u, lo = t & 0x00FFu;
        if (hi == 0xF000u) {
            if (lo == 0) *e->p++ = (uint16_t)(0xB044u | R9);
            else if (lo == 1) *e->p++ = (uint16_t)(0x4A40u | R);
            else if (lo == 2) *e->p++ = (uint16_t)(0x4840u | R);
            else if (lo == 3) { if (adv) { *e->p++ = 0x43E9u; *e->p++ = adv; } }
            else {
                static const uint16_t D[4] = { 508, 510, 508, 510 };
                *e->p++ = 0xD6E9u;
                *e->p++ = (uint16_t)(D[lo - 4] + (lo < 6 ? adv : 0));
            }
        } else if (hi == 0xF100u) {
            *e->p++ = 0xD6F1u;
            *e->p++ = (uint16_t)(R12 | lo);
        } else if (hi == 0xF200u) {
            lbl[lo] = cpos(e);
            if (has_fwd[lo]) ps8(e, fwd[lo], lbl[lo]);
        } else if (hi == 0xF300u) {
            fwd[lo] = cpos(e);
            has_fwd[lo] = 1;
            *e->p++ = PAIR_TMPL[++i];
        } else if (hi == 0xF400u) {
            uint32_t b = cpos(e);
            *e->p++ = 0x6000u;
            ps8(e, b, lbl[lo]);
        } else if (hi == 0xF500u) {
            uint16_t op = (uint16_t)(lo << 8);
            if (ft == 2) { es[nes++] = cpos(e); *e->p++ = op; }
            else { *e->p++ = op; fx->s[fx->ns++] = cpos(e); *e->p++ = 0; }
        } else if (hi == 0xF600u) {
            if (ft) { es[nes++] = cpos(e); *e->p++ = 0x6000u; }
            else { *e->p++ = 0x6000u; fx->r[fx->nr++] = cpos(e); *e->p++ = 0; }
        } else { /* 0xF700 */
            if (!ft) { *e->p++ = 0x6000u; fx->r[fx->nr++] = cpos(e); *e->p++ = 0; }
        }
    }

    if (ft) {
        uint32_t end_b = cpos(e);
        for (i = 0; i < nes; i++) ps8(e, es[i], end_b);
        if (ft == 2) { *e->p++ = 0x43E9u; *e->p++ = 512u; }
    }
}

static void *emit_view(Emit *e, int mode, int lazy_k2, EmitScratch *sc)
{
    static const uint8_t REGS[7] = { 0, 1, 2, 3, 5, 6, 7 };
    int p, lag, i;

    if (!lazy_k2) {
        uint32_t ent = cpos(e);
        for (p = 0; p < NNUE_H2; p++)
            emit_pair(e, mode, p % 7, (mode == VMODE_EVAL) ? 0 : REGS[p % 7], 0, 2, NULL);
        *e->p++ = 0x4E75u;
        return (void *)((uint8_t *)e->base + ent);
    }

    uint32_t ends[3];
    for (p = 0; p < NNUE_H2; p++) {
        if (p == 1 || p == 2) continue;
        sc->l0_flush[p] = cpos(e);
        if (p >= 3) { *e->p++ = 0x43E9u; *e->p++ = 1536u; }
        sc->entry[0][p] = cpos(e);
        emit_pair(e, mode, p % 7, (mode == VMODE_EVAL) ? 0 : REGS[p % 7], 0, 0, &sc->fix[0][p]);
    }
    for (p = 1; p < NNUE_H2; p++) {
        sc->entry[1][p] = cpos(e);
        emit_pair(e, mode, p % 7, (mode == VMODE_EVAL) ? 0 : REGS[p % 7], 1, 1, &sc->fix[1][p]);
    }
    for (i = 0; i < 3; i++) {
        ends[i] = cpos(e);
        *e->p++ = 0x43E9u; *e->p++ = (uint16_t)(512 * (i + 1));
        *e->p++ = 0x4E75u;
    }
    for (p = 2; p < NNUE_H2; p++) {
        sc->entry[2][p] = cpos(e);
        emit_pair(e, mode, p % 7, (mode == VMODE_EVAL) ? 0 : REGS[p % 7], 2, 0, &sc->fix[2][p]);
    }
    for (lag = 0; lag < 3; lag++) {
        for (p = lag; p < NNUE_H2; p++) {
            uint32_t tr, ts;
            if (lag == 0 && (p == 1 || p == 2)) continue;
            tr = (p < NNUE_H2 - 1) ? sc->entry[1][p + 1] : ends[0];
            ts = (p < NNUE_H2 - 1)
                 ? (lag == 0 ? sc->entry[1][p + 1] : (lag == 1 ? sc->entry[2][p + 1] : sc->l0_flush[p + 1]))
                 : ends[lag];
            for (i = 0; i < sc->fix[lag][p].nr; i++) pw16(e, sc->fix[lag][p].r[i], tr);
            for (i = 0; i < sc->fix[lag][p].ns; i++) pw16(e, sc->fix[lag][p].s[i], ts);
        }
    }
    return (void *)((uint8_t *)e->base + sc->entry[0][0]);
}

static void *emit_upd_view(Emit *e, int is_cap)
{
    uint32_t ent = cpos(e);
    int c, r;
    for (c = 0; c < NNUE_H2 / 8; c++) {
        *e->p++ = 0x4CD8u; *e->p++ = 0x00FFu;
        for (r = 0; r < 8; r++) *e->p++ = (uint16_t)(0x9099u | ((uint16_t)r << 9));
        for (r = 0; r < 8; r++) *e->p++ = (uint16_t)(0xD09Au | ((uint16_t)r << 9));
        if (is_cap) for (r = 0; r < 8; r++) *e->p++ = (uint16_t)(0x909Cu | ((uint16_t)r << 9));
        if (c == 0) { *e->p++ = 0x48D3u; *e->p++ = 0x00FFu; }
        else { *e->p++ = 0x48EBu; *e->p++ = 0x00FFu; *e->p++ = (uint16_t)(c * 32); }
    }
    *e->p++ = 0x4E75u;
    return (void *)((uint8_t *)e->base + ent);
}

int jit68k_build_all(void *buf, uint32_t cap_bytes, void *scratch_mem)
{
    Emit e;
    EmitScratch *sc = (EmitScratch *)scratch_mem;
    e.base = (uint16_t *)buf;
    e.p    = e.base;

    g_ram_view_eval = emit_view(&e, VMODE_EVAL, 1, sc);
    g_ram_view_q_wr = emit_view(&e, VMODE_Q_WR, 1, sc);
    g_ram_view_q_ro = emit_view(&e, VMODE_Q_RO, 1, sc);
    g_ram_view_c_ro = emit_view(&e, VMODE_C_RO, 1, sc);
    g_ram_view_c_wr = emit_view(&e, VMODE_C_WR, 0, sc);
    g_ram_upd_q     = emit_upd_view(&e, 0);
    g_ram_upd_c     = emit_upd_view(&e, 1);

    g_ram_code_bytes = cpos(&e);
    g_ram_code_buf   = buf;
    return (g_ram_code_bytes <= cap_bytes) ? 1 : 0;
}

#ifdef __m68k__
extern uint16_t smc_ttp_entry[], smc_ttp_mask[], smc_ttp_base[];
extern uint16_t smc_imp_entry[], smc_imp_base[], smc_imp_mask[], smc_imp_age[];
extern uint16_t smc_mm_castle1[], smc_mm_castle2[], smc_mm_nocastle_lbl[];
extern uint16_t smc_um_castle[], smc_um_done_lbl[], smc_um_cap_body_lbl[];
extern uint16_t smc_ev_castle[], smc_ev_after_rk_lbl[];
extern void smc_link_all(void *const *targets);

extern void *g_tt;
extern uint32_t g_mask;
extern uint8_t g_age;

#ifdef SMC_ROOT
static uint16_t s_orig_mm1[2], s_orig_mm2, s_orig_um[4], s_orig_ev;
static uint8_t  s_smc_saved, s_smc_castle_off;
#endif

static void patch_u32(uint16_t *dst, uint32_t v)
{
    dst[0] = (uint16_t)(v >> 16);
    dst[1] = (uint16_t)(v & 0xFFFFu);
}

void smc_patch_age(uint8_t age)
{
    smc_imp_age[1] = (uint16_t)age;
}

void smc_patch_boot(void)
{
    void *targets[7];
    uint32_t tt_addr = (uint32_t)g_tt;

    targets[0] = g_ram_view_eval;
    targets[1] = g_ram_view_q_wr;
    targets[2] = g_ram_view_q_ro;
    targets[3] = g_ram_view_c_wr;
    targets[4] = g_ram_view_c_ro;
    targets[5] = g_ram_upd_q;
    targets[6] = g_ram_upd_c;
    smc_link_all(targets);

    if (tt_addr != 0u) {
        patch_u32(smc_ttp_entry, 0x202F0004u);
        patch_u32(smc_ttp_mask + 1, g_mask);
        patch_u32(smc_ttp_base + 1, tt_addr);
        patch_u32(smc_imp_entry, 0x226F0004u);
        patch_u32(smc_imp_base + 1, tt_addr);
        patch_u32(smc_imp_mask + 1, g_mask);
        smc_patch_age(g_age);
    }
#ifdef SMC_ROOT
    if (!s_smc_saved) {
        int i;
        s_orig_mm1[0] = smc_mm_castle1[0]; s_orig_mm1[1] = smc_mm_castle1[1];
        s_orig_mm2 = smc_mm_castle2[0];
        for (i = 0; i < 4; i++) s_orig_um[i] = smc_um_castle[i];
        s_orig_ev = smc_ev_castle[0];
        s_smc_saved = 1;
    }
#endif
}

#ifdef SMC_ROOT
void smc_set_nocastle(int nocastle)
{
    uint8_t nc = (uint8_t)(nocastle != 0);
    if (!s_smc_saved || nc == s_smc_castle_off) return;
    if (nc) {
        int32_t d1 = (int32_t)((uint8_t *)smc_mm_nocastle_lbl - ((uint8_t *)smc_mm_castle1 + 2));
        int32_t d2 = (int32_t)((uint8_t *)smc_mm_nocastle_lbl - ((uint8_t *)smc_mm_castle2 + 2));
        int32_t du = (int32_t)((uint8_t *)smc_um_done_lbl     - ((uint8_t *)smc_um_castle  + 6));
        int32_t db = (int32_t)((uint8_t *)smc_um_cap_body_lbl - ((uint8_t *)smc_um_castle  + 8));
        int32_t de = (int32_t)((uint8_t *)smc_ev_after_rk_lbl - ((uint8_t *)smc_ev_castle  + 2));

        smc_mm_castle1[0] = 0x6000u;
        smc_mm_castle1[1] = (uint16_t)(int16_t)d1;
        smc_mm_castle2[0] = (uint16_t)(0x6000u | ((uint16_t)d2 & 0xFFu));
        smc_um_castle[0]  = 0x1829u;
        smc_um_castle[1]  = 0x0002u;
        smc_um_castle[2]  = (uint16_t)(0x6700u | ((uint16_t)du & 0xFFu));
        smc_um_castle[3]  = (uint16_t)(0x6000u | ((uint16_t)db & 0xFFu));
        smc_ev_castle[0]  = (uint16_t)(0x6000u | ((uint16_t)de & 0xFFu));
    } else {
        int i;
        smc_mm_castle1[0] = s_orig_mm1[0]; smc_mm_castle1[1] = s_orig_mm1[1];
        smc_mm_castle2[0] = s_orig_mm2;
        for (i = 0; i < 4; i++) smc_um_castle[i] = s_orig_um[i];
        smc_ev_castle[0] = s_orig_ev;
    }
    s_smc_castle_off = nc;
}
#endif

void jit68k_init(void)
{
    const uint32_t CAP = 72000u;
    Ptr p  = NewPtr((Size)CAP);
    Ptr sc = NewPtr((Size)sizeof(EmitScratch));
    if (p && sc) jit68k_build_all((void *)p, CAP, (void *)sc);
    if (sc) DisposePtr(sc);
    smc_patch_boot();
}
#endif
