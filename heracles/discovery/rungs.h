/* D34. Host-only fork at the return from an LMR scout. The second
 * search observes all writes from the first one. Neither affects stock. */
static Score alphabeta(Board *, int, Score, Score, int, int, int);

static TTBucket work_tt[65536];
static EvalEntry old_eval[131072];
static SearchCtx old_ctx;
static NnueAcc old_acc[MAX_PLY+4];
static uint16_t old_proof[MAX_PLY];
static FILE *ledger;
static unsigned forks;
static unsigned long bill;

static void path(const Board *child, int p, int alpha, int rung, int full)
{
    Board b = *child;
    TTBucket *original = g_tt;
    const unsigned start = g_ctx.nodes;
    unsigned limit = g_ctx.lim.max_nodes;
    assert(limit==76800 && start<limit && !g_ctx.stopped);
    if (rung && limit>(start&~63u)+8192) limit=(start&~63u)+8192;
    g_ctx.lim = (SearchLimits){.max_nodes=limit};
    memcpy(work_tt,original,sizeof work_tt);
    g_tt = work_tt;
    int first = 0, last = 0;
    if (rung) first = -alphabeta(&b,rung,-alpha-1,-alpha,p+1,1,0);
    const unsigned mid = g_ctx.nodes;
    if (!g_ctx.stopped) last = -alphabeta(&b,full,-alpha-1,-alpha,p+1,1,0);
    assert(g_ctx.nodes<=limit && (g_ctx.nodes==limit)==g_ctx.stopped);
    assert(b.acc==child->acc && b.hash==child->hash && b.hash_hi==child->hash_hi);
    fprintf(ledger," %d %u %d %u %d",first,mid-start,last,g_ctx.nodes-mid,
            !g_ctx.stopped ? 0 : mid==limit ? 1 : 2);
    bill += g_ctx.nodes-start;
    g_tt = original;
    memcpy(g_eval_tt,old_eval,sizeof old_eval);
    memcpy(g_nnue_acc,old_acc,sizeof old_acc);
    memcpy(tt_proof,old_proof,sizeof old_proof);
    g_ctx = old_ctx;
}

static void buy(const Board *child, int p, int d, int r, int alpha, HMove move)
{
    assert(d>=4 && d<=7 && r>=2 && r<=d-2 && g_nbuckets==65536);
    assert(g_tt && g_tt!=work_tt && g_ctx.lim.soft_ticks==102400);
    old_ctx = g_ctx;
    memcpy(old_eval,g_eval_tt,sizeof old_eval);
    memcpy(old_acc,g_nnue_acc,sizeof old_acc);
    memcpy(old_proof,tt_proof,sizeof old_proof);
    fprintf(ledger,"%u %d %d %d %d %u",g_ctx.nodes,p,d,r,alpha,move);
    const int full = d-1;
    path(child,p,alpha,full-r+1,full);
    if (r>2) path(child,p,alpha,full-1,full);
    if (forks++%97==0) path(child,p,alpha,0,full);
    fputc('\n',ledger);
}

static void invoice(const SearchResult *res)
{
    bill += res->nodes;
    fprintf(ledger,"R %u %lu\n",forks,bill);
    forks = 0;
    assert(bill<=50000000);
}
