#include "tt.h"
#include <stdlib.h>
#include <string.h>

typedef struct {
    TTEntry e[2];
} TTBucket;

#ifdef __m68k__
#include "board.h"
#include <stddef.h>
/* Exposed to imprint in m68k_hot.S. Only the producer's representation
 * changes; the stored flags/age, index and replacement policy are 3.2's. */
TTBucket *g_tt;
uint32_t g_mask;
uint8_t g_age;
_Static_assert(sizeof(TTBucket)==16 && offsetof(TTEntry,key16)==0 &&
    offsetof(TTEntry,move)==2 && offsetof(TTEntry,score)==4 &&
    offsetof(TTEntry,depth)==6 && offsetof(TTEntry,flags_age)==7 &&
    offsetof(Board,hash)==440 && offsetof(Board,hash_hi)==444 &&
    TT_EXACT==1 && TT_LOWER==2 && TT_UPPER==3 && SCORE_MATE_IN_MAX==28872 &&
    MAX_PLY==64, "packed 3.2 TT writer");
#else
static TTBucket *g_tt = NULL;
static uint32_t  g_mask = 0;
static uint8_t   g_age = 0;
#endif
static uint32_t  g_nbuckets = 0;
static int       g_owned = 0;

int tt_init_buf(void *buf, uint32_t bytes)
{
    uint32_t nb = 1;
    if (!buf || bytes < sizeof(TTBucket)) return 0;

#ifndef __m68k__
    if (g_owned && g_tt) {
        free(g_tt);
    }
#endif
    g_owned = 0;

    while ((nb << 1) * (uint32_t)sizeof(TTBucket) <= bytes && nb < 0x1000000u) {
        nb <<= 1;
    }

    g_tt = (TTBucket *)buf;
    g_nbuckets = nb;
    g_mask = nb - 1u;
    g_age = 0;
    tt_clear();
    return 1;
}

#ifndef __m68k__
int tt_init(uint32_t bytes)
{
    uint32_t nb = 1;
    void *mem;
    if (bytes < sizeof(TTBucket)) return 0;

    while ((nb << 1) * (uint32_t)sizeof(TTBucket) <= bytes && nb < 0x1000000u) {
        nb <<= 1;
    }

    mem = malloc((size_t)nb * sizeof(TTBucket));
    if (!mem) return 0;

    if (g_owned && g_tt) {
        free(g_tt);
    }
    g_tt = (TTBucket *)mem;
    g_nbuckets = nb;
    g_mask = nb - 1u;
    g_age = 0;
    g_owned = 1;
    tt_clear();
    return 1;
}

void tt_free(void)
{
    if (g_owned && g_tt) {
        free(g_tt);
    }
    g_tt = NULL;
    g_nbuckets = 0;
    g_mask = 0;
    g_owned = 0;
}
#endif

void tt_clear(void)
{
    if (g_tt && g_nbuckets) {
        memset(g_tt, 0, (size_t)g_nbuckets * sizeof(TTBucket));
    }
}

#ifdef HERACLES_SWITCHBOARD
/* As tt_init_buf() on the existing table: age 0 and empty (host.c per game). */
void tt_reset(void)
{
    g_age = 0;
    tt_clear();
}
#endif

void tt_new_age(void)
{
#ifdef __m68k__
    g_age += 4;  /* modulo 64, already shifted into bits 7..2 */
#else
    g_age = (uint8_t)((g_age + 1u) & 63u);
#endif
}

uint32_t tt_size_bytes(void)
{
    return g_nbuckets * (uint32_t)sizeof(TTBucket);
}

TTEntry *tt_probe(uint32_t hash, uint16_t hash_hi)
{
    TTBucket *b;
    if (!g_tt) return NULL;
    b = &g_tt[hash & g_mask];
    if (b->e[0].key16 == hash_hi && TT_FLAG(&b->e[0]) != TT_NONE) return &b->e[0];
    if (b->e[1].key16 == hash_hi && TT_FLAG(&b->e[1]) != TT_NONE) return &b->e[1];
    return NULL;
}

#ifndef __m68k__
void tt_store(uint32_t hash, uint16_t hash_hi, HMove move, Score score,
              int depth, uint8_t flag, int ply)
{
    TTBucket *b;
    TTEntry *slot;
    if (!g_tt) return;
    b = &g_tt[hash & g_mask];

    /* 1. Exact key match: overwrite (preserve old move if new move is MV_NONE) */
    if (b->e[0].key16 == hash_hi && TT_FLAG(&b->e[0]) != TT_NONE) {
        slot = &b->e[0];
        if (move == MV_NONE) move = slot->move;
        /* Protect deeper same-age entries (including against depth-0 qsearch TT_EXACT!) */
        if (TT_AGE(slot) == g_age &&
            ((flag == TT_EXACT && depth < slot->depth) ||
             (flag != TT_EXACT && depth + 2 < slot->depth))) {
            slot->move = move;
            return;
        }
    } else if (b->e[1].key16 == hash_hi && TT_FLAG(&b->e[1]) != TT_NONE) {
        slot = &b->e[1];
        if (move == MV_NONE) move = slot->move;
        if (TT_AGE(slot) == g_age &&
            ((flag == TT_EXACT && depth < slot->depth) ||
             (flag != TT_EXACT && depth + 2 < slot->depth))) {
            slot->move = move;
            return;
        }
    } else if (TT_FLAG(&b->e[0]) == TT_NONE) {
        slot = &b->e[0];
    } else if (TT_FLAG(&b->e[1]) == TT_NONE) {
        slot = &b->e[1];
    } else {
        /* 2-way replacement: prefer older generation, else shallower depth */
        int old0 = (TT_AGE(&b->e[0]) != g_age);
        int old1 = (TT_AGE(&b->e[1]) != g_age);
        if (old0 != old1) {
            slot = old0 ? &b->e[0] : &b->e[1];
        } else {
            slot = (b->e[0].depth <= b->e[1].depth) ? &b->e[0] : &b->e[1];
        }
    }

    slot->key16     = hash_hi;
    slot->move      = move;
    slot->score     = tt_score_from_search(score, ply);
    slot->depth     = (int8_t)(depth < -127 ? -127 : (depth > 127 ? 127 : depth));
    slot->flags_age = (uint8_t)((g_age << 2) | (flag & 3u));
}
#endif
