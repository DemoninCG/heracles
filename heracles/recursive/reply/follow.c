/* R11. Reuse the R10 sampler, replay exactly to the same offer, change
 * the tail order and horizon locally, or follow one intervention to root. */
static void print_root(SearchResult r)
{
    char u[8];
    move_to_str(r.best_move,u);
    printf("[\"%s\",%d,%d,%u]",u,r.score,r.depth,r.nodes);
}

static void probe(void)
{
    char line[128];
    unsigned mask;
    assert(fgets(line,sizeof line,stdin) && sscanf(line,"%u",&mask)==1);
    snapshot();
    kept=completed=0;
    target.id=0;
    SearchResult base=branch(CENSUS);
    printf("[");
    print_root(base);
    printf(",%u,%u",serial,completed);
    assert(mask && mask<(1u<<kept));
    printf(","); print_root(branch(11));
    printf(","); print_root(branch(12));
    for (int i=0;i<kept;i++) if (mask & (1u<<i)) {
        target=taken[i].e;
        printf(",[%d,%u,%u",i,target.id,target.rank);
        show_return(taken[i].r);
        for (int trial=4;trial<10;trial++) {
            branch(trial);
            show_return(answer);
        }
        printf(",");
        print_root(branch(10));
        if (caught) show_return(answer);
        else printf(",null");
        printf(",\"%s\",[",where);
        for (int j=0;j<target.ply;j++) {
            char u[8]="0000";
            if (path_to_event[j]) move_to_str(path_to_event[j],u);
            printf("%s\"%s\"",j ? "," : "",u);
        }
        printf("]]");
    }
    puts("]");
    mode=0;
    restore();
}
