/* Online replay. Only sampled, potentially decisive writer/reader pairs go to disk.
 * Never change the engine's table. A writer stops owning a cell at its next write,
 * even for a logged zero bonus. Board identity here is the engine's 48-bit key. */
typedef struct { int16_t lo, hi; } Range;
static void advance(Range *a,int bonus) {
    assert(abs(bonus)<=372);
    int lo=gravity(a->lo,bonus), hi=gravity(a->hi,bonus);
    if (lo<a->lo) a->lo=lo;
    if (hi>a->hi) a->hi=hi;
}

/* Minimum current static that passes RFP for fixed ancestor, beta and TT.
 * The candidate can change "improving" or activate a previously idle TT bound. */
static int threshold(int beta,int depth,int prior,int flag,int stored) {
    if (!depth) return beta;
    int k=beta+depth*T_RFP;
    if (flag==TT_LOWER && stored>=k) return -100000;
    if (flag==TT_UPPER && stored<k) k=100000;
    int better=beta+depth*T_RFP-T_RFPI;
    if (flag==TT_LOWER && stored>=better) better=-100000;
    if (flag==TT_UPPER && stored<better) better=100000;
    if (better<=prior) better=prior+1;
    return k<better?k:better;
}

#ifdef TEST_INTERVAL
static void test_interval(void) {
    int bonuses[]={-372,-129,-1,0,1,129,372};
    /* Independent brute force for every length-five sequence including partial writes. */
    for (int t=0;t<16807;t++) {
        Range r={0,0};
        int v[32]={0},code=t;
        for (int j=0;j<5;j++) {
            int b=bonuses[code%7],n=1<<j;
            code/=7;
            advance(&r,b);
            int low=0,high=0;
            for (int m=0;m<n;m++) {
                int16_t ref=v[m];
                ram_grav(&ref,b,1024,10);
                v[m+n]=ref;
                if (ref<low) low=ref;
                if (ref>high) high=ref;
                if (v[m]<low) low=v[m];
                if (v[m]>high) high=v[m];
            }
            assert(low==r.lo && high==r.hi);
        }
    }
    for (int depth=0;depth<=6;depth++)
      for (int flag=0;flag<=3;flag++) if (flag!=TT_EXACT)
        for (int prior=-80;prior<720;prior+=11)
          for (int stored=-70;stored<700;stored+=7)
            for (int x=-80;x<720;x++) {
                int est=x;
                if (flag==TT_UPPER && stored<x) est=stored;
                if (flag==TT_LOWER && stored>x) est=stored;
                int test=depth ? est-depth*T_RFP+(x>prior ? T_RFPI : 0)>=17 : x>=17;
                assert(test==(x>=threshold(17,depth,prior,flag,stored)));
            }
    fputs("Passed: 16807 gravity sequences, all endpoint choices, dynamic RFP/TT predicates\n",stderr);
}
#endif

#ifdef ROUTE
typedef struct {
    Range r;
    int serial, delta, depth, flag, error;
    uint64_t hash;
} Owner;
static Owner owners[10*16384];
typedef struct { int64_t tests, envelope, single, same, other, pairs, sampled; } Stats;
static Stats stats[2];
static int route_flag,game,serial;
static long long nw;
static FILE *examples;
static uint64_t board_id(const Board *b) { return ((uint64_t)b->hash<<16) | b->hash_hi; }
static void route_begin(const char *file) {
#ifdef TEST_INTERVAL
    test_interval();
#endif
    examples=fopen(file,"w"); assert(examples);
}
static void route_reset(void) {
    memset(owners,0,sizeof owners); ++game; serial=0;
}
static void route_write(const Board *b,int ply,int depth,int error,const int *id,const int *bonus) {
    (void)ply;
    ++serial; ++nw;
    for (int j=0;j<6;j++) if (id[j]>=0) {
        Owner *a=&owners[id[j]];
        advance(&a->r,bonus[j]);
        int old=observed_cell(b,j,id[j]), v=gravity(old,bonus[j]);
        assert(a->r.lo<=v && v<=a->r.hi);
        a->serial=serial; a->hash=board_id(b);
        a->delta=(old-v)*weight[j];
        a->flag=route_flag; a->error=error; a->depth=depth;
    }
}
static void route_read(const Board *b,int ply,int raw,int alpha,int beta,int depth,int flag,int stored) {
    Stats *s=&stats[!!depth];
    s->tests++;
    int k=threshold(beta,depth,path[ply-2].eval,flag,stored);
    if (abs(raw)>=SCORE_MATE_IN_MAX || k>raw+280 || k<=raw-280 ||
        k>=SCORE_MATE_IN_MAX || k<=1-SCORE_MATE_IN_MAX) return;
    int cut=(k-raw)*256;
    int id[6], lo=0,hi=0,total=0;
    cells(b,ply,id);
    for (int j=0;j<6;j++) if (id[j]>=0) {
        Range r=owners[id[j]].r;
        lo+=weight[j]*r.lo; hi+=weight[j]*r.hi;
        total+=weight[j]*observed_cell(b,j,id[j]);
    }
    assert(lo<=total && total<=hi && ((total>=cut)==(corrected(b,ply,raw)>=k)));
    if (lo>=cut || hi<cut) return;
    ++s->envelope;
    int used=0,same=0,other=0;
    for (int j=0;j<6;j++) if (id[j]>=0 && !(used&(1<<j))) {
        Owner *w=&owners[id[j]];
        if (!w->serial) continue;
        int delta[6]={0}, sum=0;
        for (int i=j;i<6;i++) if (id[i]>=0 && owners[id[i]].serial==w->serial) {
            used|=1<<i;
            delta[i]=owners[id[i]].delta;
            sum+=delta[i];
            assert(delta[i]*w->error<=0);
        }
        /* All deltas from one writer have the same weak sign. No subset
         * changes this predicate if skipping every surviving write cannot. */
        if ((total>=cut)==(total+sum>=cut)) continue;
        int repeat=w->hash==board_id(b);
        if (repeat) same=1; else other=1;
        ++s->pairs;
        /* Sample writers, never individual readers. */
        uint32_t pick=2654435761u*w->serial+40503u*game;
        if (pick>>24) continue;
        ++s->sampled;
        char fen[128]; board_to_fen(b,fen,sizeof fen);
        fprintf(examples,"%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d",
                game,w->serial,w->depth,w->flag,w->error,repeat,depth,alpha,beta,raw,total,cut);
        for (int i=0;i<6;i++) fprintf(examples,"\t%d",delta[i]);
        fprintf(examples,"\t%s\n",fen);
    }
    s->single+=same||other; s->same+=same; s->other+=other;
}
static void route_report(void) {
    assert(!fclose(examples));
    fprintf(stderr,"%d games, %lld writes\n",game,nw);
    for (int i=0;i<2;i++) {
        Stats s=stats[i];
        fprintf(stderr,"%s: %lld tests, %lld envelope, %lld single, %lld same, %lld other, %lld pairs, %lld sampled\n",
                i?"RFP":"Q",s.tests,s.envelope,s.single,s.same,s.other,s.pairs,s.sampled);
    }
}
#endif
