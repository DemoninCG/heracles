/* Unity build of the Heracles engine core for cross-module inlining on MC68000.
 * Eliminates m68k stack-argument ABI overhead on hot calls (tt_probe, eval_position,
 * in_check, is_square_attacked, make_move_fast, unmake_move, movegen_*). */
#include "board.c"
#include "movegen.c"
#include "nnue.c"
#include "eval.c"
#include "tt.c"
#include "book.c"
#include "search.c"
