/* Compare demanded sums with a rebuild after a delayed child, undo, null
 * and reuse. Host diagnostic for the A-era slot lifecycle only. */
#include <assert.h>
#include <stdio.h>
#include "engine_unity.c"

static unsigned roots, rebuilds, rejected, ep, castles, promotions, mirrors[2], hits;

static void compare(const Board *b)
{
    NnueAcc fresh;
    nnue_refresh_slot(b, &fresh);
    const NnueAcc *a = nnue_sync(b);
    assert(a == b->acc && !a->dirty_w && !a->dirty_b);
    assert(a->w_xor == fresh.w_xor && a->b_xor == fresh.b_xor);
    assert(!memcmp(a->w, fresh.w, sizeof a->w) && !memcmp(a->b, fresh.b, sizeof a->b));
    rebuilds++;
}

static void walk(Board *b, int level)
{
    HMove moves[MAX_MOVES];
    NnueAcc *parent = b->acc;
    int n = movegen_all(b, moves);
    assert(n >= 0 && n <= MAX_MOVES);
    for (int i=0; i<n; ++i) {
        HMove m = moves[i];
        Undo u;
        if (!make_move(b,m,&u)) {
            ++rejected;
            assert(b->acc == parent);
            continue;
        }
        assert(b->acc == parent+1);
        ep += MV_FLAGS(m)==MF_EP;
        castles += MV_FLAGS(m)==MF_CASTLE_K || MV_FLAGS(m)==MF_CASTLE_Q;
        promotions += MV_IS_PROMO(m);
        mirrors[0] += b->acc->dirty_w==2;
        mirrors[1] += b->acc->dirty_b==2;
        if (!level) {
            /* Populate a real cache hit then reinstate the dirty slot.
             * The first legal reply now sees a two-step chain. */
            if (b->phase > 6) {
                NnueAcc dirty = *b->acc;
                g_eval_tt[b->hash & EVAL_TT_MASK].key16 = 0;
                Score sc = eval_position(b);
                assert(!b->acc->dirty_w && !b->acc->dirty_b);
                *b->acc = dirty;
                assert(eval_position(b)==sc && b->acc->dirty_w && b->acc->dirty_b);
                hits++;
            }
            walk(b,1);
        }
        compare(b);
        unmake_move(b,&u);
        assert(b->acc == parent);
        compare(b);
    }
}

int main(void)
{
    Board b;
    char line[512];
    board_init_tables();
    assert(fwrite(g_nnue_w0,sizeof g_nnue_w0,1,stdout)==1);
    assert(fwrite(g_nnue_b0,sizeof g_nnue_b0,1,stdout)==1);
    while (fgets(line,sizeof line,stdin)) {
        assert(board_set_fen(&b,line));
        ++roots;
        b.acc = g_nnue_acc;
        nnue_refresh_slot(&b,b.acc);
        if (!in_check(&b,b.side)) {
            Undo u;
            make_null_move(&b,&u);
            compare(&b);
            unmake_null_move(&b,&u);
            compare(&b);
        }
        walk(&b,0);
    }
    assert(ep && castles && promotions && mirrors[0] && mirrors[1] && hits && rejected);
    fprintf(stderr, "%u %u %u %u %u %u %u %u %u\n", roots,rebuilds,rejected,ep,castles,
            promotions,mirrors[0],mirrors[1],hits);
    return ferror(stdout);
}
