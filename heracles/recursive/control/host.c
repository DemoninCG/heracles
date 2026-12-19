/* A private shared object per seat. Board and cache lifetime is one game. */
#include <assert.h>
#include "engine_unity.c"

static Board live;
static TTBucket slots[2097152/sizeof(TTBucket)];

void start_player(void)
{
    board_init_tables();
    assert(tt_init_buf(slots,sizeof slots));
    assert(tt_size_bytes()==2097152 && sizeof(g_eval_tt)==262144);
    memset(&g_ctx,0,sizeof g_ctx);
    memset(g_eval_tt,0,sizeof g_eval_tt);
    memset(g_nnue_acc,0,sizeof g_nnue_acc);
    search_clear_state();
    board_set_startpos(&live);
}

void play_uci(const char *s)
{
    Undo u;
    HMove m=move_from_str(&live,s);
    assert(m && make_move(&live,m,&u));
}

const char *choose_uci(int n,int *out)
{
    static char uci[8];
    SearchLimits lim={.max_nodes=n};
    SearchResult r;
    search_go(&live,&lim,&r);
    assert(r.best_move && r.nodes>0 && r.nodes<=(unsigned)n);
    move_to_str(r.best_move,uci);
    out[0]=r.score; out[1]=r.depth; out[2]=r.nodes;
    return uci;
}
