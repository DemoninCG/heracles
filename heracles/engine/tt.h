#ifndef HERACLES_TT_H
#define HERACLES_TT_H

#include "board.h"

enum {
    TT_NONE  = 0,
    TT_EXACT = 1,
    TT_LOWER = 2,
    TT_UPPER = 3
};

/* Two 12-byte entries per set. With 65536 sets the index and key
 * together check the entire 48-bit position, including on replacement. */
typedef struct {
    uint32_t key;
    HMove    move;
    int16_t  score;
    int8_t   depth;
    uint8_t  flags_age; /* bits 0..1: flag, bits 2..7: 6-bit age */
    uint16_t context;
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
int      tt_usable(const TTEntry *entry, const Board *board);
#ifdef TT_PROOF
/* Dependency certificate for the returned bound, not for its ordering move. */
extern uint16_t tt_proof[MAX_PLY];
void tt_proof_edge(const Board *child, int ply, int cut);
void tt_proof_draw(const Board *b, int ply);
#ifdef TT_PROJECT
int tt_proof_zero(const TTEntry *e, const Board *b, Score alpha, Score beta);
#endif
#if TT_PROOF == 3
void tt_proof_root(const Board *b);
int tt_search_draw(const Board *b, int ply);
#endif
#ifdef AUDIT_PROOF
#define AUDIT(x) x
#else
#define AUDIT(x)
#endif
#define PROOF_START(p) do { tt_proof[p] = 0; AUDIT(audit_clear(p);) } while (0)
#ifdef TT_WITNESS
uint16_t tt_restore(const TTEntry *e);
#define PROOF_TT(p,e) do { tt_proof[p] = tt_restore(e); AUDIT(audit_load(p,e);) } while (0)
#else
#define PROOF_TT(p,e) do { tt_proof[p] = (e)->context; AUDIT(audit_load(p,e);) } while (0)
#endif
#endif
void     tt_store(const Board *board, HMove move, Score score,
                  int depth, uint8_t flag, int ply);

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

#endif /* HERACLES_TT_H */
