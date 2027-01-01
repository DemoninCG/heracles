/* Deferred diagnostic: host copy of the full search with the same edits as the guest. */
#include <assert.h>
#include <stdio.h>
#include "engine_unity.c"

static void dump(const char *file) {
    FILE *fp=fopen(file,"wb");
    assert(fp);
    fwrite(&correction,1,sizeof correction,fp);
    fwrite(continuation,1,sizeof continuation,fp);
    fwrite(g_eval_tt,1,sizeof g_eval_tt,fp);
    assert(!fclose(fp));
}
int main(int argc,char **argv) {
    Board b;
    board_init_tables();
    assert(tt_init(1048576));
    char buf[8192],text[8];
    while (fgets(buf,sizeof buf,stdin)) {
        buf[strcspn(buf,"\r\n")]=0;
        if (!strcmp(buf,"new")) {
            tt_clear();
            g_age=0;
            memset(g_eval_tt,0,sizeof g_eval_tt);
            search_clear_state();
            board_set_startpos(&b);
        } else if (buf[0]=='+') {
            HMove m=move_from_str(&b,buf+1);
            Undo u;
            assert(m && make_move(&b,m,&u));
        } else if (buf[0]=='?') {
            SearchResult r;
            SearchLimits lim={.max_nodes=atoi(buf+1)};
            search_go(&b,&lim,&r);
            move_to_str(r.best_move,text);
            printf("[\"%s\",%d,%d,%u]\n",text,r.score,r.depth,r.nodes);
        } else assert(board_set_fen(&b,buf));
    }
    if (argc>1) dump(argv[1]);
    return 0;
}
