/* Held-out replay. Write every update to alternative tables in the same
 * order; each history gets the recorded bonuses and its own prior values.
 * Sample readers before examining the effect on any policy. */
enum { APPLY, FIXED, HALF, THREE_QUARTERS, FIVE_QUARTERS, SHUFFLE, FIT, POLICIES };
typedef struct { int id[6]; int16_t b[6]; int context; } Teach;
typedef struct {
    int id[6], time, cut, depth, beta, total;
    char fen[128];
} Query;
static int16_t alt[POLICIES][10*16384];
static Teach *events;
static Query *readers;
static int *mixed,cap_events,cap_readers,ne,nr,game,route_flag;
static long long writes_seen,tests_seen,sampled,different;
static FILE *examples;
static uint32_t seed=20261230;
static uint32_t random32(void) {
    seed^=seed<<13; seed^=seed>>17; seed^=seed<<5;
    return seed;
}
static void route_begin(const char *file) {
    examples=fopen(file,"w"); assert(examples);
}
static void route_write(const Board *b,int ply,int depth,int error,const int *id,const int *bonus) {
    (void)b; (void)ply;
    if (ne==cap_events) {
        cap_events=cap_events?2*cap_events:32768;
        events=realloc(events,sizeof(*events)*cap_events);
        mixed=realloc(mixed,sizeof(*mixed)*cap_events);
        assert(events && mixed);
    }
    Teach *e=&events[ne];
    for (int j=0;j<6;j++) { e->id[j]=id[j]; e->b[j]=bonus[j]; }
    mixed[ne++]=e->context=4*(route_flag==TT_LOWER)+2*(depth>1)+(abs(error)>=64);
    writes_seen++;
}
static void route_read(const Board *b,int ply,int raw,int alpha,int beta,int depth,int flag,int stored) {
    (void)alpha;
    tests_seen++;
    if (random32()>>23) return;
    sampled++;
    int k=threshold(beta,depth,path[ply-2].eval,flag,stored);
    if (abs(raw)>=SCORE_MATE_IN_MAX || k>raw+280 || k<=raw-280 ||
        k>=SCORE_MATE_IN_MAX || k<=1-SCORE_MATE_IN_MAX) return;
    if (nr==cap_readers) {
        cap_readers=cap_readers?2*cap_readers:8192;
        readers=realloc(readers,sizeof(*readers)*cap_readers);
        assert(readers);
    }
    Query *q=&readers[nr++];
    q->time=ne; q->cut=(k-raw)*256; q->depth=depth; q->beta=beta;
    cells(b,ply,q->id);
    q->total=observed_sum(b,q->id);
    assert((q->total>=q->cut)==(corrected(b,ply,raw)>=k));
    board_to_fen(b,q->fen,sizeof q->fen);
}
static void apply_event(int t) {
    Teach *e=&events[t];
    int mask=actions[e->context], shuffled=actions[mixed[t]];
    for (int j=0;j<6;j++) if (e->id[j]>=0) {
        int id=e->id[j],b=e->b[j];
        int bonus[POLICIES]={b,j==1?0:b,b/2,b*3/4,b*5/4,
                             (shuffled>>j&1)?0:b,(mask>>j&1)?0:b};
        for (int m=0;m<POLICIES;m++) alt[m][id]=gravity(alt[m][id],bonus[m]);
    }
}
static void flush_game(void) {
    for (int i=ne-1;i>0;i--) {
        int j=(int)(((uint64_t)random32()*(i+1))>>32);
        int x=mixed[i]; mixed[i]=mixed[j]; mixed[j]=x;
    }
    memset(alt,0,sizeof alt);
    int t=0;
    for (int i=0;i<nr;i++) {
        Query *q=&readers[i];
        while (t<q->time) apply_event(t++);
        int results=0;
        for (int m=0;m<POLICIES;m++) {
            int sum=0;
            for (int j=0;j<6;j++) if (q->id[j]>=0) sum+=weight[j]*alt[m][q->id[j]];
            if (m==APPLY) assert(sum==q->total);
            results|=(sum>=q->cut)<<m;
        }
        if (results && results!=(1<<POLICIES)-1) {
            different++;
            fprintf(examples,"%d\t%d\t%d\t%d\t%s\n",game,q->depth,q->beta,results,q->fen);
        }
    }
    while (t<ne) apply_event(t++);
    ne=nr=0;
}
static void route_reset(void) {
    if (game) flush_game();
    ++game;
}
static void route_report(void) {
    flush_game();
    assert(!fclose(examples));
    fprintf(stderr,"%d games, %lld writes, %lld tests, %lld sampled, %lld differ\n",
            game,writes_seen,tests_seen,sampled,different);
}
