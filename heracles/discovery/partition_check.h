/* Interpreter-only harness. The release routine is linked separately.
 * Recompute history indices from file and rank bits, without boot data. */
extern uint32_t score_quiets_part_m68k(HMove *, int16_t *, int, const int16_t *);
static int16_t history_test[4096];

typedef struct {
    HMove m[MAX_MOVES+2];
    int16_t s[MAX_MOVES+2];
} TestArrays;

static int check_list(int n, unsigned first)
{
    static TestArrays actual, expected;
    int pos = 1, end = 1+n;
    memset(&expected,0x55,sizeof expected);
    for (int j=0; j<n; ++j) {
        unsigned k = first + j*127u;
        HMove m = (HMove)((k&127u) | ((k&0x3f80u)<<1));
#ifdef CHECK_END_RANKS
        /* Extra 13-bit permutation: both subtype bits, 64 origins,
         * 8 files, either end rank and either capture bit. */
        if (first & 0x80000000u || (first & 0x40000000u && j%3==1))
            m = (HMove)(0x80u | (k&127u) | ((k&0x780u)<<1)
                        | ((k&0x800u) ? 0x7000u : 0) | ((k&0x1000u)<<3));
#endif
        expected.m[1+j] = m;
    }
    actual = expected;
    uint32_t bounds = score_quiets_part_m68k(actual.m+1,actual.s+1,n,history_test);
    for (int i=1; i<end;) {
        HMove m = expected.m[i];
        unsigned f = (m&7) | ((m&0x70)>>1);
        unsigned t = ((m>>8)&7) | ((m&0x7000)>>9);
        int16_t score = history_test[f*64+t];
        if (score<0) {
            expected.m[i] = expected.m[--end];
            expected.m[end] = m;
            expected.s[end] = score;
        } else {
            if (score>0) {
                expected.m[i] = expected.m[pos];
                expected.m[pos] = m;
                expected.s[pos++] = score;
            }
            ++i;
        }
    }
    return bounds==(((uint32_t)(end-1)<<16)|(pos-1)) &&
           !memcmp(&expected,&actual,sizeof expected);
}

static uint32_t check_partition(void)
{
    static const int16_t edge[] = {0,-32768,32767,-1,1,32767,0,-32768};
    unsigned count = 0;
    /* A unique, positive value at every legal history address tests
     * the exact decoded index. The odd multiplier permutes 14-bit keys. */
    for (int i=0; i<4096; ++i) history_test[i]=i+1;
    for (unsigned k=0; k<16384; k+=128) {
        if (!check_list(128,k*127u)) return count;
        ++count;
    }
    unsigned mix = 0;
#ifdef CHECK_END_RANKS
    for (unsigned k=0; k<8192; k+=128) {
        if (!check_list(128,0x80000000u | (k*127u))) return count;
        ++count;
    }
    mix = 0x40000000u;
#endif
    for (int mode=0; mode<4; ++mode) {
        for (int i=0; i<4096; ++i)
            history_test[i]=mode<3 ? edge[mode] : edge[(i^(i>>6))&7];
        for (int n=0; n<=MAX_MOVES; ++n) {
            if (!check_list(n,mix+mode*1031u+n*11u)) return count;
            ++count;
        }
    }
    return count;
}
