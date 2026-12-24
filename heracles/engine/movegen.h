#ifndef HERACLES_MOVEGEN_H
#define HERACLES_MOVEGEN_H

#include "board.h"

/* Generate all pseudo-legal moves. Returns move count. */
int movegen_all(const Board *b, HMove *moves);

/* Generate pseudo-legal captures and queen promotions (for Quiescence Search). */
int movegen_tactical(const Board *b, HMove *moves);

/* Fast delta-filtered tactical generator for QSearch: only captures with victim >= min_vic_pt (plus Q promos). */
int movegen_tactical_q(const Board *b, HMove *moves, int min_vic_pt);

/* Generate pseudo-legal quiet moves only (plus underpromotions) for staged movegen. */
int movegen_quiet(const Board *b, HMove *moves);
int gen_castles(const Board *b, HMove *moves);

/* Generate strictly legal moves (filters via make/unmake). */
int movegen_legal(Board *b, HMove *moves);

/* Perft node counter for correctness verification. */
uint64_t perft(Board *b, int depth);

#endif /* HERACLES_MOVEGEN_H */
