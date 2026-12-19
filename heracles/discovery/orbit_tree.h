/* Host witness, not part of a proposed TT. Persistent lists so an imported
 * tree always names the score writer, even if that slot has since changed. */
typedef struct {
    uint64_t key;
    unsigned child, sibling;
} OrbitEdge;

static OrbitEdge forest[9000001];
static unsigned allocated,branch[MAX_PLY],roots[131072];

static unsigned root_number(const TTEntry *e)
{
    return (unsigned)(audit_slot(e)-audit_table);
}

static void add_branch(const Board *b, int p)
{
    if (!b->halfmove) return;
    assert(b->ply<MAX_GAME_HIST && b->ep_sq==SQ_NONE);
    uint64_t key = ((uint64_t)b->hash_hi<<32)|b->hash;
    assert(b->hist_hash[b->ply]==b->hash && b->hist_hash_hi[b->ply]==b->hash_hi);
    ++allocated;
    assert(allocated < sizeof forest / sizeof *forest);
    forest[allocated] = (OrbitEdge){key,branch[p+1],branch[p]};
    branch[p] = allocated;
}
