#include "tt.h"
#include "nnue.h"
#include <stdlib.h>
#include <string.h>

typedef struct {
    TTEntry e[2];
} TTBucket;

static TTBucket *g_tt = NULL;
static uint32_t  g_mask = 0;
static uint32_t  g_nbuckets = 0;
static uint8_t   g_age = 0;
static int       g_owned = 0;

#if defined(FAST_PROOF) && (!defined(TT_PROOF) || TT_PROOF != 2 || defined(TT_WITNESS))
#error FAST_PROOF is the MC68000 implementation of the twofold Scope certificate
#endif
#ifdef TT_PROOF
#if defined(__m68k__) && defined(FAST_PROOF)
#define ASM_PROOF
typedef char check_context[(offsetof(TTEntry,context) == 10 && offsetof(TTEntry,score) == 6 &&
                           offsetof(Board,halfmove) == 439 && offsetof(Board,ply) == 454 &&
                           offsetof(Board,hash) == 440 && MAX_GAME_HIST == 512 &&
                           TT_LOWER == 2 && TT_UPPER == 3 &&
                           offsetof(TTEntry,flags_age) == 9 && offsetof(Board,rep_start) == 3528 &&
                           offsetof(Board,hist_hash) == 456) ? 1 : -1];
#endif
/* A proof doesn't depend on positions before a capture or pawn move.
 * Store an overestimate of the remaining dependencies: maximum number
 * of reversible plies (top nibble), OR of their hash bits (low 12).
 * A collision can only deny reuse. Never transfer a source-path draw.
 * f000..ffff are reserved: overlong, reset-only, or unusable. */
enum { PROOF_LONG = 0xf000, PROOF_RESET = 0xf001, PROOF_NEED = 0xf100,
       PROOF_PASS = 0xf200, PROOF_DIRTY = 0xffff };
uint16_t tt_proof[MAX_PLY];

#ifdef AUDIT_PROOF
#include "proofcheck.h"
#endif

#ifdef TT_WITNESS
#if TT_PROOF != 2 || defined(TT_TRAIL)
#error Witnesses require the twofold certificate and exclusive use of 64 KiB
#endif
/* A one-sided proof can require a specific ancestor, even though adding
 * more draws cannot hurt its bound. Store that exact 48-bit witness with
 * its distance, never recycle a slot until the generation changes. */
enum { WITNESS_BASE = 0xd000, PROOF_MAX = 0xc000 };
typedef struct {
    uint32_t low;
    uint16_t high;
    uint8_t distance, age;
} Witness;
static Witness witnesses[8192];

static unsigned remember(const Board *b, unsigned needs)
{
    unsigned d = 1, i;
    int j;
    Witness *w;
    if (!needs || (needs & (needs-1))) return PROOF_DIRTY;
    while ((needs >>= 1)) ++d;
    j = (int)b->ply - (int)d;
    if (j < b->rep_start || d > b->halfmove || b->ply >= MAX_GAME_HIST) return PROOF_DIRTY;
    i = (b->hist_hash[j] ^ (d << 9)) & 8191;
    w = witnesses + i;
    if (w->distance && w->age == g_age) {
        if (w->distance != d || w->low != b->hist_hash[j] || w->high != b->hist_hash_hi[j])
            return PROOF_DIRTY;
    } else {
        w->low = b->hist_hash[j];
        w->high = b->hist_hash_hi[j];
        w->distance = d;
        w->age = g_age;
    }
    return WITNESS_BASE + i;
}

uint16_t tt_restore(const TTEntry *e)
{
    if (e->context >= WITNESS_BASE && e->context < PROOF_LONG)
        return PROOF_NEED | (1u << (witnesses[e->context-WITNESS_BASE].distance-1));
    return e->context;
}
#else
enum { PROOF_MAX = 0xe000 };
#endif

#ifndef ASM_PROOF
static unsigned proof_bit(uint32_t hash)
{
    static const uint16_t bits[16] = {
        1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048, 1, 2, 4, 8
    };
    return bits[hash & 15];
}
#endif

#if TT_PROOF == 3
/* Threefold experiment. The current prefix may already have visited
 * some board twice. Cache that fact on the search stack, including
 * game history, never across a reset or a synthetic pass. */
static uint8_t duplicate[MAX_GAME_HIST];

void tt_proof_root(const Board *b)
{
    int i, j, first = (int)b->ply - b->halfmove;
    if (first < b->rep_start) first = b->rep_start;
    if (b->ply >= MAX_GAME_HIST) return;
    duplicate[b->ply] = 0;
    for (i = first+4; i <= b->ply; ++i) {
        for (j = i-4; j >= first; j -= 2) {
            if (b->hist_hash[i] == b->hist_hash[j] && b->hist_hash_hi[i] == b->hist_hash_hi[j]) {
                duplicate[b->ply] = 1;
                return;
            }
        }
    }
}

int tt_search_draw(const Board *b, int ply)
{
    int i = b->ply;
    if (b->halfmove < 4) return 0;
    if (b->halfmove >= 100) return 1;
    if (i >= MAX_GAME_HIST || !ply) return game_draw_claimable(b);
    if (is_repetition_or_fifty(b)) {
        duplicate[i] = 1;
        return game_draw_claimable(b);
    }
    duplicate[i] = b->halfmove > 4 && i > b->rep_start && duplicate[i-1];
    return 0;
}
#endif

void tt_proof_draw(const Board *b, int ply)
{
    AUDIT(audit_draw(b, ply);)
    tt_proof[ply] = PROOF_DIRTY;
#if TT_PROOF >= 2
    /* Keep the distance to the nearest witness. Once we back up to
     * that witness the cycle lies wholly inside the retained subtree.
     * A 50-move return still requires the original clock. */
    if (b->halfmove < 100 && b->ply < MAX_GAME_HIST) {
        int n;
#if TT_PROOF == 3
        int need = 2;
#else
        int need = 1;
#endif
        for (n = 4; n <= b->halfmove && n + b->rep_start <= b->ply; n += 2) {
            if (b->hist_hash[b->ply-n] == b->hash && b->hist_hash_hi[b->ply-n] == b->hash_hi && !--need) {
#ifdef TT_WITNESS
                if (n <= 8) tt_proof[ply] = PROOF_NEED | (1u << (n-1));
#else
                tt_proof[ply] = PROOF_NEED + n;
#endif
                break;
            }
        }
    }
#else
    (void)b;
#endif
}

#ifndef ASM_PROOF
#if TT_PROOF == 2
/* A singleton gets a 12-bit fingerprint, not a one-bit filter. The
 * multi-key span-one mask uses the otherwise empty 0001..0fff range. */
static unsigned proof_expand(unsigned x)
{
    if (!x || x >= 0x2000) return x;
    return 0x1000 | (x < 0x1000 ? x : proof_bit(x));
}
#endif

void tt_proof_edge(const Board *child, int ply, int cut)
{
    unsigned a = cut ? 0 : tt_proof[ply];
    AUDIT(audit_edge(child, ply, cut);)
#if TT_PROOF >= 2
    if (child->halfmove) {
        unsigned c = tt_proof[ply+1];
#if TT_PROOF == 2
        if (!a && !c) {
            a = 0x1000 | (child->hash & 4095);
        } else
#endif
        if (a >= PROOF_RESET || c >= PROOF_RESET) {
            /* Discard the incoming mask until the external requirements
             * are met. Saturate rather than infer a shorter span then. */
            if (a >= PROOF_PASS || c >= PROOF_PASS || a == PROOF_RESET || c == PROOF_RESET)
                a = PROOF_DIRTY;
            else {
#ifdef TT_WITNESS
                /* The stack uses a set of distances 1..8. Moving up a
                 * ply satisfies bit zero; only singleton sets go to TT. */
                a = (a >= PROOF_NEED ? a : PROOF_NEED) | (c >= PROOF_NEED ? (c & 255) >> 1 : 0);
#else
                if (c > PROOF_NEED) --c;
                if (c > a) a = c;
#endif
                if (a == PROOF_NEED) a = PROOF_LONG;
            }
        } else if (c >= PROOF_MAX || a == PROOF_LONG) a = PROOF_LONG;
        else {
#if TT_PROOF == 3
            /* A child can only occur twice on this line if there are
             * at least four further plies available for its return. */
            if (c >= 0x4000) a |= proof_bit(child->hash);
            c += 0x1000;
            a = ((a > c ? a : c) & 0xf000) | ((a | c) & 0xfff);
#else
            a = proof_expand(a);
            c = proof_expand(c) + 0x1000;
            a = ((a > c ? a : c) & 0xf000) | ((a | c) & 0xfff) | proof_bit(child->hash);
            if (a < 0x2000) a &= 4095;
#endif
        }
    }
#else
    if (child->halfmove && a < PROOF_RESET) {
        unsigned c = tt_proof[ply+1];
        if (c >= PROOF_RESET) a = PROOF_DIRTY;
        else if (c >= 0xe000 || a == PROOF_LONG) a = PROOF_LONG;
        else {
            c += 0x1000;
            a = ((a > c ? a : c) & 0xf000) | ((a | c) & 0xfff) | proof_bit(child->hash);
        }
    }
#endif
    tt_proof[ply] = a;
}

static int proof_usable(const TTEntry *e, const Board *b)
{
    unsigned mask = e->context;
    int n = b->halfmove, i, first, span;
    if (n >= 100 || b->ply >= MAX_GAME_HIST) return 0;
#if TT_PROOF >= 2
    /* Two immediately post-pass positions have the same empty suffix.
     * A stored pass is never evidence at a real move or another clock. */
    if (b->rep_start > b->ply) return mask == (unsigned)(PROOF_PASS + n);
#else
    if (b->rep_start > b->ply) return 0;
#endif
    if (mask > PROOF_RESET) return 0;
#ifdef TT_WITNESS
    if (mask >= WITNESS_BASE && mask < PROOF_LONG) {
        const Witness *w = witnesses + (mask-WITNESS_BASE);
        int j = (int)b->ply - w->distance;
        return TT_AGE(e) == g_age && w->age == g_age && w->distance &&
               n >= w->distance && j >= b->rep_start &&
               b->hist_hash[j] == w->low && b->hist_hash_hi[j] == w->high;
    }
#endif
    if (!n || !mask) return 1;
    if (mask == PROOF_RESET) return 0;
    /* Inserting a draw cannot invalidate a nonpositive lower bound
     * or a nonnegative upper bound. No source draw was needed. */
    if ((TT_FLAG(e) == TT_LOWER && e->score <= 0) ||
        (TT_FLAG(e) == TT_UPPER && e->score >= 0)) return 1;
    span = mask >> 12;
#if TT_PROOF == 2
    if (!span) span = 1;
#endif
    if (span == 15 || n + span >= 100) return 0;
#if TT_PROOF == 3
    if (n + span < 8) return 1;
    if (n >= 4 && duplicate[b->ply]) return 0;
    if (span <= 4) return 1;
    /* No key occurs twice in the prefix, including the current board.
     * A new claim must use at least two visits below this node. */
    span -= 4;
#else
    if (n + span < 4) return 1;
#endif
    first = (int)b->ply - n;
    if (first < b->rep_start) first = b->rep_start;
#if TT_PROOF == 2
    if ((mask & 0xf000) == 0x1000) {
        for (i = (int)b->ply - 3; i >= first; i -= 2)
            if (!((mask ^ b->hist_hash[i]) & 4095)) return 0;
        return 1;
    }
#endif
    /* No legal two-ply cycle. For one future ply only odd past
     * distances >=3 can repeat; for two, distances >=2. */
    for (i = (int)b->ply - (span < 3 ? 4-span : 1); i >= first; i -= span == 1 ? 2 : 1)
        if (mask & proof_bit(b->hist_hash[i])) return 0;
    return 1;
}
#endif /* !ASM_PROOF */

#ifdef TT_PROJECT
/* No external source draw: even if the new clock or path inserts a
 * draw, a win is still at least a draw, and a loss at most a draw.
 * This proves only a zero cutoff, never a new static estimate. */
int tt_proof_zero(const TTEntry *e, const Board *b, Score alpha, Score beta)
{
#ifdef TT_WITNESS
    if (e->context >= WITNESS_BASE && e->context < PROOF_LONG) return 0;
#endif
    if (e->context > PROOF_LONG || b->halfmove >= 100 ||
        b->ply >= MAX_GAME_HIST || b->rep_start > b->ply) return 0;
    AUDIT(assert(!audit_slot(e)->draw && !audit_slot(e)->synthetic);)
    return (beta <= 0 && TT_FLAG(e) != TT_UPPER && e->score >= 0) ||
           (alpha >= 0 && TT_FLAG(e) != TT_LOWER && e->score <= 0);
}
#endif
#endif

#ifdef TT_TRAIL
/* Collision-free names for reversible move strings within one search.
 * IDs 1/2 are a clock reset and the current root. Each additional move
 * records both squares and all four previous castling bits. With the
 * current board this determines every predecessor. EP and table overflow
 * are deliberately move-only. A live ID is never displaced or recycled. */
static uint32_t trails[16384];

static uint16_t trail_id(const Board *b)
{
    NnueAcc *a = b->acc;
    int left = b->halfmove;
    unsigned id;
    if (!a) return 0xffff;
    while (left && a != g_nnue_acc && !a->trail) {
        --a;
        --left;
    }
    id = !left ? 1 : a == g_nnue_acc ? 2 : a->trail;
    while (a != b->acc && id != 0xffff) {
        uint32_t key;
        unsigned move, pos;
        ++a;
        if (a->previous_rights == 255) return 0xffff;
        move = (a->previous_rights << 12) | (SQ64_TBL[a->mv_from] << 6) | SQ64_TBL[a->mv_to];
        key = (uint32_t)id << 16 | move;
        pos = ((id * 73u) ^ move ^ (move >> 5)) & 16383;
        if (trails[pos] && trails[pos] != key) pos ^= 8191;
        if (!trails[pos]) trails[pos] = key;
        id = trails[pos] == key ? pos + 3 : 0xffff;
        a->trail = id;
    }
    return id;
}
#endif

int tt_init_buf(void *buf, uint32_t bytes)
{
    uint32_t nb = 1;
    if (!buf || bytes < sizeof(TTBucket)) return 0;

    if (g_owned && g_tt) {
        free(g_tt);
    }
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

void tt_clear(void)
{
    if (g_tt && g_nbuckets) {
        memset(g_tt, 0, (size_t)g_nbuckets * sizeof(TTBucket));
    }
}

void tt_new_age(void)
{
    g_age = (uint8_t)((g_age + 1u) & 63u);
#ifdef TT_TRAIL
    memset(trails, 0, sizeof trails);
    if (!g_age) tt_clear();
#endif
#ifdef TT_WITNESS
    if (!g_age) {
        tt_clear();
        memset(witnesses, 0, sizeof witnesses);
    }
#endif
}

uint32_t tt_size_bytes(void)
{
    return g_nbuckets * (uint32_t)sizeof(TTBucket);
}

static uint32_t tt_key(uint32_t hash, uint16_t hash_hi)
{
    return (hash & 0xffff0000u) | hash_hi;
}

/* A move can transfer even if its bound cannot. No previous position can
 * repeat across a pawn move or capture. For one reversible search ply, the
 * two squares reconstruct the prior board; verify unchanged EP and rights
 * against the stored key. Longer histories are move-only by default. */
#if defined(FULL_HISTORY) || defined(AUDIT_TRAIL)
#include <assert.h>
/* Expensive host reference, never linked into the application. */
typedef struct {
    uint32_t low[99];
    uint16_t high[99];
    uint8_t clock, known;
} History;
static History paths[131072];
#endif

#ifndef TT_PROOF
static uint16_t tt_context(const Board *b)
{
    int i = b->ply, n = b->halfmove;
#ifdef TT_TRAIL
    if (n >= 100 || i >= MAX_GAME_HIST || (b->rep_start && i-n < b->rep_start)) return 0xffff;
    return n ? trail_id(b) : 0;
#else
    if (n >= 100 || i >= MAX_GAME_HIST || i - n < b->rep_start) return 0xffff;
    if (!n) return 0;
#if defined(STRICT_HISTORY)
    return 0xffff;
#elif defined(FULL_HISTORY)
    return (uint16_t)((n << 8) | (b->acc ? b->acc - g_nnue_acc : 0));
#elif defined(CLOCK_ONLY)
    return n;
#elif defined(PATH_CHECKSUM)
    uint16_t path = 0;
    while (n-- > 0) {
        path = (uint16_t)((path << 3) | (path >> 13));
        path ^= b->hist_hash_hi[--i];
    }
    return (uint16_t)((b->halfmove << 9) | ((path ^ (path >> 7)) & 511));
#else
    if (n == 1 && b->acc && b->acc != g_nnue_acc) {
        int from = b->acc->mv_from, to = b->acc->mv_to;
        const PcSqEntry *row = PCSQ_TBL[b->sq[to]];
        if ((b->hash ^ ZOB_SIDE ^ row[from].zob ^ row[to].zob) == b->hist_hash[i-1] &&
            (b->hash_hi ^ ZOB_SIDE_HI ^ row[from].zob_hi ^ row[to].zob_hi) == b->hist_hash_hi[i-1])
            return MAKE_MOVE(from, to, MF_QUIET);
    }
    return 0xffff;
#endif
#endif
}
#endif

#ifndef ASM_PROOF
int tt_usable(const TTEntry *entry, const Board *board)
{
#ifdef TT_PROOF
    int ok = proof_usable(entry, board);
    AUDIT(ok = audit_probe(entry, board, ok);)
    return ok;
#else
#ifdef TT_TRAIL
    if (entry->context && TT_AGE(entry) != g_age) return 0;
#endif
    if (entry->context == 0xffff || entry->context != tt_context(board)) return 0;
#if defined(FULL_HISTORY) || defined(AUDIT_TRAIL)
    if (entry->context) {
        const History *p = &paths[2 * (board->hash & g_mask) +
                                  (entry == &g_tt[board->hash & g_mask].e[1])];
        int n = board->halfmove < board->ply ? board->halfmove : board->ply;
        int start = board->ply - n;
        int same = p->clock == board->halfmove && p->known == n &&
                   !memcmp(p->low, board->hist_hash + start, n * sizeof(uint32_t)) &&
                   !memcmp(p->high, board->hist_hash_hi + start, n * sizeof(uint16_t));
#ifdef AUDIT_TRAIL
        assert(same);
#endif
        return same;
    }
#endif
    return 1;
#endif
}
#endif

TTEntry *tt_probe(uint32_t hash, uint16_t hash_hi)
{
    TTBucket *b;
    uint32_t key = tt_key(hash, hash_hi);
    if (!g_tt) return NULL;
    b = &g_tt[hash & g_mask];
    if (b->e[0].key == key && TT_FLAG(&b->e[0]) != TT_NONE) return &b->e[0];
    if (b->e[1].key == key && TT_FLAG(&b->e[1]) != TT_NONE) return &b->e[1];
    return NULL;
}

void tt_store(const Board *board, HMove move, Score score,
              int depth, uint8_t flag, int ply)
{
    TTBucket *b;
    TTEntry *slot;
    uint32_t hash = board->hash;
    uint32_t key = tt_key(hash, board->hash_hi);
    if (!g_tt) return;
    b = &g_tt[hash & g_mask];

    /* 1. Exact key match: overwrite (preserve old move if new move is MV_NONE) */
    if ((b->e[0].key == key && TT_FLAG(&b->e[0])) ||
        (b->e[1].key == key && TT_FLAG(&b->e[1]))) {
        slot = b->e[0].key == key && TT_FLAG(&b->e[0]) ? &b->e[0] : &b->e[1];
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

    slot->key       = key;
    /* On a small-machine fallback we have fewer than 16 index bits.
     * Use those entries for ordering only, never as score evidence. */
#ifdef TT_PROOF
    AUDIT(audit_save(slot, ply, board);)
    slot->context = tt_proof[ply];
    if (slot->context > PROOF_RESET && !board->halfmove) slot->context = PROOF_RESET;
#ifdef TT_WITNESS
    if (slot->context > PROOF_NEED && slot->context < PROOF_PASS &&
        ((flag == TT_LOWER && score <= 0) || (flag == TT_UPPER && score >= 0)))
        slot->context = remember(board, slot->context & 255);
#endif
    if (board->rep_start > board->ply)
#if TT_PROOF >= 2
        slot->context = PROOF_PASS + board->halfmove;
#else
        slot->context = PROOF_DIRTY;
#endif
    if (g_mask < 65535 || board->halfmove >= 100)
        slot->context = PROOF_DIRTY;
#else
    slot->context   = g_mask >= 65535 ? tt_context(board) : 0xffff;
#endif
#if defined(FULL_HISTORY) || defined(AUDIT_TRAIL)
    if (slot->context && slot->context != 0xffff) {
        History *p = &paths[2 * (hash & g_mask) + (slot == &b->e[1])];
        int n = board->halfmove < board->ply ? board->halfmove : board->ply;
        int start = board->ply - n;
        p->clock = board->halfmove;
        p->known = n;
        memcpy(p->low, board->hist_hash + start, n * sizeof(uint32_t));
        memcpy(p->high, board->hist_hash_hi + start, n * sizeof(uint16_t));
    }
#endif
    slot->move      = move;
    slot->score     = tt_score_from_search(score, ply);
    slot->depth     = (int8_t)(depth < -127 ? -127 : (depth > 127 ? 127 : depth));
    slot->flags_age = (uint8_t)((g_age << 2) | (flag & 3u));
}
