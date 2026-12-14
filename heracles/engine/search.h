#ifndef HERACLES_SEARCH_H
#define HERACLES_SEARCH_H

#include "board.h"

/* Clock callback returning monotonic ticks (e.g., 60Hz Mac TickCount or host ms) */
typedef uint32_t (*HeraclesTicksFn)(void);
/* Optional periodic poll callback (returns non-zero to abort search early) */
typedef int (*HeraclesPollFn)(void);
/* Optional iteration callback for live UI / UCI info */
typedef void (*HeraclesInfoFn)(int depth, Score score, uint32_t nodes,
                               uint32_t elapsed_ticks, HMove best_move);

typedef struct {
    int             max_depth;      /* 1..MAX_PLY (0 = MAX_PLY) */
    uint32_t        soft_ticks;     /* preferred stop time (0 = unlimited) */
    uint32_t        hard_ticks;     /* hard stop time (0 = unlimited) */
    uint32_t        max_nodes;      /* node limit (0 = unlimited) */
    int             use_book;       /* probe embedded GM opening book */
    HeraclesTicksFn ticks_fn;
    HeraclesPollFn  poll_fn;
    HeraclesInfoFn  info_fn;
} SearchLimits;

typedef struct {
    HMove    best_move;
    HMove    ponder_move;
    Score    score;
    int      depth;
    uint32_t nodes;
    uint32_t elapsed_ticks;
    int      stopped;
    int      from_book;
} SearchResult;

void search_clear_state(void);
void search_alloc_time(uint32_t rem_ticks, uint32_t inc_ticks, int moves_to_go,
                       uint32_t fixed_ticks, uint32_t *out_soft, uint32_t *out_hard);
void search_go(Board *b, const SearchLimits *lim, SearchResult *res);

#endif /* HERACLES_SEARCH_H */
