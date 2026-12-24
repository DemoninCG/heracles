/* Differential checks for the two integer recurrences and per-ply storage. */
#include <stdio.h>
#include <stdlib.h>
#include "engine_unity.c"

/* k=0 is null. Synthetic non-null deltas cover every destination and
 * every nonzero piece nibble (including promotions and spare codes).
 * Only the delta and the move's presence may matter, never the board. */
static void push(Board *b, int ply, int k)
{
    g_ctx.move_stack[ply] = k ? 1 : MV_NONE;
    if (k) {
        b->acc++;
        b->acc->mv_to_pc = k / 64;
        b->acc->mv_to = SQ_FROM_64(k % 64);
        corr_push(b, ply);
    } else {
        correction.dest[ply+2] = 0;
    }
}

static void check(Board *b, int ply, int last, int prev)
{
    uint16_t a, c;
    previous_keys(b, ply, &a, &c);  /* with SOFT_CHECK: also runs the original */
    if (a != last*32 || c != prev*32 ||
        corr_index(ply) != (last && prev ? ((last*16) ^ prev) : -1)) abort();
}

static unsigned keys(void)
{
    Board b = {0};
    unsigned n = 0;
    board_init_tables();
    b.acc = g_nnue_acc;
    check(&b, 0, 0, 0);
    for (int i = 63; i < 1024; ++i) {
        int prev = i == 63 ? 0 : i;
        b.acc = g_nnue_acc;
        push(&b, 0, prev);
        check(&b, 1, prev, 0);
        for (int j = 63; j < 1024; ++j) {
            int last = j == 63 ? 0 : j;
            push(&b, 1, last);
            check(&b, 2, last, prev);
            /* A collision can never alias any missing-key read. */
            if (prev && last && ((prev*32 ^ last) < 1024 || (prev*32 ^ last) >= 32768)) abort();
            if (last) --b.acc;
            check(&b, 1, prev, 0);
            ++n;
        }
    }
    return n;
}

int main(void)
{
    unsigned n = 0;
    for (int d = 0; d < 16; ++d) {
        int b = HIST_BONUS[d];
        if (b < 0 || b > 1200) abort();
        for (int sign = -1; sign <= 1; sign += 2) {
            for (int h = -8000; h <= 8000; ++h) {
                int16_t v = h;
                history_cell(&v, sign*b, b*8, sign > 0);
                if (v < -8000 || v > 8000) abort();
                ++n;
            }
        }
    }
    for (int b = -256; b <= 256; ++b) {
        for (int h = -1024; h <= 1024; ++h) {
            int16_t v = h;
            gravity(&v, b, abs(b)*64);
            if (v < -1024 || v > 1024) abort();
            ++n;
        }
    }
    printf("%u %u\n", n, keys());
    return 0;
}
