/* Compile this translation unit with -I<trials> -I<engine>. No patching
 * executable state: warm and cold reruns reconstruct each fork from moves. */
#define HERACLES_REPLAY
#include "engine_unity.c"

static uint64_t cost, verification;
static unsigned limit;
static char prefix[4096];
static int warm;

static SearchResult run(int site, unsigned id)
{
    SearchResult r;
    Board b;
    SearchLimits lim = {0};
    char moves[sizeof prefix];
    strcpy(moves, prefix);
    tt_clear();
    g_age = 0;
    search_clear_state();
    board_set_startpos(&b);
    tracing = forcing = direct_q = 0;
    int left = 1;
    for (char *p = moves; *p; p++) left += *p == ' ';
    for (char *s = strtok(moves, " "); s; s = strtok(NULL, " ")) {
        if (warm && left == 2) {
            lim.max_nodes = 10240;
            search_go(&b, &lim, &r);
            cost += r.nodes;
        }
        HMove m = move_from_str(&b, s);
        assert(m && play_game_move(&b, m));
        left--;
    }
    memset(&tr, 0, sizeof tr);
    tr.seed = sample_seed;
    tracing = 1;
    intervention = site;
    target = id;
    lim.max_nodes = limit;
    search_go(&b, &lim, &r);
    cost += r.nodes;
    tracing = 0;
    return r;
}

static void fen(const Board *b)
{
    char f[128];
    board_to_fen(b, f, sizeof f);
    printf("\t%s", f);
}

static void move(HMove m)
{
    char s[8];
    move_to_str(m, s);
    printf("\t%s", s);
}

typedef struct {
    Board child, leaf;
    int value, plies;
} Edge;

static void private_search(Board *b, int depth)
{
    tt_clear();
    search_clear_state();
    memset(&g_ctx.lim, 0, sizeof g_ctx.lim);
    memset(g_ctx.eval_stack, 0, sizeof g_ctx.eval_stack);
    g_ctx.eval_stack[0] = SCORE_NONE;
    g_ctx.nodes = g_ctx.stopped = 0;
    g_ctx.root_depth = depth;
    g_ctx.lim.max_nodes = 4096;
    b->acc = g_nnue_acc;
    nnue_refresh_slot(b, b->acc);
    direct_q = 0;
}

static int edge(Sample *s, HMove m, int depth, Edge *out)
{
    Undo u;
    Board b = s->b;
    private_search(&b, depth);
    int mk = make_move_search(&b, m, &u, in_check(&b, b.side));
    assert(mk);
    g_ctx.move_stack[0] = m;
    forcing = 1;
    int v = -alphabeta(&b, depth-1, -SCORE_INF, SCORE_INF, 1, 1, mk-1);
    forcing = 0;
    verification += g_ctx.nodes;
    if (g_ctx.stopped || !leaf_at[1] || abs(v) > 1500) return 0;
    out->child = b;
    out->leaf = leaves[1];
    out->leaf.acc = NULL;
    out->value = v;
    out->plies = leaf_at[1];
    int signed_leaf = nnue_eval_board(&out->leaf) * (out->plies & 1 ? -1 : 1);
    return signed_leaf == v;
}

static void examples(void)
{
    target = 0;
    for (int i = 0; i < 2; i++) {
        for (unsigned k = 0; k < VISITS && k < tr.visits[i]; k++) {
            printf("V\t%d\t%u", i, tr.visits[i]);
            fen(&tr.points[i][k]);
            puts("");
        }
    }
    int kept = 0;
    for (int i = 0; i < SCOUTS * 2 && kept < 4; i++) {
        int st = i % 2;
        if ((unsigned)i/2 >= tr.edges[st]) continue;
        Sample *s = &tr.candidates[st][i/2];
        s->b.acc = NULL;
        HMove legal[MAX_MOVES];
        int n = movegen_legal(&s->b, legal);
        if (n < 2) continue;
        HMove a = s->move, b;
        do { b = legal[draw(n)]; } while (b == a);
        Edge first, second, again_a, again_b;
        int depth = s->depth;
        if (!edge(s, a, depth, &first) || !edge(s, b, depth, &second) ||
            !edge(s, b, depth+1, &again_b) || !edge(s, a, depth+1, &again_a)) continue;
        int diff = first.value - second.value, next = again_a.value - again_b.value;
        if (diff * next <= 0) continue;
        printf("D\t%d\t%d\t%d\t%d\t%d\t%d\t%d", st, depth, first.value, second.value,
               next, first.plies, second.plies);
        fen(&s->b);
        move(a); move(b);
        fen(&first.child); fen(&second.child);
        fen(&first.leaf); fen(&second.leaf);
        puts("");
        kept++;
    }
}

static void fork_event(int site, Event original, SearchResult baseline)
{
    SearchResult changed = run(site, original.id);
    Event *e = &tr.event[site];
    assert(e->id == original.id && e->enter == original.enter &&
           e->parent.move == original.parent.move && e->iteration == original.iteration &&
           e->scout == original.scout && e->alpha == original.alpha && e->beta == original.beta &&
           e->parent.b.hash == original.parent.b.hash && e->parent.b.hash_hi == original.parent.b.hash_hi);
    printf("X\t%d\t%u\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d", site,
           e->id, e->iteration, e->stage, e->parent.depth, e->alpha, e->beta, e->scout,
           original.ret, e->ret, (int)original.end - (int)e->enter, e->end ? (int)(e->end - e->enter) : -1,
           changed.best_move != baseline.best_move, changed.depth);
    move(changed.best_move);
    move(e->parent.move);
    fen(&e->parent.b);
    /* Verify changed sides of the window against private, deeper searches.
     * Parent of lazy q is not the stored child: leave those ungraded. */
    if ((site == NEAR || site == FAR) && e->end &&
        (original.ret > e->alpha) != (e->ret > e->alpha)) {
        for (int d = 1; d <= 2; d++) {
            Board b = e->parent.b;
            private_search(&b, e->parent.depth + d);
            g_ctx.lim.max_nodes = 32768;
            int sc = alphabeta(&b, e->parent.depth + d, -SCORE_INF, SCORE_INF, 0, 0, 0);
            verification += g_ctx.nodes;
            printf("\t%d", g_ctx.stopped ? SCORE_NONE : sc);
        }
    }
    puts("");
}

int main(int argc, char **argv)
{
    board_init_tables();
    assert(tt_init(1536 * 1024));
    assert(argc == 3);
    limit = atoi(argv[1]);
    int mode = atoi(argv[2]);
    unsigned index;
    while (scanf("%u %d %4095[^\n]", &index, &warm, prefix) == 3) {
        sample_seed = 0x1392645u + index;
        retry_seed = mode == 3 ? xorshift(0xc57fc2b1u + index) : 0;
        cost = verification = 0;
        SearchResult r = run(-1, 0);
        printf("R\t%u\t%d\t%u\t%d\t%d\t%u\t%u\t%u\t%u\t%d\t%u\t%u\t%u\t%u",
               index, warm, r.nodes, r.depth, r.score, tr.passes, tr.failed, tr.wasted,
               r.nodes - tr.last, tr.completed != r.best_move, tr.count[0], tr.count[1], tr.count[2], tr.count[3]);
        move(r.best_move);
        puts("");
        if (mode == 3 && tr.failed) {
            static Trace prior;
            prior = tr;
            selected_retry = tr.open_id;
            SearchResult fork = run(-1, 0);
            assert(selected_retry && tr.open_nodes == prior.open_nodes &&
                   tr.open_move == prior.open_move && tr.open_score == prior.open_score &&
                   tr.open_depth == prior.open_depth && tr.open_alpha == prior.open_alpha &&
                   tr.open_beta == prior.open_beta);
            printf("W\t%u\t%u\t%d\t%d\t%d\t%u\t%u\t%d\t%d\t%u",
                   selected_retry, prior.failed, tr.open_depth, tr.open_alpha, tr.open_beta,
                   tr.open_nodes, tr.wasted, fork.depth, fork.score, fork.nodes);
            move(fork.best_move);
            puts("");
            selected_retry = 0;
        } else if (mode == 1 || mode == 2) {
            static Trace original;
            original = tr;
            if (mode == 2) {
                SearchResult same = run(-1, 0);
                assert(r.nodes == same.nodes && r.best_move == same.best_move &&
                       r.score == same.score && r.depth == same.depth && tr.wasted == original.wasted);
                for (int s = 0; s < SITES; s++) {
                    Event e = original.event[s];
                    assert(e.id == tr.event[s].id && e.end == tr.event[s].end &&
                           e.ret == tr.event[s].ret && e.enter == tr.event[s].enter);
                    if (e.end) fork_event(s, e, r);
                    tr = original;
                }
            }
            examples();
        }
        printf("C\t%llu\t%llu\n", (unsigned long long)cost, (unsigned long long)verification);
        fflush(stdout);
    }
    tt_free();
}
