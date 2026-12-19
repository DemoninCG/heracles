/* Host-only R17. Save touched buckets before their FIRST write during
 * a trial. Don't undo a reduced search before its own full-depth retry. */
enum { BUCKETS=BYTES/sizeof(TTBucket) };
static struct {
    unsigned nt, ne;
    unsigned t[BUCKETS], e[EVAL_TT_SIZE];
    unsigned char tt_seen[BUCKETS], eval_seen[EVAL_TT_SIZE];
    TTBucket tt[BUCKETS], all_tt[BUCKETS];
    EvalEntry eval[EVAL_TT_SIZE], all_eval[EVAL_TT_SIZE];
    SearchCtx ctx;
    Board board;
    NnueAcc acc[MAX_PLY+4];
    uint8_t age;
    int full;
} undo_log;

static void log_tt(void *addr)
{
    unsigned i=(TTBucket *)addr-g_tt;
    assert(i<BUCKETS);
    if (!undo_log.tt_seen[i]) {
        undo_log.tt_seen[i]=1;
        undo_log.t[undo_log.nt++]=i;
        undo_log.tt[i]=g_tt[i];
    }
}

static void log_eval(void *addr)
{
    unsigned i=(EvalEntry *)addr-g_eval_tt;
    assert(i<EVAL_TT_SIZE);
    if (!undo_log.eval_seen[i]) {
        undo_log.eval_seen[i]=1;
        undo_log.e[undo_log.ne++]=i;
        undo_log.eval[i]=g_eval_tt[i];
    }
}

static void enter(Board *b,int full)
{
    assert(!probing && !undo_log.ne && !undo_log.nt && active && !g_ctx.stopped);
    assert(sizeof *g_tt==16 && g_mask+1==BUCKETS);
    undo_log.ctx=g_ctx;
    undo_log.board=*b;
    undo_log.age=g_age;
    memcpy(undo_log.acc,g_nnue_acc,sizeof g_nnue_acc);
    undo_log.full=full;
    if (full) {
        memcpy(undo_log.all_tt,g_tt,BYTES);
        memcpy(undo_log.all_eval,g_eval_tt,sizeof g_eval_tt);
    }
    probing=1;
}

static void reset_branch(Board *b)
{
    while (undo_log.nt) {
        unsigned i=undo_log.t[--undo_log.nt];
        g_tt[i]=undo_log.tt[i];
        undo_log.tt_seen[i]=0;
    }
    while (undo_log.ne) {
        unsigned i=undo_log.e[--undo_log.ne];
        g_eval_tt[i]=undo_log.eval[i];
        undo_log.eval_seen[i]=0;
    }
    assert(g_age==undo_log.age && b->hash==undo_log.board.hash &&
           b->hash_hi==undo_log.board.hash_hi && b->ply==undo_log.board.ply);
    *b=undo_log.board;
    g_ctx=undo_log.ctx;
    memcpy(g_nnue_acc,undo_log.acc,sizeof g_nnue_acc);
    if (undo_log.full) {
        assert(!memcmp(undo_log.all_tt,g_tt,BYTES));
        assert(!memcmp(undo_log.all_eval,g_eval_tt,sizeof g_eval_tt));
    }
}

static unsigned permute(unsigned x)
{
    x^=x>>16; x*=0x7feb352dU; x^=x>>15; x*=0x846ca68bU;
    return x^(x>>16);
}

typedef struct {
    unsigned serial, at, work;
    int reduction, score;
} Match;

static unsigned salt, completed, interrupted;

static void alternatives(Match *same,Board *b,HMove m,Score alpha,Score beta,
                         int ply,int depth,int chk,int r,int h)
{
    unsigned id=queries-blank, rank=permute(salt^id);
    if (rank&7) return;
    int chosen=r-(h>>11);
    if (chosen<0) chosen=0;
    if (chosen>depth-2) chosen=depth-2;
    assert(beta==alpha+1 && depth>=3 && depth<=6 && id && id<(1u<<20));
    enter(b,!(rank&511));
    unsigned start=node_count();
    printf("! %u %u %u %u %d %u %d",id,start,b->hash,b->hash_hi,ply,m,beta);
    int mask=0;
    /* The extra two labels start at depth and depth+1 respectively. */
    for (int j=0;j<depth+1;j++) {
        int extra=j>depth-2 ? j-(depth-2) : 0;
        if (extra && mask!=3) break;
        g_ctx.lim.max_nodes=0;
        int first=-via_gate(b,-beta,-alpha,ply+1,depth-1+(extra ? extra : -j),chk,1);
        int sc=first;
        if (!extra && j && first>alpha)
            sc=-via_gate(b,-beta,-alpha,ply+1,depth-1,chk,1);
        assert(!g_ctx.stopped && node_count()>start);
        unsigned work=node_count()-start;
        if (!extra) mask|=1<<(sc>=beta);
        printf(" %d %d %u",first,sc,work);
        if (j==chosen) *same=(Match){id,start,work,chosen,sc};
        reset_branch(b);
    }
    putchar('\n');
    assert(same->serial);
    probing=0;
}

static void finish_match(Match same,int reduction,int score)
{
    assert(reduction==same.reduction);
    if (g_ctx.stopped) {
        assert(node_count()-same.at<=same.work);
        printf("~ %u\n",same.serial);
        interrupted++;
    } else {
        assert(node_count()-same.at==same.work && score==same.score);
        completed++;
    }
}
