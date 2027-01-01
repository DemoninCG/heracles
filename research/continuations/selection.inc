/* Rank static occurrences using only H. Reveal S only after the ranking.
 * The tree is already materialized: this measures information, not speed. */
enum { LIMIT = 64, REPEATS = 16 };
enum { RANDOM, DISTANCE, RADIUS };
typedef struct { int index, distance, radius; } Offer;

typedef struct {
    int *parent, *value;
    Offer *offers;
    int n, root;
} Trial;

/* On the way down, keep the strongest alternative to the selected child
 * at each ancestor. Two extrema suffice, including ties. */
static void prepare(Trial *t, int i, int l, int u) {
    int h = t->value[i] = p[i].score[1][H];
    if (p[i].kind == FIXED) return;
    if (p[i].kind == STATIC_PAIR) {
        int width = (h > l ? h : l) - (h < u ? h : u);
        t->offers[t->n++] = (Offer){i, abs(h - t->value[t->root]), width};
        return;
    }
    int high = p[i].kind == MAX_NODE;
    int first = high ? -SCORE_INF : SCORE_INF, second = first, leader = -1;
    EACH(i, j) {
        int x = p[j].score[1][H];
        if (better(i, x, first)) {
            second = first;
            first = x;
            leader = j;
        } else if (better(i, x, second)) second = x;
    }
    assert(first == h);
    EACH(i, j) {
        int other = j == leader ? second : first;
        t->parent[j] = i;
        prepare(t, j, high && l < other ? other : l, !high && u > other ? other : u);
    }
}

static void substitute(Trial *t, int i, int e) {
    t->value[i] = p[i].score[1][e];
    while (i != t->root) {
        i = t->parent[i];
        int x = t->value[i+1];
        EACH(i, j) if (better(i, t->value[j], x)) x = t->value[j];
        if (x == t->value[i]) return;
        t->value[i] = x;
    }
}

static unsigned next_random(uint32_t *s) {
    *s ^= *s << 13;
    *s ^= *s >> 17;
    *s ^= *s << 5;
    return *s;
}

static int order(const Trial *t, int rule, int *indices) {
    int key[LIMIT], n = 0;
    for (int j = 0; j < t->n; ++j) {
        Offer q = t->offers[j];
        int k = rule == RADIUS ? q.radius : rule == DISTANCE ? q.distance : 0;
        if (n == LIMIT && k >= key[LIMIT-1]) continue;
        int pos = n < LIMIT ? n++ : LIMIT - 1;
        while (pos && key[pos-1] > k) {
            key[pos] = key[pos-1];
            indices[pos] = indices[pos-1];
            --pos;
        }
        key[pos] = k;
        indices[pos] = q.index;
        if (rule == RANDOM && n == LIMIT) break;
    }
    return n;
}

static void selection(int i, uint32_t seed) {
    Trial t = {.root = i};
    t.parent = malloc(used * sizeof(int));
    t.value = malloc(used * sizeof(int));
    t.offers = malloc((p[i].end - i) * sizeof(Offer));
    assert(t.parent && t.value && t.offers);
    prepare(&t, i, -SCORE_INF, SCORE_INF);
    assert(t.n == slots(i));
    printf(",\"chosen\":[");
    for (int rep = 0; rep < REPEATS; ++rep) {
        for (int j = t.n; j > 1; --j) {
            uint32_t bound = (uint32_t)j;
            uint32_t x;
            do x = next_random(&seed); while (x < (0u - bound) % bound);
            int k = (int)(x % bound);
            Offer q = t.offers[j-1];
            t.offers[j-1] = t.offers[k];
            t.offers[k] = q;
        }
        printf("%s[", rep ? "," : "");
        for (int rule = RANDOM; rule <= RADIUS; ++rule) {
            int indices[LIMIT], n = order(&t, rule, indices), count = 0;
            printf("%s[", rule == RANDOM ? "" : ",");
            for (int budget = 1; budget <= LIMIT; budget *= 4) {
                while (count < budget && count < n) substitute(&t, indices[count++], S);
                printf("%s%d", budget == 1 ? "" : ",", t.value[i]);
            }
            if (n == t.n) assert(t.value[i] == p[i].score[1][S]);
            while (count) substitute(&t, indices[--count], H);
            assert(t.value[i] == p[i].score[1][H]);
            printf("]");
        }
        printf("]");
    }
    printf("]");
    free(t.parent);
    free(t.value);
    free(t.offers);
}
