/* Keep the release's evaluation table on H for lookup and replacement.
 * A sidecar supplies the alternate score only to selected readers. */
typedef struct {
    uint64_t key;
    int16_t h, s;
    uint8_t q, seen, purchased, valid;
} Pair;
static Pair role_cache[EVAL_TT_SIZE];
static struct {
    unsigned mask, reads[4], unique[4], new_scores, prepared, paid, alias, clock, emergency;
} role;

/* Optional, for cross-role-only host experiments. An exact copy of the
 * writer's evaluator input lets the grader wait for an actual reader. */
typedef struct {
    uint8_t squares[128], side, castle, ep, halfmove;
} SavedInput;
static SavedInput *waiting;
static int cross;
static int cross_read(const Board *, Pair *, int, bool);

/* Host-only memoization between treatments of one position. Compare the
 * board and metadata explicitly. No lookup affects measured search work. */
typedef struct {
    uint64_t key;
    uint8_t squares[128], side, rights, ep;
    int score;
} Memo;
static Memo *memo;
enum { MEMO_N = 1 << 17 };

static int once(const Board *b) {
    uint64_t key = key_of(b);
    Memo *m = &memo[shuffle_key(key) & (MEMO_N-1)];
    if (m->key != key || m->side != b->side || m->rights != b->castle || m->ep != b->ep_sq ||
        memcmp(m->squares, b->sq, 128)) {
        m->key = key;
        m->side = b->side;
        m->rights = b->castle;
        m->ep = b->ep_sq;
        memcpy(m->squares, b->sq, 128);
        m->score = teacher(b);
    }
    return m->score;
}

static void score_written(const Board *b, int h) {
    Pair *e = &role_cache[b->hash & EVAL_TT_MASK];
    *e = (Pair){.key = key_of(b), .h = h, .s = h, .valid = buyer.request.valid, .q = buyer.request.q};
    if (!e->valid) { ++role.emergency; return; }
    ++role.new_scores;
    if (cross) return;
    if (role.mask & (3u << (2*e->q))) {
        /* Establish the score at production. The number a deployable
         * policy needs is priced separately when it first uses it. */
        if (waiting && (q_policy || !(role.mask & (1u << (3*e->q))))) {
            SavedInput *s = &waiting[b->hash & EVAL_TT_MASK];
            memcpy(s->squares, b->sq, sizeof s->squares);
            s->side = b->side;
            s->castle = b->castle;
            s->ep = b->ep_sq;
            s->halfmove = b->halfmove;
        } else e->s = (int16_t)once(b);
        ++role.prepared;
    }
}

static int score_read(const Board *b, int raw, bool q) {
    if (b->npcount[0] + b->npcount[1] == 2 && b->pwcount[0] + b->pwcount[1] == 1) return raw;
    if (!b->pwcount[0] && !b->pwcount[1] && b->phase <= 6) {
        Score value;
        if (eval_pawnless_endgame(b, &value)) return raw;
    }
    Pair *e = &role_cache[b->hash & EVAL_TT_MASK];
    if (!e->valid) return raw;
    assert(e->h == raw);
    uint64_t diff = e->key ^ key_of(b);
    if (diff & UINT64_C(0x0000ffffffffffff)) ++role.alias;
    else if (diff) ++role.clock;
    unsigned kind = 2*e->q + q;
    unsigned bit = 1u << kind;
    ++role.reads[kind];
    if (!(e->seen & bit)) ++role.unique[kind];
    e->seen |= bit;
    if (cross) return cross_read(b,e,raw,q);
    if (!(role.mask & bit)) return raw;
    if (!e->purchased) {
        ++role.paid;
        if (waiting && (q_policy || !(role.mask & (1u << (3*e->q))))) {
            const SavedInput *s = &waiting[b->hash & EVAL_TT_MASK];
            Board copy = *b;
            memcpy(copy.sq, s->squares, sizeof s->squares);
            copy.side = s->side;
            copy.castle = s->castle;
            copy.ep_sq = s->ep;
            copy.halfmove = s->halfmove;
            /* Only the FEN is read; no move generation from the copy. */
            e->s = (int16_t)teacher(&copy);
        }
    }
    e->purchased = 1;
    return e->s;
}

static void roles_turn(Board *b, unsigned cap) {
    if (!memo) memo = calloc(MEMO_N, sizeof(*memo));
    if (!memo) abort();
    memset(memo, 0, MEMO_N * sizeof(*memo));
    mixing = true;
    printf("{");
    for (int mask = 0; mask < 16; ++mask) {
        memset(&role, 0, sizeof role);
        role.mask = mask;
        Result r = cold(b, cap);
        printf("%s\"r%d\":[", mask ? "," : "", mask);
        print_mv(r.move);
        printf(",%d,%d,%u,%u,%u,%u,%u,%u,%u", r.score, r.depth, (unsigned)r.nodes, role.new_scores,
               role.paid, role.prepared, role.alias, role.clock, role.emergency);
        for (int j = 0; j < 4; ++j) printf(",%u", role.reads[j]);
        for (int j = 0; j < 4; ++j) printf(",%u", role.unique[j]);
        printf("]");
        assert(role.new_scores == role.unique[0] + role.unique[3]);
        assert(role.paid <= role.prepared && role.prepared <= role.new_scores);
    }
    mixing = false;
    printf("}\n");
    fflush(stdout);
}
