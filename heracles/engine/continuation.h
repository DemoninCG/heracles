/* CONTH on the release search. The two 32K tables retain F2's exact
 * collisions. Only ordinary quiets are partitioned by the combined score;
 * the killer / TT / countermove paths still see ordinary history. */
/* A null move pushes no accumulator. The stored destination is the piece
 * AFTER promotion; reading b->sq instead would miss recaptures. There is
 * no valid key 0, since every real piece has a nonzero code. */
#ifdef SOFT_CHECK
static inline uint16_t previous_key(const NnueAcc *a)
{
    return (a->mv_to_pc << 11) | (SQ64_TBL[a->mv_to] << 5);
}

static inline void old_keys(const Board *b, int ply, uint16_t *one, uint16_t *two)
{
    const NnueAcc *a = b->acc;
    *one = *two = 0;
    if (ply && PLY(ply-1).move) {
        *one = previous_key(a);
        a--;
    }
    if (ply >= 2 && PLY(ply-2).move) *two = previous_key(a);
}

#endif
extern uint16_t ch_prefix[1024];
static inline void previous_keys(const Board *b, int ply, uint16_t *one, uint16_t *two)
{
    (void)b;
    *one = ch_prefix[PLY(ply-1).dest];
    *two = ch_prefix[PLY(ply-2).dest];
#ifdef SOFT_CHECK
    uint16_t x, y;
    old_keys(b, ply, &x, &y);
    if (ch_prefix[x >> 5] != *one || ch_prefix[y >> 5] != *two) abort();
#endif
}

static inline uint16_t move_key(const Board *b, HMove m)
{
    return b->sq[MV_FROM88(m)] | ((m & 0x7700) >> 1);
}

static inline void reward_quiet(const Board *b, HMove m, int16_t bonus,
                                uint16_t one, uint16_t two, int16_t factor, int reward)
{
    uint16_t k = move_key(b, m);
    history_cell(&HISTORY(b->side, m), bonus, factor, reward);
    bonus = bonus * T_CONTB / 4;
    factor = (bonus < 0 ? -bonus : bonus) << 3;
    if (one) history_cell(&continuation[0][one ^ k], bonus, factor, reward);
    if (two) history_cell(&continuation[1][two ^ k], bonus, factor, reward);
}

static S_NOINLINE void learn_quiets(const Board *b, int ply, HMove winner,
                                    const HMove *tried, int n, int16_t bonus)
{
    uint16_t one, two;
    previous_keys(b, ply, &one, &two);
    int16_t factor = bonus << 3;
    reward_quiet(b, winner, bonus, one, two, factor, 1);
    bonus = bonus * T_MALUS / 4;
    factor = bonus << 3;
    for (int i = 0; i < n; i++)
        reward_quiet(b, tried[i], -bonus, one, two, factor, 0);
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
#ifdef SOFT_CHECK
    if (count <= 0 || count > MV_STRIDE || (uintptr_t)moves - (uintptr_t)scores != 32768) abort();
#endif
#ifdef __m68k__
    return partition_ch(moves, scores, count, hist, b->sq, continuation[0], 2*one, 2*two);
#endif
    int pos = 0, neg = count, i = 0;
    while (i < neg) {
        HMove m = moves[i];
        uint16_t key = move_key(b, m);
        int16_t value = 2*hist[HC_IDX(m)];
        #ifdef SOFT_CHECK
        if ((!one && continuation[0][key]) || (!two && continuation[1][key])) abort();
#endif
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
