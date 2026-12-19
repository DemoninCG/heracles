/* D54. Called only at search.c's three probes and four store sites.
 * g_tt supplies B. The partner and cold tables get the identical store
 * requests, NOT copies of the winning slots. Neither can authorize B. */
static TTBucket partner[65536], cold[65536];
static unsigned char touched[65536], needed[2][65536], prior[2][65536];
static int active, bank, hint;
static unsigned reads, writes, raw_diff, move_diff, bound_diff;
static FILE *trace;

static int differs(const TTEntry *a, const TTEntry *b)
{
    return (!a || !b) ? a!=b : memcmp(a,b,sizeof *a)!=0;
}

static TTEntry *relay_read(const Board *b, HMove *m)
{
    TTEntry *real=tt_probe(b->hash,b->hash_hi);
    if (!active) {
        *m=real ? real->move : MV_NONE;
        return real;
    }
    const unsigned ix=b->hash & g_mask;
    TTBucket *base=g_tt;
    TTEntry *e[2], *empty;
    e[bank]=real;
    g_tt=partner;
    e[1-bank]=tt_probe(b->hash,b->hash_hi);
    g_tt=cold;
    empty=tt_probe(b->hash,b->hash_hi);
    g_tt=base;

    /* Raw chronological record: key, event type (0), two 12-byte
       replies in R,Y order. Zero flag distinguishes a miss. */
    uint16_t event[16]={0};
    memcpy(event,&b->hash,4);
    event[2]=b->hash_hi;
    touched[ix]=1;
    for (int i=0;i<2;++i) {
        if (differs(e[i],empty)) needed[i][ix]=1;
        if (!e[i]) continue;
        memcpy(event+4+6*i,e[i],12);
        if (TT_AGE(e[i])!=g_age) {
            assert(TT_AGE(e[i])<g_age && needed[i][ix]);
            prior[i][ix]=1;
        }
    }
    assert(fwrite(event,sizeof event,1,trace)==1);
    ++reads;
    raw_diff+=differs(e[0],e[1]);
    move_diff+=event[6]!=event[12];
    /* The bound reader does not consult move or age (Scope 2). */
    const TTEntry *a=e[0], *z=e[1];
    bound_diff+=(!a || !z) ? a!=z :
        a->score!=z->score || a->depth!=z->depth ||
        TT_FLAG(a)!=TT_FLAG(z) || a->context!=z->context;
    *m=e[hint] ? e[hint]->move : MV_NONE;
    return real;
}

static void relay_write(const Board *b, HMove m, Score score,
                        int depth, uint8_t flag, int ply)
{
    tt_store(b,m,score,depth,flag,ply);
    if (!active) return;
    TTBucket *base=g_tt;
    g_tt=partner;
    tt_store(b,m,score,depth,flag,ply);
    g_tt=cold;
    tt_store(b,m,score,depth,flag,ply);
    g_tt=base;
    uint16_t event[16]={0,0,b->hash_hi,flag,m,(uint16_t)score,(uint16_t)depth,
                        (uint16_t)ply,tt_proof[ply],b->halfmove,b->rep_start>b->ply,g_age};
    memcpy(event,&b->hash,4);
    assert(flag && fwrite(event,sizeof event,1,trace)==1);
    ++writes;
}
