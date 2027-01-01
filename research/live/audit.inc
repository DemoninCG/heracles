/* Measure revisitation without changing the search. Also test the top one
 * occurrence of each ranking at the exact time it was originally used. */
enum { Q_USED, MAIN_USED, TT_REPLIED, OTHER_VISIT, CLOCK_ONLY, ABSENT, REASONS };

static int recognize(const Call *c) {
    if (c->eligible) return Q_USED;
    if (c->main_eval) return MAIN_USED;
    if (c->tt_cut) return TT_REPLIED;
    return OTHER_VISIT;
}

static void classify(unsigned from, unsigned to, unsigned slots) {
    /* Group different rule-50 clocks in the same open-addressed chain.
     * Record the first applicable category in the enum above per key. */
    int status[MAX_BUY], map[TABLE] = {0};
    const uint64_t low = UINT64_C(0x0000ffffffffffff);
    for (unsigned j = 0; j < slots; ++j) {
        unsigned i = shuffle_key(patch.target[j].key & low) & (TABLE-1);
        while (map[i]) i = (i+1) & (TABLE-1);
        map[i] = (int)j + 1;
        status[j] = ABSENT;
    }
    for (unsigned j = from; j < to; ++j) {
        const Call *c = &calls[j];
        unsigned i = shuffle_key(c->key & low) & (TABLE-1);
        while (map[i]) {
            int k = map[i]-1;
            uint64_t d = patch.target[k].key ^ c->key;
            if (!(d & low))
                status[k] = smallest(status[k], d ? CLOCK_ONLY : recognize(c));
            i = (i+1) & (TABLE-1);
        }
    }
    int data[REASONS] = {0};
    for (unsigned j = 0; j < slots; ++j) ++data[status[j]];
    printf("[");
    for (int i = 0; i < REASONS; ++i) printf("%s%d", i ? "," : "", data[i]);
    printf("]");
}

static void audit_turn(Board *board, unsigned cap) {
    last = (Attempt){0};
    patch = (Overlay){0};
    tracking = 1;
    freeze_at = cap;
    Result x = cold(board, 2*cap);
    tracking = 0;
    freeze_at = 0;
    rank_stops();
    printf("{\"twice\":"); output(x);
    printf(",\"meta\":{\"end\":%u,\"previous\":%d", last.end, last.previous);
    for (int r = 0; r < RULES; ++r) {
        install(r, 64, 0, true);
        printf(",\"%s\":[", names[r]);
        for (unsigned k = 8; k <= 64; k *= 8) {
            unsigned n = k < patch.count ? k : patch.count;
            if (k > 8) printf(",");
            classify(last.end+1, x.nodes, n);
            printf(",");
            classify(cap, x.nodes, n);
        }
        printf(",[");
        for (unsigned k = 0, z = 0; k < last.n && z < 8; ++k) {
            const Site *s = &last.sites[k];
            if (patch.map[cell(s->key)] != z+1) continue;
            const Call *c = &calls[s->node];
            printf("%s[%u,%d,%d,%d,%d,%d,%d,%d,%d]", z ? "," : "", s->node,
                   c->ply, c->b-c->a, c->cached, s->priority[RANGE], s->priority[LOWER],
                   s->priority[ENTRY], s->priority[DISTANCE], abs(c->h-last.previous));
            ++z;
        }
        printf("]]");
    }
    printf("}");
    patch = (Overlay){0};
    for (int r = 0; r < RULES; ++r) {
        if (last.n) {
            rule = r;
            qsort(last.sites, last.n, sizeof(Site), compare_sites);
            single_node = last.sites[0].node;
        }
        for (int d = 0; d < 3; ++d) {
            delta_cp = (d-1)*48;
            single_hits = 0;
            printf(",\"%s%s\":", names[r], d == 0 ? "Minus" : d == 1 ? "Teach" : "Plus");
            output(cold(board, cap));
            assert(single_hits == (single_node != 0));
        }
        single_node = 0;
    }
    printf("}\n");
    fflush(stdout);
    free(last.sites);
}
