/* Private interpreter only. Even a rejected SEE must restore each square. */
extern int original_see_ge(const Board *, HMove, int16_t);
static uint64_t p8_exchanges(Board *b)
{
    HMove moves[MV_STRIDE];
    static const int16_t margin[] = {-951, -500, -101, -100, -99, -1, 0, 1, 99, 100, 101, 320, 951};
    int n = movegen_all(b, moves);
    uint32_t tests = 0;
    cmp_copy = *b;
    for (int i = 0; i < n; ++i) {
        for (unsigned k = 0; k < sizeof margin / sizeof margin[0]; ++k) {
            int v = original_see_ge(b, moves[i], margin[k]);
            if ((v != 0 && v != 1) || memcmp(b, &cmp_copy, sizeof *b)) return 0;
            if (dirty_see_ge(b, moves[i], margin[k]) != v || memcmp(b, &cmp_copy, sizeof *b)) return 0;
            if (p8_call_see_ge(b, moves[i], margin[k]) != v || memcmp(b, &cmp_copy, sizeof *b)) return 0;
            if (see_ge(b, moves[i], margin[k]) != v || memcmp(b, &cmp_copy, sizeof *b)) return 0;
            ++tests;
        }
    }
    return tests;
}
