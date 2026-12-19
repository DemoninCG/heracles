/* Host-only accounting at the actual eval cache miss. Use the original
 * synchronizer and evaluation. Infer MC68000 reads from the packed lanes
 * (NE_PAIR_Q128 sometimes reads T[0] even though the C path skips it). */
#include <assert.h>

#if NNUE_H != 48 || !NNUE_QA128 || NNUE_BIPOLAR
#error Expected QA128 H48
#endif

static struct {
    unsigned evals, pairs[4], zero, saturated;
    unsigned roots, forward[2], mirrored, backfill, standalone;
} traffic;

static void traffic_view(const NnueAcc *cur, int black)
{
    const NnueAcc *p = cur;
    while (p > g_nnue_acc && (black ? p->dirty_b : p->dirty_w) == 1) --p;
    if (black ? p->dirty_b : p->dirty_w) {
        ++traffic.mirrored;
        traffic.backfill += cur - p;
    } else {
        for (; p < cur; ++p) ++traffic.forward[p[1].cap_pc != PC_EMPTY];
    }
}

static Score traffic_eval(const Board *b)
{
    const NnueAcc *a = b->acc;
    ++traffic.evals;
    if (a) {
        traffic_view(a, 0);
        traffic_view(a, 1);
    } else {
        ++traffic.standalone;
        a = g_nnue_acc;
    }
    Score score = nnue_eval_board(b);
    assert(!(a->dirty_w | a->dirty_b));
    for (int i = 0; i < NNUE_H; ++i) {
        int32_t v = i < NNUE_H2 ? a->w[i] : a->b[i-NNUE_H2];
        int lo = (int16_t)v, hi = (int16_t)(((uint32_t)v + 32768) >> 16);
        int high_read = v >= 0, low_read = lo > 0 || (!lo && high_read);
        assert(high_read || hi <= 0);
        ++traffic.pairs[2*high_read+low_read];
        traffic.zero += (low_read && !lo) + (high_read && !hi);
        traffic.saturated += (lo > 508) + (hi > 508);
    }
    return score;
}

static void traffic_report(void)
{
    fprintf(stderr, "{\"evals\":%u,\"reads\":[%u,%u,%u,%u],\"zero\":%u,\"saturated\":%u,"
            "\"roots\":%u,\"quiet\":%u,\"captures\":%u,\"mirrored\":%u,"
            "\"backfill\":%u,\"standalone\":%u}\n", traffic.evals,
            traffic.pairs[0], traffic.pairs[1], traffic.pairs[2], traffic.pairs[3],
            traffic.zero, traffic.saturated, traffic.roots, traffic.forward[0],
            traffic.forward[1], traffic.mirrored, traffic.backfill, traffic.standalone);
}

#define nnue_eval_board(b) traffic_eval(b)
#define nnue_refresh_slot(b, acc) (++traffic.roots, nnue_refresh_slot(b, acc))
