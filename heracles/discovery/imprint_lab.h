/* One portable record stream for Y host and the guest diagnostic.
   The table is the one already allocated. Test each size by mask. */
#ifdef __m68k__
typedef struct { TTEntry e[2]; } TTBucket;
extern TTBucket *g_tt;
extern uint8_t g_age;
extern uint32_t g_mask, *edge_bank;
extern int imprint_checked(const Board *,HMove,Score,uint16_t,uint16_t,TTBucket *,uint32_t);
#endif

static uint16_t im_word(const uint8_t *p)
{
    return (uint16_t)((p[0]<<8)|p[1]);
}

static uint32_t im_long(const uint8_t *p)
{
    return ((uint32_t)im_word(p)<<16)|im_word(p+2);
}

static TTEntry im_entry(const uint8_t *p)
{
    TTEntry e={im_long(p),im_word(p+4),(Score)im_word(p+6),p[8],p[9],im_word(p+10)};
    return e;
}

static uint32_t check_imprint(const uint8_t *p, uint32_t n)
{
    static Board b;
    TTBucket *base=g_tt;
    uint8_t age=g_age;
    uint32_t mask=g_mask;
    uint32_t i=0;
    for (;i<n;++i,p+=74) {
        b.hash=im_long(p);
        b.hash_hi=im_word(p+4);
        g_mask=im_word(p+6);
        HMove m=im_word(p+8);
        Score s=(Score)im_word(p+10);
        uint16_t df=im_word(p+12), ply=im_word(p+14);
        tt_proof[ply]=im_word(p+16);
        b.halfmove=im_word(p+18);
        b.ply=im_word(p+20);
        b.rep_start=im_word(p+22);
        unsigned epoch=im_word(p+24);
        TTBucket *where=base+(b.hash&g_mask);
        g_tt=g_mask ? base : NULL;
        TTBucket expected;
        for (int j=0;j<2;++j) {
            where->e[j]=im_entry(p+26+12*j);
            expected.e[j]=im_entry(p+50+12*j);
        }
#ifdef __m68k__
        g_age=(uint8_t)(4*(epoch+63));
        tt_new_age();
        if (g_age!=epoch*4) break;
        if (!imprint_checked(&b,m,s,df,ply,g_tt ? where : NULL,
                             ((uint32_t)im_word(p)<<16)|b.hash_hi)) break;
#else
        g_age=epoch;
        tt_store(&b,m,s,df>>8,df&3,ply);
#endif
        if (memcmp(&expected,where,24)) break;
    }
    g_tt=base;
    g_age=age;
    g_mask=mask;
    return i;
}

#ifndef __m68k__
int main(void)
{
    static uint8_t buf[131072];
    if (!tt_init(2097152)) return 2;
    size_t n=fread(buf,1,sizeof buf,stdin);
    if (n%74 || !feof(stdin)) return 3;
    printf("%u\n",check_imprint(buf,n/74));
    tt_free();
    return 0;
}
#endif
