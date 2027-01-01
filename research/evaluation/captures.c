/* Observe Simple's existing full-window quiescence in isolation on each child. */
#include <stdio.h>
#include "nnue.h"
#include "../simple/search.c"

/* The original lab labelled a file in one process, retaining the eval cache.
 * Replay in the same order and check every cache hit against the raw net. */
static int check_cache(void)
{
    Board board;
    char fen[256];
    int row = 0;
    while (fgets(fen, sizeof fen, stdin)) {
        fen[strcspn(fen, "\r\n")] = 0;
        if (!board_set_fen(&board, fen)) return 2;
        int hit = cached_eval(&board);
        int score = eval_position(&board);
        if (hit != NO_EVAL && hit == score) {
            int cold = nnue_eval_board(&board);
            if (score != cold) printf("%d %d %d\n", row, score, cold);
        }
        ++row;
    }
    return ferror(stdin) || ferror(stdout);
}

int main(int argc, char **argv)
{
    Board board;
    char fen[256];
    board_set_startpos(&board);
    if (argc == 2 && !strcmp(argv[1], "--check-cache")) return check_cache();
    if (!tt_init(1024 * 1024)) return 1;
    while (fgets(fen, sizeof fen, stdin)) {
        fen[strcspn(fen, "\r\n")] = 0;
        if (!board_set_fen(&board, fen) || in_check(&board, board.side)) return 2;
        new_game();
        turn = (Turn){0};
        int raw = eval_position(&board);
        int q = quiescence(&board, -SCORE_INF, SCORE_INF, 0, false, true);
        if (turn.stopped || q < raw) return 3;
        printf("%d %d %lu\n", raw, q, (unsigned long)turn.nodes);
    }
    tt_free();
    return ferror(stdin) || ferror(stdout);
}
