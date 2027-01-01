/* These are unscaled, signed input weights in source lane order. */
static void install_input(FILE *f) {
    int same=0;
    for (int row=-1;row<12*64;row++) {
        int32_t *dst=row<0?g_nnue_b0:g_nnue_w0[row/64][row%64];
        for (int j=0;j<NNUE_H2;j++) {
            int a=4*word(f);
            int b=4*word(f);
            int32_t value=NNUE_PACK(a,b);
            same+=dst[j]==value;
            dst[j]=value;
        }
    }
    if (getenv("EXPECT_IDENTITY")) assert(same==769*NNUE_H2);
}
