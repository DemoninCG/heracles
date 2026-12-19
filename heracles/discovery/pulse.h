/* D63. nodes is exact at polls. Elsewhere read the pending charges too.
   Nothing can enter with stopped set. A slow call must still test it. */
#if defined(__m68k__) || defined(PULSE_AUDIT)
#define PULSE_ACTIVE 1
#if PULSE_BYTE
uint8_t pulse_phase;
#if PULSE_DOWN
#define PULSE_ZERO 64
#define READ_NODES() (g_ctx.nodes + (64u - pulse_phase))
#else
#define PULSE_ZERO 0
#define READ_NODES() (g_ctx.nodes + (pulse_phase >> 2))
#endif
#endif

static inline __attribute__((always_inline)) int pulse_charge(void)
{
#ifdef PULSE_AUDIT
    assert(!g_ctx.stopped);
#endif
#if PULSE_BYTE
    /* Both edges write phase. No C expression between update and BEQ. */
#ifdef __m68k__
#if PULSE_DOWN
    __asm__ goto ("subq.b #1,pulse_phase\n\tbeq.w %l[poll]" : : : "cc", "memory" : poll);
#else
    __asm__ goto ("addq.b #4,pulse_phase\n\tbeq.w %l[poll]" : : : "cc", "memory" : poll);
#endif
#else
    pulse_phase = (uint8_t)(pulse_phase + (PULSE_DOWN ? -1 : 4));
    if (!pulse_phase) goto poll;
#endif
    return PULSE_GATE ? 0 : g_ctx.stopped;
poll:
#if PULSE_DOWN
    pulse_phase = PULSE_ZERO;
#endif
    g_ctx.nodes += 64u;
#else
    if (++g_ctx.nodes & 63u) return 0;
#endif
    check_time_slow();
    return g_ctx.stopped;
}
#else
#define PULSE_ACTIVE 0
#endif

#ifndef READ_NODES
#define READ_NODES() g_ctx.nodes
#endif
