#ifndef HERACLES_HOST_WDL_H
#define HERACLES_HOST_WDL_H

#include "board.h"

/* Host-only upper-bound experiment. The default engine does not link Fathom. */
void host_wdl_init(void);
int host_wdl_probe(const Board *b);

#endif
