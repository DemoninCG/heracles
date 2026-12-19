/* D41. Only the low-word transition and folded mask tables are candidates
 * for the Mac. Forest, square keys and the path audit are host-only. */
#include "orbit_keys.h"
static FILE *orbit_file;
static unsigned root_rights;

static unsigned walk(unsigned head, int i, const Board *b, const TTEntry *e, int span)
{
    unsigned conflict = 0;
    for (unsigned n=head; n; n=forest[n].sibling) {
        const OrbitEdge *f = forest+n;
        assert(n<=allocated && f->child<n && f->sibling<n && i<=span);
        assert(contains(audit_slot(e),f->key) && (proof_bit(f->key)&e->context));
        fprintf(orbit_file," %llu",(unsigned long long)(((uint64_t)i<<48)|f->key));
        for (int d=1; d<=b->halfmove && d+b->rep_start<=b->ply; ++d)
            if (d+i>=4 && !((d+i)&1) && path_key(b,b->ply-d)==f->key) ++conflict;
        conflict += walk(f->child,i+1,b,e,span);
    }
    return conflict;
}

static void orbit(const Refusal *r, const Board *b, const TTEntry *e, int span)
{
    if (span>4) return;
    assert(span>=1 && r->depth && b->ep_sq==SQ_NONE && path_key(b,b->ply)==r->key);
    unsigned known = b->ply-b->rep_start;
    if (known>b->halfmove) known=b->halfmove;
    int joint = !root_rights && r->ply>=3 && b->halfmove>=3;
    int basic=1,two=1,three=1,bad=1;
    int one_count=0,two_count=0,three_count=0;
    const unsigned word=e->context;
    for (int d=1; d<=(int)known; ++d) {
        int first = d&1 ? 1 : 2;
        if (first+d<4) first+=2;
        if (first>span) continue;
        uint32_t past=b->hist_hash[b->ply-d];
        if (!(word & proof_bit(past))) continue;
        int clear=0,second=0,third=0;
        if (d&1) {
            unsigned k=(b->hash^past)&65535;
            int miss=!(orbit_delta[!!b->castle][b->side][k>>3] & (1u<<(k&7)));
            if (span<=2) {
                ++one_count;
                clear=miss;
            }
            if (!miss) bad=0;
        } else bad=0;
        if (joint && d==2 && span<=3) {
            ++two_count;
            second=!(word & proof_bit(b->hash^past^b->hist_hash[b->ply-1]));
        }
        if (joint && d==1) {
            assert(span>=3);
            ++three_count;
            third=!(orbit_pair[word&4095] & (1u<<((b->hash^past)&15)));
        }
        basic &= clear;
        two &= clear|second;
        three &= clear|second|third;
    }
    unsigned yes=basic | (two<<1) | (three<<2) | (bad<<3);
    fprintf(orbit_file,"%u %u %u %u %u %u %u %u %u %d %d %d %u",
            r->at,number(e),stamp[number(e)],r->ply,b->side,b->castle,root_rights,word,known,
            one_count,two_count,three_count,yes);
    for (unsigned d=1; d<=known; ++d)
        fprintf(orbit_file," %llu",(unsigned long long)path_key(b,b->ply-d));
    fputs(" :",orbit_file);
    unsigned conflicts=walk(roots[number(e)],1,b,e,span);
    assert(!conflicts || !three);
    fprintf(orbit_file," : %u\n",conflicts);
}
