/* Swap only private state. Every answer sees the same actual moves. */
static Result iterations[MAX_PLY+1];
static int n_iter;
static void keep_iteration(Result r) {
    assert(n_iter < MAX_PLY);
    iterations[n_iter++] = r;
}

static void swap_record(const Board *start, unsigned cap, char *text) {
    static State early, late;
    Board b = *start;
    new_game();
    n_iter = 0;
    Result h = choose_move(&b, cap, 0, keep_iteration);
    save_state(&early);
    Result d = cold(&b, 2*cap);
    save_state(&late);
    printf("{\"h\":"); output(h);
    printf(",\"d\":"); output(d);
    printf(",\"leaders\":[");
    for (int i = 0; i < n_iter; ++i) {
        printf("%s[", i ? "," : "");
        print_mv(iterations[i].move);
        printf(",%d,%u]", iterations[i].score, (unsigned)iterations[i].nodes);
    }
    printf("]");
    for (int i = 0; i < 2; ++i) {
        char *reply = strtok(i ? NULL : text, " ");
        assert(reply);
        if (!strcmp(reply, "-")) continue;
        assert(h.move == d.move);
        b = *start;
        Undo u;
        if (!make_move(&b, h.move, &u)) abort();
        HMove m = move_from_str(&b, reply);
        if (!m || !make_move(&b, m, &u)) abort();
        printf(",\"%c\":[", i == 0 ? 'R' : 'V');
        for (int k = 0; k < 10; ++k) {
            if (k) printf(",");
            if (k < 8) {
                State *tt = k & 1 ? &late : &early;
                memcpy(g_tt, tt->table, sizeof early.table);
                g_age = tt->age;
                memcpy(g_eval_tt, k & 2 ? late.evaluation : early.evaluation, sizeof early.evaluation);
                memcpy(&memory, k & 4 ? late.history : early.history, sizeof memory);
            } else if (k == 8) new_game();
            else load_state(&early);
            Board fresh = b;
            output(choose_move(&fresh, k == 9 ? 2*cap : cap, 0, NULL));
        }
        printf("]");
    }
    printf("}\n");
    fflush(stdout);
}
