/* SplitView aliases the original contiguous 56-long full kernel ABI.
 * Per perspective: 0 clean, 1/2 both dirty (step/mirror), 4/8 only slow
 * dirty (step/mirror). Make, unmake, nulls and all metadata stay as in N1.
 * Always fill fast before slow, including when walking back from a mirror. */
#ifndef __m68k__
#include <assert.h>
#else
extern void q_nnue_apply_both_m68k(const NnueAcc *, NnueAcc *);
extern void refresh_part(int32_t *, const int32_t *, const int32_t **, int, int);
extern void step_part(int32_t *, const int32_t *, const int32_t *, const int32_t *,
                      const int32_t *, int);
#pragma GCC push_options
#pragma GCC optimize ("Os")
#endif

static inline uint8_t *state(NnueAcc *v, int side)
{
    return side ? &v->dirty_b : &v->dirty_w;
}

static inline int32_t *part(NnueAcc *v, int side, int slow)
{
    SplitView *p = side ? &v->black : &v->white;
    return slow ? p->Acc_Slow : p->Acc_Fast;
}

static void ready(NnueAcc *v, int side, int slow, int flip)
{
    uint8_t *d = state(v, side);
#ifndef __m68k__
    assert(slow ? (*d == 4 || *d == 8) : (*d == 1 || *d == 2));
#endif
    *d = slow ? 0 : *d << 2;
    if (side) v->b_xor = flip;
    else v->w_xor = flip;
}

static void fill_view(const Board *b, NnueAcc *cur, int side, int slow)
{
    int mask = slow ? 12 : 3;
    if (!(*state(cur, side) & mask)) return;
    int start = slow ? 32 : 0, n = slow ? 24 : 32;
    int flip = (side ? 0x70 : 0) ^ ((b->nplist[side][0] & 4) ? 7 : 0);
    int color = side ? 8 : 0;
    NnueAcc *p = cur;
    while (p > g_nnue_acc && (*state(p, side) & mask) == (slow ? 4 : 1)) --p;
    int reverse = *state(p, side) & mask;
    if (reverse) {
        int32_t *dst = part(cur, side, slow);
        const int32_t *rows[32];
        int nr = 0;
        for (int c = 0; c < 2; ++c) {
            for (int k = 0; k < b->npcount[c] + b->pwcount[c]; ++k) {
                int sq = k < b->npcount[c] ? b->nplist[c][k] : b->pwlist[c][k - b->npcount[c]];
                rows[nr++] = W0_PTR(b->sq[sq] ^ color, sq ^ flip) + start;
            }
        }
#ifdef __m68k__
        refresh_part(dst, g_nnue_b0 + start, rows, nr, n);
#else
        memcpy(dst, g_nnue_b0 + start, n * sizeof(*dst));
        for (int r = 0; r < nr; ++r)
            for (int j = 0; j < n; ++j) dst[j] = (uint32_t)dst[j] + rows[r][j];
#endif
        ready(cur, side, slow, flip);
    }
    /* Crossings refresh on the actual board and backfill to the boundary,
     * never across it. Otherwise advance from the closest clean ancestor. */
    NnueAcc *from = reverse ? cur : p;
    while (from != (reverse ? p : cur)) {
        NnueAcc *to = reverse ? from - 1 : from + 1;
        const NnueAcc *m = reverse ? from : to;
        const int32_t *src = part(from, side, slow);
        int32_t *dst = part(to, side, slow);
        const int32_t *del = W0_PTR(m->mv_pc ^ color, m->mv_from ^ flip) + start;
        const int32_t *add = W0_PTR(m->mv_to_pc ^ color, m->mv_to ^ flip) + start;
        const int32_t *cap = m->cap_pc ? W0_PTR(m->cap_pc ^ color, m->cap_sq ^ flip) + start : NULL;
#ifdef __m68k__
        if (!reverse) step_part(dst, src, del, add, cap, n);
        else
#endif
        for (int j = 0; j < n; ++j) {
            uint32_t diff = (uint32_t)add[j] - del[j];
            if (cap) diff -= cap[j];
            dst[j] = reverse ? (uint32_t)src[j] - diff : (uint32_t)src[j] + diff;
        }
        if (m->rk_pc) {
            del = W0_PTR(m->rk_pc ^ color, m->rk_from ^ flip) + start;
            add = W0_PTR(m->rk_pc ^ color, m->rk_to ^ flip) + start;
            for (int j = 0; j < n; ++j) {
                uint32_t diff = (uint32_t)add[j] - del[j];
                dst[j] = reverse ? (uint32_t)dst[j] - diff : (uint32_t)dst[j] + diff;
            }
        }
        ready(to, side, slow, flip);
        from = to;
    }
}

static void sync_parts(const Board *b, NnueAcc *cur, int full)
{
    for (int c = 0; c < 2; ++c) {
        fill_view(b, cur, c, 0);
        if (full) fill_view(b, cur, c, 1);
    }
}

const NnueAcc *q_sync(const Board *b)
{
    NnueAcc *cur = b->acc;
    if (!cur) {
        cur = g_nnue_acc;
        cur->dirty_w = cur->dirty_b = 2;
    }
    if (!((cur->dirty_w | cur->dirty_b) & 3)) return cur;
#ifdef __m68k__
    NnueAcc *p = cur;
    while (p > g_nnue_acc && p->dirty_w == 1 && p->dirty_b == 1 && !p->rk_pc) --p;
    if (!((p->dirty_w | p->dirty_b) & 3)) {
        for (++p; p <= cur; ++p) q_nnue_apply_both_m68k(p - 1, p);
        return cur;
    }
#endif
    sync_parts(b, cur, 0);
    return cur;
}
#ifdef __m68k__
#pragma GCC pop_options
#endif
