static void probe(void)
{
    SearchLimits lim={.max_nodes=LIMIT};
    SearchResult r,t;
    static TTBucket end_tt[BUCKETS];
    static EvalEntry end_eval[EVAL_TT_SIZE];
    static SearchCtx end_ctx;
    snapshot();
    active=1;
    search_go(&live,&lim,&r);
    for (unsigned i=0;i<LIMIT;i++)
        if (callers[i].n) printf("^ %u %s\n",i,callers[i].seen);
    memcpy(end_tt,g_tt,BYTES);
    memcpy(end_eval,g_eval_tt,sizeof g_eval_tt);
    end_ctx=g_ctx;
    restore();
    active=2;
    search_go(&live,&lim,&t);
    assert(selected==visited && t.best_move==r.best_move && t.score==r.score);
    assert(t.nodes==r.nodes && t.depth==r.depth);
    assert(!memcmp(end_tt,g_tt,BYTES) && !memcmp(end_eval,g_eval_tt,sizeof g_eval_tt));
    assert(!memcmp(&end_ctx,&g_ctx,sizeof g_ctx));
    char u[8];
    move_to_str(r.best_move,u);
    printf("%s %d %d %u %u %u %u\n",u,r.score,r.depth,r.nodes,queries,blank,visited);
}
