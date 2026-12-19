/* D54. One fresh process per leg. Share D53's checked state operations.
   PLAIN links the original unity source without the dual-table hooks. */
#define main unused_d53_main
#include "inherit.c"
#undef main

static void unpack(FILE *f, const Board *b, Snapshot *s)
{
    uint32_t n;
    int last=-1;
    s->board=*b;
    assert(fread(&n,4,1,f)==1 && n<=65536);
    assert(fread(&s->age,1,1,f)==1 && s->age<63);
    assert(fread(s->counter,sizeof s->counter,1,f)==1);
    assert(fread(s->quiet,sizeof s->quiet,1,f)==1);
    assert(fread(s->capture,sizeof s->capture,1,f)==1);
    /* saved[] starts zero in this new process. */
    for (unsigned j=0;j<n;++j) {
        uint16_t k;
        assert(fread(&k,2,1,f)==1 && k>last);
        assert(fread(&s->tt[k],24,1,f)==1);
        last=k;
    }
}

#ifndef PLAIN
static void summarize(FILE *f, int i)
{
    const Snapshot *s=&saved[i];
    uint32_t n=0, hits=0, probes=0;
    for (int k=0;k<65536;++k) {
        assert(prior[i][k]<=needed[i][k] && needed[i][k]<=touched[k]);
        n+=needed[i][k];
        hits+=prior[i][k];
        probes+=touched[k];
    }
    printf("P %d %u %u %u\n",i,probes,n,hits);
    if (!f) return;
    assert(fwrite(&n,4,1,f)==1 && fwrite(&s->age,1,1,f)==1);
    assert(fwrite(s->counter,sizeof s->counter,1,f)==1);
    assert(fwrite(s->quiet,sizeof s->quiet,1,f)==1);
    assert(fwrite(s->capture,sizeof s->capture,1,f)==1);
    for (int k=0;k<65536;++k) {
        if (!needed[i][k]) continue;
        uint16_t ix=k;
        assert(fwrite(&ix,2,1,f)==1 && fwrite(&s->tt[k],24,1,f)==1);
    }
}
#endif

static void run(Board *b, const char *line)
{
    SearchLimits lim={0};
    SearchResult r;
    const Board before=*b;
    char move[8];
    assert(sscanf(line,"? %u%d",&lim.max_nodes,&lim.max_depth)==2);
    assert((lim.max_nodes>0)!=(lim.max_depth>0));
    if (!lim.max_nodes) lim.max_nodes=1048576;
    lim.info_fn=record;
    search_go(b,&lim,&r);
    same(&before,b);
    work+=r.nodes;
    move_to_str(r.best_move,move);
    printf("%s %d %d %u\n",move,r.score,r.depth,r.nodes);
    assert(r.nodes<=lim.max_nodes && (!lim.max_depth || r.nodes<1048576));
    printf("A %04x",r.ponder_move);
#ifndef PLAIN
    if (active)
        printf(" %u %u %u %u %u",reads,writes,raw_diff,move_diff,bound_diff);
#endif
    putchar('\n');
    fflush(stdout);
}

int main(int argc, char **argv)
{
    Board b;
    int snaps=0, targets=0;
    char line[80];
    assert(argc==4 && sizeof(TTBucket)==24 && sizeof(HMove)==2);
    int collect=!strcmp(argv[1],"collect");
    FILE *f=fopen(argv[2],collect ? "wbx" : "rb");
    assert(f);
#ifdef PLAIN
    assert(!collect);
#else
    trace=fopen(argv[3],"wbx");
    assert(trace);
#endif
    board_init_tables();
    assert(tt_init(2097152) && g_nbuckets==65536 && tt_size_bytes()==1572864);
    while (fgets(line,sizeof line,stdin)) {
        if (line[0]=='!') {
            assert(!targets);
            reset(&b);
        } else if (line[0]=='+') {
            HMove m=move_from_str(&b,line+1);
            assert(m && play_game_move(&b,m));
        } else if (line[0]=='@') {
            assert(collect && snaps<2 && line[1]-'0'==snaps);
            snapshot(&b,snaps++);
        } else if (line[0]=='*') {
            assert(!collect && !snaps);
            while (snaps<2) unpack(f,&b,&saved[snaps++]);
            assert(fgetc(f)==EOF && feof(f) && saved[0].age==saved[1].age);
        } else if (line[0]=='=') {
            int mask;
            assert(snaps==2 && sscanf(line+1,"%d",&mask)==1 && mask>=0 && mask<16);
            restore(&b,(mask>>1)&3);
#ifdef PLAIN
            assert(mask==15*targets);
#else
            assert(mask==targets);
            active=1;
            bank=(mask>>1)&1;
            hint=mask&1;
            memcpy(partner,saved[1-bank].tt,sizeof partner);
            memset(cold,0,sizeof cold);
            reads=writes=raw_diff=move_diff=bound_diff=0;
#endif
            ++targets;
        } else {
            run(&b,line);
        }
    }
    assert(feof(stdin) && snaps==2);
#ifdef PLAIN
    assert(targets==2);
#else
    assert(targets==16 && !fclose(trace));
    for (int i=0;i<2;++i) summarize(collect ? f : NULL,i);
#endif
    assert(!fclose(f));
    printf("TOTAL %lu\n",work);
    tt_free();
    return 0;
}
