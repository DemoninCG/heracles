static void print_move(HMove m)
{
    char text[8]="0000";
    if (m) move_to_str(m,text);
    printf("\"%s\"",text);
}

static void one(int edit)
{
    restore();
    SearchLimits cap={.max_nodes=98304};
    SearchResult r;
    armed=1;
    replace=edit;
    found=child_done=cutoff_done=0;
    search_go(&live,&cap,&r);
    assert(found);
    armed=0;
    Undo u;
    assert(r.best_move && make_move(&live,r.best_move,&u));
    unmake_move(&live,&u);
    printf("[[");
    for (int i=0;i<=goal.ply;i++) {
        if (i) putchar(',');
        print_move(path[i]);
    }
    printf("],");
    if (child_done) printf("[%d,%d,%u]",initial,child_score,child_work);
    else printf("null");
    if (cutoff_done) {
        assert(child_done);
        printf(",[");
        print_move(parent_best);
        printf(",%d,%u,%d]",parent_score,parent_work,more);
    } else printf(",null");
    printf(",[");
    print_move(r.best_move);
    printf(",%d,%d,%u]]",r.score,r.depth,r.nodes);
}

static void probe(void)
{
    snapshot();
    char line[256];
    while (fgets(line,sizeof line,stdin)) {
        assert(sscanf(line,"%u%u%u%d%u%d%d%d%d%d%d",&goal.at,&goal.lo,&goal.hi,
            &goal.ply,&goal.move,&goal.beta,&goal.h,&goal.r,&goal.cap,&goal.old,&goal.next)==11);
        putchar('[');
        one(0);
        putchar(',');
        one(1);
        puts("]");
    }
}
