/* D46. Experiment in a private G tree. No new work on proof edges.
 * Modes: H=0, P=1, B=2, J=3. Only the passive audit uses all four. */
#ifdef __m68k__
#error Host experiment only
#endif
typedef struct {
    uint8_t tag, clock, known, anchor;
    uint8_t distances[4];
    uint32_t low[4];
    uint16_t high[4];
} Foot;
typedef char check_foot_size[sizeof(Foot)==32 ? 1 : -1];

#if FP_MODE < 0
#define FP_START 0
#define FP_END 4
#else
#define FP_START FP_MODE
#define FP_END (FP_MODE+1)
#endif
static Foot records[FP_END-FP_START][4096];
enum { FP_CLEAR, FP_WRITE, FP_DEEP, FP_TRY, FP_SCAN, FP_KEY, FP_DONE,
       FP_DENIED, FP_DIRECT, FP_COMPARE, FP_GRANT, FP_FIELDS };
#ifdef AUDIT_PROOF
static unsigned bill[4][FP_FIELDS];
#define BILL(k,f) (++bill[k][f])
#else
#define BILL(k,f) ((void)0)
#endif

static void foot_begin(void)
{
    AUDIT(++fp_turn; memset(bill,0,sizeof bill); memset(facts,0,sizeof facts);)
    for (int k=FP_START;k<FP_END;++k) if (k&2) {
        for (int i=0;i<4096;++i) records[k-FP_START][i].clock=0;
        BILL(k,FP_CLEAR);
    }
}

static int foot_valid(const Board *b)
{
    return g_mask==65535 && b->halfmove && b->halfmove<100 &&
           b->ply<MAX_GAME_HIST-MAX_PLY && b->rep_start<=b->ply && b->ep_sq==SQ_NONE;
}

static unsigned foot_slot(const Board *b,const TTEntry *e)
{
    unsigned j = b->hash & 65535;
    return 2*j + (e==&g_tt[j].e[1]);
}

/* Clock is a validity byte and is published last. Never accept a
 * successfully encoded prefix after finding a fifth relevant key. */
static int foot_pack(Foot *r,int k,const Board *b,int p,unsigned tag,unsigned word)
{
    BILL(k,FP_TRY);
    int n = b->halfmove, known=b->ply-b->rep_start;
    if (known>n) known=n;
    int anchor = (k&2) && known>=p ? p : 0;
    int last = anchor ? anchor-1 : known;
    int span = word<8192 ? 1 : (int)(word>>12);
    int filter = (k&1) && word && word<PROOF_LONG && n+span<100;
    if (!filter && last>4) return 0;
    memset(r,0,sizeof *r);
    r->tag=tag;
    r->known=known;
    r->anchor=anchor;
    int j=0;
    for (int d=1;d<=last;++d) {
        BILL(k,FP_SCAN);
        int i=b->ply-d;
        uint32_t x=b->hist_hash[i];
        if (filter) {
            if (span==1 && (d<3 || !(d&1))) continue;
            if (span==2 && d==1) continue;
            if (word>=4096 && word<8192) {
                if ((x^word)&4095) continue;
            } else if (!(word & proof_bit(x))) continue;
        }
        if (j>=4) return 0;
        BILL(k,FP_KEY);
        r->distances[j]=d;
        r->low[j]=x;
        r->high[j]=b->hist_hash_hi[i];
        ++j;
    }
    BILL(k,FP_DONE);
    r->clock=n;
    return 1;
}

static void foot_store(const Board *b,const TTEntry *e,int p)
{
    AUDIT(fp_saved(b,e,p);)
    for (int k=FP_START;k<FP_END;++k) {
        BILL(k,FP_WRITE);
        if (e->depth<2 || g_mask!=65535) continue;
        BILL(k,FP_DEEP);
        unsigned id=foot_slot(b,e);
        Foot *r=&records[k-FP_START][id&4095];
        r->clock=0;
        if (foot_valid(b)) foot_pack(r,k,b,p,id>>12,e->context);
    }
}

static unsigned foot_probe(const Board *b,const TTEntry *e,int p,int depth,int pv,
                           Score alpha,Score beta)
{
    unsigned flags=0;
    for (int k=FP_START;k<FP_END;++k) {
        BILL(k,FP_DENIED);
        if (!p || pv || depth<1 || e->depth<depth || e->depth<2) continue;
        Score s=tt_score_to_search(e->score,p);
        int f=TT_FLAG(e);
        if (f!=TT_EXACT && !(f==TT_LOWER && s>=beta) && !(f==TT_UPPER && s<=alpha)) continue;
        BILL(k,FP_DIRECT);
        if (!foot_valid(b)) continue;
        unsigned id=foot_slot(b,e);
        const Foot *r=&records[k-FP_START][id&4095];
        if (r->tag!=(id>>12) || r->clock!=b->halfmove) continue;
        Foot target;
        if (!foot_pack(&target,k,b,p,id>>12,e->context)) continue;
        BILL(k,FP_COMPARE);
        if (!memcmp(&target,r,sizeof target)) {
            BILL(k,FP_GRANT);
            flags|=1u<<k;
        }
    }
    return flags;
}
