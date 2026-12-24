/* Interpreter-only test. Included after continuation.h. Check the installed
 * partition and its allocation-failure path against logical (unpermuted)
 * histories. Keep guard words and verify the untouched middle scores. */
#ifdef __m68k__
static int16_t sample(int mode, int bank, int cell)
{
    static const int16_t fringe[] = {0, -8000, -1, 1, 8000, 0, 2, -3, 5, -2, 0, 0, -7, 7, -4, 4};
    if (bank && cell < 2048) return 0;
    if (!mode) return bank ? 0 : 2*(cell-2048);
    if (mode < 4) return fringe[mode == 3 ? 4 : mode-1];
    return fringe[(cell ^ (cell >> 6) ^ (cell >> 11) ^ (5*bank)) & 15];
}

/* In the first 192 lists permute each entire D15b raw domain by an odd
 * stride. The other lists mix ordinary moves and both promotion rims. */
static HMove word_at(unsigned k)
{
    if (k < 16384)
        return (k & 127) | ((k & 0x3f80) << 1);
    k -= 16384;
    return 128 | (k & 127) | ((k & 0x780) << 1) |
           ((k & 0x800) ? 0x7000 : 0) | ((k & 0x1000) << 3);
}

static int one_list(int mode, int n, unsigned start)
{
    static Board board;
    HMove *moves = g_ctx.mv_buf[2], expected[MV_STRIDE];
    int16_t *scores = g_ctx.sc_buf[2], wanted[MV_STRIDE];
    int begin = 1 + n % 37, end = begin+n, pos = begin;
    int one = mode == 0 || mode == 4 ? 0 : 64+(n*17)%960;
    int two = mode == 0 || mode == 5 ? 0 : mode == 6 ? one : 1023-(n*71)%960;
    correction.dest[3] = one;
    correction.dest[2] = two;
    for (int j=0; j<128; ++j) board.sq[j] = 1+(j+n)%15;
    memset(wanted, 0x55, sizeof wanted);
    memset(expected, 0xaa, sizeof expected);
    for (int j=0; j<n; ++j) {
        unsigned k = start+j;
        k = mode ? (k*701)%24576 : k < 16384 ? (k*127)%16384 : 16384+(k*127)%8192;
        expected[begin+j] = word_at(k);
    }
    memcpy(moves, expected, sizeof expected);
    memcpy(scores, wanted, sizeof wanted);
    uint32_t bounds = order_quiets(&board, 2, moves+begin, scores+begin, n, &g_ctx.history[0][0][0]);
    for (int i=begin; i<end;) {
        HMove m = expected[i];
        int f = (m & 7) | ((m & 0x70) >> 1);
        int t = ((m >> 8) & 7) | ((m & 0x7000) >> 9);
        int key = 64*board.sq[m & 0x77]+t;
        int s = 2*sample(mode, 0, 64*f+t);
        if (one) s += sample(mode, 1, (32*one)^key);
        if (two) s += sample(mode, 2, (32*two)^key);
        s = s >= 0 ? s/4 : -((3-s)/4);
        if (s < 0) {
            expected[i] = expected[--end];
            expected[end] = m;
            wanted[end] = s;
        } else {
            if (s > 0) {
                expected[i] = expected[pos];
                expected[pos] = m;
                wanted[pos++] = s;
            }
            ++i;
        }
    }
    return bounds == (((uint32_t)(end-begin)<<16) | (pos-begin)) &&
           !memcmp(moves, expected, sizeof expected) && !memcmp(scores, wanted, sizeof wanted);
}

uint32_t check_lists(int path)
{
    unsigned count = 0;
    uint16_t *saved = quiet_mid;
    if (!saved) return 0;
    if (path == 2) quiet_mid = NULL;
    for (int mode=0; mode<=7; ++mode) {
        if (mode <= 4) {
            for (int k=0; k<4096; ++k)
                g_ctx.history[0][k%64][k/64] = sample(mode, 0, k);
            for (int h=0; h<32768; ++h) {
                int address = ((h & 63)<<8) | ((h>>6) & 255) | (h & 16384);
                for (int bank=0; bank<2; ++bank)
                    continuation[bank][address] = sample(mode, bank+1, h);
            }
        }
        if (!mode) {
            for (unsigned i=0; i<24576; i+=128) {
                if (!one_list(mode, 128, i)) goto done;
                ++count;
            }
        } else {
            for (int n=1; n<=MAX_MOVES; ++n) {
                if (!one_list(mode, n, 1031*mode+n*11)) goto done;
                ++count;
            }
        }
    }
done:
    quiet_mid = saved;
    return count;
}
#endif
