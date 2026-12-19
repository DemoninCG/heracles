/* D20, host observer only. A descriptor denotes every possible set of
 * tied tail weights. No score from a hypothetical model reaches search. */
#include <assert.h>
#include <stdio.h>

typedef struct {
    uint8_t fixed[64]; /* actual pieces for pawns & kings */
    uint8_t count[2][5]; /* knight, light/dark bishops, rook, queen */
    int8_t phase;
} Tail;

static Tail describe(const Board *b)
{
    Tail t = {0};
    for (int i=0; i<64; ++i) {
        int f = i%8, r = i/8;
        uint8_t pc = b->sq[16*r+f];
        if (pc == 0) continue;
        int type = pc & 7;
        assert(pc<15 && type>=1 && type<=6);
        if (type==1 || type==6) t.fixed[i] = pc;
        else {
            int bank = type==2 ? 0 : type==3 ? 1+((r+f)&1) : type-1;
            ++t.count[pc>>3][bank];
        }
    }
    t.phase = b->phase;
    return t;
}

static int equal_tail(const Tail *a, const Tail *b)
{
    return a->phase==b->phase && !memcmp(a->fixed,b->fixed,sizeof a->fixed)
        && !memcmp(a->count,b->count,sizeof a->count);
}

enum { FORWARD, ANCESTOR, DUAL, N_MODES };
typedef struct {
    Tail value;
    unsigned valid, side;
} TailMemo;

static struct {
    Tail board;
    TailMemo forward, ancestor, dual[2];
    int same;
} shadow[MAX_PLY+4];
static TailMemo stale[MAX_PLY+4];

static struct {
    unsigned pushes, invariant, captures, promotions, kings, mirrors, castles;
    unsigned evals, chained, both_steps, copied_views, walks, max_walk;
    unsigned stale_tests, stale_errors, flipped, new_hits, standalone;
    unsigned hits[N_MODES];
    uint64_t clocks[N_MODES][3];
} stats;

static void owner_root(const Board *b)
{
    assert(b->acc==g_nnue_acc);
    memset(shadow,0,sizeof shadow);
    memset(stale,0,sizeof stale);
    shadow[0].board = describe(b);
}

/* Called after helpers have installed victim, promotion, rook and phase,
 * even for an attempt about to fail the king-attack test. */
static void owner_push(const Board *b)
{
    const NnueAcc *a = b->acc;
    if (!a) return;
    int i = a-g_nnue_acc;
    assert(i>0 && i<MAX_PLY+4);
    memset(&shadow[i],0,sizeof shadow[i]);
    shadow[i].board = describe(b);
    int pt = PC_TYPE(a->mv_pc);
    int same = !a->cap_pc && pt>=PT_KNIGHT && pt<=PT_QUEEN;
    assert(same==equal_tail(&shadow[i].board,&shadow[i-1].board));
    shadow[i].same = same;
    ++stats.pushes;
    stats.invariant += same;
    stats.captures += a->cap_pc!=0;
    stats.promotions += a->mv_pc!=a->mv_to_pc;
    stats.kings += pt==PT_KING;
    stats.mirrors += a->dirty_w==2 || a->dirty_b==2;
    stats.castles += a->rk_pc!=0;
}

/* Reconstruct the 68000 two-view path BEFORE host synchronization.
 * An asymmetric dirty chain, castle or backfill gets no copy credit. */
static void owner_before(const NnueAcc *cur)
{
    assert(cur);
    const NnueAcc *p = cur;
    while (p>g_nnue_acc && p->dirty_w==1 && p->dirty_b==1 && !p->rk_pc) --p;
    if (p->dirty_w || p->dirty_b) return;
    if (cur-p>1) ++stats.chained;
    while (p<cur) {
        ++p;
        ++stats.both_steps;
        if (shadow[p-g_nnue_acc].same) stats.copied_views += 2;
    }
}

static int use_memo(TailMemo *m, const Tail *board, int side)
{
    if (m->valid) {
        assert(equal_tail(&m->value,board));
        return 1;
    }
    m->valid = 1;
    m->value = *board;
    m->side = side;
    return 0;
}

static void owner_after(const Board *b)
{
    const NnueAcc *a = b->acc;
    int i = a-g_nnue_acc, side = b->side;
    Tail board = describe(b);
    assert(!(a->dirty_w | a->dirty_b) && equal_tail(&board,&shadow[i].board));
    ++stats.evals;
    int start = i;
    while (shadow[start].same) --start;
    unsigned walk = i-start;
    stats.walks += walk;
    if (walk>stats.max_walk) stats.max_walk = walk;
    int hit[N_MODES];
    int parent = i;
    while (parent>start && !shadow[parent].forward.valid) --parent;
    if (parent!=i && shadow[parent].forward.valid) {
        for (int k=parent+1; k<=i; ++k) shadow[k].forward = shadow[parent].forward;
    }
    hit[FORWARD] = use_memo(&shadow[i].forward,&board,side);
    hit[ANCESTOR] = use_memo(&shadow[start].ancestor,&board,side);
    hit[DUAL] = use_memo(&shadow[start].dual[side],&board,side);
    assert(hit[ANCESTOR]>=hit[FORWARD] && hit[ANCESTOR]>=hit[DUAL]);
    stats.new_hits += hit[ANCESTOR]-hit[FORWARD];
    stats.flipped += shadow[start].ancestor.side!=side;
    if (stale[i].valid) {
        ++stats.stale_tests;
        stats.stale_errors += !equal_tail(&stale[i].value,&board);
    }
    stale[i].valid = 1;
    stale[i].value = board;

    unsigned cost[3] = {0};
    for (int j=0; j<48; ++j) {
        static const int price[4] = {42,82,84,120};
        int32_t word = j<24 ? a->w[j] : a->b[j-24];
        int l = (int16_t)word, h = (int16_t)(((uint32_t)word+32768u)>>16);
        int high = word>=0, low = l>0 || (!l && high);
        assert(!(l&3) && !(h&3));
        cost[(j%24)/8] += price[low+2*high]+2*(l>508)+2*(h>508);
    }
    for (int m=0; m<N_MODES; ++m) {
        stats.hits[m] += hit[m];
        for (int g=0; g<3; ++g) stats.clocks[m][g] += hit[m]*cost[g];
    }
}

static void owner_report(void)
{
    fprintf(stderr,"%u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u %u",
            stats.pushes,stats.invariant,stats.captures,stats.promotions,stats.kings,
            stats.mirrors,stats.castles,stats.evals,stats.chained,stats.both_steps,
            stats.copied_views,stats.walks,stats.max_walk,stats.stale_tests,
            stats.stale_errors,stats.flipped,stats.new_hits);
    for (int m=0; m<N_MODES; ++m) {
        fprintf(stderr," %u",stats.hits[m]);
        for (int g=0; g<3; ++g) fprintf(stderr," %llu",(unsigned long long)stats.clocks[m][g]);
    }
    fprintf(stderr," %u\n",stats.standalone);
    memset(&stats,0,sizeof stats);
}
