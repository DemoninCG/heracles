/* D42. Artificial rejected records exercise the rescue predicate in
 * isolation. No history read is allowed on the out-of-bounds cases. */
#include <assert.h>
#include <stdio.h>
#include "engine_unity.c"

static Board b;
static TTEntry e;
static unsigned tests;

static void want(int yes)
{
    int got=wake_cut(&b,&e,4,1,0,0,1);
    assert(got==yes);
    ++tests;
}

int main(void)
{
    board_init_tables();
    orbit_tables();
    g_mask=65535;
    e.flags_age=TT_EXACT;
    e.depth=1;
    b.ply=b.halfmove=5;
    b.ep_sq=SQ_NONE;
    unsigned miss=0,hit=0;
    for (unsigned k=1;k<65536;++k) {
        if (orbit_delta[0][0][k>>3] & (1u<<(k&7))) hit=k;
        else miss=k;
    }
    assert(hit && miss);
    b.hist_hash[0]=b.hist_hash[2]=miss;
    e.context=proof_bit(miss);
    want(1);
    b.ep_sq=SQ_E8; want(0);
    b.ep_sq=SQ_NONE; b.rep_start=6; want(0);
    b.rep_start=0; b.halfmove=99; want(0);
    b.halfmove=98; want(1);
    b.halfmove=5; b.ply=512; want(0);
    b.ply=5; g_mask=32767; want(0);
    g_mask=65535;
    assert(!wake_cut(&b,&e,4,1,1,0,1));
    assert(!wake_cut(&b,&e,0,1,0,0,1));
    assert(!wake_cut(&b,&e,4,2,0,0,1));
    assert(!wake_cut(&b,&e,4,0,0,0,1));
    const unsigned special[]={0,0x1001,0x3001,PROOF_LONG,PROOF_RESET,
                              PROOF_NEED+4,PROOF_PASS+5,PROOF_DIRTY};
    for (unsigned i=0;i<sizeof special/sizeof *special;++i) {
        e.context=special[i]; want(0);
    }
    e.context=proof_bit(miss)|proof_bit(hit);
    b.hist_hash[0]=hit; want(0); /* later veto after earlier success */
    b.rep_start=1; want(1);
    e.flags_age=TT_LOWER; e.score=0; want(0);
    e.score=1; want(1);
    e.flags_age=TT_UPPER; want(0);
    e.score=0; want(1);
    e.score=-28900;
    assert(!wake_cut(&b,&e,4,1,0,-28897,-28896));
    assert(wake_cut(&b,&e,4,1,0,-28896,-28895));
    e.flags_age=TT_EXACT;
    b.rep_start=3;
    b.hist_hash[3]=1; b.hist_hash[4]=2;
    e.context=0x2002;
    want(1);
    wake_root_rights=1; want(0);
    wake_root_rights=0; b.halfmove=2; want(0);
    b.halfmove=3; want(1);
    assert(!wake_cut(&b,&e,2,1,0,0,1));
    e.context|=1<<3; want(0);
    e.context=0x2002; b.halfmove=98; want(0);
    b.halfmove=4; b.rep_start=1; b.hist_hash[1]=1;
    b.hist_hash[2]=0; want(0);
    printf("%u predicate and 7 call-site cases\n",tests);
    return 0;
}
