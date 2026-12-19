/* D40. Enter immediately before the logical AB count. Run this program
 * against both the old engine and each new, uninstrumented host build. */
#include <assert.h>
#include <stdio.h>
#include "engine_unity.c"
#ifndef TAB
#define TAB alphabeta
#endif

static int calls;
static int abort_search(void)
{
    assert(g_ctx.nodes==512);
    ++calls;
    return 1;
}

static Board b;
static const char start[] = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
static const char mate[] = "k7/1Q6/2K5/8/8/8/8/8 b - - 0 100";

static void prepare(const char *fen)
{
    memset(&g_ctx,0,sizeof g_ctx);
    search_clear_state();
    tt_clear();
    assert(board_set_fen(&b,fen));
    g_ctx.root_depth=3;
    calls=0;
}

static void test(int p, Score a, Score z, int charge, int stopped, Score wanted, unsigned word)
{
    unsigned first=g_ctx.nodes;
    int check=in_check(&b,b.side);
    tt_proof[p]=0xdaad;
    Score got=TAB(&b,0,a,z,p,1,check);
    assert(g_ctx.nodes==first+charge && g_ctx.stopped==stopped);
    assert(got==wanted && tt_proof[p]==word);
    printf("%d %d %u %u %d %d %04x %d\n",p,check,first,g_ctx.nodes,stopped,got,tt_proof[p],calls);
}

int main(void)
{
    board_init_tables();
    assert(tt_init(2097152));
    for (int k=1;k<=2;++k) {
        prepare(start);
        g_ctx.nodes=64-k;
        g_ctx.lim.max_nodes=64;
        test(3,-100,100,k,1,0,0);
        prepare(start);
        g_ctx.nodes=512-k;
        g_ctx.lim.poll_fn=abort_search;
        test(3,-100,100,k,1,0,0);
        assert(calls==1);
    }
    prepare(start);
    test(3,-SCORE_INF,SCORE_INF,2,0,eval_position(&b),0);
    prepare(start);
    test(MAX_PLY-1,-SCORE_INF,SCORE_INF,1,0,eval_position(&b),0);
    prepare(start);
    test(3,-30000,-28999,1,0,-28997,0);
    prepare(start);
    test(3,28999,30000,1,0,28999,0);
    prepare("7k/8/8/8/8/8/8/4K3 w - - 0 100");
    test(3,-50,50,1,0,0,0);
    prepare("7k/8/8/8/8/8/5Q2/4K3 w - - 100 100");
    test(3,-50,50,1,0,0,PROOF_DIRTY);
    prepare(start);
    const char *cycle[]={"g1f3","g8f6","f3g1","f6g8"};
    for (int i=0;i<4;++i) assert(play_game_move(&b,move_from_str(&b,cycle[i])));
    test(4,-50,50,1,0,0,PROOF_NEED+4);
    prepare("k7/8/1QK5/8/8/8/8/8 b - - 0 100");
    test(3,-50,50,2,0,0,0);
    prepare(mate);
    test(3,-50,50,1,0,-SCORE_MATE+3,0);
    prepare(mate);
    test(6,-50,50,2,0,-SCORE_MATE+6,0);
    tt_free();
    return 0;
}
