/* Delay every read until the end of the chosen interval. Check all
 * slots again on unwind, even those left pending at an earlier mirror. */
static int p4_chain_ok(Board *b)
{
    NnueAcc ref, before = *b->acc;
    slow_views(b, &ref);
    if (nnue_eval_board(b) != slow_score(b, &ref)) return 0;
    return !memcmp(b->acc, &ref, offsetof(NnueAcc, mv_pc)) &&
        !memcmp(&b->acc->mv_pc, &before.mv_pc, sizeof before - offsetof(NnueAcc, mv_pc));
}

uint64_t check_views(Board *b, int mode)
{
    unsigned checks = 0;
    Undo u[16];
    HMove moves[16];
    if (mode < 1 || mode > 3) return 0;
    int n = p4_length[mode-1];
    for (int j = 0; j < n; ++j) {
        moves[j] = move_from_str(b, p4_names[mode-1][j]);
        if (!moves[j] || !make_move(b, moves[j], &u[j])) return 0;
    }
    for (int j = n; j; --j) unmake_move(b, &u[j-1]);
    for (int first = 0; first < n; ++first) {
        b->acc = g_nnue_acc;
        nnue_refresh_slot(b, b->acc);
        for (int last = first+1; last <= n; ++last) {
            for (int j = first; j < last; ++j) {
                if (!make_move(b, moves[j], &u[j])) return 0;
                if (b->acc != g_nnue_acc+j-first+1) return 0;
            }
            for (int j = last; j > first; --j) {
                if (!p4_chain_ok(b)) return 0;
                ++checks;
                unmake_move(b, &u[j-1]);
            }
            if (b->acc != g_nnue_acc || !p4_chain_ok(b)) return 0;
            ++checks;
        }
        b->acc = NULL;
        if (!make_move(b, moves[first], &u[first])) return 0;
    }
    return checks;
}
#endif
