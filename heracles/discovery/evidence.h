/* D12b. Offline only. A chronological DAG: all links point backwards
 * within this search. A later store can replace a handle but never a node.
 * A retained reset has no edges depending on the incoming history. */
enum { PASS_PATH=1, CLOCK_PATH=2, OPAQUE_IMPORT=4, CHANGED_IMPORT=8 };
typedef struct {
    uint8_t sq[128], castle, ep, side, clock;
    uint64_t key;
} Position;
typedef struct {
    Position pos;
    unsigned sibling, children;
    HMove move;
    int answer;
} Edge;
typedef struct {
    unsigned edges, opaque, draw, imports;
} Tree;
typedef struct {
    uint64_t signature;
    unsigned queries, positive, lost, added, need, intersects;
} Reading;
typedef struct {
    Position pos;
    Tree tree;
    Reading original;
} Proof;

static Tree current[MAX_PLY];
static Edge dag[102401];
static unsigned allocated, side[16384];
static Proof proofs[131072];
static unsigned merges,real_writes,publications,grafts;

static Position position_of(const Board *b)
{
    Position p;
    memcpy(p.sq,b->sq,128);
    p.castle=b->castle; p.ep=b->ep_sq; p.side=b->side; p.clock=b->halfmove;
    p.key = ((uint64_t)b->hash_hi<<32)|b->hash;
    return p;
}

static void equal_position(const Position *p, const Board *b)
{
    assert(!memcmp(p->sq,b->sq,128) && p->castle==b->castle && p->ep==b->ep_sq);
    assert(p->clock==b->halfmove && p->side==b->side);
    assert(p->key==(((uint64_t)b->hash_hi<<32)|b->hash));
}

static void new_dag(void)
{
    allocated = merges = real_writes = publications = grafts = 0;
    memset(side,0,sizeof side);
}

static void retain(const Board *child, HMove m, int p, int cut)
{
    Tree *a = current+p;
    if (cut) *a=(Tree){0};
    if (!child->halfmove) return;
    ++merges;
    Tree c = a[1];
    if (child->halfmove>=100) c.opaque |= CLOCK_PATH;
    if (!reversible(child,p+1) || !complete) c.opaque |= OPAQUE_IMPORT;
    a->opaque |= c.opaque;
    if (a->opaque) return;
    assert(allocated<102400);
    Edge *e = dag+(++allocated);
    e->pos = position_of(child);
    e->move = m;
    e->answer = c.draw;
    e->sibling = a->edges;
    e->children = c.edges;
    a->edges = allocated;
    a->imports += c.imports;
}

/* Rebuild every retained position using a detached board. Recompute the
 * exact boolean, rather than asking whether the old score would still cut.
 * No EP ambiguity here: the edges under test are all reversible. */
static void visit_tree(Board *b, unsigned head, unsigned base, Reading *r)
{
    for (unsigned i=head; i; i=dag[i].sibling) {
        const Edge *e = dag+i;
        Undo u;
        assert(i<=allocated && e->sibling<i && e->children<i);
        assert(make_move(b,e->move,&u));
        equal_position(&e->pos,b);
        assert(!b->acc && b->ply<MAX_GAME_HIST && b->halfmove<100 &&
               b->halfmove && b->ep_sq==SQ_NONE && path_key(b,b->ply)==e->pos.key);
        int answer=0, outside=0;
        for (int k=(int)b->ply-4; k>=(int)b->ply-b->halfmove; k-=2) {
            assert(k>=b->rep_start);
            if (path_key(b,k)!=e->pos.key) continue;
            answer=1;
            if ((unsigned)k<=root_index || (unsigned)k>=base) outside=1;
        }
        assert(answer==is_repetition_or_fifty(b));
        r->queries++;
        r->positive += answer;
        r->need |= answer && !outside;
        r->added += answer && !e->answer;
        r->lost += !answer && e->answer;
        r->signature |= UINT64_C(1)<<(e->pos.key & 63);
        for (unsigned k=root_index+1; k<base; ++k)
            if (path_key(b,k)==e->pos.key) r->intersects=1;
        visit_tree(b,e->children,base,r);
        unmake_move(b,&u);
    }
}

static Reading read_proof(const Board *b, const Proof *proof)
{
    Board copy = *b;
    copy.acc=NULL;
    Reading r={0};
    equal_position(&proof->pos,b);
    visit_tree(&copy,proof->tree.edges,b->ply,&r);
    return r;
}

static void publish(const TTEntry *entry, const Board *b, int p)
{
    unsigned index = (unsigned)(writer(entry)-written), *owner = side+(index&16383);
    ++real_writes;
    if (*owner==index+1) *owner=0;
    if (!complete || !writer(entry)->real) return;
    Proof *s = proofs+index;
    s->pos = position_of(b);
    s->tree = current[p];
    assert(!s->tree.draw);
    if (s->tree.opaque) return;
    s->original = read_proof(b,s);
    assert(!s->original.lost && !s->original.added);
    if (!s->original.need) {
        *owner = index+1;
        ++publications;
    }
}

static void import_tree(int p, const Board *b, const TTEntry *e)
{
    ++grafts;
    current[p] = (Tree){.opaque=OPAQUE_IMPORT};
    Writer *w = writer(e);
    if (!complete || !reversible(b,p) || w->epoch!=epoch || w->ply!=(unsigned)p || !w->real)
        return;
    Proof *s = proofs+(w-written);
    equal_position(&s->pos,b);
    current[p] = s->tree;
    if (s->tree.opaque) return;
    Reading check = read_proof(b,s);
    if (check.lost || check.added) current[p].opaque=CHANGED_IMPORT;
    ++current[p].imports;
}

static void recheck(Refusal *r, const Board *b, const TTEntry *e)
{
    if (r->kind<5) return;
    unsigned index=(unsigned)(writer(e)-written);
    Proof *s=proofs+index;
    equal_position(&s->pos,b);
    r->opaque=s->tree.opaque;
    if (r->opaque) return;
    Reading x=read_proof(b,s);
    assert(x.queries==s->original.queries && x.signature==s->original.signature);
    r->queries=x.queries; r->imports=s->tree.imports;
    r->positive=s->original.positive;
    r->lost=x.lost; r->added=x.added;
    r->external=s->original.need; r->intersects=x.intersects;
    r->resident=side[index&16383]==index+1;
    uint64_t target=0;
    for (unsigned k=root_index+1; k<b->ply; ++k)
        target |= UINT64_C(1)<<(path_key(b,k)&63);
    r->alias=!!(x.signature & target);
    assert(!r->intersects || r->alias);
    assert((r->external || r->intersects) || !(r->lost || r->added));
    if (r->kind==5) assert(!r->lost && !r->added);
}

static void report_tree(const Refusal *r, unsigned now)
{
    if (r->kind>=5)
        fprintf(stderr,"T %u %u %u %u %u %u %u %u %u %u %u %u\n",
                r->at,now,r->opaque,r->queries,r->positive,r->imports,r->lost,r->added,
                r->external,r->intersects,r->alias,r->resident);
}
