static void request(const char *line)
{
    unsigned i;
    Site s;
    assert(sscanf(line,"> %u %u %u %d %d %d %d %d %d %d %d %d %d",
                  &i,&s.at,&s.hash,&s.high,&s.ply,&s.move,&s.beta,&s.legal,
                  &s.cap,&s.h,&s.r,&s.action,&s.depth)==13);
    assert(i<s.at && s.at<LIMIT && s.move && !sites[i].move);
    sites[i]=s;
    requested++;
}

static void probe(void)
{
    (void)permute;
    (void)see;
    SearchLimits lim={.max_nodes=LIMIT};
    SearchResult r,t;
    static TTBucket end_tt[BUCKETS];
    static EvalEntry end_eval[EVAL_TT_SIZE];
    static SearchCtx end_ctx;
    snapshot();
    /* First pass with neither words nor probes. Second pass must leave
     * the same context and both complete caches, including the last ply. */
    active=1;
    search_go(&live,&lim,&r);
    memcpy(end_tt,g_tt,BYTES);
    memcpy(end_eval,g_eval_tt,sizeof g_eval_tt);
    end_ctx=g_ctx;
    restore();
    active=2;
    search_go(&live,&lim,&t);
    assert(requested==completed && t.best_move==r.best_move && t.score==r.score);
    assert(t.nodes==r.nodes && t.depth==r.depth);
    assert(!memcmp(end_tt,g_tt,BYTES) && !memcmp(end_eval,g_eval_tt,sizeof g_eval_tt));
    assert(!memcmp(&end_ctx,&g_ctx,sizeof g_ctx));
    char u[8];
    move_to_str(r.best_move,u);
    printf("%s %d %d %u\n",u,r.score,r.depth,r.nodes);
}
