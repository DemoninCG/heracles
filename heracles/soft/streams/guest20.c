#ifdef __m68k__
extern int dirty_quiets(const Board *, HMove *);

static int compare20(const Board *b, unsigned *flags)
{
    static Board backup;
    HMove ref[MV_STRIDE+2], actual[MV_STRIDE+2];
    memcpy(&backup, b, sizeof backup);
    memset(ref, 0x5a, sizeof ref);
    memcpy(actual, ref, sizeof ref);
    int n = old_quiets(b, ref+1);
    if (n < 0 || n > MV_STRIDE || memcmp(&backup, b, sizeof backup)) return 0;
    if (dirty_quiets(b, actual+1) != n || memcmp(&backup, b, sizeof backup) ||
        memcmp(actual, ref, sizeof ref)) return 0;
    for (int i = 1; i <= n; ++i) {
        uint16_t mask = ref[i] & 0x8888;
        if (mask == MF_CASTLE_K) *flags |= 1;
        if (mask == MF_CASTLE_Q) *flags |= 2;
        if (MV_IS_PROMO(ref[i])) *flags |= MV_IS_CAP(ref[i]) ? 8 : 4;
        if (mask == MF_DBL_PAWN) *flags |= 16;
    }
    return 1;
}

uint64_t check_entries(Board *b, int mode)
{
    unsigned flags = 0;
    if (mode != 1) return stencil_cases(mode-2);
    if (!compare20(b, &flags)) return 0;
    HMove all[MV_STRIDE];
    int n = movegen_all(b, all), lists = 1;
    for (int j = 0; j < n; ++j) {
        Undo u;
        if (!make_move(b, all[j], &u)) continue;
        if (!compare20(b, &flags)) return 0;
        unmake_move(b, &u);
        ++lists;
    }
    return lists | (flags << 12);
}
#endif
