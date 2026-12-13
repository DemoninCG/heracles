#ifndef HERACLES_KBD_H
#define HERACLES_KBD_H

#include <stdint.h>
#include <stdbool.h>

#define KBD_QUEUE_SIZE 64

typedef struct {
    int  keycode;
    bool down;
} kbd_evt_t;

typedef enum {
    KBD_IDLE = 0,
    KBD_RECEIVING_CMD,
    KBD_RECEIVED_CMD,
    KBD_RECEIVING_END_CMD
} kbd_state_t;

typedef struct {
    kbd_state_t state;
    bool        have_result;
    uint8_t     result_byte;
    uint8_t     instant_data;
    int         inquiry_timer; /* in 60 Hz ticks */

    uint64_t    timer_expire;  /* 0 = inactive, else CPU cycle when cmd/end-cmd fires */
    int         timer_kind;    /* 1 = recv_cmd, 2 = recv_end_cmd */

    kbd_evt_t   q[KBD_QUEUE_SIZE];
    int         q_head;
    int         q_tail;
} macplus_kbd_t;

void kbd_init(macplus_kbd_t *k);
void kbd_push_event(macplus_kbd_t *k, int mac_keycode, bool down);
void kbd_on_cb2_change(macplus_kbd_t *k, uint8_t cb2, uint64_t now_cycles);
void kbd_on_timer(macplus_kbd_t *k, uint8_t (*shift_in)(void *ctx),
                  void (*shift_out)(void *ctx, uint8_t v),
                  void (*set_cb2)(void *ctx, uint8_t v), void *ctx);
void kbd_tick_vbl(macplus_kbd_t *k,
                  void (*shift_out)(void *ctx, uint8_t v),
                  void (*set_cb2)(void *ctx, uint8_t v), void *ctx);

#endif /* HERACLES_KBD_H */
