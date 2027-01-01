/* Synchronous UCI for deterministic matches. No wall clock, book or pondering. */
#include <errno.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "player.h"
#include "eval.h"
#include "tt.h"

static int trace;

static void report(Result r)
{
    char move[8];
    move_to_str(r.move, move);
    printf("info depth %d score ", r.depth);
    if (abs(r.score) > SCORE_MATE_IN_MAX) {
        int mate = (SCORE_MATE - abs(r.score) + 1) / 2;
        printf("mate %d", r.score < 0 ? -mate : mate);
    } else printf("cp %d", r.score);
    printf(" nodes %" PRIu32 " pv %s\n", r.nodes, move);
    if (trace)
        fprintf(stderr, "%d:%d:%" PRIu32 ":%04x ", r.depth, r.score, r.nodes, (unsigned)r.move);
}

static int position(Board *b, char *args)
{
    char *moves = strstr(args, " moves ");
    if (moves) *moves = '\0';
    if (!strcmp(args, "startpos")) board_set_startpos(b);
    else if (strncmp(args, "fen ", 4) || !board_set_fen(b, args + 4)) return 0;
    if (moves) {
        for (char *s = strtok(moves + 7, " "); s; s = strtok(NULL, " ")) {
            HMove m = move_from_str(b, s);
            Undo undo;
            if (!m || !make_move(b, m, &undo)) return 0;
        }
    }
    return 1;
}

static void go(Board *b, char *args)
{
    uint32_t nodes = 0;
    int depth = 0;
    for (char *key = strtok(args, " "); key; key = strtok(NULL, " ")) {
        char *value = strtok(NULL, " "), *end;
        if (!value || *value == '-') goto invalid;
        errno = 0;
        unsigned long n = strtoul(value, &end, 10);
        if (errno || *end || !n) goto invalid;
        if (!strcmp(key, "nodes") && n <= UINT32_MAX - 63u) nodes = (uint32_t)n;
        else if (!strcmp(key, "depth") && n < MAX_PLY) depth = (int)n;
        else goto invalid;
    }
    if (!nodes && !depth) goto invalid;
    Result r = choose_move(b, nodes, depth, report);
    char move[8];
    move_to_str(r.move, move);
    if (trace) /* The historical probe spells MV_NONE as a1a1. UCI uses 0000. */
        fprintf(stderr, "%s %d %d %" PRIu32 "\n", move, r.score, r.depth, r.nodes);
    printf("info nodes %" PRIu32 "\n", r.nodes);
    printf("bestmove %s\n", r.move ? move : "0000");
    return;

invalid:
    puts("info string expected go nodes N or go depth D with positive limits");
    puts("bestmove 0000");
}

int main(int argc, char **argv)
{
    trace = argc == 2 && !strcmp(argv[1], "--trace");
    if (argc > 1 && !trace) return 2;
    Board board;
    char line[4096];
    board_set_startpos(&board);
    if (!tt_init(1024 * 1024)) return 1;
    new_game();
    while (fgets(line, sizeof line, stdin)) {
        line[strcspn(line, "\r\n")] = '\0';
        if (!strcmp(line, "uci")) {
            puts("id name Heracles 3.6 Simple");
            puts("uciok");
        } else if (!strcmp(line, "isready")) puts("readyok");
        else if (!strcmp(line, "ucinewgame")) new_game();
        else if (!strncmp(line, "position ", 9)) {
            if (!position(&board, line + 9)) {
                fputs("Invalid position or move list\n", stderr);
                tt_free();
                return 2;
            }
        } else if (!strncmp(line, "go ", 3)) go(&board, line + 3);
        else if (!strcmp(line, "eval")) printf("eval %d\n", eval_position(&board));
        else if (!strcmp(line, "quit")) break;
        fflush(stdout);
    }
    tt_free();
    return 0;
}
