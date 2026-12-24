#ifndef HERACLES_SEARCH_H
#define HERACLES_SEARCH_H

#include "board.h"
#include "version.h"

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

#if defined(HERACLES_SWITCHBOARD) || defined(HERACLES_FEATURES)
#if defined(HERACLES_SWITCHBOARD) && defined(HERACLES_FEATURES)
#error "runtime switches (HERACLES_SWITCHBOARD) or a fixed feature set (HERACLES_FEATURES), not both"
#endif
#define HERACLES_SB 1
/* Feature bits: runtime switches on the host switchboard (UCI "setoption name
 * SW_<NAME> value 0|1"), or a fixed set compiled in (HERACLES_FEATURES). */
#define SW_SPC       0x0001u
#define SW_LMRDS     0x0002u
#define SW_ALPHARED1 0x0004u
#define SW_DRAW      0x0008u
/* F2 ports of the review/search-ideas EXP_* flags (search.c, "F2 ports") */
#define SW_QSMC      0x0010u
#define SW_CORR      0x0020u
#define SW_CONTH     0x0040u
#define SW_SE        0x0080u
#define SW_R50       0x0100u
#define SW_HIND      0x0200u
#define SW_THREAT    0x0400u
#endif
#ifdef HERACLES_SWITCHBOARD
extern uint32_t g_sw;
void search_full_reset(void);
#endif

#endif /* HERACLES_SEARCH_H */
