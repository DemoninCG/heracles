#include "rtc.h"
#include <string.h>

#define GROUP1_BASE 0x10
#define GROUP2_BASE 0x08

void rtc_init(macplus_rtc_t *rtc, uint32_t start_date_sec)
{
    memset(rtc, 0, sizeof(*rtc));
    rtc->unenabled = 1;
    rtc->seconds = start_date_sec;

    /* Valid Mac Plus PRAM defaults (matching classic Mac Plus initialization) */
    rtc->pram[0x00 + GROUP1_BASE] = 0xA8; /* 168 = valid */
    rtc->pram[0x03 + GROUP1_BASE] = 0x22; /* serial ports A & B async */
    rtc->pram[0x04 + GROUP1_BASE] = 204;  /* port A hi */
    rtc->pram[0x05 + GROUP1_BASE] = 10;   /* port A lo */
    rtc->pram[0x06 + GROUP1_BASE] = 204;  /* port B hi */
    rtc->pram[0x07 + GROUP1_BASE] = 10;   /* port B lo */
    rtc->pram[0x0D + GROUP1_BASE] = 2;    /* default font lo */
    rtc->pram[0x0E + GROUP1_BASE] = (6 << 4) | 3; /* auto-key thresh/rate */

    rtc->pram[0x00 + GROUP2_BASE] = 0;    /* speaker vol / track speed */
    rtc->pram[0x01 + GROUP2_BASE] = (8 << 4) | 8; /* double-click / caret blink */
    rtc->pram[0x02 + GROUP2_BASE] = 4;    /* disk cache size */
    rtc->pram[0x03 + GROUP2_BASE] = (3 << 2); /* menu blink */

    /* Extended PRAM signature ("Bugs") */
    rtc->pram[12] = 0x42;
    rtc->pram[13] = 0x75;
    rtc->pram[14] = 0x67;
    rtc->pram[15] = 0x73;
}

void rtc_tick_second(macplus_rtc_t *rtc)
{
    rtc->seconds++;
}

static uint8_t rtc_access_pram(macplus_rtc_t *rtc, uint8_t data, bool wr, uint8_t idx)
{
    if (wr) {
        if (!rtc->wr_protect) {
            rtc->pram[idx] = data;
        }
        return data;
    }
    return rtc->pram[idx];
}

static uint8_t rtc_access_reg(macplus_rtc_t *rtc, uint8_t data, bool wr, uint8_t cmd)
{
    uint8_t t = (cmd & 0x7C) >> 2;
    if (t < 8) {
        unsigned shift = (t & 3u) * 8u;
        if (wr) {
            if (!rtc->wr_protect) {
                rtc->seconds = (rtc->seconds & ~(0xFFu << shift)) | ((uint32_t)data << shift);
            }
        } else {
            data = (uint8_t)((rtc->seconds >> shift) & 0xFFu);
        }
    } else if (t < 12) {
        data = rtc_access_pram(rtc, data, wr, (uint8_t)((t & 3u) + GROUP2_BASE));
    } else if (t < 16) {
        if (wr && t == 13) {
            rtc->wr_protect = (data & 0x80) != 0;
        }
    } else {
        data = rtc_access_pram(rtc, data, wr, (uint8_t)((t & 0x0Fu) + GROUP1_BASE));
    }
    return data;
}

static void rtc_do_cmd(macplus_rtc_t *rtc)
{
    switch (rtc->mode) {
    case 0:
        if ((rtc->shift_data & 0x78) == 0x38) {
            rtc->saved_cmd = rtc->shift_data;
            rtc->mode = 2;
        } else if (rtc->shift_data & 0x80) {
            rtc->shift_data = rtc_access_reg(rtc, 0, false, rtc->shift_data);
            rtc->data_next_out = 1;
        } else {
            rtc->saved_cmd = rtc->shift_data;
            rtc->mode = 1;
        }
        break;
    case 1:
        (void)rtc_access_reg(rtc, rtc->shift_data, true, rtc->saved_cmd);
        rtc->mode = 0;
        break;
    case 2:
        rtc->sector = (uint8_t)(((rtc->saved_cmd & 0x07) << 5) | ((rtc->shift_data & 0x7C) >> 2));
        if (rtc->saved_cmd & 0x80) {
            rtc->shift_data = rtc->pram[rtc->sector];
            rtc->data_next_out = 1;
            rtc->mode = 0;
        } else {
            rtc->mode = 3;
        }
        break;
    case 3:
        (void)rtc_access_pram(rtc, rtc->shift_data, true, rtc->sector);
        rtc->mode = 0;
        break;
    }
}

void rtc_set_unenabled(macplus_rtc_t *rtc, uint8_t v)
{
    rtc->unenabled = v ? 1 : 0;
    if (rtc->unenabled) {
        rtc->mode = 0;
        rtc->data_out = 0;
        rtc->data_next_out = 0;
        rtc->shift_data = 0;
        rtc->counter = 0;
    }
}

void rtc_set_clock(macplus_rtc_t *rtc, uint8_t v)
{
    uint8_t nv = v ? 1 : 0;
    if (nv == rtc->clock_line) return;
    rtc->clock_line = nv;
    if (!rtc->unenabled && rtc->clock_line) {
        rtc->data_out = rtc->data_next_out;
        rtc->counter = (uint8_t)((rtc->counter - 1) & 0x07);
        if (rtc->data_out) {
            rtc->data_line = (uint8_t)((rtc->shift_data >> rtc->counter) & 1);
            if (rtc->counter == 0) {
                rtc->data_next_out = 0;
            }
        } else {
            rtc->shift_data = (uint8_t)((rtc->shift_data << 1) | (rtc->data_line & 1));
            if (rtc->counter == 0) {
                rtc_do_cmd(rtc);
            }
        }
    }
}

void rtc_set_data(macplus_rtc_t *rtc, uint8_t v)
{
    rtc->data_line = v ? 1 : 0;
}

uint8_t rtc_get_data(const macplus_rtc_t *rtc)
{
    return rtc->data_line;
}
