/* Host diagnostic only, after the export. Emit every score in order and
 * a census of the actual packed pairs, independent of D31's bitsets. */
#include <assert.h>

static uint32_t visits[NNUE_H2][4][4];

static int category(int x)
{
    assert(x % 4 == 0 && x >= -32764 && x <= 32764);
    return (x >= 0) + (x > 0) + (x > 508);
}

static void visit(const int32_t *view)
{
    for (int i = 0; i < NNUE_H2; ++i) {
        int low = (int16_t)view[i];
        int high = ((int64_t)view[i] - low) / 65536;
        visits[i][category(low)][category(high)]++;
    }
}

static Score record_eval(const Board *b)
{
    Score score = nnue_eval_board(b);
    const NnueAcc *acc = b->acc ? b->acc : g_nnue_acc;
    assert(!acc->dirty_w && !acc->dirty_b);
    visit(acc->w);
    visit(acc->b);
    int16_t value = score;
    assert(score == value && fwrite(&value, sizeof value, 1, stderr) == 1);
    return score;
}

static void traffic_report(void)
{
    assert(fwrite(visits, sizeof visits, 1, stderr) == 1);
}

#define nnue_eval_board(b) record_eval(b)
