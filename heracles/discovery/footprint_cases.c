/* Artificial writer and reader histories, including collisions in both
 * directions. Test the compact functions separately from any search. */
#include <assert.h>
#include <stdio.h>
#include "engine_unity.c"

static Board b;
static TTEntry *e;
static int tests;

static void want(int yes,int p)
{
    unsigned flags=foot_probe(&b,e,p,2,0,0,1);
    assert(flags==(yes ? (1u<<FP_MODE) : 0u));
    ++tests;
}

int main(void)
{
    assert(tt_init(2097152) && sizeof records==131072);
    int filtered=FP_MODE%2, base=FP_MODE>=2;
    b.ply=10; b.halfmove=4; b.ep_sq=SQ_NONE;
    e=&g_tt[0].e[0];
    e->context=1;
    e->depth=2;
    e->flags_age=TT_EXACT;
    foot_begin();
    foot_store(&b,e,7);
    want(1,7);
    b.hist_hash_hi[7]^=7; want(0,7);
    b.hist_hash_hi[7]^=7;
    b.hist_hash_hi[8]^=7; want(filtered,7);
    b.hist_hash_hi[8]^=7;
    b.hist_hash[7]=1; want(0,7);
    b.hist_hash[7]=2; foot_store(&b,e,7);
    b.hist_hash[7]=0; want(0,7);
    b.hist_hash[7]=3; want(filtered,7);
    b.hist_hash[7]=0; foot_store(&b,e,7);
    g_mask=32767; want(0,7); g_mask=65535;
    b.rep_start=11; want(0,7); b.rep_start=0;
    b.ep_sq=SQ_E8; want(0,7); b.ep_sq=SQ_NONE;
    b.ply=448; want(0,7); b.ply=10;
    b.halfmove=5; want(0,7);
    b.halfmove=100; want(0,7);
    b.halfmove=4;
    e->depth=1; want(0,7); e->depth=2;
    e->flags_age=TT_LOWER; want(0,7);
    e->score=1; want(1,7);
    e->flags_age=TT_UPPER; want(0,7);
    e->flags_age=TT_EXACT;
    assert(!foot_probe(&b,e,7,2,1,0,2) && !foot_probe(&b,e,0,2,0,0,1));
    assert(!foot_probe(&b,e,7,3,0,0,1));
    b.hash=2048;
    TTEntry *other=&g_tt[2048].e[0];
    *other=*e;
    foot_store(&b,other,7);
    b.hash=0; want(0,7);
    foot_store(&b,e,7);
    e->move=1; want(1,7);
    foot_begin(); want(!base,7);
    b.halfmove=6;
    e->context=PROOF_NEED+2;
    foot_store(&b,e,8); want(0,8);
    foot_store(&b,e,3); want(base,3);
    want(0,4);
    b.hist_hash_hi[9]=1; want(0,3);
    b.hist_hash_hi[9]=0;
    b.halfmove=4;
    e->context=PROOF_DIRTY;
    foot_store(&b,e,7); want(1,7);
    b.hist_hash_hi[9]=1; want(0,7);
    b.hist_hash_hi[9]=0;
    b.halfmove=10; e->context=0x3fff;
    foot_store(&b,e,11); want(0,11);
    b.halfmove=4; e->context=0x1000;
    foot_store(&b,e,6);
    b.hist_hash[7]=4096; want(0,6);
    b.hist_hash[7]=0;
    e->context=1; b.halfmove=99; b.rep_start=6;
    foot_store(&b,e,6);
    b.hist_hash_hi[8]=1; want(0,6);
    b.hist_hash_hi[8]=0; want(1,6);
    b.rep_start=11;
    foot_store(&b,e,6);
    b.rep_start=6; want(0,6);
    tt_free();
    printf("%d %d\n",FP_MODE,tests);
    return 0;
}
