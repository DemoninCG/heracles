/* R19. Plain X01, replace one post-clamp reduction and finish the root.
 * The search uses the actual count stop throughout. */
static struct {
    unsigned at, lo, hi, move;
    int ply, beta, h, r, cap, old, next;
} goal;
static int armed, found, replace, initial, child_done, cutoff_done, ordinal;
static unsigned child_work, parent_work;
static int child_score, parent_score, more;
static HMove path[MAX_PLY], parent_best;

static int locate(Board *b,int ply,HMove m,int ordinal_now,Score a,Score z,
                  int h,int r,int cap)
{
    assert(!found && b->hash==goal.lo && b->hash_hi==goal.hi);
    assert(ply==goal.ply && m==goal.move && a+1==z && z==goal.beta);
    assert(h==goal.h && r==goal.r && cap==goal.cap);
    assert(goal.next!=goal.old && goal.next>=0 && goal.next<=cap);
    ordinal=ordinal_now;
    memcpy(path,g_ctx.move_stack,(ply+1)*sizeof(HMove));
    found=1;
    return 1;
}
