/* No-book interpreter only. Do not call the production slow path as oracle. */
#ifdef __m68k__
static int __attribute__((noinline)) p3_ref(const Board *b)
{
    if (b->halfmove >= 100) return 1;
    for (int d=4; d<=b->halfmove && d<=b->ply; d+=2) {
        unsigned i = b->ply-d;
        if (i < MAX_GAME_HIST && b->hist_hash[i] == b->hash &&
            b->hist_hash_hi[i] == b->hash_hi) return 1;
    }
    return 0;
}

uint64_t check_entries(Board *b, int mode)
{
    uint32_t n = 0;
#ifdef P3_REP
    static const uint16_t pp[] = {0,1,3,4,5,6,7,17,101,510,511,512,513,514,515,516,517,609,610,611,65535};
    static const uint8_t hh[] = {0,1,3,4,5,6,7,8,17,90,98,99,100,101,255};
    b->hash = 0xabc0de00UL;
    b->hash_hi = 0x1538;
    memset(b->hist_hash, 0, sizeof b->hist_hash);
    memset(b->hist_hash_hi, 0, sizeof b->hist_hash_hi);
    for (int i=0; i<sizeof pp/sizeof *pp; ++i)
        for (int j=0; j<sizeof hh; ++j) {
            b->ply = pp[i];
            b->halfmove = hh[j];
            int at[] = {0,1,510,511,b->ply-2,b->ply-4,b->ply-5,b->ply-6,
                        b->ply-b->halfmove,b->ply-b->halfmove+1,b->ply-b->halfmove-2};
            for (int k=0; k<sizeof at/sizeof *at; ++k) {
                int pos = at[k] & 511;
                b->hist_hash[pos] = b->hash ^ (mode == 2);
                b->hist_hash_hi[pos] = b->hash_hi ^ (mode == 3);
                if (mode == 4) b->hist_hash[(pos+2)&511] = b->hash;
                if (p3_ref(b) != p3_rep(b)) return 0;
                b->hist_hash[pos] = b->hist_hash_hi[pos] = 0;
                b->hist_hash[(pos+2)&511] = 0;
                ++n;
            }
        }
#endif
#ifdef P3_WINDOW
    for (int d=mode-1; d<64; d+=4) {
        Score lo = d-29000, hi = 28999-d;
        Score v[] = {-32768,-30000,lo-1,lo,lo+1,-123,-1,0,1,77,hi-1,hi,hi+1,30000,32767};
        for (int i=0; i<15; ++i) for (int j=0; j<15; ++j) {
            Score a = v[i], z = v[j];
            Score x = a < lo ? lo : a, y = z > hi ? hi : z;
            int cut = p3_window(&a, &z, d);
            if (cut != (x >= y) || a != x || (!cut && z != y)) return 0;
            ++n;
        }
    }
#endif
    return n;
}
#endif
