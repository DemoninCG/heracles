#include "host_wdl.h"

#include <stdlib.h>
#include <tbprobe.h>

static unsigned wdl_limit;

void host_wdl_init(void)
{
    const char *path = getenv("HERACLES_TB_PATH");
    const char *limit = getenv("HERACLES_TB_PIECES");
    unsigned requested = limit ? (unsigned)atoi(limit) : 5;
    if (path && tb_init(path)) {
        wdl_limit = requested < TB_LARGEST ? requested : TB_LARGEST;
    }
}

static unsigned piece_count(const Board *b)
{
    return b->npcount[WHITE] + b->npcount[BLACK] + b->pwcount[WHITE] + b->pwcount[BLACK];
}

/* -1/0/+1 from side to move, or 2 for a position with no table. */
int host_wdl_probe(const Board *b)
{
    uint64_t side[2] = {0};
    uint64_t pt[PT_KING + 1] = {0};
    unsigned result;
    int color, i;
    if (piece_count(b) > wdl_limit || b->castle) return 2;
    for (color = 0; color < 2; color++) {
        for (i = 0; i < b->npcount[color]; i++) {
            uint8_t sq = b->nplist[color][i];
            uint64_t bit = UINT64_C(1) << SQ64_TBL[sq];
            side[color] |= bit;
            pt[PC_TYPE(b->sq[sq])] |= bit;
        }
        for (i = 0; i < b->pwcount[color]; i++) {
            uint64_t bit = UINT64_C(1) << SQ64_TBL[b->pwlist[color][i]];
            side[color] |= bit;
            pt[PT_PAWN] |= bit;
        }
    }
    result = tb_probe_wdl(side[WHITE], side[BLACK], pt[PT_KING], pt[PT_QUEEN],
                          pt[PT_ROOK], pt[PT_BISHOP], pt[PT_KNIGHT], pt[PT_PAWN],
                          0, 0, b->ep_sq == SQ_NONE ? 0 : SQ64_TBL[b->ep_sq],
                          b->side == WHITE);
    if (result == TB_RESULT_FAILED) return 2;
    if (result == TB_WIN) return 1;
    if (result == TB_LOSS) return -1;
    return 0;
}

