/* D28 host only. Save a witness from the pre-move board, not from
 * NnueAcc: the producer and the two-view consumer are checked separately. */
#include <assert.h>
#include <stdio.h>

typedef struct { uint8_t pc, f, placed, t, victim, at; } Edge;
static Edge incoming[MAX_PLY+4];

static void witness_edge(const Board *b, unsigned m)
{
    if (!b->acc) return;
    int i = b->acc-g_nnue_acc+1;
    assert(i>0 && i<MAX_PLY+4);
    Edge *e = &incoming[i];
    e->f = m&119;
    e->t = (m>>8)&119;
    e->pc = b->sq[e->f];
    assert(e->pc && e->pc/8==b->side);
    e->placed = (m&128) ? 8*b->side+2+!!(m&8)+2*!!(m&2048) : e->pc;
    e->at = e->t;
    if ((m&0x8888)==0x8008) e->at += b->side ? 16 : -16;
    e->victim = b->sq[e->at];
    assert(!!(m&32768)==!!e->victim);
}

static void demanded_edges(const Board *b)
{
    const NnueAcc *a = b->acc;
    if (!a) return;
    const NnueAcc *p = a;
    while (p>g_nnue_acc && p->dirty_w==1 && p->dirty_b==1 && !p->rk_pc) --p;
    if (p->dirty_w || p->dirty_b || p==a) return;
    const uint8_t wx = (b->nplist[0][0]&4) ? 7 : 0;
    const uint8_t bx = (b->nplist[1][0]&4) ? 119 : 112;
    assert(p->w_xor==wx && p->b_xor==bx);
    while (p<a) {
        ++p;
        Edge e = incoming[p-g_nnue_acc];
        assert(p->mv_pc==e.pc && p->mv_to_pc==e.placed);
        assert(p->mv_from==e.f && p->mv_to==e.t);
        assert(p->cap_pc==e.victim && (!e.victim || p->cap_sq==e.at));
        uint8_t record[] = {e.pc,e.f,e.placed,e.t,e.victim,e.at,wx,bx};
        assert(fwrite(record,1,8,stdout)==8);
    }
}
