/* No-book diagnostic. Evaluate signed scalar contributions from the head
 * weights, not the LUT, even when a clamped lane contributes exactly zero. */
static int p4_scale(int lane)
{
    return p4_eight[lane % NNUE_H] ? 8 : 4;
}

static int32_t p4_score(int bucket, int lane, int q)
{
    if (q <= 0) return 0;
    if (q > 127) q = 127;
    int32_t w = NNUE_W1[2*bucket*NNUE_H + lane];
    int32_t v = w*q*q;
    return v < 0 ? -((-v + 8192) / 16384) : (v + 8192) / 16384;
}

static int slow_score(const Board *b, const NnueAcc *a)
{
    int bucket = NNUE_PHASE_BKT[b->phase > 24 ? 24 : b->phase];
    int32_t score = NNUE_B1[bucket];
    for (int j = 0; j < NNUE_H; ++j) {
        uint32_t x = ((j >= NNUE_H2) ^ b->side ? a->b : a->w)[j % NNUE_H2];
        int low = (int16_t)x, high = (int16_t)((x-(uint32_t)low) >> 16);
        score += p4_score(bucket, 2*j, low / p4_scale(2*j));
        score += p4_score(bucket, 2*j+1, high / p4_scale(2*j+1));
    }
    int result = score >= 0 ? score/16 : -((-score+15)/16);
    return (int16_t)(result + (b->side ? -b->mat : b->mat));
}

static int p4_artificial(void)
{
    int32_t vectors[NNUE_H];
    static const int16_t edges[] = {-4095,-127,-1,0,1,63,126,127,128,4095};
    unsigned n = 0;
    for (int b = 0; b < NNUE_N_BUCKETS; ++b) {
        for (int i = 0; i < 100; ++i) {
            int32_t score = NNUE_B1[b];
            for (int j = 0; j < NNUE_H; ++j) {
                int k = (i+j*17) % 100;
                int l = edges[k/10], h = edges[k%10];
                vectors[j] = NNUE_PACK(l*p4_scale(2*j), h*p4_scale(2*j+1));
                score += p4_score(b, 2*j, l) + p4_score(b, 2*j+1, h);
            }
            if (nnue_eval_m68k(vectors, vectors+NNUE_H2, g_nnue_lut_bkt[b], NNUE_B1[b]) != score)
                return 0;
            ++n;
        }
    }
    return n;
}

