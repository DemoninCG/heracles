/* Independent attack predicate. No delta, step, piece-bit or 0x88 mapping tables. */
#ifdef __m68k__
extern int checked_attack(const Board *, int, int);
#else
#define checked_attack is_square_attacked
#endif

static uint32_t check_attacks(void)
{
    enum { SQ_A6 = 5*16, SQ_C2 = 16+2 };
    static Board b;
    uint32_t count = 0;
    memset(&b,0,sizeof b);
    memset(b.sq_pad_lo,0x80,sizeof b.sq_pad_lo);
    memset(b.sq_pad_hi,0x80,sizeof b.sq_pad_hi);
    for (int x=0; x<128; ++x) b.sq[x] = (x&8) ? PC_OFFBOARD : 0;
    for (int side=0; side<2; ++side) {
        for (int f=0; f<64; ++f) {
            int src = f%8 + 16*(f/8);
            b.nplist[side][0] = src;
            for (int t=0; t<64; ++t) {
                int dst = t%8 + 16*(t/8);
                int dx = t%8 - f%8, dy = t/8 - f/8;
                int u = dx<0 ? -dx : dx, v = dy<0 ? -dy : dy;
                int d = u>v ? u : v;
                int diag = u==v && d, straight = (!u || !v) && d;
                int step = (dx>0)-(dx<0) + 16*((dy>0)-(dy<0));
                for (int pt=1; pt<=6; ++pt) {
                    int ray = (pt==3 || pt==5) && diag;
                    ray |= (pt==4 || pt==5) && straight;
                    int contact = pt==1 ? (u==1 && dy==(side ? -1 : 1)) :
                                  pt==2 ? (u*v==2) : (pt==6 && d==1);
                    b.npcount[side] = pt!=1;
                    b.sq[src] = MAKE_PC(side,pt);
                    for (unsigned bits=0; bits<(ray ? 1u<<(d-1) : 1u); ++bits) {
                        if (ray) {
                            for (int k=1; k<d; ++k)
                                b.sq[src+step*k] = bits&(1u<<(k-1)) ? MAKE_PC(side^1,2) : 0;
                        }
                        for (int occupied=0; occupied<=(f!=t); ++occupied) {
                            if (occupied) b.sq[dst] = MAKE_PC(side^1,6);
                            if (checked_attack(&b,dst,side)!=(contact || (ray && !bits))) return count;
                            ++count;
                        }
                        if (f!=t) b.sq[dst] = 0;
                    }
                    if (ray) for (int k=1; k<d; ++k) b.sq[src+k*step] = 0;
                    b.sq[src] = 0;
                }
            }
        }
        /* Rejection, blocked ray, repeated misses, and optional last hit.
         * Verify every suffix count, especially the two exhaustion paths. */
        b.nplist[side][0] = SQ_H8;
        b.nplist[side][1] = SQ_A8;
        b.sq[SQ_H8] = MAKE_PC(side,6);
        b.sq[SQ_A8] = MAKE_PC(side,4);
        b.sq[SQ_A6] = MAKE_PC(side^1,1);
        for (int j=2; j<16; ++j) {
            int sq = 16*(3+(j-2)/7)+1+(j-2)%7;
            b.nplist[side][j] = sq;
            b.sq[sq] = MAKE_PC(side,2);
        }
        for (int n=0; n<=16; ++n) {
            b.npcount[side] = n;
            if (checked_attack(&b,SQ_A1,side)!=0) return count;
            ++count;
            if (n>=3) {
                uint8_t old = b.nplist[side][n-1];
                b.nplist[side][n-1] = SQ_C2;
                b.sq[SQ_C2] = MAKE_PC(side,2);
                if (checked_attack(&b,SQ_A1,side)!=1) return count;
                ++count;
                b.sq[SQ_C2] = 0;
                b.nplist[side][n-1] = old;
            }
        }
        for (int x=0; x<128; ++x) if (!(x&8)) b.sq[x] = 0;
    }
    return count;
}
