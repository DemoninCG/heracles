/* Compare the generator with the independent portable square walker.
 * Artificial lists need no legal kings on the other side: use raw mode
 * only there. The normal N1 tests below this include Q and the reducer. */
extern int dirty_gen(const Board *, HMove *, int);
extern int portable_gen(const Board *, HMove *);

static int stencil_cases(int side)
{
    static Board b, before;
    HMove actual[MV_STRIDE+2], expected[MV_STRIDE+2];
    int count = 0;
    for (int j = 0; j < 64; ++j) {
        int origin = SQ88_TBL[j];
        for (int pt = 2; pt <= 6; ++pt) {
            for (int pattern = 0; pattern < 4; ++pattern) {
                board_clear(&b);
                b.side = side;
                int king = pt == PT_KING ? origin : SQ88_TBL[j ^ 63];
                b.sq[king] = MAKE_PC(side, PT_KING);
                b.sq[origin] = MAKE_PC(side, pt);
                b.nplist[side][0] = king;
                b.npcount[side] = 1;
                if (pt != PT_KING) b.nplist[side][b.npcount[side]++] = origin;
                for (int i = 0; i < 64; ++i) {
                    int sq = SQ88_TBL[i];
                    if (sq == king || sq == origin) continue;
                    int rim = !(sq & 7) || (sq & 7) == 7 || sq < 8 || sq >= 112;
                    if (pattern == 1 || (pattern == 2 && rim) ||
                        (pattern == 3 && ((i*11+j*7) % 17 < 5)))
                        b.sq[sq] = MAKE_PC(side ^ (pattern < 3 || (i & 1)), 1+(i%6));
                }
                memcpy(&before, &b, sizeof b);
                memset(actual, 0x5a, sizeof actual);
                memset(expected, 0x5a, sizeof expected);
                int n = portable_gen(&b, expected+1);
                if (n < 0 || n > MV_STRIDE || dirty_gen(&b, actual+1, -1) != n ||
                    memcmp(actual, expected, sizeof actual) || memcmp(&b, &before, sizeof b)) return 0;
                ++count;
            }
        }
    }
    return count;
}
