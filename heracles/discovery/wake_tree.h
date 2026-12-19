/* Audit-only provenance. No storage is read by the compact policy. */
#include "orbit_tree.h"
enum { DENIED, DIRECT, SHORT, SCANS, ONE, TWO, GRANTS, COARSE, STORES,
       IMPORTS, OLD_IMPORTS, LINKED_STORES, LINKED_IMPORTS, REGRANTS,
       OLD_GRANTS, PROTECTED, EDGE_COUNT, VISITED, N_STATS };
static unsigned stats[N_STATS],turn,serial[131072],written_at[131072];
static unsigned char inherited[MAX_PLY],linked[131072];
static uint64_t owner_key[131072];
static unsigned char reach[2][2][65536];

static uint64_t live_key(const Board *b)
{
    return ((uint64_t)b->hash_hi<<32) | b->hash;
}

static uint64_t previous(const Board *b,int d)
{
    unsigned i = b->ply-d;
    assert(i<MAX_GAME_HIST && i>=b->rep_start);
    return ((uint64_t)b->hist_hash_hi[i]<<32) | b->hist_hash[i];
}

static int projected_bit(unsigned mask,uint64_t x)
{
    return (mask>>((x%16)%12))&1;
}

static int wide_bit(const Dependencies *a,uint64_t x)
{
    return (a->bits[(x%4096)/64]>>(x%64))&1;
}

static void ownership(const TTEntry *e)
{
    unsigned j = root_number(e);
    assert(serial[j] && written_at[j]<=turn && g_mask==65535);
    uint64_t k = owner_key[j];
    assert(j/2==(k&65535) && e->key==((k&0xffff0000)|(k>>32)));
}

static void publish_tree(const Board *b, const TTEntry *e, int p)
{
    unsigned j = root_number(e);
    ++stats[STORES];
    assert(++serial[j]);
    written_at[j]=turn;
    owner_key[j]=live_key(b);
    roots[j]=branch[p];
    linked[j]=inherited[p];
    stats[LINKED_STORES]+=linked[j];
    ownership(e);
    /* The projection also includes dependencies made irrelevant to
     * repetition by a null. Check it on publication, including imports. */
    const Dependencies *a = audit_slot(e);
    unsigned word = e->context;
    if (word>=PROOF_LONG) return;
    assert(!a->draw && !a->synthetic && a->clock==b->halfmove);
    assert(a->span==(word==0 ? 0 : word<8192 ? 1 : (int)(word>>12)));
    for (int n=0; n<64; ++n) {
        uint64_t v=a->bits[n];
        while (v) {
            unsigned pos=64*n+__builtin_ctzll(v);
            if (word>=4096 && word<8192) assert(pos==(word&4095));
            else assert(projected_bit(word,pos));
            v &= v-1;
        }
    }
}

static void import_tree(int p,const TTEntry *e)
{
    ownership(e);
    unsigned j=root_number(e);
    ++stats[IMPORTS];
    stats[OLD_IMPORTS]+=written_at[j]!=turn;
    branch[p]=roots[j];
    inherited[p]=linked[j];
    stats[LINKED_IMPORTS]+=inherited[p];
}

static void grow(const Board *b,int p)
{
    if (b->halfmove) {
        ++stats[EDGE_COUNT];
        inherited[p]|=inherited[p+1];
        add_branch(b,p);
    }
}

static void snapshot(int depth,uint32_t nodes)
{
    fprintf(stderr,"%c %d %u",depth ? 'I' : 'R',depth,nodes);
    for (int j=0;j<N_STATS;++j) fprintf(stderr," %u",stats[j]);
    fputc('\n',stderr);
}
