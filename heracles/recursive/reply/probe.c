static SearchResult branch(int intervention)
{
    SearchLimits lim={.max_nodes=16384};
    SearchResult r;
    mode=intervention;
    serial=caught=0;
    restore();
    search_go(&live,&lim,&r);
    assert(caught==(mode!=CENSUS));
    return r;
}

static void show_return(Return r)
{
    printf(",[%d,%d,%d,%d,%d,%d]",r.move,r.score,r.work,r.tries,r.pos_a,r.pos_b);
}

static void probe(void)
{
    snapshot();
    kept=completed=0;
    SearchResult root=branch(CENSUS);
    char u[8];
    move_to_str(root.best_move,u);
    printf("[[\"%s\",%d,%d,%u],%u,%u,[",u,root.score,root.depth,root.nodes,serial,completed);
    for (int i=0;i<kept;i++) {
        Event e=target=taken[i].e;
        Return normal=taken[i].r;
        if (i) printf(",");
        printf("[[%u,%u,%u,%u,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,"
               "%d,%d,%d,%d,%d,%d,%d,%d,%d,%d]",
               e.id,e.rank,e.at,e.hash,e.hi,e.iteration,e.ply,e.depth,e.beta,
               e.stat,e.eval,e.phase,e.improving,e.legal,e.nq,e.tt,e.prev,e.a,
               e.alt,e.ha,e.hb,e.ca,e.cb,e.pca,e.pcb,e.prior,e.left);
        int zero=!(e.hash&15);
        if (zero) {
            branch(ZERO);
            assert(!memcmp(&normal,&answer,sizeof answer));
        }
        printf(",%d",zero);
        show_return(normal);
        branch(EXCHANGE);
        show_return(answer);
        if ((answer.score>=e.beta)!=(normal.score>=e.beta)) {
            branch(FULL);
            show_return(answer);
        }
        printf("]");
    }
    puts("]]");
    mode=0;
    restore();
}
