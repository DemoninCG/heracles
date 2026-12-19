/* D04. Host-only instrumentation inserted in a throwaway SprintAD copy.
 * No shadow result participates in search.  Run with AUDIT_PROOF, TT_PROOF=2. */
#if defined(__m68k__) || !defined(AUDIT_PROOF) || TT_PROOF != 2 || defined(WIDE_SHADOW)
#error Invalid census build
#endif

static uint32_t tt_key(uint32_t hash, uint16_t hash_hi);

enum { OVERWRITTEN=1, PROTECTED, EVICTED };
typedef struct {
    TTEntry e;
    Dependencies dep;
    int kind;
} Lost;

static Lost lost[131072];
static uint64_t seen_keys[1<<20];
static int distinct_keys;

/* Only membership since the last clear. Empty=0; every 48-bit key fits +1. */
static int seen_key(const Board *b, int insert)
{
    uint64_t key = (((uint64_t)b->hash_hi << 32) | b->hash) + 1;
    unsigned i = (key*UINT64_C(11400714819323198485)) >> 44;
    while (seen_keys[i] && seen_keys[i] != key) i = (i+1) & ((1<<20)-1);
    if (seen_keys[i]) return 1;
    if (insert) {
        ++distinct_keys;
        assert(distinct_keys < (1<<19));
        seen_keys[i] = key;
    }
    return 0;
}

static void reset_losses(void)
{
    for (int i=0; i<131072; ++i) lost[i].kind = 0;
    memset(seen_keys, 0, sizeof seen_keys);
    distinct_keys = 0;
}

static unsigned replaced[4];
static Lost *before_store(const Board *b, TTEntry *slot)
{
    assert(g_mask == 65535);
    seen_key(b, 1);
    Lost *record = &lost[audit_slot(slot)-audit_table];
    record->kind = 0;
    if (TT_FLAG(slot)) {
        record->e = *slot;
        record->dep = *audit_slot(slot);
        record->kind = slot->key == tt_key(b->hash,b->hash_hi) ? OVERWRITTEN : EVICTED;
    }
    return record;
}

static void after_store(Lost *record, TTEntry *slot, int protect)
{
    if (protect) {
        /* We let the real store normalize this rejected score into the slot.
         * Swap the two back, while retaining the stock move-only update. */
        assert(record->kind == OVERWRITTEN && record->e.key == slot->key);
        TTEntry winner = record->e;
        Dependencies proof = record->dep;
        winner.move = slot->move;
        record->e = *slot;
        record->dep = *audit_slot(slot);
        record->kind = PROTECTED;
        *slot = winner;
        *audit_slot(slot) = proof;
    }
    ++replaced[record->kind];
}

typedef struct {
    unsigned probes, never_stored, evicted, recent_eviction, eviction_cuts;
    unsigned matches, denied, stock_cuts, conflicts, denied_without_usable;
    unsigned alternative_usable, losses, extra, after_denial, old, older_winner;
    unsigned static_only, shallow_static;
} Counts;
static Counts by_kind[2];  /* AB, Q */

typedef struct {
    unsigned start;
    int q, stock_cut, extra, kind, denied, usable, depth, ply, alpha, beta;
    TTEntry stock, alt;
    uint32_t hash;
    uint16_t high;
} Visit;

static int cuts(const TTEntry *e, int ply, int depth, int pv, int alpha, int beta)
{
    if (depth && (!ply || pv || e->depth < depth)) return 0;
    int s = tt_score_to_search(e->score, ply);
    return TT_FLAG(e)==TT_EXACT || (TT_FLAG(e)==TT_LOWER && s>=beta) ||
           (TT_FLAG(e)==TT_UPPER && s<=alpha);
}

static int alternative_ok(const Lost *r, const Board *b)
{
    /* The original independent 4096-bin guard reads these through a special
     * audit_slot pointer only. It asserts every compressed acceptance. */
    audit_alt = r->e;
    audit_alt_dep = r->dep;
    return audit_probe(&audit_alt,b,proof_usable(&audit_alt,b));
}

static void observe(Visit *v, const Board *b, TTEntry *e, unsigned n,
                    int ply, int depth, int pv, int alpha, int beta)
{
    int q = depth == 0;
    Counts *c = &by_kind[q];
    c->probes++;
    if (!e) {
        if (!seen_key(b,0)) { ++c->never_stored; return; }
        ++c->evicted;
        /* Prior writes displaced by other keys are outside the main ceiling. */
        for (unsigned i=0; i<2; ++i) {
            Lost *r = &lost[2*(b->hash & g_mask)+i];
            if (r->kind != EVICTED || r->e.key != tt_key(b->hash,b->hash_hi)) continue;
            ++c->recent_eviction;
            if (alternative_ok(r,b) && cuts(&r->e,ply,depth,pv,alpha,beta)) ++c->eviction_cuts;
            break;
        }
        return;
    }
    ++c->matches;
    int allowed = proof_usable(e,b);
    c->denied += !allowed;
    v->start = n;
    v->stock_cut = allowed && cuts(e,ply,depth,pv,alpha,beta);
    c->stock_cuts += v->stock_cut;
    if (v->stock_cut) v->stock = *e;
    v->ply = ply;
    const Lost *r = &lost[audit_slot(e)-audit_table];
    if (r->kind == PROTECTED || r->kind == OVERWRITTEN) {
        assert(e->key == r->e.key);
        ++c->conflicts;
        v->usable = alternative_ok(r,b);
        if (v->usable) {
            ++c->alternative_usable;
            v->alt = r->e;
        }
        int would_cut = v->usable && cuts(&r->e,ply,depth,pv,alpha,beta);
        if (v->stock_cut && !would_cut) ++c->losses;
        if (!v->stock_cut && would_cut) {
            ++c->extra;
            c->after_denial += !allowed;
            c->old += TT_AGE(&r->e) != g_age;
            c->older_winner += TT_AGE(e) != g_age;
            v->extra = 1; v->q = q; v->depth = depth; v->kind = r->kind;
            v->denied = !allowed; v->stock = *e;
            v->alpha = alpha; v->beta = beta; v->hash = b->hash; v->high = b->hash_hi;
        }
    }
    c->denied_without_usable += !allowed && !v->usable;
}

static void observe_static(const Visit *v, int estimate, int actual, int depth)
{
    if (!v->usable || v->extra) return;
    int s = tt_score_to_search(v->alt.score,v->ply);
    int flag = TT_FLAG(&v->alt);
    if (flag != TT_EXACT && !(flag==TT_LOWER && s>estimate) &&
        !(flag==TT_UPPER && s<estimate)) s = estimate;
    if (s != actual) {
        ++by_kind[0].static_only;
        by_kind[0].shallow_static += v->alt.depth < depth;
    }
}

static void finish_visit(const Visit *v, Score score, unsigned now, int stopped)
{
    if (v->stock_cut)
        assert(now == v->start && score == tt_score_to_search(v->stock.score, v->ply));
    if (!v->extra) return;
    /* Count intervals are (start,end]. A probe at a leaf saves zero. */
    assert(now >= v->start);
    fprintf(stderr, "E %u %u %d %d %d %d %d %d %d %d %04x%08x %d",
            v->start, now, !!stopped, v->q, v->kind, v->denied, v->ply, v->depth,
            v->alpha, v->beta, (unsigned)v->high, v->hash, g_age);
    for (int i=0; i<2; ++i) {
        const TTEntry *e = i ? &v->alt : &v->stock;
        fprintf(stderr, " %u %d %d %u %u %u", e->move, e->score, e->depth,
                TT_FLAG(e), TT_AGE(e), e->context);
    }
    fputc('\n', stderr);
}

static void census_report(void)
{
    for (int i=0; i<2; i++) {
        Counts *c = by_kind+i;
        fprintf(stderr, "C %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u\n",
                c->probes, c->never_stored, c->evicted, c->recent_eviction, c->eviction_cuts,
                c->matches, c->denied, c->stock_cuts, c->conflicts, c->denied_without_usable,
                c->alternative_usable, c->losses, c->extra, c->after_denial, c->old,
                c->older_winner, c->static_only, c->shallow_static);
    }
    fprintf(stderr,"R %u %u %u %u\n", replaced[0],replaced[1],replaced[2],replaced[3]);
    memset(replaced, 0, sizeof replaced);
    memset(by_kind, 0, sizeof by_kind);
}
