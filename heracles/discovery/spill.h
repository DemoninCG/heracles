/* D58. Only observe primary misses. All tables start clear in one process
   per leg. None of these stores or hits change the engine's TT or stack. */
#if defined(__m68k__) || !defined(AUDIT_PROOF) || defined(WIDE_SHADOW) || TT_PROOF != 2
#error Host observer only
#endif
typedef struct Displaced {
    struct Displaced *next;
    uint16_t bucket;
    TTEntry entry;
    Dependencies dep;
} Displaced;

typedef struct {
    TTEntry entry;
    uint16_t bucket, spare;
} SpillCell;

static Displaced *archive[1<<20];
static SpillCell spare[4][8192]; /* B0, X0, B2, X2 */
static FILE *events;
static struct {
    unsigned reads, hits, writes, protected, both, evicted, deep, skipped;
    unsigned ghost, admitted, moves, bound, hint;
    unsigned look[3], found[4][3];
} bill;

static Displaced **directory(uint16_t ix, uint32_t key)
{
    uint64_t h=((uint64_t)key<<16)|ix;
    Displaced **p=&archive[(h*UINT64_C(11400714819323198485))>>44];
    while (*p && ((*p)->bucket!=ix || (*p)->entry.key!=key)) p=&(*p)->next;
    return p;
}

static SpillCell *cell(int k, uint16_t ix, uint32_t key)
{
    return &spare[k][(ix^((k&1) ? key : 0))&8191];
}

static int matches(const SpillCell *s, uint16_t ix, uint32_t key)
{
    return TT_FLAG(&s->entry) && s->bucket==ix && s->entry.key==key;
}

/* Called before the full write, while the evictee owns its audit slot.
   A protected move changes the primary entry, never the side tables. */
static void displace(uint16_t ix, uint32_t key, TTEntry *slot)
{
    if (!TT_FLAG(slot) || slot->key==key) return;
    assert(TT_FLAG(&g_tt[ix].e[0]) && TT_FLAG(&g_tt[ix].e[1]));
    assert(slot==&g_tt[ix].e[0] || slot==&g_tt[ix].e[1]);
    ++bill.evicted;
    bill.deep+=slot->depth>=2;
    Displaced **p=directory(ix,slot->key);
    if (!*p) {
        *p=malloc(sizeof **p);
        assert(*p);
        (*p)->next=NULL;
        (*p)->bucket=ix;
    }
    (*p)->entry=*slot;
    (*p)->dep=*audit_slot(slot);
    for (int k=0;k<4;++k) {
        SpillCell *s=cell(k,ix,slot->key);
        if (k<2 || slot->depth>=2) {
            s->bucket=ix;
            s->entry=*slot;
        } else if (matches(s,ix,slot->key)) {
            s->entry.flags_age=0;
        }
    }
}

typedef struct {
    TTEntry e; /* The ghost seen at entry may itself change during a child. */
    unsigned start, loop, end, mask, prior;
    uint16_t bucket;
    int alpha, beta, ply, depth, direct, usable;
} SpillVisit;

static void missed(SpillVisit *v, const Board *b, const TTEntry *actual,
                   unsigned n, int ply, int depth, int pv, int alpha, int beta)
{
    ++bill.reads;
    if (actual) { ++bill.hits; return; }
    if (depth && (!ply || pv)) { ++bill.skipped; return; }
    int category=!depth ? 0 : depth<3 ? 1 : 2;
    ++bill.look[category];
    uint16_t ix=b->hash;
    uint32_t key=tt_key(b->hash,b->hash_hi);
    const Displaced *p=*directory(ix,key);
    for (int k=0;k<4;++k) {
        const SpillCell *s=cell(k,ix,key);
        if (!matches(s,ix,key)) continue;
        assert(p && !memcmp(&s->entry,&p->entry,sizeof p->entry));
        assert(k<2 || p->entry.depth>=2);
        ++bill.found[k][category];
        v->mask|=1u<<k;
    }
    if (!p) return;
    ++bill.ghost;
    v->e=p->entry;
    assert(p->bucket==ix && v->e.key==key && TT_FLAG(&v->e));
    assert(TT_AGE(&v->e)>0 && TT_AGE(&v->e)<=g_age);
    v->bucket=ix;
    v->alpha=alpha;
    v->beta=beta;
    v->depth=depth;
    v->ply=ply;
    v->start=n;
    bill.moves+=v->e.move!=0;
    /* Give the independent monitor precisely the displaced score's
       dependencies, never whatever now occupies the primary slot. */
    audit_ghost=v->e;
    ghost_dep=p->dep;
    v->usable=tt_usable(&audit_ghost,b);
    bill.admitted+=v->usable;
    int score=tt_score_to_search(v->e.score,ply);
    int flag=TT_FLAG(&v->e);
    v->direct=v->usable && v->e.depth>=depth &&
        (flag==TT_EXACT || (flag==TT_LOWER && score>=beta) || (flag==TT_UPPER && score<=alpha));
}

static void delayed(SpillVisit *v, const Board *b, HMove m, int legal, unsigned before)
{
    if (v->direct || legal<2 || m!=v->e.move || !is_pseudo_legal(b,m)) return;
    assert(m && v->depth>0 && v->loop>=v->start && before>v->loop);
    v->prior=legal-1;
    v->end=before;
}

static void finished(const SpillVisit *v, Score score, unsigned n, int stopped)
{
    if (!v->direct && !v->prior) return;
    const TTEntry *e=&v->e;
    unsigned a=v->direct ? v->start : v->loop;
    unsigned z=v->direct ? n : v->end;
    assert(a<=z && z<=n && (!v->prior || (!stopped && score>=v->beta)));
    if (v->direct) ++bill.bound;
    else ++bill.hint;
    uint16_t row[20]={g_age,a,a>>16,z,z>>16,v->bucket,e->key,e->key>>16,
        v->alpha,v->beta,v->ply,v->depth,e->move,e->score,e->depth,e->flags_age,e->context,
        v->mask|((!!v->prior)<<4)|((!!stopped)<<5)|(v->usable<<6),score,v->prior};
    assert(fwrite(row,sizeof row,1,events)==1);
}

static void report_spill(void)
{
    printf("S %u %u %u %u %u %u %u %u %u %u %u %u %u",bill.reads,bill.hits,
           bill.writes,bill.protected,bill.both,bill.evicted,bill.deep,bill.skipped,
           bill.ghost,bill.admitted,bill.moves,bill.bound,bill.hint);
    for (int j=0;j<3;++j) printf(" %u",bill.look[j]);
    for (int k=0;k<4;++k)
        for (int j=0;j<3;++j) printf(" %u",bill.found[k][j]);
    putchar('\n');
    memset(&bill,0,sizeof bill);
}
