/* N1: three independent reservoirs per search; no use of engine RNG. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
enum { UNIFORM, NEAR, RIVAL, KINDS, KEEP=40 };
static char sample[KINDS][KEEP][2][128];
static unsigned visits[KINDS], turn;
static uint32_t prng = 20261220u;

static int slot(int kind)
{
    unsigned n = ++visits[kind];
    if (n <= KEEP) return n-1;
    prng ^= prng << 13; prng ^= prng >> 17; prng ^= prng << 5;
    return (int)(((uint64_t)prng * n) >> 32);
}

static void visit(const Board *b, int kind)
{
    int i = slot(kind);
    if (i < KEEP) board_to_fen(b, sample[kind][i][0], 128);
}

static void rivals(const Board *b, HMove best, HMove next)
{
    int i = slot(RIVAL);
    if (i >= KEEP) return;
    for (int j = 0; j < 2; ++j) {
        Board child = *b;
        Undo u;
        child.acc = NULL;
        int ok = make_move(&child, j ? next : best, &u);
        assert(ok);
        board_to_fen(&child, sample[RIVAL][i][j], 128);
    }
}

static void emit(void)
{
    if (turn++) {
        for (int k = 0; k < KINDS; ++k)
            for (int i = 0; i < KEEP && i < (int)visits[k]; ++i)
                fprintf(stderr, "%u|%d|%s|%s\n", turn, k, sample[k][i][0], sample[k][i][1]);
    }
    memset(visits, 0, sizeof visits);
}
