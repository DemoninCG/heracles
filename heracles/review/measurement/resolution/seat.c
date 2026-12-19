/* M7 host only. Two independent copies per match, using R05's full reset. */
#include "host.c"

/* Use the already rounded tables checked by integer.lut, not a new evaluator. */
void install(const int16_t *bias, const int16_t *table)
{
    board_init_tables();
    assert(sizeof g_nnue_lut == 8 * 96 * 128 * sizeof *table);
    memcpy(g_nnue_b1, bias, sizeof g_nnue_b1);
    memcpy(g_nnue_lut, table, sizeof g_nnue_lut);
}

static char trace[MAX_PLY + 1][8];
static int values[MAX_PLY + 1], iterations;

static void remember(int d, Score s, uint32_t n, uint32_t ticks, HMove m)
{
    (void)n;
    (void)ticks;
    assert(d == ++iterations && d <= MAX_PLY && m);
    move_to_str(m, trace[d]);
    values[d] = s;
}

/* Report the actual submission first, followed by the two most recent
 * completed iterations, including repeats. Salvage can change the move. */
const char *measure(int n, int *out)
{
    SearchLimits lim = {.max_nodes=n, .info_fn=remember};
    SearchResult r;
    iterations = 0;
    memset(trace, 0, sizeof trace);
    search_go(&live, &lim, &r);
    assert(r.best_move && r.nodes > 0 && r.nodes <= (unsigned)n);
    move_to_str(r.best_move, trace[0]);
    out[0] = r.score;
    out[1] = r.depth;
    out[2] = r.nodes;
    return trace[0];
}

const char *previous(int ago, int *sc)
{
    if (ago >= iterations) return NULL;
    *sc = values[iterations-ago];
    return trace[iterations-ago];
}
