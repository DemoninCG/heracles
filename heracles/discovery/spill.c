/* D58. One played leg per process. Reuse D53's state checks and lines. */
#define main unused_snapshot_main
#include "inherit.c"
#undef main

int main(int argc,char **argv)
{
    Board b;
    char line[80];
    assert(argc==2 && sizeof(TTEntry)==12 && sizeof spare[0]==131072);
    events=fopen(argv[1],"wbx");
    assert(events);
    board_init_tables();
    assert(tt_init(2097152) && g_mask==65535 && tt_size_bytes()==1572864);
    reset(&b);
    while (fgets(line,sizeof line,stdin)) {
        if (line[0]=='+') {
            HMove m=move_from_str(&b,line+1);
            assert(m && play_game_move(&b,m));
        } else {
            unsigned expected;
            SearchResult r;
            SearchLimits lim={0};
            char move[8];
            const Board before=b;
            assert(line[0]=='?' && sscanf(line+1,"%u%d%u",&lim.max_nodes,&lim.max_depth,&expected)==3);
            assert(lim.max_nodes==expected+(lim.max_depth ? 64 : 0) && g_age<55);
            lim.info_fn=record;
            search_go(&b,&lim,&r);
            same(&before,&b);
            move_to_str(r.best_move,move);
            printf("%s %d %d %u\n",move,r.score,r.depth,r.nodes);
            report_spill();
            fflush(stdout);
            assert(r.nodes==expected);
        }
    }
    assert(feof(stdin) && !fclose(events));
    tt_free();
    return 0;
}
