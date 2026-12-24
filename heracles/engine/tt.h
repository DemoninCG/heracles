#ifndef HERACLES_TT_H
#define HERACLES_TT_H

#include "types.h"

enum {
    TT_NONE  = 0,
    TT_EXACT = 1,
    TT_LOWER = 2,
    TT_UPPER = 3
};

/* Compact 8-byte TT entry */
typedef struct {
    uint16_t key16;
    HMove    move;
    int16_t  score;
    int8_t   depth;
    uint8_t  flags_age; /* bits 0..1: flag, bits 2..7: 6-bit age */
} TTEntry;

#define TT_FLAG(e)  ((uint8_t)((e)->flags_age & 3u))
#define TT_AGE(e)   ((uint8_t)((e)->flags_age >> 2))

/* Initialize TT using caller-provided buffer (must stay alive) */
int  tt_init_buf(void *buf, uint32_t bytes);

/* Initialize TT using heap malloc (host / testing) */
int  tt_init(uint32_t bytes);
void tt_free(void);

void tt_clear(void);
void tt_new_age(void);

TTEntry *tt_probe(uint32_t hash, uint16_t hash_hi);
#ifndef __m68k__
void     tt_store(uint32_t hash, uint16_t hash_hi, HMove move, Score score,
                  int depth, uint8_t flag, int ply);
#endif

static inline Score tt_score_from_search(Score s, int ply)
{
    if (s > SCORE_MATE_IN_MAX)  return (Score)(s + ply);
    if (s < -SCORE_MATE_IN_MAX) return (Score)(s - ply);
    return s;
}

static inline Score tt_score_to_search(Score s, int ply)
{
    if (s > SCORE_MATE_IN_MAX)  return (Score)(s - ply);
    if (s < -SCORE_MATE_IN_MAX) return (Score)(s + ply);
    return s;
}

uint32_t tt_size_bytes(void);

#ifdef HERACLES_SWITCHBOARD
void tt_reset(void);
#endif

#endif /* HERACLES_TT_H */
