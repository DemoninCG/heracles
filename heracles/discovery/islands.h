/* D24. Side stream only; keep D20's original observation and checks. */
#include <stdlib.h>
#include <stdio.h>
#include <assert.h>

static FILE *stream;
static void event(unsigned k, unsigned index, unsigned x, unsigned y)
{
    assert(index<MAX_PLY+4 && x<256 && y<256);
    const uint8_t r[] = {k,index,x,y};
    if (!stream) {
        stream = fopen(getenv("ISLAND_TRACE"),"wbx");
        assert(stream);
    }
    assert(fwrite(r,1,sizeof r,stream)==sizeof r);
}

static unsigned mover, source, target;
static void endpoints(const Board *b, HMove m)
{
    source = m&119;
    target = (m>>8)&119;
    mover = b->sq[source];
    assert(PC_COLOR(mover)==b->side && mover && source!=target);
}

static int cell(unsigned pc, unsigned s)
{
    int file = s&7, rank = s>>4;
    assert(!(s&0x88));
    if (pc&8) rank = 7-rank;
    if (file>3) file = 7-file;
    return ((pc&7)-2)*32+rank*4+file;
}

static void edge(const Board *b, int i, int same)
{
    const NnueAcc *a = b->acc;
    assert(a->mv_from==source && a->mv_to==target && a->mv_pc==mover);
    assert(!b->sq[source] && b->sq[target]==a->mv_to_pc);
    if (same) {
        assert(mover==b->sq[target] && !a->cap_pc && !a->rk_pc);
        unsigned x = cell(mover,source), y = cell(mover,target);
        assert(x<128 && y<128);
        event(2,i,x,y);
    } else event(1,i,0,0);
}
