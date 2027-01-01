/* Independent, cold 3.6 full-window root searches. FEN-only labels deliberately
 * have no repetition history. The two completed depths must agree at beta. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include "engine_unity.c"

static int scores[MAX_PLY+1],done;
static void iteration(int d,Score score,uint32_t n,uint32_t t,HMove m) {
    (void)n; (void)t; (void)m;
    scores[d]=score;
    done=d;
}
int main(void) {
    Board b;
    board_init_tables();
    assert(tt_init(1u<<20));
    char buf[256];
    while (fgets(buf,sizeof buf,stdin)) {
        char *fen;
        int d=strtol(buf,&fen,10);
        assert(d>=5 && d<=9);
        assert(board_set_fen(&b,fen+1));
        tt_clear(); g_age=0;
        search_clear_state();
        memset(g_eval_tt,0,sizeof g_eval_tt);
        SearchLimits lim={.max_depth=d,.max_nodes=32768,.info_fn=iteration};
        SearchResult r;
        done=0;
        search_go(&b,&lim,&r);
        if (done==d) printf("%d %d %u\n",scores[d-1],scores[d],r.nodes);
        else printf("x x %u\n",r.nodes);
    }
    return 0;
}
