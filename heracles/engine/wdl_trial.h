#ifndef HERACLES_WDL_TRIAL_H
#define HERACLES_WDL_TRIAL_H

#ifdef HERACLES_HOST_WDL
#include "host_wdl.h"
#endif

/* Return -1/0/+1 from side to move, or 2 for a position with no table. */
static int trial_wdl_probe(Board *b)
{
#ifdef HERACLES_HOST_WDL
    return host_wdl_probe(b);
#else
    unsigned nonpawns = b->npcount[WHITE] + b->npcount[BLACK];
    unsigned pawns = b->pwcount[WHITE] + b->pwcount[BLACK];
    uint8_t strong, piece;
    HMove legal[MAX_MOVES];
    int i, count;

    if (nonpawns + pawns > 3 || b->castle) return 2;
    if (pawns) return kpk_wdl(b);
    if (nonpawns == 2) return 0;

    strong = b->npcount[WHITE] == 2 ? WHITE : BLACK;
    piece = PC_TYPE(b->sq[b->nplist[strong][1]]);
    if (piece == PT_KNIGHT || piece == PT_BISHOP) return 0;
    if (b->side == strong) return 1;

    /* A bare king draws by taking the major piece or by stalemate. */
    count = movegen_legal(b, legal);
    if (!count) return in_check(b, b->side) ? -1 : 0;
    for (i = 0; i < count; i++) {
        if (MV_IS_CAP(legal[i])) return 0;
    }
    return -1;
#endif
}

#ifdef HERACLES_WDL_CUTOFF
static Score trial_wdl_bound(Board *b, Score alpha, Score beta)
{
    int wdl;
    /* Without DTZ, use decisive bounds only immediately after a zeroing move. */
    if (b->halfmove) return SCORE_NONE;
    wdl = trial_wdl_probe(b);
    if (wdl == 0) return 0;
    if (wdl == 1 && beta <= 1800) return 1800;
    if (wdl == -1 && alpha >= -1800) return -1800;
    return SCORE_NONE;
}
#endif

static int trial_move_wdl(Board *b, HMove move)
{
    Undo undo;
    int wdl;
    if (!make_move(b, move, &undo)) return 2;
    wdl = is_repetition_or_fifty(b) ? 0 : trial_wdl_probe(b);
    unmake_move(b, &undo);
    return wdl == 2 ? 2 : -wdl;
}

static HMove trial_wdl_guard(Board *b, HMove chosen, const HMove *legal, int count)
{
    HMove alternative = MV_NONE;
    int i, played, parent;
    if (count < 2 || b->halfmove >= 80) return chosen;
    parent = trial_wdl_probe(b);
    if (parent < 0 || parent == 2) return chosen;
    played = trial_move_wdl(b, chosen);
    if (played >= parent) return chosen;
    for (i = 0; i < count; i++) {
        HMove move = legal[i];
        if (move == chosen || trial_move_wdl(b, move) != parent) continue;
        if (MV_IS_CAP(move) || PC_TYPE(b->sq[MV_FROM88(move)]) == PT_PAWN) return move;
        if (alternative == MV_NONE) alternative = move;
    }
    return alternative == MV_NONE ? chosen : alternative;
}

#endif
