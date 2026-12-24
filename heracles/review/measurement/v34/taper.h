/* Host definition; endpoint entries in sixteenths of a deployed cp. */
#include "table.h"
static Score tapered(const Board *b, int sum, int mat, int bucket)
{
    int mg = 0, eg = 0;
    for (int i = 0; i < 64; ++i) {
        int pc = b->sq[SQ88_TBL[i]];
        if (!pc) continue;
        int sq = PC_COLOR(pc) == WHITE ? i : (i ^ 56);
        int idx = (PC_TYPE(pc)-1)*64 + sq;
        int sign = PC_COLOR(pc) == b->side ? 1 : -1;
        mg += sign * endpoint[idx];
        eg += sign * endpoint[384+idx];
    }
    int phase = b->phase > 24 ? 24 : b->phase;
    int delta = (mg*phase + eg*(24-phase))/24;
    if (bucket >= 3) delta = delta*9/10; /* same K90 gain as the neural path */
    return ((sum+delta) >> 4) + mat;
}
