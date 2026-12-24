/* Test-only. The incoming list can be kingless, empty or full. */
#ifdef __m68k__
extern int test_private(const Board *, int, int);

static int scan_pair(Board *b, int t, int side)
{
    int expected = is_square_attacked(b, t, side);
    /* Test both selector forms. In particular, leave a dirty high byte
     * on the enemy-discovery edge. */
    return expected == test_private(b, t, (1-side)*16)
        && expected == test_private(b, t, 0x8000 | (1-side));
}

uint64_t check_lasso(Board *b, int mode)
{
    unsigned long n = 0;
    for (int c=0; c<2; ++c) {
        board_clear(b);
        for (int t=0; t<128; ++t) if (!(t & 0x88)) {
            if (mode == 1) {
                for (int s=0; s<128; ++s) if (!(s & 0x88)) {
                    b->nplist[c][0] = s;
                    for (int p=1; p<=6; ++p) {
                        b->npcount[c] = p != 1;
                        b->sq[s] = MAKE_PC(c, p);
                        if (!scan_pair(b, t, c)) return 0;
                        ++n;
                    }
                    b->sq[s] = 0;
                }
            } else if (mode == 2) {
                board_clear(b);
                for (int i=0; i<=16; ++i) {
                    if (i) {
                        int j = ((t >> 4)*8+(t & 7)+19*i) & 63;
                        int s = j+(j & ~7);
                        b->nplist[c][i-1] = s;
                        b->sq[s] = MAKE_PC(c, 2+(i+t)%4);
                    }
                    b->npcount[c] = i;
                    if (!scan_pair(b, t, c)) return 0;
                    ++n;
                }
            } else {
                /* Every single blocker between a queen and the target.
                 * Then force the scanner to resume and find a knight. */
                for (int s=0; s<128; ++s) if (!(s & 0x88)) {
                    int step = DELTA_STEP[128+t-s];
                    if (!step) continue;
                    for (int z=s+step; z!=t; z+=step) {
                        b->sq[z] = MAKE_PC(1-c, PT_KNIGHT);
                        b->sq[s] = MAKE_PC(c, PT_QUEEN);
                        b->nplist[c][0] = s;
                        b->npcount[c] = 1;
                        if (!scan_pair(b, t, c) || is_square_attacked(b, t, c)) return 0;
                        int j = t+((t & 7)<6 ? 2 : -2)+(t<112 ? 16 : -16);
                        b->sq[j] = MAKE_PC(c, PT_KNIGHT);
                        b->nplist[c][1] = j;
                        b->npcount[c] = 2;
                        if (!scan_pair(b, t, c) || !is_square_attacked(b, t, c)) return 0;
                        b->sq[s] = b->sq[z] = b->sq[j] = 0;
                        n += 2;
                    }
                }
            }
        }
    }
    return n;
}
#endif
