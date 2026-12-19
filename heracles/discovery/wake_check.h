/* Independent host test on all rejected AB entries. Distance is the
 * disjunction of the allowed future plies, rather than a specialized
 * starting distance/stride. Input is one byte per residue from Python. */
typedef struct {
    unsigned at,slot,writer;
    int beta,score;
} Offer;

static void check_tree(const Board *b,const TTEntry *e,unsigned head,int i)
{
    const Dependencies *a=audit_slot(e);
    for (unsigned n=head;n;n=forest[n].sibling) {
        const OrbitEdge *x = &forest[n];
        assert(n<=allocated && x->child<n && x->sibling<n && i<=a->span);
        assert(wide_bit(a,x->key) && projected_bit(e->context,x->key));
        for (int d=1;d<=b->halfmove && d+b->rep_start<=b->ply;++d)
            if (i+d>=4 && (i+d)%2==0) assert(x->key!=previous(b,d));
        ++stats[VISITED];
        fprintf(stderr," %llu",(unsigned long long)(((uint64_t)i<<48)|x->key));
        check_tree(b,e,x->child,i+1);
    }
}

static int examine(Offer *offer,const Board *b,const TTEntry *e,int p,int depth,
                   int pv,int alpha,int beta)
{
    ++stats[DENIED];
    ownership(e);
    unsigned slot=root_number(e);
    assert(owner_key[slot]==live_key(b) && !proof_usable(e,b));
    if (p==0 || pv || depth>e->depth) return 0;
    assert(depth>0 && beta==alpha+1);
    int score=e->score;
    if (abs(score)>28872) score+=score<0 ? p : -p;
    int flag=e->flags_age%4;
    assert(flag && score==tt_score_to_search(e->score,p));
    if (flag==2 && score<beta) return 0;
    if (flag==3 && score>alpha) return 0;
    ++stats[DIRECT];
    const Dependencies *a=audit_slot(e);
    int span=a->span;
    int word=e->context;
    if (a->synthetic || a->draw || b->rep_start>b->ply || b->ply>=512 ||
        b->ep_sq!=128 || span<1 || span>2 || b->halfmove+span>=100 ||
        (word>>12)!=(span==1 ? 0 : 2)) return 0;
    assert(word && previous(b,0)==live_key(b));
    ++stats[SHORT];
    int known=b->halfmove,blocked=0,overlap=0,matches=0;
    if (known>b->ply-b->rep_start) known=b->ply-b->rep_start;
    for (int d=known;d>=1;--d) {
        uint64_t past=previous(b,d);
        for (int i=1;i<=span;++i) {
            if ((d+i)%2 || d+i<4) continue;
            ++stats[SCANS];
            if (!projected_bit(word,past)) continue;
            ++matches;
            overlap|=wide_bit(a,past);
            if (i==1) {
                ++stats[ONE];
                blocked|=reach[b->castle!=0][b->side][(past^live_key(b))%65536];
            } else if (d==2 && wake_root_rights==0 && b->halfmove>2 && p>2) {
                ++stats[TWO];
                uint64_t step=previous(b,2)^previous(b,1);
                blocked|=projected_bit(word,live_key(b)^step);
            } else blocked=1;
        }
    }
    assert(matches);
    if (blocked) return 0;
    ++stats[GRANTS];
    stats[COARSE]+=overlap;
    stats[OLD_GRANTS]+=written_at[slot]!=turn;
    stats[REGRANTS]+=linked[slot];
    *offer=(Offer){g_ctx.nodes,slot,serial[slot],beta,score};
    if (WAKE_LIVE) {
        fprintf(stderr,"A %u %u %u %u %u %d %d %d %d %d %d %d %d %llu"
                       " %d %d %d %d %d %d %d %d %d %d %d",
                g_ctx.nodes,slot,serial[slot],turn-written_at[slot],linked[slot],
                p,depth,e->depth,flag,e->score,score,alpha,beta,(unsigned long long)live_key(b),
                b->side,b->castle,(int)wake_root_rights,b->ply,b->rep_start,b->halfmove,
                a->clock,word,span,overlap,known);
        for (int d=1;d<=known;++d) fprintf(stderr," %llu",(unsigned long long)previous(b,d));
        fputs(" :",stderr);
        check_tree(b,e,roots[slot],1);
        fputc('\n',stderr);
    }
    return 1;
}

static void finish_offer(Offer o,int score)
{
    if (!o.at) return;
    if (WAKE_LIVE) {
        assert(g_ctx.nodes==o.at && !g_ctx.stopped && score==o.score);
    } else {
        fprintf(stderr,"B %u %u %d %u %u %d %d %d\n",o.at,g_ctx.nodes,!!g_ctx.stopped,
                o.slot,o.writer,o.beta,o.score,score);
    }
}
