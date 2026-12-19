/* D53. Host-only snapshots between actual searches. No changes to search_go. */
#include <assert.h>
#include <stddef.h>
#include <stdio.h>
#include "engine_unity.c"

#if defined(__m68k__) || defined(NDEBUG) || TT_PROOF != 2 || !defined(FAST_PROOF)
#error Host replay only, assertions required
#endif

typedef struct {
    TTBucket tt[65536];
    uint8_t age;
    HMove counter[2][64][64];
    int16_t quiet[2][64][64], capture[16][64][8];
    Board board;
} Snapshot;

static Snapshot saved[2];
static unsigned long work;

/* Empty list tails, pidx for empty squares and future history cells are scratch. */
static void same(const Board *a, const Board *b)
{
    assert(!a->acc && !b->acc && a->ply==b->ply && a->rep_start==b->rep_start);
    assert(!memcmp(a,b,offsetof(Board,nplist)));
    assert(a->side==b->side && a->castle==b->castle && a->ep_sq==b->ep_sq);
    assert(a->halfmove==b->halfmove && a->hash==b->hash && a->hash_hi==b->hash_hi);
    assert(a->phase==b->phase && a->mat==b->mat && a->ply<MAX_GAME_HIST);
    assert(!memcmp(a->hist_hash,b->hist_hash,(a->ply+1)*sizeof *a->hist_hash));
    assert(!memcmp(a->hist_hash_hi,b->hist_hash_hi,(a->ply+1)*sizeof *a->hist_hash_hi));
    for (int c=0;c<2;++c) {
        assert(a->npcount[c]==b->npcount[c] && a->pwcount[c]==b->pwcount[c]);
        assert(!memcmp(a->nplist[c],b->nplist[c],a->npcount[c]));
        assert(!memcmp(a->pwlist[c],b->pwlist[c],a->pwcount[c]));
    }
    for (int s=0;s<128;++s)
        if (!(s&0x88) && a->sq[s]) assert(a->pidx[s]==b->pidx[s]);
}

static void reset(Board *b)
{
    memset(&g_ctx,0,sizeof g_ctx);
    memset(tt_proof,0,sizeof tt_proof);
    memset(g_nnue_acc,0,sizeof g_nnue_acc);
    g_age=0;
    tt_clear();
    search_clear_state();
    board_set_startpos(b);
}

static void snapshot(const Board *b, int i)
{
    Snapshot *s=&saved[i];
    s->board=*b;
    s->age=g_age;
    memcpy(s->tt,g_tt,sizeof s->tt);
    memcpy(s->counter,g_ctx.countermove,sizeof s->counter);
    memcpy(s->quiet,g_ctx.history,sizeof s->quiet);
    memcpy(s->capture,g_ctx.cap_hist,sizeof s->capture);
    if (i==1) {
        const Snapshot *r=&saved[0];
        same(&r->board,b);
        assert(r->age==s->age);
        unsigned different=0;
        for (unsigned j=0;j<g_nbuckets;++j)
            different+=memcmp(r->tt+j,s->tt+j,sizeof(TTBucket))!=0;
        printf("# %u %u %d %d %d\n",(unsigned)s->age,different,
               memcmp(r->counter,s->counter,sizeof s->counter)!=0,
               memcmp(r->quiet,s->quiet,sizeof s->quiet)!=0,
               memcmp(r->capture,s->capture,sizeof s->capture)!=0);
    }
}

static void restore(Board *b, int mask)
{
    const Snapshot *t=&saved[mask&1], *h=&saved[(mask>>1)&1];
    reset(b);
    *b=saved[0].board;
    g_age=t->age;
    memcpy(g_tt,t->tt,sizeof t->tt);
    memcpy(g_ctx.countermove,h->counter,sizeof h->counter);
    memcpy(g_ctx.history,h->quiet,sizeof h->quiet);
    memcpy(g_ctx.cap_hist,h->capture,sizeof h->capture);
}

static void record(int d, Score score, uint32_t nodes, uint32_t ticks, HMove move)
{
    assert(!ticks);
    printf("%d:%d:%u:%04x ",d,score,nodes,move);
}

int main(void)
{
    Board b;
    char line[80];
    int snaps=0;
    board_init_tables();
    assert(tt_init(2097152) && g_nbuckets==65536 && tt_size_bytes()==sizeof saved[0].tt);
    assert(tt_size_bytes()==1572864);
    while (fgets(line,sizeof line,stdin)) {
        if (line[0]=='!') {
            reset(&b);
        } else if (line[0]=='+') {
            HMove m=move_from_str(&b,line+1);
            assert(m && play_game_move(&b,m));
        } else if (line[0]=='@') {
            assert(snaps<2 && line[1]-'0'==snaps);
            snapshot(&b,snaps++);
        } else if (line[0]=='=') {
            assert(snaps==2 && line[1]>='0' && line[1]<='7');
            restore(&b,line[1]-'0');
        } else if (line[0]=='.') {
            assert(snaps==2);
            snaps=0;
        } else {
            SearchResult r;
            SearchLimits lim={0};
            char move[8];
            const Board before=b;
            assert(line[0]=='?' && sscanf(line+1,"%u%d",&lim.max_nodes,&lim.max_depth)==2);
            assert((lim.max_nodes>0)!=(lim.max_depth>0));
            if (!lim.max_nodes) lim.max_nodes=1048576;
            assert(work+lim.max_nodes<=360000000);
            lim.info_fn=record;
            search_go(&b,&lim,&r);
            same(&before,&b);
            work+=r.nodes;
            move_to_str(r.best_move,move);
            printf("%s %d %d %u\n",move,r.score,r.depth,r.nodes);
            fflush(stdout);
            assert(r.nodes<=lim.max_nodes && (!lim.max_depth || r.nodes<1048576));
        }
    }
    assert(!snaps && feof(stdin));
    printf("TOTAL %lu\n",work);
    tt_free();
    return 0;
}
