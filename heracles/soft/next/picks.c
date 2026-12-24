/* Interpreter test of a generated reduction in its original saved frame.
 * Keep an independent array snapshot across simulated intervening learning. */
#ifdef __m68k__
extern int n1_invoke(const Board *, HMove *, int, int);

static int one_pick(Board *b, int n, int start, int mode)
{
    HMove *moves = g_ctx.mv_buf[1], copy[MV_STRIDE];
    int16_t *scores = g_ctx.sc_buf[1], ref[MV_STRIDE];
    unsigned offset = (MV_STRIDE-n)/2;
    static const unsigned flags[4] = {0x8000, 0x8008, 0x8888, 0x0888};
    memset(copy, 0xa5, sizeof copy);
    memset(ref, 0x5a, sizeof ref);
    for (int i=0; i<n; ++i) {
        unsigned j = ((start+i)*8191u)&16383;
        unsigned f = j&63, t = (j>>6)&63;
        copy[offset+i] = (f+8*(f/8)) | ((t+8*(t/8))<<8) | flags[j>>12];
    }
    HMove skip = mode ? copy[offset+n/2] : 0;
    if (mode == 1) copy[offset] = copy[offset+n-1] = skip;
    if (mode == 2) for (int i=0; i<n; ++i) copy[offset+i] = skip;
    if (mode == 3) for (int i=0; i<n; ++i) copy[offset+i] = (copy[offset+i]&0x7777)|0x0888;
    memcpy(moves, copy, sizeof copy);
    memcpy(scores, ref, sizeof ref);
    for (unsigned i=offset; i<offset+n; ++i) {
        HMove m = copy[i];
        int t = (m>>8)&119;
        int a = b->sq[m&119], v = (m&0x8888)==0x8008 ? 1 : b->sq[t]&7;
        int h = g_ctx.cap_hist[a][(t&7)+8*(t/16)][v];
        int s = (m&0x8000) ? 256*v-8*(a&7)+(h<0 ? -((31-h)/32) : h/32) : 0;
        if (m&128) s += 1280;
        ref[i] = m == skip ? -30000 : s;
    }
    if (n1_invoke(b, moves+offset, n, skip) != n) return 0;
    /* A child may have changed the table before the next pick. */
    g_ctx.cap_hist[1][0][1] ^= 0x5a5a;
    for (int k=0; k<n && k<3; ++k) {
        unsigned first = offset+k, top = first;
        for (unsigned i=first+1; i<offset+n; ++i) if (ref[i]>ref[top]) top=i;
        HMove m = copy[first]; copy[first] = copy[top]; copy[top] = m;
        int16_t s = ref[first]; ref[first] = ref[top]; ref[top] = s;
        if (k && pick_best_move(moves+offset, scores+offset, n, k) != copy[first]) return 0;
        if (memcmp(copy, moves, sizeof copy) || memcmp(ref, scores, sizeof ref)) return 0;
    }
    return 1;
}

uint64_t check_picks(Board *b, int unused)
{
    unsigned count = 0;
    for (unsigned i=0; i<128; ++i) b->sq[i]=1+(i*7)%15;
    for (unsigned i=0; i<8192; ++i) {
        int a=i/512, t=(i/8)%64, v=i%8;
        g_ctx.cap_hist[a][t][v]=(int16_t)(i*3217u+32767u);
        uint32_t pair = n1_pair[8*a+v];
        if ((pair&65535) != a*1024+v*2 || (int16_t)(pair>>16) != v*256-(a&7)*8 ||
            n1_to[t+(t/8)*8] != 16*t) return 0;
    }
    for (int j=0; j<16384; j+=128) {
        if (!one_pick(b, 128, j, 0)) return 0;
        ++count;
    }
    for (int mode=0; mode<4; ++mode) for (int n=1; n<=MV_STRIDE; ++n) {
        if (!one_pick(b, n, 279*n+19*mode, mode)) return 0;
        ++count;
    }
    return count;
}
#endif
