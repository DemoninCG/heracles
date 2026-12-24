/* Exercise deferred parents, inverse fills across special moves and unmake
 * against the independent full rebuild, including every packed slow word. */
#include <assert.h>
#include <stdio.h>
#include "engine_unity.c"

static unsigned schedules, checked;

static void verify(Board *b, int full)
{
    NnueAcc oracle;
    nnue_refresh_slot(b, &oracle);
    int n = b->acc - g_nnue_acc;
    int32_t saved[9][2][24];
    assert(n >= 0 && n < 9);
    for (int j = 0; !full && j <= n; ++j) {
        memcpy(saved[j][0], g_nnue_acc[j].white.Acc_Slow, 96);
        memcpy(saved[j][1], g_nnue_acc[j].black.Acc_Slow, 96);
    }
    const NnueAcc *v = full ? nnue_sync(b) : q_sync(b);
    assert(v == b->acc && v->w_xor == oracle.w_xor && v->b_xor == oracle.b_xor);
    assert(!memcmp(v->w, oracle.w, full ? 224 : 128));
    assert(!memcmp(v->b, oracle.b, full ? 224 : 128));
    for (int j = 0; !full && j <= n; ++j) {
        assert(!memcmp(saved[j][0], g_nnue_acc[j].white.Acc_Slow, 96));
        assert(!memcmp(saved[j][1], g_nnue_acc[j].black.Acc_Slow, 96));
    }
    checked++;
}

/* Choose skip, Q, or main after each move. Revisit every live ancestor
 * going back up. On the last ply also verify the result through a null. */
static void path(const char *fen, const char **moves, int length)
{
    Board b;
    Undo u[8], null;
    HMove codes[8];
    assert(board_set_fen(&b, fen));
    unsigned count = 1;
    for (int k = 0; k < length; ++k) {
        codes[k] = move_from_str(&b, moves[k]);
        assert(codes[k] && make_move(&b, codes[k], &u[k]));
        count *= 3;
    }
    for (unsigned i = 0; i < count; ++i) {
        assert(board_set_fen(&b, fen));
        b.acc = g_nnue_acc;
        nnue_refresh_slot(&b, b.acc);
        unsigned bits = i;
        for (int k = 0; k < length; ++k, bits /= 3) {
            assert(make_move(&b, codes[k], &u[k]));
            if (bits % 3) verify(&b, bits % 3 == 2);
        }
        if (!in_check(&b, b.side)) {
            make_null_move(&b, &null);
            assert(b.acc == g_nnue_acc + length);
            verify(&b, 0);
            unmake_null_move(&b, &null);
        }
        for (int k = length; k >= 0; --k) {
            verify(&b, 0);
            verify(&b, 1);
            if (k) unmake_move(&b, &u[k-1]);
        }
        schedules++;
    }
}

int main(void)
{
    board_init_tables();
    path("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
         (const char *[]){"e2e4","e7e5","g1f3","b8c6","f1b5","a7a6","b5c6","d7c6"}, 8);
    path("3k4/pp6/8/8/8/8/PP6/4K3 w - - 0 1",
         (const char *[]){"e1d1","d8e8","a2a4","a7a5","d1e1","e8d8","e1d1","d8e8"}, 8);
    path("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
         (const char *[]){"e1g1","e8c8","f1f7","d8d7","f7d7"}, 5);
    path("4k3/1P6/8/3pP3/8/8/8/4K3 w - d6 0 1",
         (const char *[]){"e5d6","e8d7","b7b8n","d7d6","b8c6"}, 5);
    path("r3k3/1P6/8/8/8/8/7p/4K3 w - - 0 1",
         (const char *[]){"b7a8q","e8d7","e1d2","h2h1q"}, 4);
    printf("%u schedules; %u packed comparisons\n", schedules, checked);
    return 0;
}
