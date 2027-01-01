/* Sample true cache lifetimes from H. All labels are side observations:
 * H alone determines the moves, windows and termination. */
typedef struct { int16_t x[24]; uint8_t q[224]; } Observation;
_Static_assert(sizeof(Observation) == 272, "record layout");
enum Field {
    ID, NODE, PLY, DEPTH, ITER, PHASE, SIDE, MAT, HCP, SCP, HMIRROR, SMIRROR,
    A0, B0, SOURCE_Q, AUX, MAIN_READS, Q_READS, Q_GAP, Q_RANGE,
    M_GAP, M_RANGE, CUTOFF_Q, EXACT_Q
};
static Observation *sample;
static unsigned *producer, *credit;
static int sample_id, n_sample, n_neural;
static unsigned sample_seed;

static uint8_t clip128(int n) { return (uint8_t)clamp(n >> 2, 0, 127); }

static void sample_write(const Board *b, int h) {
    unsigned slot = b->hash & EVAL_TT_MASK;
    producer[slot] = 0;
    if (!buyer.request.valid) return;
    ++n_neural;
    if ((shuffle_key(((uint64_t)sample_seed << 32) + n_neural) & 7) != 0) return;
    assert(b->acc && !b->acc->dirty_w && !b->acc->dirty_b);
    assert(!in_check(b, WHITE) && !in_check(b, BLACK));
    assert(active && n_sample+1 < (int)room);
    producer[slot] = ++n_sample;
    Observation *s = &sample[n_sample];
    *s = (Observation){0};
    int16_t *x = s->x;
    x[ID] = sample_id;
    x[NODE] = turn.nodes;
    x[PLY] = buyer.request.ply;
    x[DEPTH] = calls[active].depth;
    x[ITER] = turn.iteration;
    x[PHASE] = b->phase;
    x[SIDE] = b->side;
    x[MAT] = material(b);
    x[HCP] = h;
    x[SCP] = teacher(b);
    Board alt = *b;
    alt.side ^= 1;
    alt.ep_sq = SQ_NONE;
    /* Raw scores only. The alternate position never enters either cache. */
    x[HMIRROR] = nnue_eval_board(&alt);
    x[SMIRROR] = teacher(&alt);
    x[A0] = buyer.request.a;
    x[B0] = buyer.request.b;
    x[SOURCE_Q] = buyer.request.q;
    x[AUX] = calls[active].auxiliary;
    x[M_GAP] = x[Q_GAP] = x[M_RANGE] = x[Q_RANGE] = 32767;
    for (int side = 0; side < 2; ++side) {
        const int32_t *packed = (side ^ b->side) ? b->acc->b : b->acc->w;
        for (int i = 0; i < 56; ++i) {
            uint32_t v = (uint32_t)packed[i];
            s->q[112*side+2*i] = clip128((int16_t)v);
            s->q[112*side+2*i+1] = clip128((int16_t)((v+32768u)>>16));
        }
    }
}

static void sample_read(const Board *b, int raw, bool q) {
    if (b->npcount[0] + b->npcount[1] == 2 && b->pwcount[0] + b->pwcount[1] == 1) return;
    if (!b->pwcount[0] && !b->pwcount[1] && b->phase <= 6) {
        Score value;
        if (eval_pawnless_endgame(b, &value)) return;
    }
    unsigned k = producer[b->hash & EVAL_TT_MASK];
    if (!k) return;
    assert(active && calls[active].q == q && sample[k].x[HCP] == raw);
    credit[active] = k;
    ++sample[k].x[q ? Q_READS : MAIN_READS];
}

static void attribute(unsigned cap, unsigned n) {
    calls[0].path = (Span){-SCORE_INF, SCORE_INF, -SCORE_INF, SCORE_INF, -SCORE_INF, SCORE_INF};
    unsigned end = 0;
    for (unsigned j = 1; j <= n; ++j) {
        Call *c = &calls[j];
        if (!c->parent) end = c->end;
        if (end >= cap) continue; /* unfinished root call */
        c->path = calls[c->parent].path;
        extend(&c->path, c->v, c->v > c->a, c->v < c->b);
        if (!credit[j] || c->auxiliary) continue;
        int16_t *x = sample[credit[j]].x;
        int h = orient(x[HCP], c->ply);
        int gap = largest(0, largest(c->a-h, h-c->b));
        int width = largest(c->path.top,h) - smallest(c->path.bottom,h);
        int g = c->q ? Q_GAP : M_GAP, w = c->q ? Q_RANGE : M_RANGE;
        x[g] = (int16_t)smallest(x[g], gap);
        x[w] = (int16_t)smallest(x[w], width);
        if (c->q && c->v == h) {
            x[CUTOFF_Q] += (c->ply & 1) ? h <= c->a : h >= c->b;
            x[EXACT_Q] += c->a < h && h < c->b;
        }
    }
}

static int collect_data(const char *net, const char *budget, const char *dest) {
    unsigned cap = (unsigned)strtoul(budget, NULL, 10);
    if (cap < 64 || cap >= 32768 || cap % 64 || !tt_init(1u<<20)) return 2;
    open_teacher(net);
    FILE *out = fopen(dest, "wb");
    if (!out) return 2;
    room = cap+1;
    calls = calloc(room, sizeof(Call));
    sample = calloc(room, sizeof(Observation));
    credit = calloc(room, sizeof(unsigned));
    producer = calloc(EVAL_TT_SIZE, sizeof(unsigned));
    if (!calls || !sample || !credit || !producer) return 2;
    Board board;
    char input[8192];
    while (fgets(input, sizeof input, stdin)) {
        char *text = strchr(input, '\t');
        if (!text) return 2;
        *text++ = 0;
        sample_id = atoi(input);
        assert(0 <= sample_id && sample_id < 32768);
        load(&board, text);
        sample_seed = board.hash ^ 20261227u;
        memset(credit, 0, room*sizeof(unsigned));
        memset(producer, 0, EVAL_TT_SIZE*sizeof(unsigned));
        n_sample = n_neural = 0;
        last = (Attempt){0};
        collecting = true;
        tracking = 1;
        Result r = cold(&board, cap);
        collecting = false;
        tracking = 0;
        attribute(cap, r.nodes);
        Result clean = cold(&board, cap);
        assert(same(r, clean));
        for (int i = 1; i <= n_sample; ++i)
            assert(sample[i].x[MAIN_READS] + sample[i].x[Q_READS] > 0);
        if (fwrite(sample+1, sizeof(Observation), n_sample, out) != (size_t)n_sample) return 2;
        printf("%d %u %d %d %d %d\n", sample_id, (unsigned)r.nodes, n_neural, n_sample, r.depth, r.score);
    }
    if (fclose(out)) return 2;
    return ferror(stdin) || ferror(stdout);
}
