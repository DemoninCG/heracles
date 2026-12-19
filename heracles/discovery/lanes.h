/* D31. Observer only. Accumulate all lane intersections in batches of 64
 * views. Keep per-root stock branch counts on a separate scalar path. */
#include <assert.h>

static uint64_t masks[48][4];
static uint32_t joint[48][48][4][4], audit_lane[7];
static unsigned used;

static void intersect(void)
{
    for (int a = 0; a < 48; ++a)
        for (int b = a; b < 48; ++b)
            for (int i = 0; i < 4; ++i)
                for (int j = 0; j < 4; ++j)
                    joint[a][b][i][j] += __builtin_popcountll(masks[a][i] & masks[b][j]);
    memset(masks, 0, sizeof masks);
    used = 0;
}

static int bin_lane(int x)
{
    assert(x >= -32764 && x <= 32764 && x % 4 == 0);
    return x < 0 ? 0 : !x ? 1 : x <= 508 ? 2 : 3;
}

static void observe_view(const int32_t *v)
{
    uint64_t bit = UINT64_C(1) << used;
    for (int k = 0; k < 24; ++k) {
        int lo = (int16_t)v[k];
        int hi = (int16_t)((uint32_t)v[k] >> 16) + (lo < 0);
        masks[2*k][bin_lane(lo)] |= bit;
        masks[2*k+1][bin_lane(hi)] |= bit;
        int high = v[k] >= 0, low = lo > 0 || (!lo && high);
        ++audit_lane[low+2*high];
        audit_lane[4] += (low && !lo) + (high && !hi);
        audit_lane[5] += (lo > 508) + (hi > 508);
    }
    if (++used == 64) intersect();
}

static Score observe_eval(const Board *b)
{
    Score score = nnue_eval_board(b);
    const NnueAcc *p = b->acc ? b->acc : g_nnue_acc;
    assert(!p->dirty_w && !p->dirty_b);
    observe_view(p->w);
    observe_view(p->b);
    ++audit_lane[6];
    return score;
}

static void observe_report(void)
{
    assert(fwrite(audit_lane, sizeof audit_lane, 1, stderr) == 1);
    memset(audit_lane, 0, sizeof audit_lane);
}

static void finish_lanes(void)
{
    if (used) intersect();
    assert(fwrite(joint, sizeof joint, 1, stderr) == 1);
}

#define nnue_eval_board(b) observe_eval(b)
