/* D12 host observer. Attribute refusals to the writer of the score, never
 * to the most recent ordering move. The search cannot read these answers. */
#if defined(__m68k__) || !defined(AUDIT_PROOF) || TT_PROOF != 2 || defined(WIDE_SHADOW)
#error Wrong build for the refusal observer
#endif
typedef struct {
    unsigned epoch, ply, real, clock;
    uint64_t path[MAX_PLY];
} Writer;
typedef struct {
    unsigned at, ply, kind, depth, flag;
    uint64_t key;
    int score, alpha, beta;
} Refusal;
static Writer written[131072];
static unsigned epoch, root_index, root_clock, complete;

static void next_epoch(const Board *b)
{
    assert(++epoch && g_mask==65535);
    root_index = b->ply;
    root_clock = b->halfmove;
    complete = root_index < MAX_GAME_HIST && root_index >= b->rep_start+root_clock;
}

static int reversible(const Board *b, int ply)
{
    /* A null raises rep_start past the root and a reset drops the clock. */
    return b->ply==root_index+ply && b->ply<MAX_GAME_HIST && b->rep_start<=root_index &&
           b->halfmove==root_clock+ply && b->halfmove<100;
}

static uint64_t path_key(const Board *b, unsigned i)
{
    return ((uint64_t)b->hist_hash_hi[i]<<32) | b->hist_hash[i];
}

static Writer *writer(const TTEntry *e)
{
    return &written[audit_slot(e)-audit_table];
}

static void remember_score(const TTEntry *e, const Board *b, int ply)
{
    Writer *w = writer(e);
    w->epoch = epoch;
    w->ply = ply;
    w->clock = b->halfmove;
    w->real = reversible(b,ply);
    if (w->real) {
        assert(ply<MAX_PLY);
        for (int k=1; k<ply; ++k)
            w->path[k] = path_key(b,root_index+k);
    }
}

static void refused(Refusal *r, const Board *b, const TTEntry *e, unsigned now,
                    int ply, int depth, int pv, int alpha, int beta)
{
    if (pv || !ply || e->depth < depth) return;
    int s = tt_score_to_search(e->score,ply);
    int flag = TT_FLAG(e);
    if (!(flag==TT_EXACT || (flag==TT_LOWER && s>=beta) || (flag==TT_UPPER && s<=alpha)))
        return;
    Writer *w = writer(e);
    assert(w->epoch && !proof_usable(e,b));
    *r = (Refusal){now,ply,0,depth,flag,((uint64_t)b->hash_hi<<32)|b->hash,s,alpha,beta};
    if (w->epoch!=epoch) r->kind=1;
    else if (w->ply!=(unsigned)ply) r->kind=2;
    else if (!w->real || !reversible(b,ply)) r->kind=3;
    else if (!complete) r->kind=4;
    else {
        assert(w->clock==b->halfmove && TT_AGE(e)==g_age);
        r->kind=5;
        for (int k=1; k<ply; ++k)
            if (w->path[k]!=path_key(b,root_index+k)) r->kind=6;
    }
}

static void refused_end(const Refusal *r, unsigned now, int stopped)
{
    if (!r->kind) return;
    assert(r->at && now>=r->at);
    fprintf(stderr,"E %u %u %d %u %u %u %u %012llx %d %d %d\n",
            r->at,now,!!stopped,r->kind,r->ply,r->depth,r->flag,
            (unsigned long long)r->key,r->score,r->alpha,r->beta);
}
