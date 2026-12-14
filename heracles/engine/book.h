#ifndef HERACLES_BOOK_H
#define HERACLES_BOOK_H

#include "board.h"

#define BOOK_MODE_OFF    0
#define BOOK_MODE_BEST   1  /* Tournament mode: always highest-weight verified move */
#define BOOK_MODE_VARIED 2  /* Varied mode: weighted PRNG choice among sound book moves */

/* Seed internal PRNG used by BOOK_MODE_VARIED */
void book_seed(uint32_t seed);

/* Set / get global default book mode (default: BOOK_MODE_BEST) */
void book_set_mode(int mode);
int  book_get_mode(void);

/* Probe embedded GM opening book (O(log N) 40-bit Zobrist binary search).
 * Returns legal HMove on hit, or MV_NONE on miss / BOOK_MODE_OFF. */
HMove book_probe_mode(Board *b, int mode);
HMove book_probe(Board *b);

uint32_t book_entry_count(void);

#endif /* HERACLES_BOOK_H */
