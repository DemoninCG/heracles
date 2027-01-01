/* Cold Heracles 3.6 H112 evaluation (no eval cache pollution) for dataset labeling. */
#include <string.h>
#include "board.h"
#include "eval.h"
#include "nnue.h"

extern const int16_t MAT_SKIP_PC[16];
static Board b;

void her_init(void) {
    static int ready = 0;
    if (!ready) {
        board_init_tables();
        board_clear(&b);
        ready = 1;
    }
}

int her_eval(const unsigned char *p, int black, unsigned long long key) {
    (void)p; (void)black; (void)key;
    return 0;
}

int her_eval_cold(const unsigned char *p, int black, int *out_phase, int *out_mat) {
    b.npcount[0] = b.npcount[1] = 1;
    b.pwcount[0] = b.pwcount[1] = 0;
    b.phase = 0;
    b.mat = 0;
    for (int s = 0; s < 64; ++s) {
        int pc = p[s], sq = SQ_FROM_64(s);
        b.sq[sq] = pc;
        if (!pc) continue;
        int c = pc >> 3, t = pc & 7;
        if (t == PT_PAWN) b.pwlist[c][b.pwcount[c]++] = sq;
        else if (t == PT_KING) b.nplist[c][0] = sq;
        else b.nplist[c][b.npcount[c]++] = sq;
        b.phase += PHASE_WT[t];
        b.mat += MAT_SKIP_PC[pc];
    }
    b.side = black;
    *out_phase = b.phase;
    *out_mat = b.mat;
    return nnue_eval_board(&b);
}
