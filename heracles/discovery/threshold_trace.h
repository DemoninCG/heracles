/* Observe the two logical completions even when a single C frame
 * handled both. First-charge exits do not emit a fictitious Q return. */
static unsigned q_starts, fused, only_ab, stop_ab, stop_q, checked_zero;

static Score logged_q(Board *b,Score a,Score z,int p,int mode)
{
    unsigned starts=q_starts, n=g_ctx.nodes;
    assert(mode>=0 && mode<=2);
    Score r=BODY_Q(b,a,z,p,mode);
    if (!mode) {
        ++fused;
        if (q_starts==starts) {
            assert(g_ctx.nodes==n+1);
            ++only_ab;
            stop_ab+=!!g_ctx.stopped;
            return r;
        }
        assert(g_ctx.nodes>=n+2);
        if (g_ctx.stopped && g_ctx.nodes==n+2) ++stop_q;
    }
    assert(q_starts>starts);
    returned(1,p,g_ctx.nodes,r,tt_proof[p],g_ctx.stopped);
    return r;
}

#undef TQ
#define TQ logged_q
static Score logged_ab(Board *b,int d,Score a,Score z,int p,int n,int i)
{
    assert(p>=0 && p<64 && d>=0 && d<=127 && (p || d));
    assert((i==0 || i==1) && (n==0 || n==1));
    if (!d && i) ++checked_zero;
    Score r=BODY_STEP(b,d,a,z,p,n,i);
    returned(0,p,g_ctx.nodes,r,tt_proof[p],g_ctx.stopped);
    return r;
}
#undef TAB
#define TAB logged_ab
