/* Injected in a private build of continuations/observe.c after the finite
 * game is built. Only H, the input window and the order enter walk(). */
enum { TOP = 4, NO = -1 };
static const int widths[] = {-1, 0, 2, 4, 8, 16, 32, 64};
typedef struct {
    int first, next, last, stamp;
    int reported, low, high, entry_width;
    int true_width;
    int repaired_low, repaired_high;
} Info;
static Info *t;
static int generation;

typedef struct {
    int n, id[TOP], width[TOP];
} Ranking;

static int maximum(int a, int b) { return a > b ? a : b; }
static int minimum(int a, int b) { return a < b ? a : b; }
static int hscore(int i) { return p[i].score[1][H]; }

static void offer(Ranking *ranking, int i, int width) {
    /* Traversal-independent occurrence ID breaks ties. */
    int k = ranking->n;
    while (k && (width < ranking->width[k-1] ||
                 (width == ranking->width[k-1] && i < ranking->id[k-1]))) {
        if (k < TOP) {
            ranking->width[k] = ranking->width[k-1];
            ranking->id[k] = ranking->id[k-1];
        }
        --k;
    }
    if (k < TOP) {
        ranking->width[k] = width;
        ranking->id[k] = i;
        if (ranking->n < TOP) ++ranking->n;
    }
}

static int contains(const Ranking *list, int i) {
    for (int j = 0; j < list->n; ++j)
        if (list->id[j] == i) return 1;
    return 0;
}

static int overlap(const Ranking *a, const Ranking *b) {
    int n = 0;
    for (int j = 0; j < a->n; ++j) n += contains(b, a->id[j]);
    return n;
}

/* 0 generation, 1 by H pilot work where available, 2 omniscient order. */
static void order_tree(int root, int mode) {
    for (int i = root; i < p[root].end; ++i) {
        t[i].first = NO;
        EACH(i, j) {
            int *ptr = &t[i].first;
            while (*ptr != NO) {
                if ((mode == 1 && p[j].work[H] > p[*ptr].work[H]) ||
                    (mode == 2 && better(i, hscore(j), hscore(*ptr)))) break;
                ptr = &t[*ptr].next;
            }
            t[j].next = *ptr;
            *ptr = j;
        }
    }
}

static int walk(int i, int a, int b, int d) {
    assert(a-b <= d);
    t[i].stamp = generation;
    t[i].last = NO;
    int v;
    if (p[i].kind <= STATIC_PAIR) {
        v = hscore(i);
        t[i].entry_width = maximum(a, v) - minimum(b, v);
        t[i].low = t[i].high = v;
    } else {
        int lo = a, hi = b;
        int up = p[i].kind == MAX_NODE;
        v = up ? -SCORE_INF : SCORE_INF;
        for (int j = t[i].first; j != NO; j = t[j].next) {
            int child = walk(j, lo, hi, d);
            if (better(i, child, v)) v = child;
            if (up) lo = maximum(lo, v);
            else hi = minimum(hi, v);
            t[i].last = j;
            if (lo-hi > d) break;
        }
        t[i].low = v < a-d ? -SCORE_INF : v;
        t[i].high = v > b+d ? SCORE_INF : v;
    }
    t[i].reported = v;
    return v;
}

typedef struct {
    Ranking all, seen, before, after, lower;
    int hits, paid, visited, cuts, ambiguous, sharp, lower_diff, full_nodes;
} Stats;

typedef struct {
    int min_true, max_true, min_return, max_return;
    int max_low, min_high, min_low, max_high;
} Span;

static void paths(int i, Span s, int d, Stats *stats) {
    int visible = t[i].stamp == generation;
    ++stats->full_nodes;
    s.min_true = minimum(s.min_true, hscore(i));
    s.max_true = maximum(s.max_true, hscore(i));
    if (visible) {
        ++stats->visited;
        if (t[i].last != NO && t[t[i].last].next != NO) ++stats->cuts;
        assert(t[i].low <= hscore(i) && hscore(i) <= t[i].high);
        s.min_return = minimum(s.min_return, t[i].reported);
        s.max_return = maximum(s.max_return, t[i].reported);
        s.max_low = maximum(s.max_low, t[i].low);
        s.min_high = minimum(s.min_high, t[i].high);
        s.min_low = minimum(s.min_low, t[i].low);
        s.max_high = maximum(s.max_high, t[i].high);
    }
    if (p[i].kind == STATIC_PAIR) {
        int w = t[i].true_width = s.max_true-s.min_true;
        offer(&stats->all, i, w);
        if (w <= d) {
            ++stats->hits;
            assert(visible);
        }
        if (visible) {
            ++stats->paid;
            int lower = maximum(0, s.max_low-s.min_high), upper = s.max_high-s.min_low;
            int reported = s.max_return-s.min_return;
            assert(lower <= w && w <= upper);
            assert(t[i].entry_width <= w);
            if (reported <= d || w <= d) assert(w == reported);
            stats->ambiguous += upper != lower;
            stats->sharp += reported == w;
            stats->lower_diff += lower != reported;
            offer(&stats->seen, i, w);
            offer(&stats->before, i, t[i].entry_width);
            offer(&stats->after, i, reported);
            offer(&stats->lower, i, lower);
        }
    }
    EACH(i, j) paths(j, s, d, stats);
}

/* Re-evaluate the full game and the surviving tree after edits.
 * `paid` only names visited stops; hidden branches retain H. The last
 * two terms allow each pruned alternative any score in [-INF,+INF]. */
typedef struct {
    int full, traced, low, high, clipped, short_clipped;
} Edited;

static Edited edits(int i, int d, const Ranking *paid) {
    int visible = t[i].stamp == generation;
    if (p[i].kind <= STATIC_PAIR) {
        int h = hscore(i), teacher = p[i].score[1][S];
        int x = visible && contains(paid, i) ? teacher : h;
        int delta = maximum(d, 0);
        int clipped = clamp(teacher, h-delta/2, h+delta-delta/2);
        return (Edited){x, x, x, x, clipped, clipped};
    }
    int up = p[i].kind == MAX_NODE;
    int start = up ? -SCORE_INF : SCORE_INF;
    Edited v = {start, start, start, start, start, start};
    EACH(i, j) {
        Edited c = edits(j, d, paid);
        if (better(i, c.full, v.full)) v.full = c.full;
        if (better(i, c.clipped, v.clipped)) v.clipped = c.clipped;
        if (!visible) continue;
        if (t[j].stamp != generation) {
            if (up) v.high = SCORE_INF;
            else v.low = -SCORE_INF;
            continue;
        }
        if (better(i, c.traced, v.traced)) v.traced = c.traced;
        if (better(i, c.low, v.low)) v.low = c.low;
        if (better(i, c.high, v.high)) v.high = c.high;
        if (better(i, c.short_clipped, v.short_clipped)) v.short_clipped = c.short_clipped;
    }
    if (visible) {
        assert(v.low <= v.full && v.full <= v.high);
        t[i].repaired_low = v.low;
        t[i].repaired_high = v.high;
    }
    return v;
}

#ifdef REPAIR
#include "repair.inc"
#endif

static void emit(int root, Board *b) {
    /* This replaces only the output stage of the original observer. */
    pilot_root = root;
    if (p[root].kind != FIXED) {
        new_game();
        choose_move(b, PILOT, 0, NULL);
    }
    free(t);
    t = calloc(used, sizeof(Info));
    if (!t) abort();
    printf("{\"hs\":[%d,%d],\"slots\":%d,\"rows\":[", hscore(root), p[root].score[1][S], slots(root));
#ifdef REPAIR
    for (int mode = 1; mode < 2; ++mode) {
#else
    for (int mode = 0; mode < 3; ++mode) {
#endif
        order_tree(root, mode);
        for (unsigned k = 0; k < sizeof(widths)/sizeof(widths[0]); ++k) {
            int d = widths[k];
            ++generation;
            int score = walk(root, -SCORE_INF, SCORE_INF, d);
            assert(score == hscore(root));
            Stats st = {0};
            Span initial = {SCORE_INF, -SCORE_INF, SCORE_INF, -SCORE_INF,
                            -SCORE_INF, SCORE_INF, SCORE_INF, -SCORE_INF};
            paths(root, initial, d, &st);
            Edited z = edits(root, d, &st.after);
            assert(z.clipped == z.short_clipped);
            if (d >= 0 && st.hits >= TOP) assert(overlap(&st.all, &st.after) == TOP);
#ifdef REPAIR
            repair_test(root, k, z, &st);
#else
            printf("%s[%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d]",
                mode || k ? "," : "", mode, d, st.full_nodes, st.visited, st.cuts,
                st.paid, st.hits, st.ambiguous, st.sharp, st.lower_diff, st.all.n,
                overlap(&st.all, &st.seen), overlap(&st.all, &st.before),
                overlap(&st.all, &st.after), overlap(&st.all, &st.lower),
                z.full, z.traced, z.low, z.high);
#endif
        }
    }
    printf("]}");
}
