/* Null-perturbation control: same warm state, node budget shifted by +-64/128. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "board.c"
#include "movegen.c"
#include "nnue.c"
#include "search.h"
#include "eval.c"
#include "tt.c"
#include "book.c"
#include "search.c"
enum { BYTES=2097152 };
static struct { Board b; SearchCtx ctx; TTBucket table[BYTES/16]; EvalEntry eval[EVAL_TT_SIZE]; NnueAcc acc[MAX_PLY+4]; uint8_t age; } warm;
static Board live;
static void snapshot(void){ warm.b=live; warm.ctx=g_ctx; warm.age=g_age; memcpy(warm.table,g_tt,BYTES); memcpy(warm.eval,g_eval_tt,sizeof g_eval_tt); memcpy(warm.acc,g_nnue_acc,sizeof g_nnue_acc); }
static void restore(void){ live=warm.b; g_ctx=warm.ctx; g_age=warm.age; memcpy(g_tt,warm.table,BYTES); memcpy(g_eval_tt,warm.eval,sizeof g_eval_tt); memcpy(g_nnue_acc,warm.acc,sizeof g_nnue_acc); }
static void probe(void){
    static const int budgets[]={1408,1472,1536,1600,1664,16384};
    snapshot(); printf("[");
    for (int i=0;i<6;i++){ SearchLimits l={.max_nodes=budgets[i]}; SearchResult r; restore(); search_go(&live,&l,&r);
        char u[8]; move_to_str(r.best_move,u); printf("%s[\"%s\",%d]",i?",":"",u,r.score); }
    puts("]"); restore();
}
int main(void){
    char line[128]; board_init_tables(); assert(tt_init(BYTES)); search_clear_state();
    while (fgets(line,sizeof line,stdin)) {
        if (line[0]=='!') board_set_startpos(&live);
        else if (line[0]=='+') { HMove m=move_from_str(&live,line+1); Undo u; assert(m && make_move(&live,m,&u)); }
        else if (line[0]=='*') probe();
        else { SearchLimits lim={0}; SearchResult r; int s,d; unsigned n; char want[8],got[8];
            assert(sscanf(line,"? %u%d%7s%d%d%u",&lim.max_nodes,&lim.max_depth,want,&s,&d,&n)==6);
            search_go(&live,&lim,&r); move_to_str(r.best_move,got);
            assert(!strcmp(want,got) && r.score==s && r.depth==d && r.nodes==n); }
    }
    return 0;
}
