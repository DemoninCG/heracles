/* Fast portable reference for a replacement readout. Preserve the 3.6
 * decision rules, cache behavior, incremental updates and quantization. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <stdint.h>
#include "policy.h"
#include "nnue.h"
#include "network.inc"
#include "eval.c"

void clear_evaluation(void) { memset(g_eval_tt, 0, sizeof g_eval_tt); }
int cached_eval(const Board *b) {
    const EvalEntry *entry = &g_eval_tt[b->hash & EVAL_TT_MASK];
    return entry->key16 == (b->hash_hi | 1u) ? entry->score : NO_EVAL;
}

/* Always read bytes in file order: the host format is little endian. */
static int16_t word(FILE *f) {
    int a = fgetc(f), b = fgetc(f);
    if (a < 0 || b < 0) abort();
    return (int16_t)(a + (b<<8));
}

#ifdef INSTALL_INPUT
#include "input.inc"
#endif

static void install(const char *file) {
    if (!strcmp(file,"H")) return;
    FILE *f = fopen(file, "rb");
    if (!f) { perror(file); exit(2); }
    int same = 0;
    for (int i = 0; i < 8; ++i) {
        int value = word(f);
        same += g_nnue_b1[i] == value;
        g_nnue_b1[i] = (int16_t)value;
    }
    for (int b = 0; b < 8; ++b)
        for (int j = 0; j < 224; ++j)
            for (int r = 0; r < 128; ++r) {
                int v = word(f);
                if (!r && v) abort();
                same += g_nnue_lut[b][j/2][r][j%2] == v;
                g_nnue_lut[b][j/2][r][j%2] = (int16_t)v;
            }
#ifdef INSTALL_INPUT
    install_input(f);
#endif
    if (fgetc(f) != EOF) abort();
    fclose(f);
    if (getenv("EXPECT_IDENTITY")) assert(same == 8+16*112*128);
}

#define choose_move search_core
#include "search.c"
#undef choose_move

Result choose_move(Board *b, uint32_t nodes, int depth, void (*report)(Result)) {
    assert(!b->acc);
    b->acc = &g_nnue_acc[0];
    nnue_refresh_slot(b, b->acc);
    Result r = search_core(b, nodes, depth, report);
    assert(b->acc == &g_nnue_acc[0]);
    b->acc = NULL;
    return r;
}

#define main uci_main
#include "uci.c"
#undef main

int main(int argc, char **argv) {
    board_init_tables();
    if (argc == 5 && !strcmp(argv[3],"play")) {
        unsigned cap = (unsigned)strtoul(argv[2], NULL, 10);
        if (cap == 0 || cap % 64 || !tt_init(1u<<20)) return 2;
        install(argv[4]);
        char buf[8192];
        Board b;
        puts("ready");
        fflush(stdout);
        while (fgets(buf, sizeof buf, stdin)) {
            buf[strcspn(buf, "\r\n")] = 0;
            if (!strcmp(buf, "quit")) break;
            if (!strcmp(buf, "new")) {
                new_game();
                puts("ready");
            } else {
                char *line = strchr(buf,'\t');
                if (line) *line++ = 0;
                if (!board_set_fen(&b, buf)) abort();
                if (line) for (char *s = strtok(line, " "); s; s = strtok(NULL, " ")) {
                    Undo u;
                    HMove m = move_from_str(&b, s);
                    if (!m || !make_move(&b, m, &u)) abort();
                }
                Result r = choose_move(&b, cap, 0, NULL);
                char name[8];
                move_to_str(r.move, name);
                printf("[\"%s\",%d,%d,%u,0,%u]\n", name, r.score, r.depth,
                       (unsigned)r.nodes, (unsigned)r.nodes);
            }
            fflush(stdout);
        }
        tt_free();
        return 0;
    }
    const char *file = getenv("HERACLES_READOUT");
    if (file) install(file);
    return uci_main(argc, argv);
}
