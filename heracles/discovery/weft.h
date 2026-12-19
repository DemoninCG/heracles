/* D38, host observer only. The real TT handles all scores. Each m has
 * one tag directory, with parallel payloads for the alternative programs.
 * Serial numbers and 4096-bin projections are checks, not inputs. */
typedef struct { uint32_t n,l,i,y; } Weft;
typedef struct { unsigned owner,serial; Weft bits; } Cell;
typedef struct { unsigned published,lookups,missing,collisions; } Traffic;
static struct {
    unsigned starts,draws,nulls,edges,reversible,stores,imports,denied;
    Traffic traffic[3];
} toll;
static Cell extra[3][16384];
static Weft strand[3][MAX_PLY];
static unsigned stamp[131072];

static int multi(unsigned word)
{
    return (word && word<4096) || (word>=8192 && word<PROOF_LONG);
}

static Weft unit(unsigned hash)
{
    uint32_t n = 1u<<(hash&31);
    return (Weft){n,n,1u<<((hash>>4)&31),1u<<((hash>>7)&31)};
}

static Weft joined(Weft a, Weft b)
{
    return (Weft){a.n|b.n,a.l|b.l,a.i|b.i,a.y|b.y};
}

/* Independent projections from all occupied shadow bins. */
static Weft projected(const TTEntry *e)
{
    const Dependencies *d = audit_slot(e);
    uint32_t low=0,middle=0,high=0;
    for (unsigned i=0; i<64; i++) {
        uint64_t v = d->bits[i];
        if (!v) continue;
        low |= (uint32_t)v | (uint32_t)(v>>32);
        high |= 1u<<(i/2);
        for (int j=0; j<4; j++)
            if ((v>>(16*j)) & 65535) middle |= 1u<<(4*(i%8)+j);
    }
    return (Weft){low,low,middle,high};
}

static void check_bits(Weft v, Weft exact)
{
    assert(!(exact.n&~v.n) && !(exact.l&~v.l) && !(exact.i&~v.i) && !(exact.y&~v.y));
    assert(!(v.l&~v.n));
}

static void weft_start(int ply)
{
    ++toll.starts;
    for (int j=0; j<3; ++j) strand[j][ply]=(Weft){0};
}

static void weft_draw(int ply)
{
    ++toll.draws;
    for (int j=0; j<3; ++j) strand[j][ply]=(Weft){~0u,~0u,~0u,~0u};
}

static void weft_null(int ply)
{
    ++toll.nulls;
    for (int j=0; j<3; ++j) strand[j][ply]=strand[j][ply+1];
}

static void weft_edge(const Board *child, int ply, int cut)
{
    ++toll.edges;
    if (child->halfmove) ++toll.reversible;
    for (int j=0; j<3; ++j) {
        Weft *a = &strand[j][ply];
        if (cut) *a=(Weft){0};
        if (child->halfmove) *a=joined(*a,joined(a[1],unit(child->hash)));
    }
}

static unsigned number(const TTEntry *e)
{
    unsigned k = (unsigned)(audit_slot(e)-audit_table);
    assert(sizeof *e==12 && k<131072);
    assert((((uintptr_t)e>>2)-((uintptr_t)g_tt>>2))==3*k);
    return k;
}

static void weft_save(const TTEntry *e, int p)
{
    unsigned k = number(e);
    ++toll.stores;
    assert(++stamp[k]);
    if (!multi(e->context)) return;
    Weft exact = projected(e);
    assert(!audit_slot(e)->synthetic && !audit_slot(e)->draw);
    for (int j=0; j<3; ++j) if (e->depth>=1+2*j) {
        Cell *c = &extra[j][k&16383];
        check_bits(strand[j][p],exact);
        *c=(Cell){k+1,stamp[k],strand[j][p]};
        ++toll.traffic[j].published;
    }
}

static void weft_load(int p, const TTEntry *e)
{
    unsigned k=number(e), mask=e->context;
    Weft exact=projected(e);
    ++toll.imports;
    for (int j=0; j<3; ++j) {
        Weft v={~0u,~0u,~0u,~0u};
        if (!mask) v=(Weft){0};
        else if (mask>=4096 && mask<8192) v=unit(mask);
        else if (multi(mask)) {
            Cell *c=&extra[j][k&16383];
            Traffic *bill=&toll.traffic[j];
            int read=e->depth>=1+2*j;
            bill->lookups += read;
            if (read && c->owner==k+1) {
                assert(c->serial==stamp[k]);
                v=c->bits;
            } else {
                ++bill->missing;
                bill->collisions += read;
                uint32_t word=(mask&4095)|((mask&15)<<12);
                v.l=word|(word<<16);
            }
        }
        check_bits(v,exact);
        strand[j][p]=v;
    }
}

static unsigned passes(Weft v, Weft all, Weft both)
{
    return (!(v.n&all.n)) | ((!(v.l&all.l))<<1) | ((!(v.i&all.i))<<2) |
           ((!(v.i&both.i))<<3) | ((!(v.y&both.y))<<4);
}

static void weft_offer(const Refusal *r, const Board *b, const TTEntry *e)
{
    unsigned word=e->context;
    if (!r->depth || !multi(word) || b->rep_start>b->ply || b->halfmove>=100 ||
        b->ply>=MAX_GAME_HIST || g_mask!=65535 || e->depth<1) return;
    unsigned span = word<4096 ? 1 : word>>12;
    if (span+b->halfmove>=100) return;
    const Dependencies *s = audit_slot(e);
    assert(!s->synthetic && !s->draw && (unsigned)s->span==span);
    Weft all={0},both={0},exact=projected(e);
    unsigned k=number(e),n=0,actual=0,ideal=0;
    /* For span 1 only odd distances >=3. For 2 start at
     * distance 2; from 3 on consider every known predecessor. */
    int first = span>=3 ? 1 : 4-(int)span;
    for (int d=first; d<=b->halfmove && d+b->rep_start<=b->ply; d+=span==1 ? 2 : 1) {
        uint32_t h=b->hist_hash[b->ply-d];
        all=joined(all,unit(h));
        if (proof_bit(h)&word) both=joined(both,unit(h));
        ++n;
    }
    assert(n && both.n && both.i && both.y);
    fprintf(stderr,"X %u %u %u %u %u %u %u %u %u %u %u %u",
            r->at,k,stamp[k],n,exact.n,exact.i,exact.y,all.n,all.i,all.y,both.i,both.y);
    for (int j=0; j<3; ++j) {
        Cell c=e->depth>=1+2*j ? extra[j][k&16383] : (Cell){0};
        Weft v=c.bits;
        fprintf(stderr," %u %u %u %u %u %u",c.owner,c.serial,v.n,v.l,v.i,v.y);
        if (c.owner!=k+1) continue;
        assert(stamp[k]==c.serial);
        check_bits(v,exact);
        ideal |= passes(exact,all,both)<<(5*j);
        actual |= passes(v,all,both)<<(5*j);
    }
    assert(!(actual&~ideal));
    if (ideal) assert(!r->detail.hit && r->detail.reason>=5);
    /* Retain the known suffix before the distance filter. The offline
     * reader derives the scan, projections and joint test from it. */
    unsigned known=b->ply-b->rep_start;
    if (known>b->halfmove) known=b->halfmove;
    fprintf(stderr," %u %u %u :",ideal,actual,known);
    for (unsigned d=1; d<=known; ++d)
        fprintf(stderr," %u",b->hist_hash[b->ply-d]&4095);
    fputc('\n',stderr);
}

static void weft_report(void)
{
    fprintf(stderr,"Y %u %u %u %u %u %u %u %u",toll.starts,toll.draws,toll.nulls,toll.edges,
            toll.reversible,toll.stores,toll.imports,toll.denied);
    for (int j=0; j<3; ++j) {
        Traffic t=toll.traffic[j];
        fprintf(stderr," %u %u %u %u",t.published,t.lookups,t.missing,t.collisions);
    }
    fputc('\n',stderr);
    memset(&toll,0,sizeof toll);
}
