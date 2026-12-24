/* W2. Decode one lane at a time into the normal SWAR table at startup.
 * The predictor uses codebook indices, not signed QA128 weights. Each
 * piece/lane starts afresh, including the two 48-square pawn planes. */
typedef struct {
    const uint8_t *src;
    uint16_t mask;
} RiceBits;

static unsigned rice_get(RiceBits *d, unsigned count)
{
    unsigned v = 0;
    while (count--) {
        v = (v << 1) | ((*d->src & d->mask) != 0);
        d->mask >>= 1;
        if (!d->mask) {
            d->mask = 128;
            ++d->src;
        }
    }
    return v;
}

static void rice_unpack(void)
{
    RiceBits d = {NNUE_L0_COMP, 128};
    uint8_t plane[64];
    for (int i = 0; i < 12; ++i) {
        int pt = i % 6 + 1;
        int start = pt == PT_PAWN ? 8 : 0;
        g_nnue_wrow[(i / 6) * 8 + pt] = (uint8_t *)g_nnue_w0[i];
        for (int j = 0; j < NNUE_H; ++j) {
            unsigned center = rice_get(&d, 8);
            unsigned mode = rice_get(&d, 2);
            unsigned k = rice_get(&d, 3);
            for (int s = start; s < 64 - start; ++s) {
                unsigned above = s >= start + 8 ? plane[s - 8] : center;
                unsigned left = (s & 7) ? plane[s - 1] : center;
                unsigned pred = mode == 0 ? center : mode == 1 ? above :
                    mode == 2 ? (above + left + 2 * center) >> 2 : (above + left) >> 1;
                unsigned q = 0;
                while (!rice_get(&d, 1)) ++q;
                unsigned z = (q << k) | rice_get(&d, k);
                uint8_t ix = (uint8_t)(pred + ((z >> 1) ^ (0u - (z & 1u))));
                plane[s] = ix;
                int32_t w = 4 * (int32_t)NNUE_CODEBOOK[ix];
                int32_t *p = &g_nnue_w0[i][s][j >> 1];
                if (j & 1) *p = NNUE_PACK(*p, w);
                else *p = w;
            }
        }
    }
}
