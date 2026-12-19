/* Independent decision: compare by distance, with no packed records
 * and no shared-root elision in the equality check. */
typedef struct { unsigned at,flags; int score,beta; } FootOffer;

static int fp_relevant(const TTEntry *e,int d,int clock,uint64_t key)
{
    int span=audit_slot(e)->span;
    if (!e->context || e->context>=PROOF_LONG || span+clock>=100) return 1;
    for (int i=1;i<=span;++i)
        if (i+d>=4 && (i+d)%2==0 && fp_hit(e->context,key)) return 1;
    return 0;
}

static int fp_truth(int k,const Board *b,const TTEntry *e,const Original *w,int p)
{
    if (resident[root_number(e)%4096]!=w->serial || w->n<0 ||
        w->n!=fp_length(b) || w->clock!=b->halfmove) return 0;
    int anchor=0;
    if (k>=2) {
        if (w->turn!=fp_turn) return 0;
        anchor=w->p<=w->n ? w->p : 0;
        if (anchor!=(p<=w->n ? p : 0)) return 0;
    }
    int needed=0;
    for (int d=w->n;d;--d) {
        uint64_t old=w->past[d-1], now=fp_past(b,d);
        if (anchor && d>=anchor) {
            assert(old==now);
            continue;
        }
        if (k%2 && !fp_relevant(e,d,w->clock,old) && !fp_relevant(e,d,w->clock,now)) continue;
        if (old!=now || ++needed>4) return 0;
    }
    return 1;
}

static void fp_visit(const Board *b,const TTEntry *e,const Original *w,unsigned head,int i)
{
    const Dependencies *a=audit_slot(e);
    for (unsigned j=head;j;j=forest[j].sibling) {
        const OrbitEdge *x=forest+j;
        assert(j<=allocated && x->child<j && x->sibling<j && i<=a->span);
        assert(fp_hit(e->context,x->key));
        assert((a->bits[x->key%4096/64]>>(x->key%64))&1);
        for (int d=1;d<=w->n;++d)
            if (d+i>=4 && (d+i)%2==0)
                assert((w->past[d-1]==x->key)==(fp_past(b,d)==x->key));
        ++facts[F_VISIT];
        fprintf(stderr," %llu",(unsigned long long)(((uint64_t)i<<48)|x->key));
        fp_visit(b,e,w,x->child,i+1);
    }
}

static unsigned fp_reference(FootOffer *o,const Board *b,const TTEntry *e,int p,
                             int depth,int pv,int alpha,int beta)
{
    ++facts[F_DENIED];
    Original *w=fp_owner(e);
    assert(w->key==fp_key(b) && !proof_usable(e,b) && depth>=1);
    if (!p || pv || depth>e->depth || e->depth<=1) return 0;
    int score=e->score, f=e->flags_age%4;
    if (abs(score)>28872) score+=score<0 ? p : -p;
    assert(score==tt_score_to_search(e->score,p) && f && alpha+1==beta);
    if ((f==2 && score<=alpha) || (f==3 && score>=beta)) return 0;
    ++facts[F_DIRECT];
    unsigned yes=0;
    for (int k=FP_START;k<FP_END;++k)
        if (fp_truth(k,b,e,w,p)) yes|=1u<<k;
    if (!yes) return 0;
    ++facts[F_EVENT];
    int different=0;
    for (int i=0;i<w->n;++i) different|=w->past[i]!=fp_past(b,i+1);
    facts[F_DIFFER]+=different;
    facts[F_OLD]+=w->turn!=fp_turn;
    facts[F_REGRANT]+=w->linked;
    facts[F_SPECIAL]+=e->context>=PROOF_LONG;
    *o=(FootOffer){g_ctx.nodes,yes,score,beta};
    fprintf(stderr,"A %u %u %u %u %u %d %d %d %d %d %d %d %d %d %llu %d %d %d %u %d",
            g_ctx.nodes,yes,root_number(e),w->serial,fp_turn-w->turn,w->linked,
            p,w->p,depth,e->depth,f,e->score,score,beta,(unsigned long long)w->key,
            b->ply,b->rep_start,w->clock,e->context,w->n);
    for (int i=0;i<w->n;++i) fprintf(stderr," %llu",(unsigned long long)w->past[i]);
    for (int i=0;i<w->n;++i) fprintf(stderr," %llu",(unsigned long long)fp_past(b,i+1));
    fputs(" :",stderr);
    if (different) {
        assert(!(yes&5) && e->context<PROOF_LONG && !audit_slot(e)->draw);
        fp_visit(b,e,w,roots[root_number(e)],1);
    }
    fputc('\n',stderr);
    return yes;
}

static void fp_end(FootOffer o,Score score)
{
    if (!o.at) return;
    if (FP_MODE>=0) {
        assert(o.at==g_ctx.nodes && score==o.score && !g_ctx.stopped);
    } else {
        fprintf(stderr,"E %u %u %d %d\n",o.at,g_ctx.nodes,!!g_ctx.stopped,score);
    }
}

static void fp_snapshot(int depth,uint32_t nodes)
{
    fprintf(stderr,"%c %d %u",depth?'I':'R',depth,nodes);
    for (int k=FP_START;k<FP_END;++k)
        for (int i=0;i<FP_FIELDS;++i) fprintf(stderr," %u",bill[k][i]);
    for (int i=0;i<F_TOTAL;++i) fprintf(stderr," %u",facts[i]);
    fputc('\n',stderr);
}
