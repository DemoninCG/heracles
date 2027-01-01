/* Reopen only overlapping intervals. The exact replacement values in `z`
 * are an oracle for assertions and never enter resolve(). */
typedef struct { int calls, new_nodes, new_stops, queried; } Cost;

static int resolve(int i, int a, int b, const Ranking *edits, Cost *cost, int reuse) {
    ++cost->calls;
    int fresh = t[i].stamp != generation;
    cost->new_nodes += fresh;
    if (p[i].kind <= STATIC_PAIR) {
        cost->new_stops += fresh && p[i].kind == STATIC_PAIR;
        cost->queried += p[i].kind == STATIC_PAIR;
        return p[i].score[1][contains(edits, i) ? S : H];
    }
    if (reuse && !fresh) {
        if (t[i].repaired_low == t[i].repaired_high || t[i].repaired_low >= b)
            return t[i].repaired_low;
        if (t[i].repaired_high <= a) return t[i].repaired_high;
    }
    int up = p[i].kind == MAX_NODE;
    int best = up ? -SCORE_INF : SCORE_INF;
    for (int j = t[i].first; j != NO; j = t[j].next) {
        int value = resolve(j, a, b, edits, cost, reuse);
        if (better(i, value, best)) best = value;
        if (up) a = maximum(a, best);
        else b = minimum(b, best);
        if (a >= b) break;
    }
    return best;
}

/* Bottom-up profile of small spans. Each group is indexed by the lower
 * endpoint's distance from the node's return, between 0 and D. */
typedef struct { int n, high[TOP]; } Bin;
typedef struct { int peak, checks, inserts, live, highwater; } Memory;

static void retain(Bin *bin, int high, Memory *m) {
    if (bin->n == TOP && bin->high[TOP-1] <= high) return;
    ++m->inserts;
    int k = bin->n < TOP ? bin->n++ : TOP-1;
    while (k && bin->high[k-1] > high) {
        bin->high[k] = bin->high[k-1];
        --k;
    }
    bin->high[k] = high;
}

static int merge_bins(int from, Bin *src, int v, Bin *out, int d, Memory *m) {
    int n = 0;
    for (int k = 0; k <= d; ++k) {
        int low = minimum(v, from-k);
        for (int s = 0; s < src[k].n; ++s) {
            ++m->checks;
            int high = maximum(v, src[k].high[s]);
            if (high-low > d) continue;
            Bin *dst = &out[v-low];
            int old = dst->n;
            retain(dst, high, m);
            n += dst->n - old;
        }
    }
    return n;
}

/* Replay only the visited children in original order. The provisional
 * best at insertion lies between a child's return and its parent's final
 * return. Add it immediately and rebase when a better child appears. */
static int profile(int i, int d, Bin *out, Memory *m) {
    memset(out, 0, (d+1)*sizeof(*out));
    if (p[i].kind == FIXED) return 0;
    if (p[i].kind == STATIC_PAIR) {
        retain(out, t[i].reported, m);
        return 1;
    }
    Bin bins[65], old[65];
    int n = 0, v = p[i].kind == MAX_NODE ? -SCORE_INF : SCORE_INF;
    for (int j = t[i].first; j != NO && t[j].stamp == generation; j = t[j].next) {
        m->live += n;
        int count = profile(j, d, bins, m);
        m->highwater = maximum(m->highwater, m->live + count);
        m->live -= n;
        if (better(i, t[j].reported, v)) {
            if (n) {
                memcpy(old, out, (d+1)*sizeof(*out));
                memset(out, 0, (d+1)*sizeof(*out));
                n = merge_bins(v, old, t[j].reported, out, d, m);
            }
            v = t[j].reported;
        }
        n += merge_bins(t[j].reported, bins, v, out, d, m);
        m->peak = maximum(m->peak, n);
        m->highwater = maximum(m->highwater, m->live + n);
    }
    assert(v == t[i].reported);
    assert(n <= (d+1)*TOP);
    return n;
}

static void check_profile(int root, int d, const Stats *stats, Memory *memory) {
    if (d < 0) return;
    Bin result[65];
    profile(root, d, result, memory);
    Ranking best = {0};
    int count = 0;
    for (int k = 0; k <= d; ++k)
        for (int i = 0; i < result[k].n; ++i)
            offer(&best, count++, result[k].high[i] - t[root].reported + k);
    assert(best.n == minimum(stats->hits, TOP));
    for (int k = 0; k < best.n; ++k) assert(best.width[k] == stats->all.width[k]);
}

typedef struct { int low, high, resolved; Cost cost; } Initial;
static Initial first_arm[8];

static int sign_of(int d) { return (d > 0) - (d < 0); }

static void repair_test(int root, unsigned k, Edited z, const Stats *s) {
    Cost resume = {0}, fresh = {0}, compare = {0};
    int a = resolve(root, -SCORE_INF, SCORE_INF, &s->after, &resume, 1);
    int b = resolve(root, -SCORE_INF, SCORE_INF, &s->after, &fresh, 0);
    assert(a == z.full && b == z.full);
    int mode = 0;
    if (!root) {
        first_arm[k] = (Initial){z.low, z.high, a, resume};
    } else {
        Initial x = first_arm[k];
        int relation;
        if (z.high < x.low) relation = -1;
        else if (z.low > x.high) relation = 1;
        else {
            compare = x.cost;
            mode = 1;
            int r = resolve(root, x.resolved-1, x.resolved+1, &s->after, &compare, 1);
            relation = sign_of(r - x.resolved);
        }
        assert(relation == sign_of(z.full - x.resolved));
    }
    Memory m = {0};
    check_profile(root, widths[k], s, &m);
    printf("%s[%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d]",
           k ? "," : "", widths[k], s->visited, s->paid, z.full, z.traced,
           resume.calls, resume.new_nodes, resume.new_stops, fresh.calls, fresh.queried,
           mode, compare.calls, compare.new_stops, m.peak, m.checks, m.highwater);
}
