/* D55. R chronological, R sparse, Y chronological, Y sparse.
   Same board prefix, calls and stop instructions in each comparison. */
#include "stamp_relay.h"

int main(int argc,char **argv)
{
    Board b;
    char line[80];
    int side=0,remaining=0;
    assert(argc==3);
    FILE *pack=fopen(argv[1],"rb");
    stamp_events=fopen(argv[2],"wbx");
    assert(pack && stamp_events);
    board_init_tables();
    assert(tt_init(2097152));
    while (fgets(line,sizeof line,stdin)) {
        if (line[0]=='!') {
            assert(!remaining && side<2);
            reset(&b);
        } else if (line[0]=='+') {
            HMove m=move_from_str(&b,line+1);
            assert(m && play_game_move(&b,m));
        } else if (line[0]=='*') {
            assert(!remaining && side<2);
            unpack(pack,&b,saved);
            assert(g_age==saved->age);
            remaining=2;
        } else {
            assert(line[0]=='?');
            if (remaining==1) restore(&b,0);
            run(&b,line);
            stamp_report();
            if (remaining && !--remaining) ++side;
        }
    }
    assert(feof(stdin) && side==2 && fgetc(pack)==EOF && feof(pack));
    assert(!fclose(pack) && !fclose(stamp_events));
    tt_free();
    return 0;
}
