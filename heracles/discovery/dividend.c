/* D59. Reuse the exact D53 state boundary, carrying the independent
   dependency evidence with the selected TT, including on crossed forks. */
#define main unused_snapshot_main
#include "inherit.c"
#undef main

#if !defined(AUDIT_PROOF) || defined(WIDE_SHADOW)
#error Require the independent checker, never the wider admission policy
#endif

static Dependencies deps[2][131072];
static unsigned long allowance;

static void resume_at(Board *b, int mask)
{
    restore(b,mask);
    memset(audit_stack,0,sizeof audit_stack);
    memcpy(audit_table,deps[mask&1],sizeof audit_table);
    assert(!memcmp(g_tt,saved[mask&1].tt,sizeof saved[0].tt));
    const Snapshot *h=&saved[mask>>1];
    assert(!memcmp(g_ctx.countermove,h->counter,sizeof h->counter));
    assert(!memcmp(g_ctx.history,h->quiet,sizeof h->quiet));
    assert(!memcmp(g_ctx.cap_hist,h->capture,sizeof h->capture));
}

static void play_real(Board *b, const char *s)
{
    HMove m=move_from_str(b,s);
    assert(m && play_game_move(b,m));
}

static SearchResult run_to(Board *b, unsigned cap, int depth, char tag)
{
    const Board before=*b;
    SearchResult r;
    SearchLimits lim={0};
    char move[8];
    assert(cap && work+cap<=allowance && g_age<55);
    lim.max_nodes=cap;
    lim.max_depth=depth;
    lim.info_fn=record;
    printf("%c ",tag);
    search_go(b,&lim,&r);
    same(&before,b);
    work+=r.nodes;
    move_to_str(r.best_move,move);
    printf("%s %d %d %u\n",move,r.score,r.depth,r.nodes);
    fflush(stdout);
    assert(r.best_move && r.nodes && r.nodes<=cap && !r.from_book);
    if (r.stopped) assert(r.nodes==cap && !(cap%64));
    return r;
}

/* Read-only survey. Print both raw ways so the scorer can resolve the
   lookup independently. No permission or move is granted by this code. */
static void probe_pair(const Board *b, const char *name)
{
    TTBucket *live=g_tt;
    printf("P %s %08x %04x",name,b->hash,b->hash_hi);
    for (int k=0;k<2;++k) {
        g_tt=saved[k].tt;
        TTBucket *q=g_tt+(b->hash&g_mask);
        TTEntry *e=tt_probe(b->hash,b->hash_hi);
        assert(!e || e==q->e || e==q->e+1);
        printf(" %d ",e ? (int)(e-q->e) : -1);
        for (size_t j=0;j<sizeof *q;++j) printf("%02x",((unsigned char *)q)[j]);
    }
    g_tt=live;
    putchar('\n');
}

static void survey(Board *b)
{
    Board before=*b;
    HMove legal[MAX_MOVES];
    probe_pair(b,"-");
    int n=movegen_legal(b,legal);
    for (int j=0;j<n;++j) {
        char name[8];
        Undo u;
        move_to_str(legal[j],name);
        assert(make_move(b,legal[j],&u));
        probe_pair(b,name);
        unmake_move(b,&u);
    }
    same(&before,b);
}

static void paired(Board *b, unsigned cap, int d, unsigned next, const char *move,
                   const char *reply)
{
    assert(d>0 && cap%64==0 && next && next%64==0);
    /* Temporarily use slot 1 for the state BEFORE the source turn. */
    snapshot(b,0);
    saved[1]=saved[0];
    memcpy(deps[1],audit_table,sizeof audit_table);
    SearchResult early=run_to(b,cap,d,'E');
    assert(!early.stopped && early.depth==d && early.nodes<cap);
    snapshot(b,0);
    memcpy(deps[0],audit_table,sizeof audit_table);
    resume_at(b,3);
    SearchResult full=run_to(b,cap,0,'C');
    assert(full.stopped && full.depth==d && full.nodes==cap);
    snapshot(b,1);
    memcpy(deps[1],audit_table,sizeof audit_table);

    unsigned credit=(cap-early.nodes)&~63u;
    Board target;
    for (int j=0;j<5;++j) {
        resume_at(b,j%4);
        play_real(b,move);
        play_real(b,reply);
        if (!j) {
            target=*b;
            survey(b);
            *b=target;
        } else same(&target,b);
        run_to(b,next+(j==4 ? credit : 0),0,"0123+"[j]);
    }
    resume_at(b,3);
}

int main(void)
{
    Board b;
    char line[96];
    assert(fgets(line,sizeof line,stdin) && sscanf(line,"!%lu",&allowance)==1);
    board_init_tables();
    assert(tt_init(2097152) && g_mask==65535 && tt_size_bytes()==sizeof saved[0].tt);
    assert(sizeof(TTBucket)==24 && sizeof deps[0]==sizeof audit_table);
    reset(&b);
    while (fgets(line,sizeof line,stdin)) {
        unsigned cap,n;
        int depth;
        if (line[0]=='+') {
            play_real(&b,line+1);
        } else if (line[0]=='*') {
            char move[8],reply[8];
            assert(sscanf(line+1,"%u%d%u%7s%7s",&cap,&depth,&n,move,reply)==5);
            paired(&b,cap,depth,n,move,reply);
        } else {
            assert(line[0]=='?' && sscanf(line+1,"%u%d%u",&cap,&depth,&n)==3);
            assert(run_to(&b,cap,depth,'C').nodes==n);
        }
    }
    assert(feof(stdin));
    printf("TOTAL %lu",work);
    for (int i=0;i<3;++i) {
        unsigned long tests=0;
        for (int j=0;j<8;++j) tests+=audit_counts[i][j];
        printf(" %lu %lu",tests,audit_counts[i][0]);
    }
    putchar('\n');
    tt_free();
    return 0;
}
