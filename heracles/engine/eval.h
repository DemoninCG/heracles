#ifndef HERACLES_EVAL_H
#define HERACLES_EVAL_H

#include "board.h"

/* Initialize PSQT_SWAR and evaluation lookup tables */
void eval_init_tables(void);
void eval_clear_cache(void);

/* Static evaluation from side-to-move's perspective (centipawns) */
Score eval_position(const Board *b);

/* Lazy static evaluation: skips non-pawn loop when fast (PSQT + PawnHash) is far outside [alpha, beta] */
Score eval_position_lazy(const Board *b, Score alpha, Score beta);

#ifdef HERACLES_KPK_DTZ
/* Only for legal positions with two kings and one pawn. */
int kpk_dtz(const Board *b);
#endif

#ifdef HERACLES_SMALL_WDL
/* Only for legal positions with two kings and one pawn. */
int kpk_wdl(const Board *b);
#endif

/* Simple piece values for MVV-LVA / SEE / delta pruning */
extern const Score PIECE_VAL_MG[8];
extern const Score PIECE_VAL_EG[8];

#endif /* HERACLES_EVAL_H */
