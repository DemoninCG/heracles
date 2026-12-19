/* D22 diagnostic driver only. Expose the real search entries, not an
 * implementation of the memo. The host checks the actual guest stack. */
#include "../engine/nnue.h"

static uint32_t tail_command(Board *b, uint32_t word)
{
    static Undo u[MAX_PLY];
    static int depth;
    HMove moves[MAX_MOVES];
    int op = (int)(word >> 16);
    if (!op) {
        depth = 0;
        b->acc = g_nnue_acc;
        nnue_refresh_slot(b, b->acc);
    } else if (op == 1 || op == 2) {
        int n = movegen_all(b, moves);
        if (depth >= MAX_PLY) return 99;
        for (int i = 0; i < n; ++i) {
            if (moves[i] != (HMove)word) continue;
            int chk = in_check(b, b->side);
            int r = op == 1 ? make_move_fast(b, moves[i], u+depth, chk)
                            : make_move_search(b, moves[i], u+depth, chk);
            if (r) ++depth;
            return r;
        }
        return 98;
    } else if (op == 3 || op == 5) {
        if (!depth) return 97;
        --depth;
        if (op == 3) unmake_move(b, u+depth);
        else unmake_null_move(b, u+depth);
    } else if (op == 4) {
        if (depth >= MAX_PLY) return 96;
        make_null_move(b, u+depth++);
    } else if (op == 6) {
        return 65536L + nnue_eval_board(b);
    } else return 95;
    return 10;
}
