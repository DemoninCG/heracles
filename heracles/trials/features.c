/* Extract the deployed, side-to-move-ordered addresses, without a second
 * feature encoder in the trainer. Binary output is for the host only. */
#include <stdio.h>
#include <stdlib.h>
#include "engine_unity.c"

typedef struct {
    uint8_t q[96], bucket, side;
    int16_t mat, raw, eval, label, result;
} Row;

int main(int argc, char **argv)
{
    Board b;
    char line[1024];
    board_init_tables();
    if (argc > 1 && !strcmp(argv[1], "lut")) {
        fwrite(g_nnue_lut, sizeof g_nnue_lut, 1, stdout);
        return ferror(stdout);
    }
    while (fgets(line, sizeof line, stdin)) {
        Row r;
        const char *bar = strchr(line, '|');
        if (!board_set_fen(&b, line)) return 2;
        r.raw = nnue_eval_board(&b);
        const NnueAcc *a = g_nnue_acc;
        for (int i = 0; i < 96; i += 2) {
            const int32_t *acc = (b.side ^ (i >= 48)) ? a->b : a->w;
            uint32_t v = acc[(i % 48) / 2];
            int lo = (int16_t)v, hi = (int16_t)((v + 32768) >> 16);
            r.q[i] = lo <= 0 ? 0 : lo > 508 ? 127 : lo / 4;
            r.q[i+1] = hi <= 0 ? 0 : hi > 508 ? 127 : hi / 4;
        }
        r.side = b.side;
        r.mat = b.side ? -b.mat : b.mat;
        r.bucket = NNUE_PHASE_BKT[b.phase > 24 ? 24 : b.phase];
        r.eval = eval_position(&b);
        r.result = -1;
        r.label = 0;
        if (bar && sscanf(bar + 1, "%hd | %hd", &r.label, &r.result) != 2) return 3;
        if (fwrite(&r, sizeof r, 1, stdout) != 1) return 4;
    }
    return ferror(stdout);
}
