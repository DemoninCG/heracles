/* Interpreter only. Select from all suffix lengths, including singleton
 * tails. Re-use the permuted arrays after a simulated intervening change. */
#ifdef __m68k__
static int p2_one(int mode, int n, int start, int ply)
{
    int16_t ref[MV_STRIDE];
    HMove copy[MV_STRIDE];
    HMove *moves = g_ctx.mv_buf[ply];
    int16_t *scores = g_ctx.sc_buf[ply];
    static const int16_t edge[] = {-32768,32767,0,-1,1,32767,-32768,0};
    for (unsigned i=0; i<MV_STRIDE; ++i) {
        int16_t x = edge[(i+start)%8];
        if (mode == 0) x = -32768;
        if (mode == 1) x = -32768+i;
        if (mode == 2) x = 32767-i;
        if (mode == 3) x = (i == n-1 ? 32767 : -32768);
        if (mode == 4) x = (int16_t)(i*3571u+127u*n);
        if (mode == 5) x = (int16_t)(i%2 ? 32767 : -32768);
        copy[i] = moves[i] = (HMove)(i*3173u+start*17u);
        ref[i] = scores[i] = x;
    }
    for (int j=start; j<n && j<start+3; ++j) {
        int best = j;
        for (int i=j+1; i<n; ++i) if (ref[i] > ref[best]) best=i;
        HMove m = copy[j]; copy[j]=copy[best]; copy[best]=m;
        int16_t s = ref[j]; ref[j]=ref[best]; ref[best]=s;
        if (pick_best_move(moves, scores, n, j) != copy[j]) return 0;
        if (memcmp(moves, copy, sizeof copy) || memcmp(scores, ref, sizeof ref)) return 0;
        ref[n-1] = scores[n-1] = (int16_t)~ref[n-1];
    }
    return 1;
}

uint64_t check_entries(Board *b, int depth)
{
    unsigned mode = depth-1;
    unsigned count = 0;
    for (int length=1; length<=MV_STRIDE; ++length) {
        int start = (mode&1) ? 0 : MV_STRIDE-length;
        if (!p2_one(mode, start+length, start, length&1 ? 0 : MAX_PLY-1)) return 0;
        count += length > 3 ? 3 : length;
    }
    return count;
}
#endif
