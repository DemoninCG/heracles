#ifndef SIMPLE_PLAYER_H
#define SIMPLE_PLAYER_H

#include "board.h"

/* The entire contract between a player and the fixed-work UCI driver.
 * Leave the board unchanged. Zero means no limit on that dimension. */
typedef struct {
    HMove move;
    int score, depth;
    uint32_t nodes;
} Result;

void new_game(void);
Result choose_move(Board *b, uint32_t nodes, int depth, void (*report)(Result));

#endif
