/* D33: host observer, included only in the private copy of search.c.
 * A parent is an invocation, not a ply, position key, or iteration. */
#include <assert.h>

typedef struct {
    unsigned entry;
    int far, cheap, retried;
} Siblings;

typedef struct {
    unsigned before, middle;
    int bits, scout, stopped;
} Offer;

static unsigned offers;

static void begin_offer(Offer *e, const Siblings *s, const Board *child, HMove m,
                        int p, int d, int r, int ordinal, int quiets, int h,
                        int improving, int value, int alpha, int best, int pt)
{
    e->before = g_ctx.nodes;
    e->bits = (d<=4) | ((d-1-r==1)<<1) | ((r>=3)<<2) | ((ordinal>=6)<<3) |
              ((quiets>=3)<<4) | ((h<=0)<<5) | ((h<0)<<6) | ((!improving)<<7) |
              ((value<=alpha-64)<<8) | ((pt!=PT_PAWN)<<9) | ((best<=alpha-32)<<10) |
              (s->far<<11) | (s->cheap<<12) | (s->retried<<13);
    assert(child->sq[MV_TO88(m)]==MAKE_PC(child->side^1,pt));
    assert(g_ctx.move_stack[p]==m && value==g_ctx.eval_stack[p]);
    if (offers++ % 997 == 0) {
        fprintf(stderr,"V %u %u %u ",e->before,child->side,child->halfmove);
        for (int i=0;i<64;i++) fprintf(stderr,"%x",child->sq[SQ88_TBL[i]]);
        for (int i=0;i<=p;i++) fprintf(stderr," %u",g_ctx.move_stack[i]);
        fputc('\n',stderr);
    }
}

static void finish_offer(const Offer *e, Siblings *s, HMove m, int p, int d, int r,
                         int ordinal, int quiets, int h, int improving, int value,
                         int alpha, int best, int pt, int sc)
{
    fprintf(stderr,"%u %u %u %u %d %d %d %d %d %d %d %d %d %d %d %u %d %d %d %d %d\n",
            s->entry,e->before,e->middle,g_ctx.nodes,p,d,r,ordinal,quiets,h,improving,
            value,alpha,best,pt,m,e->bits,e->scout,sc,e->stopped,g_ctx.stopped);
    if (!g_ctx.stopped) {
        s->far = e->scout<=alpha-32;
        s->cheap = e->middle-e->before<=2;
        s->retried |= e->scout>alpha;
    }
}
