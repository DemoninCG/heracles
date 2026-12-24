/* CONTH on the release search. The two 32K tables retain F2's exact
 * collisions. Only ordinary quiets are partitioned by the combined score;
 * the killer / TT / countermove paths still see ordinary history. */
/* A null move pushes no accumulator. The stored destination is the piece
 * AFTER promotion; reading b->sq instead would miss recaptures. There is
 * no valid key 0, since every real piece has a nonzero code. */
static inline uint16_t previous_key(const NnueAcc *a)
{
    return (a->mv_to_pc << 11) | (SQ64_TBL[a->mv_to] << 5);
}

static inline void previous_keys(const Board *b, int ply, uint16_t *one, uint16_t *two)
{
    const NnueAcc *a = b->acc;
    *one = *two = 0;
    if (ply && g_ctx.move_stack[ply-1]) {
        *one = previous_key(a);
        a--;
    }
    if (ply >= 2 && g_ctx.move_stack[ply-2]) *two = previous_key(a);
}

static inline uint16_t move_key(const Board *b, HMove m)
{
    return (b->sq[MV_FROM88(m)] << 6) | MV_TO64(m);
}

static inline void reward_quiet(const Board *b, HMove m, int16_t bonus,
                                uint16_t one, uint16_t two)
{
    uint16_t k = move_key(b, m);
    update_history(&g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)], bonus);
    if (one) update_history(&continuation[0][one ^ k], bonus);
    if (two) update_history(&continuation[1][two ^ k], bonus);
}

static S_NOINLINE void learn_quiets(const Board *b, int ply, HMove winner,
                                    const HMove *tried, int n, int16_t bonus)
{
    uint16_t one, two;
    previous_keys(b, ply, &one, &two);
    reward_quiet(b, winner, bonus, one, two);
    for (int i = 0; i < n; i++)
        reward_quiet(b, tried[i], -bonus, one, two);
}

#ifdef __m68k__
extern uint32_t partition_ch(HMove *, int16_t *, int, const int16_t *,
                             const uint8_t *, const int16_t *, int, int);
#endif

static S_NOINLINE uint32_t order_quiets(const Board *b, int ply, HMove *moves,
                                         int16_t *scores, int count, const int16_t *hist)
{
    uint16_t one, two;
    previous_keys(b, ply, &one, &two);
#ifdef __m68k__
    if (quiet_mid && one && two)
        return partition_ch(moves, scores, count, hist, b->sq, continuation[0], 2*one, 2*two);
#endif
    int pos = 0, neg = count, i = 0;
    while (i < neg) {
        HMove m = moves[i];
        uint16_t key = move_key(b, m);
        int16_t value = 2*hist[(MV_FROM64(m) << 6) | MV_TO64(m)];
        if (one) value += continuation[0][one ^ key];
        if (two) value += continuation[1][two ^ key];
        /* Each term is in [-8000,8000]. Sum before shifting, including
         * negative rounding, with the same zero and swap order as F2. */
        value >>= 2;
        if (value > 0) {
            moves[i++] = moves[pos];
            moves[pos] = m;
            scores[pos++] = value;
        } else if (value < 0) {
            moves[i] = moves[--neg];
            moves[neg] = m;
            scores[neg] = value;
        } else ++i;
    }
    return ((uint32_t)neg << 16) | pos;
}
