/* Exercise the actual generator returns, including callers outside search.
 * An ordinary raw move array does not come with a score array at -32768. */
#ifdef __m68k__
static unsigned counts[3];

static int check_return(Board *b)
{
    HMove raw[MV_STRIDE], *out = g_ctx.mv_buf[1];
    int16_t *s = g_ctx.sc_buf[1], saved[MV_STRIDE];
    memset(raw, 0xa5, sizeof raw);
    memset(saved, 0x5a, sizeof saved);
    int n = movegen_tactical(b, raw);
    if (n < 0 || n > MV_STRIDE) return 0;
    memcpy(s, saved, sizeof saved);
    for (int k = -1; k <= PT_KING; ++k) {
        memset(out, 0xa5, sizeof raw);
        int q = movegen_tactical_q(b, out, k);
        if (q < 0 || q > MV_STRIDE || memcmp(s, saved, sizeof saved)) return 0;
        if (k <= 1 && (q != n || memcmp(raw, out, sizeof raw))) return 0;
        for (int j = q; j < MV_STRIDE; ++j) if (out[j] != 0xa5a5) return 0;
    }
    memset(out, 0xa5, sizeof raw);
    if (n1_gen(b, out, 2) != n) return 0;
    int top = 0;
    for (int j = 0; j < n; ++j) {
        saved[j] = score_tactical(b, raw[j]);
        if (saved[j] > saved[top]) top = j;
    }
    if (top) {
        HMove m = raw[0]; raw[0] = raw[top]; raw[top] = m;
        int16_t x = saved[0]; saved[0] = saved[top]; saved[top] = x;
    }
    ++counts[n > 1 ? 2 : n];
    return !memcmp(out, raw, sizeof raw) && !memcmp(s, saved, sizeof saved);
}

uint64_t check_entries(Board *b, int unused)
{
    HMove moves[MV_STRIDE];
    memset(counts, 0, sizeof counts);
    if (!check_return(b)) return 0;
    int n = movegen_all(b, moves);
    for (int j = 0; j < n; ++j) {
        Undo u;
        if (!make_move(b, moves[j], &u)) continue;
        if (!check_return(b)) return 0;
        unmake_move(b, &u);
    }
    return counts[0] + (counts[1] << 10) + (counts[2] << 20);
}
#endif
