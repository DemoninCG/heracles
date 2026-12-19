/* Targeted regressions. Use the unity build to exercise internal TT/q paths. */
#include <assert.h>
#include <stdio.h>
#include "engine_unity.c"

static void reset(void)
{
    tt_clear();
    search_clear_state();
    memset(&g_ctx.lim, 0, sizeof g_ctx.lim);
    g_ctx.nodes = g_ctx.stopped = 0;
}

static void check_keys(void)
{
    /* Cold signatures for the two frozen heads. Reuse each cache across
     * the corresponding equal-low pair below. */
#ifdef REGRESSION_AD
    enum { A_STATIC = 368, A_Q = 291, A_PAWN = 736, B_PAWN = -137 };
#else
    enum { A_STATIC = 366, A_Q = 290, A_PAWN = 735, B_PAWN = -139 };
#endif
    uint64_t pivot[48] = {0};
    int rank = 0;
    for (int pc = WP; pc <= BK; pc++) {
        if (!PC_TYPE(pc) || PC_TYPE(pc) > PT_KING) continue;
        for (int sq = 8; sq < 56; sq++) {
            PcSqEntry e = PCSQ_TBL[pc][SQ88_TBL[sq]];
            uint64_t v = (uint64_t)e.zob_hi << 32 | e.zob;
            for (int bit = 47; bit >= 0; bit--) {
                if (!(v >> bit & 1)) continue;
                if (!pivot[bit]) { pivot[bit] = v; rank++; break; }
                v ^= pivot[bit];
            }
        }
    }
    assert(rank == 48);
    Board a, b;
    assert(board_set_fen(&a, "8/1K6/2Pp4/1r6/8/5R2/4P1k1/8 w - - 0 1"));
    assert(board_set_fen(&b, "1R6/8/K2p4/1p5r/4k3/8/6P1/8 b - - 0 1"));
    assert(a.hash == 0x1b327239 && a.hash == b.hash && a.hash_hi != b.hash_hi);
    assert(legacy_book_tag(a.hash) == 0x68e3);
    assert(eval_position(&a) == A_STATIC && eval_position(&b) == 130);
    eval_clear_cache();
    assert(qsearch(&a, -SCORE_INF, SCORE_INF, 0, 1) == A_Q);
    eval_clear_cache();
    assert(qsearch(&b, -SCORE_INF, SCORE_INF, 0, 0) == 130);
    assert(board_set_fen(&a, "8/1K6/1PPp4/1r6/8/5R2/4P1k1/8 w - - 0 1"));
    assert(board_set_fen(&b, "1R6/8/KP1p4/1p5r/4k3/8/6P1/8 b - - 0 1"));
    assert(!in_check(&a, a.side) && !in_check(&b, b.side));
    assert(eval_position(&a) == A_PAWN && eval_position(&b) == B_PAWN);
    /* Force two ways with equal index and equal high word. */
    reset();
    b.hash = a.hash ^ 0x20010000;
    b.hash_hi = a.hash_hi;
    assert(eval_position(&a) == A_PAWN && eval_position(&b) == B_PAWN && eval_position(&a) == A_PAWN);
    tt_store(&a, MV_NONE, 42, 6, TT_EXACT, 0);
    tt_store(&b, MV_NONE, 24, 2, TT_EXACT, 0);
    assert(tt_probe(a.hash, a.hash_hi)->score == 42);
    assert(tt_probe(b.hash, b.hash_hi)->score == 24);
    b.halfmove = 1;
#ifdef TT_PROOF
    PROOF_START(0);
    tt_store(&b, MV_NONE, 24, 3, TT_EXACT, 0);
    assert(tt_usable(tt_probe(b.hash, b.hash_hi), &b));
#else
    assert(!tt_usable(tt_probe(b.hash, b.hash_hi), &b));
#endif
    b.hash = 1234; b.hash_hi = 0;
    eval_clear_cache();
    assert(eval_position(&b) == B_PAWN);
}

#ifdef TT_PROOF
static void check_proofs(void)
{
    Board b, fresh;
    Undo u[8];
    TTEntry *e;
    const char *cycle[] = {"g1f3", "g8f6", "f3g1", "f6g8"};
    const int last = TT_PROOF == 3 ? 8 : 4;
    reset();
    board_set_startpos(&b);
    for (int i = 0; i < last; i++) {
        PROOF_START(i);
        assert(make_move(&b, move_from_str(&b,cycle[i%4]), &u[i]));
        assert(SEARCH_DRAW(&b,i+1) == (i+1 == last));
    }
    assert(is_repetition_or_fifty(&b));
    /* Imagine a clean proof on a different history, ending in the start
     * position. Here the real next move would trigger a draw. */
    PROOF_START(last);
    tt_proof_edge(&b,last-1,1);
    unmake_move(&b,&u[last-1]);
    fresh = b;
    fresh.halfmove = 0;
    tt_store(&fresh, u[last-1].move, 40, 4, TT_LOWER, last-1);
    e = tt_probe(b.hash,b.hash_hi);
    assert(tt_usable(e,&fresh) && !tt_usable(e,&b));
#ifdef TT_PROJECT
    assert(tt_proof_zero(e,&b,-1,0) && !tt_proof_zero(e,&b,0,1));
#endif
    e->score = -1;
    assert(tt_usable(e,&b));
    e->score = 40;
    fresh.halfmove = 99;
    assert(!tt_usable(e,&fresh));
    fresh.halfmove = 98;
    fresh.rep_start = fresh.ply;
#if TT_PROOF == 3
    tt_proof_root(&fresh);
#endif
    assert(tt_usable(e,&fresh));

    /* In the opposite direction a score backed by a source-path draw
     * cannot be reused merely because the new history has no overlap. */
    assert(make_move(&b, u[last-1].move, &u[last-1]));
    tt_proof_draw(&b,last);
    for (int i = last-1; i >= 0; i--) {
        tt_proof_edge(&b,i,1);
        unmake_move(&b,&u[i]);
        tt_store(&b, u[i].move, 0, 5, TT_LOWER, i);
        e = tt_probe(b.hash,b.hash_hi);
        fresh = b;
        fresh.halfmove = 0;
        assert(tt_usable(e,&fresh) == (i == 0));
#ifdef TT_WITNESS
        if (i > 0) {
            assert(tt_usable(e,&b) && tt_restore(e) == tt_proof[i]);
            fresh = b;
            fresh.hist_hash_hi[0] ^= 1;
            assert(!tt_usable(e,&fresh));
            PROOF_TT(i,e);
        }
#endif
    }
    make_null_move(&b,&u[0]);
    PROOF_START(1);
    tt_store(&b, MV_NONE, 4, 2, TT_EXACT, 1);
    e = tt_probe(b.hash,b.hash_hi);
#if TT_PROOF >= 2
    assert(tt_usable(e,&b));
#endif
    fresh = b;
    fresh.halfmove++;
    assert(!tt_usable(e,&fresh));
    fresh = b;
    fresh.rep_start = 0;
    assert(!tt_usable(e,&fresh));
    unmake_null_move(&b,&u[0]);

    /* A reset-only certificate isn't an empty proof. If imported into
     * a search frame it must not turn into a portable one-ply proof. */
    assert(make_move(&b, move_from_str(&b,cycle[0]), &u[0]));
    PROOF_START(1);
    tt_proof[1] = PROOF_RESET;
    tt_proof_edge(&b,0,1);
    assert(tt_proof[0] == PROOF_DIRTY);
}
#endif

static void small_tt(void)
{
    Board b;
    board_set_startpos(&b);
    assert(tt_init(32768) && tt_size_bytes() == 24576);
    PROOF(PROOF_START(0);)
    HMove m = move_from_str(&b, "g1f3");
    tt_store(&b,m,11,1,TT_EXACT,0);
    TTEntry *e = tt_probe(b.hash,b.hash_hi);
    assert(e && e->move == m && !tt_usable(e,&b));
    /* An alias in an omitted index bit is also ordering only. */
    b.hash ^= 0x8000;
    assert(e == tt_probe(b.hash,b.hash_hi) && !tt_usable(e,&b));
    assert(tt_init(1536*1024));
}

static void search(const char *fen, int depth, const char *wanted, int score)
{
    Board b;
    SearchLimits limits = {.max_depth = depth};
    SearchResult result;
    char move[8];
    assert(board_set_fen(&b, fen));
    search_go(&b, &limits, &result);
    move_to_str(result.best_move, move);
    if (wanted) assert(!strcmp(move, wanted));
    if (score != SCORE_NONE) assert(result.score == score);
}

static void check_terminal(void)
{
    Board b;
    for (int d = 1; d <= 2; d++) {
        reset();
        search("k7/8/1QK5/8/8/8/8/8 w - - 99 100", d, "b6b7", SCORE_MATE-1);
        search("k7/8/1QK5/8/8/8/8/8 w - - 98 100", d, "b6b7", SCORE_MATE-1);
        reset();
        search("8/k1P5/2K5/8/8/8/8/8 w - - 0 1", d, "c7c8r", SCORE_NONE);
    }
    reset();
    search("7k/8/8/8/8/8/5Q2/4K3 w - - 99 100", 1, NULL, 0);
    search("6k1/8/8/8/8/8/5Q2/4K3 b - - 0 60", 1, "g8g7", -1110);
    assert(board_set_fen(&b, "k7/1Q6/2K5/8/8/8/8/8 b - - 100 100"));
    assert(qsearch(&b, -SCORE_INF, SCORE_INF, 3, 1) == -SCORE_MATE + 3);
    assert(board_set_fen(&b, "k7/1Q6/8/2K5/8/8/8/8 b - - 100 100"));
    assert(qsearch(&b, -SCORE_INF, SCORE_INF, 3, 1) == 0);
    b.halfmove = 149;
    assert(game_draw_claimable(&b) && !game_draw_automatic(&b));
    b.halfmove = 150;
    assert(game_draw_automatic(&b));
}

static void history(void)
{
    Board b, ep;
    Undo u;
    const char *cycle[] = {"g1f3", "g8f6", "f3g1", "f6g8"};
    board_set_startpos(&b);
    for (int i = 1; i <= 16; i++) {
        assert(play_game_move(&b, move_from_str(&b, cycle[(i - 1) % 4])));
        assert(is_repetition_or_fifty(&b) == (i >= 4));
        assert(game_draw_claimable(&b) == (i >= 8));
        assert(game_draw_automatic(&b) == (i >= 16));
    }
    make_null_move(&b, &u);
    assert(!is_repetition_or_fifty(&b) && b.halfmove == 16);
    unmake_null_move(&b, &u);
    assert(game_draw_automatic(&b));
    b.ply = MAX_GAME_HIST - MAX_PLY - 3;
    b.halfmove = 0;
    b.hist_hash[b.ply] = b.hash;
    b.hist_hash_hi[b.ply] = b.hash_hi;
    for (int i = 0; i < 4; i++) assert(play_game_move(&b, move_from_str(&b, cycle[i])));
    assert(b.ply == 4 && is_repetition_or_fifty(&b));
    assert(board_set_fen(&b, "4r1k1/8/8/3pP3/8/8/8/4K3 w - - 0 1"));
    assert(board_set_fen(&ep, "4r1k1/8/8/3pP3/8/8/8/4K3 w - d6 0 1"));
    assert(ep.hist_hash[0] == b.hash && ep.hist_hash_hi[0] == b.hash_hi);
    assert(board_set_fen(&ep, "4r1k1/8/8/2PpP3/8/8/8/4K3 w - d6 0 1"));
    assert(ep.hist_hash[0] == ep.hash && move_from_str(&ep, "c5d6"));
    assert(board_set_fen(&b, "8/1r2pK2/5p2/B4P2/8/4k3/8/8 b - - 17 6"));
    assert(make_move_search(&b, move_from_str(&b,"e7e5"), &u, 0) == 2);
    assert(in_check(&b, WHITE) && !move_from_str(&b, "f5e6"));
    assert(b.hist_hash[b.ply] == (b.hash ^ ZOB_EP[4]));
    unmake_move(&b, &u);
}

static void rebuilt(Board *b)
{
    Board fresh;
    char fen[128];
    board_to_fen(b, fen, sizeof fen);
    assert(board_set_fen(&fresh, fen));
    assert(fresh.hash == b->hash && fresh.hash_hi == b->hash_hi);
    assert(fresh.phase == b->phase && fresh.mat == b->mat && fresh.halfmove == b->halfmove);
    if (b->acc) {
        NnueAcc expected;
        nnue_refresh_slot(&fresh, &expected);
        const NnueAcc *got = nnue_sync(b);
        assert(!memcmp(expected.w, got->w, sizeof expected.w));
        assert(!memcmp(expected.b, got->b, sizeof expected.b));
    }
}

static int tested;
static void walk(Board *b, int depth)
{
    HMove moves[MAX_MOVES];
    int n = movegen_all(b, moves), chk = in_check(b, b->side), checker = -1;
    for (int i = 0; i < n; i++) {
        Undo u;
        HMove m = moves[i];
        int skip = chk && impossible_evasion(b, m, &checker);
        if (make_move(b, m, &u)) {
            assert(!skip);
            if (chk) tested++;
            if (depth > 1) walk(b, depth - 1);
            else rebuilt(b);
            unmake_move(b, &u);
        }
    }
}

int main(void)
{
    const char *cases[] = {
        "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
        "3r2k1/8/8/3pP3/4K3/8/8/8 w - d6 0 1",
        "r6K/3P4/8/8/8/8/8/4k3 w - - 0 1",
        "4r2k/8/8/8/1b6/8/2B5/4K3 w - - 0 1",
        "4r2k/8/8/8/8/8/4B3/4K3 b - - 0 1",
        "5k2/3p4/8/2P5/8/8/8/3K4 b - - 0 1"
    };
    board_init_tables();
    assert(tt_init(1536 * 1024) && tt_size_bytes() == 1536 * 1024);
    reset();
    check_keys();
    check_terminal();
    history();
#ifdef TT_PROOF
    check_proofs();
#endif
    small_tt();
    for (unsigned i = 0; i < sizeof cases / sizeof *cases; i++) {
        Board b;
        Undo u;
        assert(board_set_fen(&b, cases[i]));
        b.acc = g_nnue_acc;
        nnue_refresh_slot(&b, b.acc);
        make_null_move(&b, &u);
        rebuilt(&b);
        unmake_null_move(&b, &u);
        walk(&b, 3);
        rebuilt(&b);
    }
    printf("PASS rank 48, cache witnesses, terminals, clocks, history, rebuilt keys/accumulators, %d legal evasions\n", tested);
    tt_free();
}
