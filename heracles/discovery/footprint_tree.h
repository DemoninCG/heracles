/* D46 audit. Keep an uncompressed writer and an independent directory
 * of write serials, never consulted by the compact implementation. */
#include "orbit_tree.h"
typedef struct {
    uint64_t key,past[99];
    unsigned turn,serial;
    int clock,n,p,linked;
} Original;
static Original written[131072];
static unsigned fp_turn,write_serial,resident[4096];
static int inherited[MAX_PLY];
enum { F_WRITE, F_LINK_WRITE, F_PROTECTED, F_LOAD, F_LINK_LOAD, F_DENIED,
       F_DIRECT, F_EVENT, F_DIFFER, F_OLD, F_REGRANT, F_SPECIAL, F_VISIT, F_TOTAL };
static unsigned facts[F_TOTAL];

static uint64_t fp_key(const Board *b)
{
    return ((uint64_t)b->hash_hi<<32) | b->hash;
}

static uint64_t fp_past(const Board *b,int d)
{
    int i=b->ply-d;
    assert(i>=b->rep_start && i<MAX_GAME_HIST);
    return ((uint64_t)b->hist_hash_hi[i]<<32) | b->hist_hash[i];
}

static int fp_length(const Board *b)
{
    if (g_nbuckets!=65536 || b->ep_sq!=128 || !b->halfmove || b->halfmove>=100 ||
        b->rep_start>b->ply || b->ply>=448) return -1;
    assert(fp_past(b,0)==fp_key(b));
    int n=0;
    while (n<b->halfmove && b->rep_start+n<b->ply) ++n;
    return n;
}

static Original *fp_owner(const TTEntry *e)
{
    unsigned id=root_number(e);
    Original *w=written+id;
    assert(w->serial && w->turn<=fp_turn && id/2==w->key%65536);
    assert(e->key==((w->key&0xffff0000)|(w->key>>32)));
    if (e->depth>=2) assert(resident[id%4096]>=w->serial);
    return w;
}

static int fp_hit(unsigned word,uint64_t key)
{
    if (word/4096==1) return key%4096==word%4096;
    return (word>>((key%16)%12))&1;
}

static void fp_saved(const Board *b,const TTEntry *e,int p)
{
    unsigned id=root_number(e);
    Original *w=written+id;
    ++facts[F_WRITE];
    w->key=fp_key(b);
    w->serial=++write_serial;
    w->turn=fp_turn;
    w->p=p;
    w->linked=inherited[p];
    facts[F_LINK_WRITE]+=w->linked;
    roots[id]=branch[p];
    if (e->depth>=2) {
        resident[id%4096]=w->serial;
        w->clock=b->halfmove;
        w->n=fp_length(b);
        for (int j=0;j<w->n;++j) w->past[j]=fp_past(b,j+1);
    }
    assert(fp_owner(e)==w);
    unsigned word=e->context;
    if (word>=PROOF_LONG) return;
    const Dependencies *a=audit_slot(e);
    assert(!a->draw && !a->synthetic && a->clock==b->halfmove);
    assert(a->span==(word==0 ? 0 : word<8192 ? 1 : (int)word/4096));
    for (unsigned i=0;i<64;++i) {
        uint64_t v=a->bits[i];
        while (v) {
            assert(fp_hit(word,64*i+__builtin_ctzll(v)));
            v&=v-1;
        }
    }
}

static void fp_import(int p,const TTEntry *e)
{
    ++facts[F_LOAD];
    inherited[p]=fp_owner(e)->linked;
    facts[F_LINK_LOAD]+=inherited[p];
    branch[p]=roots[root_number(e)];
}

static void fp_grow(const Board *b,int p)
{
    if (!b->halfmove) return;
    inherited[p]|=inherited[p+1];
    add_branch(b,p);
}
