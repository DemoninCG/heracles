/* R20. Locate on pass 1. On pass 2 fork BEFORE entering the caller,
 * then let ab_entry itself run the prefix, retry, siblings and updates.
 * A recursive probe cannot request a second fork. */
enum { LIMIT=98304 };
typedef struct {
    int first, final, child, best, score, suffix, later;
} Result;
typedef struct {
    unsigned at, hash;
    int high, ply, move, beta, legal, cap, h, r, action;
    int n;
    char seen[MV_STRIDE+1];
    Result original;
} Caller;
static Caller callers[LIMIT];
static unsigned salt, trial_key, selected, visited;
static int trial_action, entered;
static Result trial;

static unsigned rank_at(unsigned start)
{
    return permute(salt^start^0xc01dcafeU);
}

static Result *observe(Board *b, unsigned start, ReplyRow *row, uint8_t prior,
                       uint8_t pc, HMove m, int h, int r, int cap, int ply,
                       int legal, Score alpha, Score beta)
{
    assert(beta==alpha+1 && cap>=1 && cap<=4 && start<node_count());
    if (probing) {
        if (trial_key!=start || node_count()!=callers[start].at) return NULL;
        Caller *x=callers+start;
        assert(!entered && x->hash==b->hash && x->high==b->hash_hi && x->ply==ply);
        assert(x->legal==legal && x->move==m && x->beta==beta && x->cap==cap);
        assert(x->h==h && x->r==r);
        entered=1;
        return &trial;
    }
    assert(active==1 && start<LIMIT);
    Caller *x=callers+start;
    unsigned z=blank, rank=rank_at(start), slot=1+(rank&63);
    if (slot==64) slot+=rank>>24;
    see(row,prior,pc,m,h,r,cap);
    assert(x->n<MV_STRIDE);
    x->seen[x->n++]=z==blank ? '1' : '0';
    if ((unsigned)x->n!=slot) return NULL;
    assert(!x->at);
    selected++;
    x->at=node_count(); x->hash=b->hash; x->high=b->hash_hi; x->ply=ply;
    x->legal=legal; x->move=m; x->beta=beta; x->cap=cap; x->h=h; x->r=r;
    printf("@ %u %u %u %u %d %d %d %u %u %d %d %d %d %d",start,slot,queries,
           z==blank ? queries-blank : 0,h,r,cap,x->at,x->hash,x->high,ply,m,beta,legal);
    if (!(rank&4032))
        for (int k=0;k<=ply;k++) printf(" %u",g_ctx.move_stack[k]);
    putchar('\n');
    return &x->original;
}

static void sweep(Board *b, Score alpha, Score beta, int ply, int depth, int check, int allow)
{
    unsigned start=node_count();
    Caller *x=callers+start;
    assert(x->at && !check && ply==x->ply && beta==x->beta && alpha+1==beta);
    Result *o=&x->original;
    int child=0, parent=0;
    printf("! %u %d %d",start,depth,o->suffix ? 2 : o->child ? 1 : 0);
    enter(b,!(rank_at(start)&4032));
    trial_key=start;
    for (int a=0;a<=x->cap+2;a++) {
        int extra=a>x->cap ? a-x->cap : 0;
        if (extra && child!=3) break;
        trial_action=extra ? -extra : a;
        trial=(Result){0};
        entered=0;
        g_ctx.lim.max_nodes=0;
        int sc=ab_entry(b,alpha,beta,ply,depth,check,allow);
        assert(entered && !g_ctx.stopped && trial.child>0 && sc==trial.score);
        assert(trial.suffix>=trial.child && node_count()==x->at+trial.suffix);
        if (extra) {
            assert(trial.first==trial.final);
            printf(" %d %d",trial.final,trial.child);
        } else {
            child|=1<<(trial.final>=beta);
            parent|=1<<(sc>=beta);
            printf(" %d %d %d %d %d %d %d",trial.first,trial.final,trial.child,
                   trial.best,trial.score,trial.suffix,trial.later);
            if (a==x->action) {
                assert((x->at+trial.child<LIMIT)==!!o->child);
                assert((x->at+trial.suffix<LIMIT)==!!o->suffix);
                if (o->child) {
                    assert(trial.first==o->first && trial.final==o->final && trial.child==o->child);
                }
                if (o->suffix) {
                    assert(sc==o->score && trial.best==o->best && trial.later==o->later);
                    assert(trial.suffix==o->suffix);
                }
            }
        }
        reset_branch(b);
    }
    trial_key=~0u;
    if (parent==3) {
        for (int extra=1;extra<=2;extra++) {
            g_ctx.lim.max_nodes=0;
            int score=ab_entry(b,alpha,beta,ply,depth+extra,check,allow);
            assert(!g_ctx.stopped && node_count()>start);
            printf(" %d %u",score,node_count()-start);
            reset_branch(b);
        }
    }
    probing=0;
    visited++;
    putchar('\n');
}
