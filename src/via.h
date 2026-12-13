#ifndef HERACLES_VIA_H
#define HERACLES_VIA_H

#include <stdint.h>
#include <stdbool.h>
#include "rtc.h"
#include "kbd.h"

/* VIA interrupt bits (IFR/IER) */
#define VIA_INT_CA2 0x01  /* 1 Hz RTC */
#define VIA_INT_CA1 0x02  /* 60.15 Hz VBL */
#define VIA_INT_SR  0x04  /* Keyboard shift register */
#define VIA_INT_CB2 0x08  /* Keyboard data */
#define VIA_INT_CB1 0x10  /* Keyboard clock */
#define VIA_INT_T2  0x20  /* Timer 2 */
#define VIA_INT_T1  0x40  /* Timer 1 */

typedef struct macplus macplus_t;

typedef struct {
    uint8_t  ora, orb;
    uint8_t  ddra, ddrb;
    uint8_t  t1l_l, t1l_h;
    uint8_t  t2l_l;
    uint8_t  sr, acr, pcr, ifr, ier;

    uint8_t  cb2;
    uint8_t  overlay;      /* Port A bit 4: 1 = ROM at 0x000000 */
    uint8_t  video_page2;  /* Port A bit 6: 1 = main screen 0x3FA700, 0 = alt 0x3F2700 */
    uint8_t  sound_page2;  /* Port A bit 3 */
    uint8_t  mouse_btn_up; /* Port B bit 3: 1 = up, 0 = down */
    uint8_t  irq_out;      /* 1 if (ifr & ier & 0x7F) != 0 */

    /* Timer 1 state (1 VIA tick = 10 CPU cycles) */
    uint32_t t1_counter;   /* 16-bit counter value at t1_last_cyc */
    uint64_t t1_last_cyc;
    uint64_t t1_expire_cyc;/* 0 = not scheduled */
    bool     t1_active;

    /* Timer 2 state */
    uint32_t t2_counter;
    uint64_t t2_last_cyc;
    uint64_t t2_expire_cyc;/* 0 = not scheduled */
    bool     t2_active;
} macplus_via_t;

void    via_init(macplus_via_t *v);
uint8_t via_read(macplus_via_t *v, macplus_t *m, macplus_rtc_t *rtc, macplus_kbd_t *kbd, unsigned reg);
void    via_write(macplus_via_t *v, macplus_t *m, macplus_rtc_t *rtc, macplus_kbd_t *kbd, unsigned reg, uint8_t val);

void    via_set_irq_flag(macplus_via_t *v, macplus_t *m, uint8_t mask);
void    via_clr_irq_flag(macplus_via_t *v, macplus_t *m, uint8_t mask);
void    via_check_timers(macplus_via_t *v, macplus_t *m, uint64_t now_cyc);

/* Keyboard shift-register callbacks */
uint8_t via_kbd_shift_in(macplus_via_t *v, macplus_t *m);
void    via_kbd_shift_out(macplus_via_t *v, macplus_t *m, uint8_t val);

#endif /* HERACLES_VIA_H */
