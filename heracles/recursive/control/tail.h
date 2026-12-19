/* Study only. One observation at the first qualifying non-cutting raise.
 * Cost is counted *after* the successful move. No pointer into a TT
 * bucket survives a child search. */
typedef struct {
    unsigned id,rank,start,hash;
    int hi,depth,ply,order,iteration,check,improving,tactical,tt,phase;
    int score,alpha,beta,eval,stat,move;
} Raise;
typedef struct { int move,score; unsigned work; } Tail;
static int study;  /* 0 historical, 1 census, 2 parity, 3 counterfactual */
static unsigned serial,complete;
static Raise chosen;
static Tail normal,answer;
static int caught;

static unsigned rank_event(uint32_t x)
{
    x^=x>>16; x*=0x7feb352dU; x^=x>>15; x*=0x846ca68bU;
    return x^(x>>16);
}

static int selected(Raise *r)
{
    return study>1 && r->id==chosen.id;
}

static void finish(Raise *r, HMove best, Score score, unsigned count)
{
    assert(score>=r->score && count>=r->start);
    Tail t={best,score,count-r->start};
    if (study==1) {
        if (!complete || r->rank<chosen.rank) {
            chosen=*r;
            normal=t;
        }
        complete++;
    } else if (selected(r)) {
        assert(!caught);
        caught=1;
        answer=t;
    }
}
