#include "kbd.h"
#include <string.h>

#define KBD_MAX_WAIT_TICKS 16
#define KBD_XFER_CYCLES    106ULL

void kbd_init(macplus_kbd_t *k)
{
    memset(k, 0, sizeof(*k));
    k->state = KBD_IDLE;
    k->instant_data = 0x7B;
}

void kbd_push_event(macplus_kbd_t *k, int mac_keycode, bool down)
{
    int next = (k->q_tail + 1) % KBD_QUEUE_SIZE;
    if (next == k->q_head) return; /* full */
    k->q[k->q_tail].keycode = mac_keycode;
    k->q[k->q_tail].down = down;
    k->q_tail = next;
}

static bool kbd_pop_event(macplus_kbd_t *k, int *keycode, bool *down)
{
    if (k->q_head == k->q_tail) return false;
    *keycode = k->q[k->q_head].keycode;
    *down = k->q[k->q_head].down;
    k->q_head = (k->q_head + 1) % KBD_QUEUE_SIZE;
    return true;
}

static void kbd_got_data(macplus_kbd_t *k, uint8_t v,
                         void (*shift_out)(void *, uint8_t),
                         void (*set_cb2)(void *, uint8_t), void *ctx)
{
    if (k->state != KBD_IDLE) {
        k->have_result = true;
        k->result_byte = v;
    } else {
        shift_out(ctx, v);
        set_cb2(ctx, 1);
    }
}

static bool kbd_attempt_inquiry(macplus_kbd_t *k,
                                void (*shift_out)(void *, uint8_t),
                                void (*set_cb2)(void *, uint8_t), void *ctx)
{
    int code;
    bool down;
    if (!kbd_pop_event(k, &code, &down)) return false;
    uint8_t byte;
    if (code < 64) {
        byte = (uint8_t)(code << 1);
        if (!down) byte |= 0x80;
    } else {
        byte = 0x79; /* keypad/extended prefix */
        k->instant_data = (uint8_t)((code - 64) << 1);
        if (!down) k->instant_data |= 0x80;
    }
    kbd_got_data(k, byte, shift_out, set_cb2, ctx);
    return true;
}

void kbd_on_cb2_change(macplus_kbd_t *k, uint8_t cb2, uint64_t now_cycles)
{
    if (k->state == KBD_IDLE && cb2 == 0) {
        k->state = KBD_RECEIVING_CMD;
        k->timer_kind = 1;
        k->timer_expire = now_cycles + KBD_XFER_CYCLES;
        k->inquiry_timer = 0;
    } else if (k->state == KBD_RECEIVED_CMD && cb2 == 1) {
        k->state = KBD_RECEIVING_END_CMD;
        k->timer_kind = 2;
        k->timer_expire = now_cycles + KBD_XFER_CYCLES;
    }
}

void kbd_on_timer(macplus_kbd_t *k, uint8_t (*shift_in)(void *ctx),
                  void (*shift_out)(void *ctx, uint8_t v),
                  void (*set_cb2)(void *ctx, uint8_t v), void *ctx)
{
    int kind = k->timer_kind;
    k->timer_kind = 0;
    k->timer_expire = 0;

    if (kind == 1 && k->state == KBD_RECEIVING_CMD) {
        uint8_t cmd = shift_in(ctx);
        k->state = KBD_RECEIVED_CMD;
        switch (cmd) {
        case 0x10: /* Inquiry */
            if (!kbd_attempt_inquiry(k, shift_out, set_cb2, ctx)) {
                k->inquiry_timer = KBD_MAX_WAIT_TICKS;
            }
            break;
        case 0x14: /* Instant */
            kbd_got_data(k, k->instant_data, shift_out, set_cb2, ctx);
            k->instant_data = 0x7B;
            break;
        case 0x16: /* Model */
            kbd_got_data(k, 0x0B, shift_out, set_cb2, ctx);
            break;
        case 0x36: /* Test */
            kbd_got_data(k, 0x7D, shift_out, set_cb2, ctx);
            break;
        default:
            kbd_got_data(k, 0x00, shift_out, set_cb2, ctx);
            break;
        }
    } else if (kind == 2 && k->state == KBD_RECEIVING_END_CMD) {
        k->state = KBD_IDLE;
        if (k->have_result) {
            k->have_result = false;
            shift_out(ctx, k->result_byte);
            set_cb2(ctx, 1);
        }
    }
}

void kbd_tick_vbl(macplus_kbd_t *k,
                  void (*shift_out)(void *ctx, uint8_t v),
                  void (*set_cb2)(void *ctx, uint8_t v), void *ctx)
{
    if (k->inquiry_timer > 0) {
        if (kbd_attempt_inquiry(k, shift_out, set_cb2, ctx)) {
            k->inquiry_timer = 0;
        } else {
            k->inquiry_timer--;
            if (k->inquiry_timer == 0) {
                kbd_got_data(k, 0x7B, shift_out, set_cb2, ctx);
            }
        }
    }
}
