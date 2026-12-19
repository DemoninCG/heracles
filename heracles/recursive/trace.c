/* R01. Signed producer IDs travel with values (including TT bounds), not
 * moves. Index 0 is unknown, terminal, non-neural or from before the fork. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "board.c"
#include "movegen.c"
#include "nnue.c"
#include "search.h"

enum { LIMIT=1536, DEEP=16384, BYTES=2097152 };
typedef struct {
    uint32_t hash;
    int hi, side, score, ply, iteration, alpha, beta, kind, node;
} Site;
static Site logbook[LIMIT+1], request;
static int tracking, used, read_tag, ok_tag, sent_tag, prov[MAX_PLY];
static int etag[65536], ttag[BYTES/16][2];
static int target, delta, hits;
static Score intercept(const Board *, Score);
#include "teval.c"
#include "ttable.c"
#include "book.c"

static int tt_source(const Board *b, TTEntry *entry)
{
    unsigned i = b->hash & g_mask;
    return tracking ? ttag[i][entry-g_tt[i].e] : 0;
}

static void observe(int ply, int alpha, int beta, int kind)
{
    read_tag=0;
    request.ply=ply;
    request.alpha=alpha;
    request.beta=beta;
    request.kind=kind;
}
#include "tsearch.c"

static void describe(const Board *b)
{
    char fen[128];
    board_to_fen(b,fen,sizeof fen);
    printf("\"%s\",%d,%d,\"",fen,b->phase,b->side ? -b->mat : b->mat);
    const NnueAcc *a = b->acc ? b->acc : g_nnue_acc;
    assert(!a->dirty_w && !a->dirty_b);
    for (int i=0; i<96; i+=2) {
        uint32_t v = ((b->side ^ (i>=48)) ? a->b : a->w)[(i%48)/2];
        int lo=(int16_t)v, hi=(int16_t)((v+32768)>>16);
        printf("%02x%02x", lo<=0 ? 0 : lo>508 ? 127 : lo/4, hi<=0 ? 0 : hi>508 ? 127 : hi/4);
    }
    printf("\",");
}

static Score intercept(const Board *b, Score sc)
{
    if (!tracking && !target) return sc;
    assert(++used<=LIMIT);
    if (tracking) {
        Site *s = &logbook[used];
        *s=request;
        s->hash=b->hash; s->hi=b->hash_hi; s->side=b->side;
        s->node=node_count(); s->score=sc; s->iteration=g_ctx.root_depth;
        read_tag=used;
    } else if (used==target) {
        const Site *s=&logbook[target];
        assert(b->hash==s->hash && b->hash_hi==s->hi && node_count()==(unsigned)s->node);
        assert(sc==s->score && g_ctx.root_depth==s->iteration && request.ply==s->ply);
        if (!delta) describe(b);
        hits++;
        sc+=delta;
    }
    return sc;
}

/* This driver runs one leg per process. Restore the board (including
 * piece-list order), both caches, age, histories, stack and search context. */
static struct {
    Board b;
    SearchCtx ctx;
    TTBucket table[BYTES/16];
    EvalEntry eval[EVAL_TT_SIZE];
    NnueAcc acc[MAX_PLY+4];
    uint8_t age;
} warm;
static Board live;

static void snapshot(void)
{
    warm.b=live; warm.ctx=g_ctx; warm.age=g_age;
    memcpy(warm.table,g_tt,BYTES);
    memcpy(warm.eval,g_eval_tt,sizeof g_eval_tt);
    memcpy(warm.acc,g_nnue_acc,sizeof g_nnue_acc);
}

static void restore(void)
{
    live=warm.b; g_ctx=warm.ctx; g_age=warm.age;
    memcpy(g_tt,warm.table,BYTES);
    memcpy(g_eval_tt,warm.eval,sizeof g_eval_tt);
    memcpy(g_nnue_acc,warm.acc,sizeof g_nnue_acc);
}

static SearchResult fork_search(int count, int track, int id, int amount)
{
    SearchLimits l={.max_nodes=count};
    SearchResult r;
    tracking=track; target=id; delta=amount; hits=used=sent_tag=ok_tag=0;
    if (tracking) {
        memset(etag,0,sizeof etag);
        memset(ttag,0,sizeof ttag);
    }
    restore();
    search_go(&live,&l,&r);
    assert(hits==(id!=0));
    tracking=target=0;
    return r;
}

static void show(SearchResult r)
{
    char u[8];
    move_to_str(r.best_move,u);
    printf("[\"%s\",%d,%d,%u]",u,r.score,r.depth,r.nodes);
}

static void site(int i)
{
    Site s=logbook[abs(i)];
    printf("[%d,%d,%d,%d,%d,%d,%d,%d,%d,%u,%d]",i,s.node,s.iteration,s.ply,s.kind,
           s.alpha,s.beta,s.score,s.side,s.hash,s.hi);
}

static void probe(void)
{
    static const int edits[]={-48,-16,-4,0,4,16,48};
    snapshot();
    SearchResult deep=fork_search(DEEP,0,0,0), base=fork_search(LIMIT,1,0,0);
    printf("["); show(base); printf(","); show(deep); printf(",%d",used);
    if (sent_tag) {
        int id=sent_tag, ctrl=0;
        Site s=logbook[abs(id)];
        assert((id>0 ? s.score : -s.score)==base.score);
        assert((live.side==s.side)==(id>0));
        uint32_t low=0;
        for (int i=1;i<=used;i++) {
            Site v=logbook[i];
            if (v.iteration!=s.iteration || v.side!=s.side || (v.hash==s.hash && v.hi==s.hi)) continue;
            uint32_t rank=(v.hash^s.hash)*2654435761u + i;
            if (!ctrl || rank<low) { ctrl=i; low=rank; }
        }
        printf(","); site(id); printf(",");
        SearchResult r[7];
        for (int i=0;i<7;i++) {
            r[i]=fork_search(LIMIT,0,abs(id),edits[i]);
            if (!edits[i]) assert(!memcmp(&base,&r[i],sizeof base));
        }
        printf("[");
        for (int i=0;i<7;i++) { if (i) printf(","); show(r[i]); }
        printf("]");
        if (ctrl) {
            printf(","); site(ctrl);
            for (int v=-48;v<=48;v+=96) {
                printf(","); show(fork_search(LIMIT,0,ctrl,v));
            }
        }
    }
    puts("]");
    restore();
}

int main(void)
{
    char line[128];
    board_init_tables();
    assert(tt_init(BYTES));
    search_clear_state();
    while (fgets(line,sizeof line,stdin)) {
        if (line[0]=='!') board_set_startpos(&live);
        else if (line[0]=='+') {
            HMove m=move_from_str(&live,line+1);
            Undo u;
            assert(m && make_move(&live,m,&u));
        } else if (line[0]=='*') probe();
        else {
            SearchLimits lim={0};
            SearchResult r;
            int s,d;
            unsigned n;
            char want[8],got[8];
            assert(sscanf(line,"? %u%d%7s%d%d%u",&lim.max_nodes,&lim.max_depth,want,&s,&d,&n)==6);
            search_go(&live,&lim,&r);
            move_to_str(r.best_move,got);
            assert(!strcmp(want,got) && r.score==s && r.depth==d && r.nodes==n);
        }
    }
    tt_free();
    return ferror(stdout);
}
