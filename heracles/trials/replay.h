/* Instrument only host unity builds. Reservoirs are reset for each game,
 * never for an iteration or a retry. No libc or book RNG is consumed. */
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>

enum { NEAR, LOW, HIGH, FAR, SITES, SCOUTS = 4, VISITS = 10 };
typedef struct {
    Board b;
    HMove move;
    int depth;
} Sample;
typedef struct {
    Sample parent;
    uint32_t id, enter, end;
    int alpha, beta, ret, stage, scout, iteration;
} Event;
typedef struct {
    uint32_t seed, visits[2], edges[2], count[SITES], turn;
    Board points[2][VISITS];
    Sample candidates[2][SCOUTS];
    Event event[SITES];
    unsigned passes, failed, last, wasted, finished, changes;
    int previous;
    HMove completed;
    int open_depth, open_low, open_alpha, open_beta, open_score;
    unsigned open_nodes, open_id;
    HMove open_move;
} Trace;
static Trace tr;
static uint32_t enters[MAX_PLY], target, sample_seed;
static int lower[MAX_PLY], upper[MAX_PLY], direct_q, tracing, forcing, intervention;
static int first_near[MAX_PLY], first_any[MAX_PLY];
static int leaf_at[MAX_PLY];
static Board leaves[MAX_PLY];
static unsigned selected_retry, retry_seed;

static unsigned draw(unsigned n)
{
    tr.seed = xorshift(tr.seed);
    return (unsigned)(((uint64_t)tr.seed * n) >> 32);
}

static void clear_leaf(int ply)
{
    if (forcing) leaf_at[ply] = 0;
}

static void copy_leaf(int ply)
{
    if (forcing) {
        leaf_at[ply] = leaf_at[ply+1];
        if (leaf_at[ply]) leaves[ply] = leaves[ply+1];
    }
}

static void begin_node(int ply, int alpha, int beta)
{
    clear_leaf(ply);
    enters[ply] = g_ctx.nodes;
    lower[ply] = alpha;
    upper[ply] = beta;
    first_near[ply] = first_any[ply] = 0;
}

static void visit(const Board *b, int value, int alpha, int beta, int pv)
{
    if (!tracing || target || b->rep_start || b->phase <= 6) return;
    int contested = pv || (value >= alpha - 40 && value <= beta + 40);
    for (int i = 0; i <= contested; i++) {
        unsigned n = ++tr.visits[i], k = n <= VISITS ? n-1 : draw(n);
        if (k < VISITS) tr.points[i][k] = *b;
    }
}

static int record(int site, Board *b, int parent, int depth, int score, int stage, Undo *undo)
{
    unsigned n = ++tr.count[site];
    if (target ? target != g_ctx.nodes || site != intervention : draw(n) != 0) return 0;
    Event *e = &tr.event[site];
    e->parent.b = *b;
    e->parent.b.acc = NULL;
    if (undo) unmake_move(&e->parent.b, undo);
    e->parent.move = g_ctx.move_stack[parent];
    e->parent.depth = depth;
    e->id = g_ctx.nodes;
    e->enter = enters[parent];
    e->end = 0;
    e->alpha = lower[parent];
    e->beta = upper[parent];
    e->stage = stage;
    e->scout = score;
    e->iteration = g_ctx.root_depth;
    return target != 0;
}

static int trace_retry(Board *b, Undo *u, int ply, int depth, int alpha, int sc, int near, int stage)
{
    (void)alpha;
    if (tracing && !b->rep_start) {
        int take = 0;
        if (!first_any[ply]++)
            take = record(FAR, b, ply, depth, sc, stage, u);
        if (near && !first_near[ply]++)
            take |= record(NEAR, b, ply, depth, sc, stage, u);
        if (take) return 1;
    }
#if VERIFY_LMR
    return near;
#else
    return 0;
#endif
}

static Score trace_q(Board *b, int ply, int alpha, int beta, Score value, int direct)
{
    int mat = b->side ? -b->mat : b->mat;
    int lazy = b->phase > 4 && (mat >= beta+450 || mat <= alpha-450);
    if (forcing && !lazy && !b->rep_start && b->phase > 6) {
        leaf_at[ply] = ply;
        leaves[ply] = *b;
    }
    if (!tracing) return value;
    if (!lazy) visit(b, value, alpha, beta, beta > alpha + 1);
    if (lazy && direct && ply && !b->rep_start && g_ctx.move_stack[ply-1] &&
        g_ctx.eval_stack[ply-1] != SCORE_NONE) {
        int p = -g_ctx.eval_stack[ply-1], low = mat <= alpha-450;
        int gate = low ? p >= alpha-95 : p <= beta+95;
        if (record(low ? LOW : HIGH, b, ply-1, 0, value, gate, NULL)) return eval_position(b);
    }
    return value;
}

static void finish_node(Board *b, int ply, int depth, HMove best, int score, int alpha, int beta)
{
    if (!tracing) return;
    for (int i = 0; i < SITES; i++) {
        Event *e = &tr.event[i];
        if (e->enter == enters[ply]) {
            e->ret = score;
            e->end = g_ctx.nodes;
        }
    }
    if (target || b->rep_start || b->phase <= 6 || !ply || depth < 1 || depth > 3 ||
        !best || abs(score) >= SCORE_MATE_IN_MAX) return;
    int stratum = beta > alpha+1;
    unsigned n = ++tr.edges[stratum], k = n <= SCOUTS ? n-1 : draw(n);
    if (k >= SCOUTS) return;
    tr.candidates[stratum][k] = (Sample){*b, best, depth};
}

static void pass(int d, int alpha, int beta, int score, uint32_t start)
{
    if (!tracing) return;
    if (tr.previous == d) tr.wasted += g_ctx.nodes - start;
    tr.previous = d;
    tr.passes++;
    if (g_ctx.stopped) return;
    if (score <= alpha || score >= beta) tr.failed++;
    else {
        tr.last = g_ctx.nodes;
        tr.finished = d;
        tr.completed = g_ctx.root_best;
    }
}

/* Change only the sampled failed pass; also open the other side if
 * this same iteration reverses. Every later depth is back to stock. */
static int retry_once(int depth, int score, Score *alpha, Score *beta)
{
    if (!tracing || !retry_seed || (score > *alpha && score < *beta)) return 0;
    if (!selected_retry) {
        retry_seed = xorshift(retry_seed);
        if ((uint64_t)retry_seed * tr.failed >> 32) return 0;
    }
    if (!selected_retry || tr.failed == selected_retry) {
        tr.open_depth = depth;
        tr.open_alpha = *alpha;
        tr.open_beta = *beta;
        tr.open_nodes = g_ctx.nodes;
        tr.open_id = tr.failed;
        tr.open_score = score;
        tr.open_move = g_ctx.root_best;
    }
    if (!selected_retry || tr.open_depth != depth) return 0;
    tr.open_low = score <= *alpha;
    if (tr.open_low) *alpha = -SCORE_INF;
    else *beta = SCORE_INF;
    return 1;
}
