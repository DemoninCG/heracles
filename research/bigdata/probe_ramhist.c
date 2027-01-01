/* Timebox 4B (Frontier 4): Non-Neural 4 MiB RAM Search-Memory Upgrade Probe
 * Tests zero-to-tiny-clock giant-RAM search tables that couldn't fit under System 6:
 *   H      : exact Heracles 3.6 baseline (32K colliding 1-2 ply cont hist, 1 MiB TT)
 *   RAM1   : Collision-free 1-ply + 2-ply + 4-ply continuation history (128K x 3 = 768 KiB)
 *   RAM2   : RAM1 + Pawn-Structure Quiet History (pawn_hist[512][12][64] = 768 KiB, SF19-style!)
 *   RAM3   : RAM2 + 5-table RAM corrhist (HH-5tbl-main+q, 320 KiB) [FULL NON-NEURAL RAM STACK!]
 */
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "policy.h"
#include "nnue.h"
#include "nnue_data_v33.h"

int g_ram_mode = 0; /* 0=H, 1=RAM1 (cont1/2/4 big), 2=RAM2 (+pawn_hist), 3=RAM3 (+5tbl corr) */

#include "tt.c"
#include "eval.c"
#include "ramhist_history.inc"

void clear_evaluation(void) { memset(g_eval_tt, 0, sizeof g_eval_tt); }
int cached_eval(const Board *b) {
    const EvalEntry *entry = &g_eval_tt[b->hash & EVAL_TT_MASK];
    return entry->key16 == (b->hash_hi | 1u) ? entry->score : NO_EVAL;
}
static void forget(void) { tt_clear(); clear_evaluation(); clear_history(); }

#include "ramhist_search.inc"

static void load_line(Board *b, char *line) {
    line[strcspn(line, "\r\n")] = 0;
    char *history = strchr(line, '\t');
    if (history) *history++ = 0;
    if (!board_set_fen(b, line)) abort();
    if (history) for (char *s = strtok(history, " "); s; s = strtok(NULL, " ")) {
        Undo undo;
        HMove m = move_from_str(b, s);
        if (!m || !make_move(b, m, &undo)) abort();
    }
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "Usage: probe_ramhist none <nodes> <H|RAM1|RAM2|RAM3>\n");
        return 1;
    }
    nnue_init();
    unsigned cap = (unsigned)strtoul(argv[2], NULL, 10);
    if (!cap || cap % 64 || !tt_init(1u << 20)) return 2;

    if (strcmp(argv[3], "RAM1") == 0) g_ram_mode = 1;
    else if (strcmp(argv[3], "RAM2") == 0) g_ram_mode = 2;
    else if (strcmp(argv[3], "RAM3") == 0) g_ram_mode = 3;
    else if (strcmp(argv[3], "RAM1C") == 0) g_ram_mode = 4; /* RAM1 + 5tbl-C (NO pawn_hist!) */
    else g_ram_mode = 0;

    Board b;
    board_set_startpos(&b);
    forget();
    char input[8192], text[8];
    printf("ready\n");
    fflush(stdout);
    while (fgets(input, sizeof input, stdin)) {
        if (!strncmp(input, "quit", 4)) break;
        if (!strncmp(input, "new", 3)) {
            forget();
            printf("ready\n");
        } else {
            load_line(&b, input);
            Result r = body_choose(&b, cap, 0, NULL);
            move_to_str(r.move, text);
            printf("[\"%s\",%d,%d,%u,0]\n", text, r.score, r.depth, (unsigned)r.nodes);
        }
        fflush(stdout);
    }
    return 0;
}
