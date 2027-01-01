/* Compare two decisions through one public defense. `choose_move` resets
 * the stack and NNUE root, so only the caches, TT age and history persist. */
typedef struct {
    TTBucket table[(1u << 20)/sizeof(TTBucket)];
    EvalEntry evaluation[EVAL_TT_SIZE];
    unsigned char history[sizeof memory];
    uint8_t age;
} State;

static void save_state(State *s) {
    assert(g_nbuckets == sizeof(s->table)/sizeof(*s->table));
    memcpy(s->table, g_tt, sizeof s->table);
    memcpy(s->evaluation, g_eval_tt, sizeof s->evaluation);
    memcpy(s->history, &memory, sizeof s->history);
    s->age = g_age;
}

static void load_state(const State *s) {
    memcpy(g_tt, s->table, sizeof s->table);
    memcpy(g_eval_tt, s->evaluation, sizeof s->evaluation);
    memcpy(&memory, s->history, sizeof s->history);
    g_age = s->age;
}

typedef struct { Result decision; unsigned paid, work; } Played;

static Played policy(Board *b, char code, unsigned cap) {
    static State origin;
    unsigned pilot = 0;
    patch = (Overlay){0};
    all_teacher = code == 'S';
    all_calls = 0;
    if (code == 'C') new_game();
    if (code == 'R') {
        save_state(&origin);
        tracking = 1;
        last = (Attempt){0};
        Result scout = choose_move(b, cap, 0, NULL);
        pilot = scout.nodes;
        tracking = 0;
        rank_stops();
        install(RANGE, 8, 0, false);
        free(last.sites);
        last.sites = NULL;
        load_state(&origin);
    }
    if (code == 'B') {
        buyer = (Buyer){.rule = BOTH, .block = (int)cap/64, .used = -1,
                        .seed = b->hash, .prior = {{-SCORE_INF,SCORE_INF}}};
        buying = true;
    }
    Result r = choose_move(b, code == 'D' ? 2*cap : cap, 0, NULL);
    unsigned paid = buying ? (unsigned)buyer.purchases : patch.calls + all_calls;
    all_teacher = buying = false;
    patch = (Overlay){0};
    return (Played){r, paid, pilot + r.nodes};
}

static void print_play(Played r) {
    printf("[");
    print_mv(r.decision.move);
    printf(",%d,%d,%u,%u,%u]", r.decision.score, r.decision.depth,
           (unsigned)r.decision.nodes, r.paid, r.work);
}

static void two_turns(const Board *start, unsigned cap, char *responses) {
    static State after;
    const char *first = "HDRBS";
    const char *second[] = {"HDBRC","HC","H","HB","S"};
    printf("{");
    for (int k = 0; first[k]; ++k) {
        char *text = k ? strtok(NULL, " ") : strtok(responses, " ");
        assert(text);
        Board b = *start;
        new_game();
        Played r = policy(&b, first[k], cap);
        printf("%s\"%c\":{\"first\":", k ? "," : "", first[k]);
        print_play(r);
        if (strcmp(text, "-")) {
            Undo undo;
            if (!make_move(&b, r.decision.move, &undo)) abort();
            HMove defense = move_from_str(&b, text);
            if (!defense || !make_move(&b, defense, &undo)) abort();
            save_state(&after);
            for (const char *ch = second[k]; *ch; ++ch) {
                load_state(&after);
                Board fresh = b;
                Played answer = policy(&fresh, *ch, cap);
                printf(",\"%c\":", *ch);
                print_play(answer);
            }
        }
        printf("}");
    }
    printf("}\n");
    fflush(stdout);
}
