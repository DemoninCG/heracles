#ifndef HERACLES_RTC_H
#define HERACLES_RTC_H

#include <stdint.h>
#include <stdbool.h>

typedef struct {
    uint8_t  wr_protect;
    uint8_t  data_out;
    uint8_t  data_next_out;
    uint8_t  shift_data;
    uint8_t  counter;
    uint8_t  mode;
    uint8_t  saved_cmd;
    uint8_t  sector;

    uint8_t  data_line;
    uint8_t  clock_line;
    uint8_t  unenabled;

    uint32_t seconds;
    uint8_t  pram[256];
} macplus_rtc_t;

void rtc_init(macplus_rtc_t *rtc, uint32_t start_date_sec);
void rtc_tick_second(macplus_rtc_t *rtc);
void rtc_set_unenabled(macplus_rtc_t *rtc, uint8_t v);
void rtc_set_clock(macplus_rtc_t *rtc, uint8_t v);
void rtc_set_data(macplus_rtc_t *rtc, uint8_t v);
uint8_t rtc_get_data(const macplus_rtc_t *rtc);

#endif /* HERACLES_RTC_H */
