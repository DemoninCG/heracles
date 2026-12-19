/* Host-only independent shadow of a selective bound. Each set bit names
 * one 12-bit descendant key (4096 bins vs 12 bits TOTAL in the target).
 * Unlike another hash, the projection is nested: a hit here must also
 * hit the compact mask. Track source draws and clock span separately. */
#include <assert.h>
#include <stdio.h>

typedef struct {
    uint64_t bits[64];
#if TT_PROOF == 3
    uint64_t twice[64];
#endif
    int span, draw, synthetic, clock;
#ifdef TT_WITNESS
    uint64_t required, source;
#endif
} Dependencies;

static Dependencies audit_table[131072], audit_stack[MAX_PLY];
static unsigned long audit_counts[3][8];
static unsigned long audit_need[3][8];

static Dependencies *audit_slot(const TTEntry *e)
{
    size_t i = ((const char *)e - (const char *)g_tt) / sizeof *e;
    assert(i < 131072);
    return audit_table+i;
}

static void audit_clear(int p)
{
    memset(audit_stack+p, 0, sizeof *audit_stack);
}

static void audit_draw(const Board *b, int p)
{
    audit_stack[p].draw = 1000;
    if (b->halfmove >= 100) return;
#if TT_PROOF == 3
    int previous = 1000;
#endif
    for (int i=b->rep_start; i+4<=b->ply; i++) {
        if ((b->ply-i)%2 || b->ply-i>b->halfmove) continue;
        if (b->hist_hash[i]==b->hash && b->hist_hash_hi[i]==b->hash_hi) {
#if TT_PROOF == 3
            audit_stack[p].draw = previous;
            previous = b->ply-i;
#else
            audit_stack[p].draw = b->ply-i;
#endif
        }
    }
#ifdef TT_WITNESS
    if (audit_stack[p].draw <= 63)
        audit_stack[p].required = UINT64_C(1) << (audit_stack[p].draw-1);
#endif
}

static void audit_load(int p, const TTEntry *e)
{
    audit_stack[p] = *audit_slot(e);
    if (audit_stack[p].synthetic) audit_stack[p].draw = 1000;
}

static void audit_save(const TTEntry *e, int p, const Board *b)
{
    *audit_slot(e) = audit_stack[p];
    audit_slot(e)->synthetic = b->rep_start > b->ply;
    audit_slot(e)->clock = b->halfmove;
#ifdef TT_WITNESS
    int d = audit_stack[p].draw;
    if (d > 0 && d + b->rep_start <= b->ply)
        audit_slot(e)->source = ((uint64_t)b->hist_hash_hi[b->ply-d] << 32) | b->hist_hash[b->ply-d];
#endif
}

static void audit_null(int p)
{
    audit_stack[p] = audit_stack[p+1];
}

static void audit_edge(const Board *b, int p, int cut)
{
    Dependencies *a = audit_stack+p, *c = a+1;
    if (cut) audit_clear(p);
    if (!b->halfmove) return;
    unsigned k = b->hist_hash[b->ply] & 4095;
#if TT_PROOF == 3
    for (int i=0; i<64; i++) a->twice[i] |= c->twice[i];
    if (c->span >= 4) a->twice[k/64] |= c->bits[k/64] & (UINT64_C(1) << (k%64));
#endif
    a->bits[k/64] |= UINT64_C(1) << (k%64);
    for (int i=0; i<64; i++) a->bits[i] |= c->bits[i];
    if (a->span <= c->span) a->span = c->span+1;
    if (a->draw < c->draw-1) a->draw = c->draw-1;
#ifdef TT_WITNESS
    a->required |= c->required >> 1;
#endif
}

static int audit_probe(const TTEntry *e, const Board *b, int accepted)
{
    Dependencies *s = audit_slot(e);
    unsigned long *stats = audit_counts[e->depth == 0 ? 0 : e->depth < 4 ? 1 : 2];
    int reason = 0;
    if (g_mask < 65535 || b->halfmove >= 100 || b->ply >= MAX_GAME_HIST) reason = 1;
    else if (s->synthetic || b->rep_start > b->ply)
        reason = !(s->synthetic && b->rep_start > b->ply && s->clock == b->halfmove);
    else if (!b->halfmove) reason = 0;
    else if (s->draw) {
        int safe = (TT_FLAG(e) == TT_LOWER && e->score <= 0) ||
                   (TT_FLAG(e) == TT_UPPER && e->score >= 0);
        audit_need[!safe ? 0 : e->depth < 4 ? 1 : 2][s->draw < 8 ? s->draw-1 : 7]++;
        reason = 2;
#ifdef TT_WITNESS
        int j = (int)b->ply - s->draw;
        if (safe && j >= b->rep_start && s->draw <= b->halfmove && s->draw <= 63 &&
            s->required == (UINT64_C(1) << (s->draw-1)) &&
            s->source == (((uint64_t)b->hist_hash_hi[j] << 32) | b->hist_hash[j]))
            reason = 0;
#endif
    }
    else if ((TT_FLAG(e) == TT_LOWER && e->score <= 0) ||
             (TT_FLAG(e) == TT_UPPER && e->score >= 0)) reason = 0;
    else if (s->span+b->halfmove >= 100) reason = 3;
    else if (s->span) {
#if TT_PROOF == 3
        for (int d=0; d<=b->halfmove && d+b->rep_start<=b->ply; d++) {
            int j = b->ply-d;
            unsigned k = b->hist_hash[j] & 4095;
            int twice = 0;
            for (int i=j-4; i>=b->rep_start && b->ply-i<=b->halfmove; i-=2)
                if (b->hist_hash[i]==b->hist_hash[j] && b->hist_hash_hi[i]==b->hist_hash_hi[j]) twice = 1;
            if (!twice && !d) continue;
            int first = d%2 ? 1 : 2;
            if (first+d < 4) first += 2;
            if (first+(twice ? 0 : 4) > s->span) continue;
            const uint64_t *mask = twice ? s->bits : s->twice;
            if (mask[k/64] >> (k%64) & 1) {
                reason = 4;
                break;
            }
        }
#else
        for (int d=1; d<=b->halfmove && d+b->rep_start<=b->ply; d++) {
            int first = d%2 ? 1 : 2;
            if (first+d < 4) first += 2;
            if (first > s->span) continue;
            unsigned k = b->hist_hash[b->ply-d] & 4095;
            if (s->bits[k/64] >> (k%64) & 1) {
                reason = 4;
                break;
            }
        }
#endif
    }
#ifdef WIDE_SHADOW
    accepted = !reason;
#endif
    if (accepted && reason) {
        fprintf(stderr, "audit reason=%d span=%d draw=%d mask=%04x score=%d flag=%u ply=%u n=%u rep_start=%u\n",
                reason, s->span,s->draw,e->context,e->score,TT_FLAG(e),b->ply,b->halfmove,b->rep_start);
        assert(reason == 0);
    }
    if (!accepted && !reason) reason = s->span == 1 ? 5 : s->span <= 3 ? 6 : 7;
    stats[reason]++;
    return accepted;
}

static inline void audit_report(void)
{
    fprintf(stderr, "depth: accepted / null / source draw / clock / 12-bit overlap / other denials (span 1,2-3,4+)\n");
    for (int i=0; i<3; i++) {
        fprintf(stderr,"%s:", (const char *[]){"0","1-3","4+"}[i]);
        for (int j=0; j<8; j++) fprintf(stderr, " %lu", audit_counts[i][j]);
        fputc('\n',stderr);
    }
    fputs("draw: unsafe, safe d0-3, safe d4+ by furthest witness distance 1..7,8+\n",stderr);
    for (int i=0; i<3; i++) {
        for (int j=0; j<8; j++) fprintf(stderr, " %lu", audit_need[i][j]);
        fputc('\n',stderr);
    }
}
