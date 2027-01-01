static int priority(Request r, int h) {
    int gap = largest(0, largest(r.a-h, h-r.b));
    int oriented = orient(h, r.ply);
    Competition p = buyer.prior[r.ply];
    int spread = largest(p.low, oriented) - smallest(p.high, oriented);
    switch (buyer.rule) {
        case TIMING: return 0;
        case WINDOW: return gap;
        case PREFIX: return spread;
        case BOTH: return largest(gap, spread);
        case ROOT_TWO:
            if (r.ply && (path[0].move == buyer.incumbent || path[0].move == buyer.rival))
                return abs(oriented - buyer.previous);
            return SCORE_INF;
        case OPEN: return r.b-r.a > 1 ? 0 : SCORE_INF;
        default: abort();
    }
}

static int buy(const Board *b, int h) {
    const Request r = buyer.request;
    if (!r.valid) return h; /* forced move or emergency ply limit */
    ++buyer.calls;
    if (buyer.rule < MAIN_ONLY) {
        int block = (turn.nodes-1) / buyer.block;
        if (block == buyer.used) return h;
        int offset = (turn.nodes-1) % buyer.block;
        int start = shuffle_key(buyer.seed + block) % (buyer.block/4u);
        if (offset < start) return h;
        int stage = 8 * offset / buyer.block;
        int limit = stage < 4 ? 2 : stage < 6 ? 12 : stage < 7 ? 40 : SCORE_INF;
        int gap = priority(r, h);
        if (stage != 7 && gap > limit) return h;
        buyer.weak += gap > 12;
        buyer.fallbacks += stage == 7;
        buyer.used = block;
    } else if ((buyer.rule == MAIN_ONLY && r.q) || (buyer.rule == Q_ONLY && !r.q)) return h;

    ++buyer.purchases;
    buyer.main += !r.q;
    buyer.open += (r.b-r.a > 1);
    int v = buyer.placebo ? h : teacher(b);
    if (buyer.limit) v = h + clamp(v-h, -buyer.limit, buyer.limit);
    buyer.changed += v != h;
    return v;
}

static void run_buyer(Board *b, unsigned cap, int mode, int slots, int clip, Result base, bool zero) {
    buyer = (Buyer){.rule = mode, .limit = clip, .block = slots ? (int)cap/slots : 0, .used = -1,
                    .seed = b->hash, .placebo = zero, .prior = {{-SCORE_INF, SCORE_INF}}};
    if (slots) assert(cap % slots == 0 && buyer.block >= 8);
    buying = true;
    Result r = cold(b, cap);
    buying = false;
    if (zero) assert(same(r, base));
    printf(",\"%s", zero ? "zero" : policies[mode]);
    if (slots) printf("%d", slots);
    if (clip) printf("c%d", clip);
    printf("\":[");
    print_mv(r.move);
    assert(!slots || buyer.purchases <= slots);
    printf(",%d,%d,%u,%d,%d,%d,%d,%d,%d,%d]", r.score, r.depth, (unsigned)r.nodes,
           buyer.calls, buyer.purchases, buyer.main, buyer.open, buyer.changed, buyer.weak, buyer.fallbacks);
}

static void active_turn(Board *board, unsigned cap) {
    Result h = cold(board, cap);
    printf("{\"H\":"); output(h);
    printf(",\"twice\":"); output(cold(board, 2*cap));
    run_buyer(board, cap, BOTH, 64, 0, h, true);
    for (int k = MAIN_ONLY; k <= EVERY; ++k) run_buyer(board, cap, k, 0, 0, h, false);
    for (int k = TIMING; k <= OPEN; ++k) {
        run_buyer(board, cap, k, 8, 0, h, false);
        run_buyer(board, cap, k, 64, 0, h, false);
        run_buyer(board, cap, k, 256, 0, h, false);
        run_buyer(board, cap, k, 64, 24, h, false);
    }
    printf("}\n");
    fflush(stdout);
}
