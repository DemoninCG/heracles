/* D55 host diagnostic. Derive a new bucket from a private copy, then
   let the original writer run. Only the latter can affect search. */
#include <assert.h>
#include <stdio.h>

static FILE *stamp_events;
enum { READS, HIT, WRITES, EMPTY, ONE, TWO, MATCH0, MATCH1, PROTECT,
       ZERO, CARRIED, MATE, RESET, PASS, DIRTY, WAY1, STAMP_FIELDS };
static unsigned stamp_stats[STAMP_FIELDS];

static void stamp_report(void)
{
    for (int i=0;i<STAMP_FIELDS;++i)
        fprintf(stderr,"%u%c",stamp_stats[i],i==STAMP_FIELDS-1 ? '\n' : ' ');
    memset(stamp_stats,0,sizeof stamp_stats);
}

/* 20 bytes visible to search or describing the request, then 4 bytes
   local to this physical write. No host pointers or padding. */
static TTEntry *stamp_read(uint32_t hash, uint16_t hi)
{
    TTEntry *e=tt_probe(hash,hi);
    uint16_t event[12]={hash,hash>>16,hi,0};
    ++stamp_stats[READS];
    if (e) {
        assert(TT_FLAG(e));
        memcpy(event+4,e,12);
        ++stamp_stats[HIT];
    }
    assert(fwrite(event,sizeof event,1,stamp_events)==1);
    return e;
}

static void stamp_write(const Board *b, HMove m, Score score, int depth, uint8_t flag, int ply)
{
    assert(g_tt && g_mask==65535 && sizeof(TTBucket)==24);
    assert(depth>=0 && depth<=64 && flag>=1 && flag<=3 && ply>=0 && ply<=62);
    assert(score>=-30000 && score<=30000 && g_age<64);
    const uint32_t key=(b->hash & 0xffff0000u)+b->hash_hi;
    TTBucket *live=g_tt+(uint16_t)b->hash;
    TTBucket copy=*live;
    TTEntry *a=copy.e, *z=a+1, *p;
    const unsigned epoch=g_age*4;
    const unsigned clock=b->halfmove;
    const int pass=b->rep_start>b->ply;
    uint16_t event[12]={b->hash,b->hash>>16,b->hash_hi,flag,m,score,depth,ply,
                        tt_proof[ply],(clock<<8)|(pass<<6)|g_age,0,0};
    const TTEntry empty={0};
    for (int j=0;j<2;++j) {
        const TTEntry *e=a+j;
        if (e->flags_age) assert((e->flags_age&3) && e->depth>=0 && e->depth<=64);
        else assert(!memcmp(e,&empty,12));
    }
    assert(!z->flags_age || (a->flags_age && a->key!=z->key));
    ++stamp_stats[WRITES];
    ++stamp_stats[!a->flags_age ? EMPTY : !z->flags_age ? ONE : TWO];
    stamp_stats[ZERO]+=!m;
    HMove chosen=m;
    int keep=0;
    if (a->key==key || z->key==key) {
        p=a->key==key ? a : z;
        if (p->flags_age) ++stamp_stats[p==a ? MATCH0 : MATCH1];
        if (!m) {
            event[11]=chosen=p->move;
            stamp_stats[CARRIED]+=!!chosen;
        }
        keep=((epoch^p->flags_age)<4 && p->depth>depth+2*(flag!=1));
    } else if (!a->flags_age) p=a;
    else if (!z->flags_age) p=z;
    else {
        const int x=(epoch^a->flags_age)<4, y=(epoch^z->flags_age)<4;
        p=(x!=y ? x : a->depth>z->depth) ? z : a;
    }
    stamp_stats[WAY1]+=p==z;
    event[10]=(p==z)+2*keep;
    if (keep) {
        p->move=chosen;
        ++stamp_stats[PROTECT];
    } else {
        uint16_t proof=tt_proof[ply];
        if (clock>=100) {
            ++stamp_stats[DIRTY];
            proof=0xffff;
        } else if (pass) {
            ++stamp_stats[PASS];
            proof=0xf200|clock;
        } else if (!clock && proof>0xf001) {
            ++stamp_stats[RESET];
            proof=0xf001;
        }
        uint32_t pair=((uint32_t)chosen<<16)|(uint16_t)score;
        if ((uint16_t)(score+28872)>57744) {
            ++stamp_stats[MATE];
            pair=(pair&0xffff0000u)|(uint16_t)(pair+(score<0 ? -ply : ply));
        }
        *p=(TTEntry){key,pair>>16,(int16_t)pair,depth,epoch|flag,proof};
    }
    tt_store(b,m,score,depth,flag,ply);
    assert(!memcmp(&copy,live,24));
    assert(fwrite(event,sizeof event,1,stamp_events)==1);
}
