/* R24. All edits occur at a single activation of ab_entry. Its descendants
 * have already paid at least one count and cannot match its entry count. */
enum { ORIGINAL, EXTEND, NORMAL, FULL, JOIN, UNIFORM, LIMIT=98304 };
typedef struct {
    unsigned at, hash;
    int high, ply, move, beta, legal, cap, h, r, action, depth;
} Site;
static Site sites[LIMIT];
static unsigned key, requested, completed;
static int mode, horizon;
typedef struct {
    int score, work, best, depth, moves, reduced, retries, exit;
    int order, offset, natural, applied, first, final, cost;
} Visit;
static Visit visit;

static int intervene(const Board *b, int m, int d, int legal, int r)
{
    const Site *s=sites+key;
    int v=r;
    if (mode==UNIFORM) v=0;
    if (m==s->move) {
        assert(!visit.order && b->hash==s->hash && b->hash_hi==s->high);
        if (mode==ORIGINAL || mode==EXTEND) {
            assert(node_count()==s->at && s->legal==legal && d==s->cap+2 && r==s->action);
        }
        if (mode==EXTEND) v=-horizon;
        if (mode==FULL) v=0;
        if (mode==JOIN) v=d-(s->cap+2+horizon);
        visit.order=legal;
        visit.offset=node_count()-key;
        visit.natural=r;
        visit.applied=v;
    }
    visit.reduced+=v>0;
    return v;
}

static void run_visit(Board *b, Score alpha, Score beta, int check, int allow, int how, int h)
{
    const Site *s=sites+key;
    mode=how;
    horizon=h;
    visit=(Visit){0};
    g_ctx.lim.max_nodes=0;
    int incoming=s->depth+(how==EXTEND ? 0 : h);
    visit.score=ab_entry(b,alpha,beta,s->ply,incoming,check,allow);
    visit.work=node_count()-key;
    assert(!g_ctx.stopped && visit.work>0);
    if (how==ORIGINAL || how==EXTEND) assert(visit.order);
    if (how==UNIFORM) assert(!visit.reduced);
    assert(visit.exit || visit.moves);
    printf(" %d %d %d %d %d %d %d %d %d %d %d %d %d %d %d",
           visit.score,visit.work,visit.best,visit.depth,visit.moves,visit.reduced,
           visit.retries,visit.exit,visit.order,visit.offset,visit.natural,visit.applied,
           visit.first,visit.final,visit.cost);
    reset_branch(b);
}

static void review(Board *b, Score alpha, Score beta, int ply, int depth, int check, int allow)
{
    key=node_count();
    const Site *s=sites+key;
    assert(!check && s->ply==ply && s->beta==beta && beta==alpha+1 && depth==s->depth);
    printf("! %u %d %d",key,allow,ply);
    for (int i=0;i<ply;i++) printf(" %u",g_ctx.move_stack[i]);
    printf(" %d",s->move);
    enter(b,1);
    run_visit(b,alpha,beta,check,allow,ORIGINAL,0);
    for (int h=1;h<=4;h++)
        for (int how=EXTEND;how<=UNIFORM;how++)
            run_visit(b,alpha,beta,check,allow,how,h);
    probing=0;
    completed++;
    putchar('\n');
}
