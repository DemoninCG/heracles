/* N3: on the host only, after NNUE + material, before endgame routing.
 * This rescan is the score definition, not a proposed guest implementation. */
#include "pesto.h"
static Score blend(const Board *b, Score raw)
{
#if BLEND == 1
    int mat = b->side == WHITE ? b->mat : -b->mat;
    return (7*raw + mat) / 8;
#else
    int mg = 0, eg = 0;
    for (int s = 0; s < 64; ++s) {
        int pc = b->sq[SQ88_TBL[s]];
        if (!pc) continue;
        int p = PC_TYPE(pc)-1, sign = PC_COLOR(pc) == b->side ? 1 : -1;
        int sq = PC_COLOR(pc) == WHITE ? (s ^ 56) : s;
        mg += sign * pesto_pst[0][p][sq];
        eg += sign * pesto_pst[1][p][sq];
#if BLEND == 2
        mg += sign * pesto_value[0][p];
        eg += sign * pesto_value[1][p];
#endif
    }
    int phase = b->phase > 24 ? 24 : b->phase;
    int score = (mg*phase + eg*(24-phase)) / 24;
#if BLEND == 2
    return (7*raw + score) / 8;
#elif BLEND == 3
    return raw + score/8;
#else
#error "Unknown PeSTO control"
#endif
#endif
}
