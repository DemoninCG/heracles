static void iteration(int d,Score s,uint32_t n,uint32_t ticks,HMove m)
{
    (void)ticks;
    printf("@ %d %d %u %u\n",d,s,n,m);
}

static int play(unsigned limit,int target)
{
    restore();
    queries=less=more=0;
    SearchLimits lim={.max_nodes=limit,.max_depth=target,.info_fn=iteration};
    SearchResult r;
    search_go(&live,&lim,&r);
    char u[8];
    move_to_str(r.best_move,u);
    Undo undo;
    assert(r.best_move && make_move(&live,r.best_move,&undo));
    unmake_move(&live,&undo);
    printf("%d %d %s %d %d %u %d %d %d\n",arm,target,u,r.score,r.depth,r.nodes,queries,less,more);
    return r.depth;
}

static void probe(void)
{
    snapshot();
    int target=0;
    for (arm=0;arm<ARMS;arm++) {
        int level=play(arm==1 ? 90112 : arm==2 ? 106496 : 98304,0);
        if (!arm) target=level;
        if (level<target) play(393216,target);
    }
    restore();
    arm=0;
}
