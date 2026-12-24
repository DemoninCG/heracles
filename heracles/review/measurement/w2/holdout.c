/* Use the trainer for the split and targets, and each frozen engine for
 * evaluation. Build separately: the two programs have different scales. */
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

#ifdef EXTRACT
#define main trainer_main
#include "train_nnue.c"
#undef main

enum { TOTAL = 20731505, TRAIN = 19694929, VALID = TOTAL - TRAIN };

int main(int argc, char **argv)
{
    assert(argc == 8);
    /* Only the suffix of the Fisher-Yates shuffle is needed. Keep its
     * members in file order so the original FENs can be streamed once. */
    unsigned *order = malloc(TOTAL * sizeof(*order));
    unsigned char *take = calloc(TOTAL, 1);
    assert(order && take);
    for (unsigned i = 0; i < TOTAL; i++) order[i] = i;
    g_rng = 0x123456789ABCDEF0ULL;
    for (unsigned i = TOTAL; i > TRAIN; i--) {
        unsigned j = xorshift64() % i;
        take[order[j]] = 1;
        order[j] = order[i - 1];
    }
    free(order);
    g_pos = malloc(VALID * sizeof(*g_pos));
    assert(g_pos);
    unsigned n = 0;
    for (int file = 2; file < argc; file++) {
        FILE *in = fopen(argv[file], "r");
        assert(in);
        char line[512];
        while (fgets(line, sizeof(line), in)) {
            Position pos;
            if (!parse_epd_line(line, &pos, 1, 1, 0, 0, 0, 1.0f)) continue;
            assert(n < TOTAL);
            if (!take[n++]) continue;
            assert(g_npos < VALID);
            g_pos[g_npos++] = pos;
            printf("%a %s", (double)pos.target, line);
        }
        assert(!ferror(in));
        fclose(in);
    }
    assert(n == TOTAL && g_npos == VALID);
    free(take);

    /* Verify this split by reproducing both logged losses of the frozen
     * H96 seed 2 control with the original trainer functions. */
    FILE *in = fopen(argv[1], "rb");
    int32_t hdr[5];
    assert(in && fread(hdr, sizeof(*hdr), 5, in) == 5);
    assert(hdr[0] == 0x484e4e33 && hdr[1] == 1 && hdr[2] == 96 && !hdr[3] && hdr[4] == 1);
    Net net;
    net_init(&net, 1, 0, 8, 0, 96, 0, 1, 1, 0, 0);
    assert(fread(net.w0, sizeof(float), 768*96, in) == 768*96);
    assert(fread(net.b0, sizeof(float), 96, in) == 96);
    assert(fread(net.w1, sizeof(float), 16*96, in) == 16*96);
    assert(fread(net.b1, sizeof(float), 8, in) == 8 && fgetc(in) == EOF);
    fclose(in);
    fprintf(stderr, "%.6f %.6f\n", eval_mse_float(&net, 0, VALID), eval_mse_quant(&net, 0, VALID, 8));
    net_free(&net);
    free(g_pos);
    return ferror(stdout);
}
#else
#include "engine_unity.c"

int main(void)
{
    Board b;
    board_init_tables();
    char line[640], *end;
    int n = 0;
    double sq = 0;
    while (fgets(line, sizeof(line), stdin)) {
        double target = strtod(line, &end);
        assert(end != line && *end == ' ' && board_set_fen(&b, end+1));
        int score = nnue_eval_board(&b);
        double cp = (b.side == WHITE ? score : -score) / 1.57;
        double error = 1.0 / (1.0 + exp(-0.005756462732 * cp)) - target;
        sq += error * error;
        n++;
    }
    assert(!ferror(stdin) && n == 1036576);
    printf("%.12f\n", sq / n);
    return 0;
}
#endif
