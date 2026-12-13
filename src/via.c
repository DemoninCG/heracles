#include "via.h"
#include "heracles.h"
#include <string.h>

#define VIA_CYCLES_PER_TICK 10ULL

enum {
    REG_ORB   = 0x0,
    REG_ORA_H = 0x1,
    REG_DDRB  = 0x2,
    REG_DDRA  = 0x3,
    REG_T1C_L = 0x4,
    REG_T1C_H = 0x5,
    REG_T1L_L = 0x6,
    REG_T1L_H = 0x7,
    REG_T2_L  = 0x8,
    REG_T2_H  = 0x9,
    REG_SR    = 0xA,
    REG_ACR   = 0xB,
    REG_PCR   = 0xC,
    REG_IFR   = 0xD,
    REG_IER   = 0xE,
    REG_ORA   = 0xF
};

static void via_update_irq(macplus_via_t *v, macplus_t *m)
{
    uint8_t new_irq = ((v->ifr & v->ier & 0x7Fu) != 0) ? 1 : 0;
    if (new_irq != v->irq_out) {
        v->irq_out = new_irq;
        macplus_update_ipl(m);
    }
}

void via_set_irq_flag(macplus_via_t *v, macplus_t *m, uint8_t mask)
{
    v->ifr |= (mask & 0x7Fu);
    via_update_irq(v, m);
}

void via_clr_irq_flag(macplus_via_t *v, macplus_t *m, uint8_t mask)
{
    v->ifr &= (uint8_t)~(mask & 0x7Fu);
    via_update_irq(v, m);
}

void via_init(macplus_via_t *v)
{
    memset(v, 0, sizeof(*v));
    v->overlay = 1;
    v->video_page2 = 1;
    v->sound_page2 = 1;
    v->mouse_btn_up = 1;
    v->cb2 = 1;
    v->ora = 0x78; /* overlay=1, page2=1, sndpg2=1 */
    v->orb = 0x04; /* RTC unenabled=1 */
}

static void via_sync_t1(macplus_via_t *v, macplus_t *m, uint64_t now)
{
    if (now < v->t1_last_cyc) return;
    uint64_t dticks = (now - v->t1_last_cyc) / VIA_CYCLES_PER_TICK;
    if (dticks == 0) return;
    v->t1_last_cyc += dticks * VIA_CYCLES_PER_TICK;

    uint32_t cur = v->t1_counter;
    bool free_run = (v->acr & 0x40) != 0;
    uint32_t latch = ((uint32_t)v->t1l_h << 8) | v->t1l_l;
    uint32_t period = latch + 2;

    if (dticks >= cur && (v->t1_active || free_run)) {
        if (v->t1_active) {
            via_set_irq_flag(v, m, VIA_INT_T1);
            if (!free_run) v->t1_active = false;
        }
        if (free_run) {
            uint64_t rem = dticks - cur;
            cur = period - (uint32_t)(rem % period);
            if (cur == 0) cur = period;
            v->t1_expire_cyc = v->t1_last_cyc + (uint64_t)cur * VIA_CYCLES_PER_TICK;
        } else {
            cur = (cur - (uint32_t)dticks) & 0xFFFFu;
            v->t1_expire_cyc = 0;
        }
    } else {
        cur = (cur - (uint32_t)dticks) & 0xFFFFu;
        if (v->t1_active || free_run) {
            uint64_t until = (cur == 0 ? 0x10000ULL : (uint64_t)cur);
            v->t1_expire_cyc = v->t1_last_cyc + until * VIA_CYCLES_PER_TICK;
        } else {
            v->t1_expire_cyc = 0;
        }
    }
    v->t1_counter = cur & 0xFFFFu;
}

static void via_sync_t2(macplus_via_t *v, macplus_t *m, uint64_t now)
{
    if (now < v->t2_last_cyc) return;
    uint64_t dticks = (now - v->t2_last_cyc) / VIA_CYCLES_PER_TICK;
    if (dticks == 0) return;
    v->t2_last_cyc += dticks * VIA_CYCLES_PER_TICK;

    uint32_t cur = v->t2_counter;
    if (v->t2_active && dticks >= cur) {
        v->t2_active = false;
        v->t2_expire_cyc = 0;
        via_set_irq_flag(v, m, VIA_INT_T2);
    }
    cur = (cur - (uint32_t)dticks) & 0xFFFFu;
    v->t2_counter = cur;
    if (v->t2_active) {
        uint64_t until = (cur == 0 ? 0x10000ULL : (uint64_t)cur);
        v->t2_expire_cyc = v->t2_last_cyc + until * VIA_CYCLES_PER_TICK;
    }
}

void via_check_timers(macplus_via_t *v, macplus_t *m, uint64_t now_cyc)
{
    if (v->t1_expire_cyc && now_cyc >= v->t1_expire_cyc) {
        via_sync_t1(v, m, now_cyc);
    }
    if (v->t2_expire_cyc && now_cyc >= v->t2_expire_cyc) {
        via_sync_t2(v, m, now_cyc);
    }
}

static void via_apply_ora(macplus_via_t *v, macplus_t *m)
{
    uint8_t out = (uint8_t)((v->ora & v->ddra) | (~v->ddra & 0x78u));
    v->sound_page2 = (out >> 3) & 1;
    uint8_t new_ov = (out >> 4) & 1;
    v->video_page2 = (out >> 6) & 1;
    if (new_ov != v->overlay) {
        v->overlay = new_ov;
        macplus_set_overlay(m, new_ov != 0);
    }
}

static void via_apply_orb(macplus_via_t *v, macplus_rtc_t *rtc)
{
    uint8_t out = v->orb & v->ddrb;
    if (v->ddrb & 0x04) rtc_set_unenabled(rtc, (out >> 2) & 1);
    if (v->ddrb & 0x01) rtc_set_data(rtc, out & 1);
    if (v->ddrb & 0x02) rtc_set_clock(rtc, (out >> 1) & 1);
}

static uint8_t via_read_ora_pins(const macplus_via_t *v)
{
    uint8_t pins = 0x80; /* bit 7: SCCWReq high */
    if (v->sound_page2) pins |= 0x08;
    if (v->overlay)     pins |= 0x10;
    if (v->video_page2) pins |= 0x40;
    return pins;
}

static uint8_t via_read_orb_pins(const macplus_via_t *v, const macplus_rtc_t *rtc)
{
    uint8_t pins = 0;
    if (rtc_get_data(rtc)) pins |= 0x01;
    if (rtc->clock_line)   pins |= 0x02;
    if (rtc->unenabled)    pins |= 0x04;
    if (v->mouse_btn_up)   pins |= 0x08;
    /* X2, Y2, H4 = 0 */
    return pins;
}

uint8_t via_read(macplus_via_t *v, macplus_t *m, macplus_rtc_t *rtc, macplus_kbd_t *kbd, unsigned reg)
{
    (void)kbd;
    uint64_t now = macplus_now_cycles(m);
    switch (reg & 0x0Fu) {
    case REG_ORB:
        if ((v->pcr & 0xE0) == 0) via_clr_irq_flag(v, m, VIA_INT_CB2);
        via_clr_irq_flag(v, m, VIA_INT_CB1);
        return (uint8_t)((v->orb & v->ddrb) | (via_read_orb_pins(v, rtc) & ~v->ddrb));
    case REG_ORA_H:
        if ((v->pcr & 0x0E) == 0) via_clr_irq_flag(v, m, VIA_INT_CA2);
        via_clr_irq_flag(v, m, VIA_INT_CA1);
        /* fallthrough */
    case REG_ORA:
        return (uint8_t)((v->ora & v->ddra) | (via_read_ora_pins(v) & ~v->ddra));
    case REG_DDRB:  return v->ddrb;
    case REG_DDRA:  return v->ddra;
    case REG_T1C_L:
        via_clr_irq_flag(v, m, VIA_INT_T1);
        via_sync_t1(v, m, now);
        return (uint8_t)(v->t1_counter & 0xFFu);
    case REG_T1C_H:
        via_sync_t1(v, m, now);
        return (uint8_t)((v->t1_counter >> 8) & 0xFFu);
    case REG_T1L_L: return v->t1l_l;
    case REG_T1L_H: return v->t1l_h;
    case REG_T2_L:
        via_clr_irq_flag(v, m, VIA_INT_T2);
        via_sync_t2(v, m, now);
        return (uint8_t)(v->t2_counter & 0xFFu);
    case REG_T2_H:
        via_sync_t2(v, m, now);
        return (uint8_t)((v->t2_counter >> 8) & 0xFFu);
    case REG_SR:
        via_clr_irq_flag(v, m, VIA_INT_SR);
        return v->sr;
    case REG_ACR:   return v->acr;
    case REG_PCR:   return v->pcr;
    case REG_IFR:
        return (uint8_t)((v->ifr & 0x7Fu) | (v->irq_out ? 0x80u : 0x00u));
    case REG_IER:
        return (uint8_t)(v->ier | 0x80u);
    }
    return 0;
}

void via_write(macplus_via_t *v, macplus_t *m, macplus_rtc_t *rtc, macplus_kbd_t *kbd, unsigned reg, uint8_t val)
{
    uint64_t now = macplus_now_cycles(m);
    switch (reg & 0x0Fu) {
    case REG_ORB:
        if ((v->pcr & 0xE0) == 0) via_clr_irq_flag(v, m, VIA_INT_CB2);
        via_clr_irq_flag(v, m, VIA_INT_CB1);
        v->orb = val;
        via_apply_orb(v, rtc);
        break;
    case REG_ORA_H:
        if ((v->pcr & 0x0E) == 0) via_clr_irq_flag(v, m, VIA_INT_CA2);
        via_clr_irq_flag(v, m, VIA_INT_CA1);
        /* fallthrough */
    case REG_ORA:
        v->ora = val;
        via_apply_ora(v, m);
        break;
    case REG_DDRB:
        v->ddrb = val;
        via_apply_orb(v, rtc);
        break;
    case REG_DDRA:
        v->ddra = val;
        via_apply_ora(v, m);
        break;
    case REG_T1C_L:
    case REG_T1L_L:
        v->t1l_l = val;
        break;
    case REG_T1C_H:
        v->t1l_h = val;
        via_clr_irq_flag(v, m, VIA_INT_T1);
        v->t1_counter = ((uint32_t)v->t1l_h << 8) | v->t1l_l;
        v->t1_last_cyc = now;
        v->t1_active = true;
        {
            uint64_t until = (v->t1_counter == 0 ? 0x10000ULL : (uint64_t)v->t1_counter);
            v->t1_expire_cyc = now + until * VIA_CYCLES_PER_TICK;
        }
        macplus_schedule_resync(m);
        break;
    case REG_T1L_H:
        v->t1l_h = val;
        via_clr_irq_flag(v, m, VIA_INT_T1);
        break;
    case REG_T2_L:
        v->t2l_l = val;
        break;
    case REG_T2_H:
        v->t2_counter = ((uint32_t)val << 8) | v->t2l_l;
        v->t2_last_cyc = now;
        v->t2_active = true;
        via_clr_irq_flag(v, m, VIA_INT_T2);
        {
            uint64_t until = (v->t2_counter == 0 ? 0x10000ULL : (uint64_t)v->t2_counter);
            v->t2_expire_cyc = now + until * VIA_CYCLES_PER_TICK;
        }
        macplus_schedule_resync(m);
        break;
    case REG_SR:
        v->sr = val;
        via_clr_irq_flag(v, m, VIA_INT_SR);
        if (((v->acr >> 2) & 7u) == 6u && val == 0) {
            if (v->cb2 != 0) {
                v->cb2 = 0;
                kbd_on_cb2_change(kbd, 0, now);
                macplus_schedule_resync(m);
            }
        }
        break;
    case REG_ACR:
        if ((v->acr & 0x10) != (val & 0x10)) {
            if ((val & 0x10) == 0 && v->cb2 == 0) {
                v->cb2 = 1;
                kbd_on_cb2_change(kbd, 1, now);
                macplus_schedule_resync(m);
            }
        }
        v->acr = val;
        break;
    case REG_PCR:
        v->pcr = val;
        break;
    case REG_IFR:
        via_clr_irq_flag(v, m, val & 0x7Fu);
        break;
    case REG_IER:
        if (val & 0x80) {
            v->ier |= (val & 0x7Fu);
        } else {
            v->ier &= (uint8_t)~(val & 0x7Fu);
        }
        via_update_irq(v, m);
        break;
    }
}

uint8_t via_kbd_shift_in(macplus_via_t *v, macplus_t *m)
{
    if (((v->acr >> 2) & 7u) != 7u) return 0;
    via_set_irq_flag(v, m, VIA_INT_SR | VIA_INT_CB1);
    v->cb2 = v->sr & 1u;
    return v->sr;
}

void via_kbd_shift_out(macplus_via_t *v, macplus_t *m, uint8_t val)
{
    if (((v->acr >> 2) & 7u) != 3u) return;
    v->sr = val;
    via_set_irq_flag(v, m, VIA_INT_SR | VIA_INT_CB1);
}
