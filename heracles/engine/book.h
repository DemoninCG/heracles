#ifndef HERACLES_BOOK_H
#define HERACLES_BOOK_H

#include "board.h"

/* Probe embedded GM opening book (O(log N) 48-bit Zobrist binary search).
 * Returns legal HMove on hit, or MV_NONE on miss. */
HMove book_probe(Board *b);

uint32_t book_entry_count(void);

#endif /* HERACLES_BOOK_H */
