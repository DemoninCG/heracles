/* The playing policy adds only a signed correction byte per H cache slot.
 * The diagnostic array for detecting alias and clock effects is allocated
 * exclusively in the offline shadow runs. */
typedef struct {
    uint32_t hash;
    uint16_t high;
    uint8_t clock;
    int8_t saved;
    int16_t h;
    uint8_t reason;
} Reference;
static Reference *shadow;
static int repair, fallback;
static int8_t bound[256][2];
static unsigned alias,clock_diff,bad,amended,late,distinct,read_known;
static bool fresh;
enum { UNKNOWN=-128 };
static int8_t adjustment[131072];

static void setup(const char *name,const char *net) {
    if (!strcmp(name,"H")) return;
    FILE *f=fopen(name,"rb");
    if (!f || fread(&cfg,sizeof cfg,1,f)!=1) abort();
    assert(cfg.magic==0x20261228 && cfg.model<=USE_TEACHER && cfg.rule<=1);
    assert(cfg.bytes==512 && cfg.price<=2048 && cfg.gate<=32 && cfg.rate<=127);
    fallback=(int)cfg.rate;
    if (fread(bound,1,sizeof bound,f)!=sizeof bound) abort();
    for (int i=0;i<256;i++) assert(bound[i][0]>=-127 && bound[i][0]<=bound[i][1]);
    if (cfg.model==USE_GUARD || cfg.model==USE_RISK) {
        graph_size=cfg.model==USE_GUARD?GUARD:RISK;
        if (fread(weights,sizeof(*weights),graph_size,f)!=(size_t)graph_size) abort();
        init_graph();
    }
    if (fgetc(f)!=EOF || ferror(f) || fclose(f)) abort();
    if (cfg.model==USE_TEACHER) open_teacher(net);
    if (getenv("CHECK_LAZY")) {
        shadow=calloc(131072,sizeof(*shadow));
        if (!shadow) abort();
        repair=atoi(getenv("CHECK_LAZY"))>1;
    }
}

static void bounds(const Board *b,int h,int *lo,int *hi) {
    if (b->phase<=6) {
        *lo=-fallback;
        *hi=fallback;
        return;
    }
    int phase=(b->phase>=10)+(b->phase>=13)+(b->phase>=19);
    int j=64*phase+8*clamp((h>>7)+4,0,7)+clamp(((material(b)-h)>>7)+4,0,7);
    *lo=bound[j][0];
    *hi=bound[j][1];
}

static int acquire(const Board *b,int h,int lo,int hi,int *raw) {
    if (lo==hi) return lo;
    *raw=stronger(b,h);
    return clamp(*raw-h,lo,hi);
}

static int mark(const Board *b) {
    int h=nnue_eval_board(b);
    if (!cfg.model) return h;
    unsigned idx=b->hash&131071;
    adjustment[idx]=0;
    if (!request.q) {
        ++bill.miss;
        bill.extra+=cfg.gate;
    } else {
        fresh=true;
        ++distinct;
        adjustment[idx]=UNKNOWN;
    }
    if (shadow) {
        int saved=0;
        if (request.q) {
            int lo,hi,raw;
            bounds(b,h,&lo,&hi);
            unsigned n=bill.queries;
            saved=acquire(b,h,lo,hi,&raw);
            bill.queries=n;
        }
        shadow[idx]=(Reference){b->hash,b->hash_hi,b->halfmove,(int8_t)saved,(int16_t)h,0};
    }
    return h;
}
#define nnue_eval_board mark
#include "eval.c"
#undef nnue_eval_board
_Static_assert(EVAL_TT_SIZE==sizeof adjustment,"one signed byte per slot");
void clear_evaluation(void) { memset(g_eval_tt,0,sizeof g_eval_tt); }
int cached_eval(const Board *b) {
    const EvalEntry *e=&g_eval_tt[b->hash&EVAL_TT_MASK];
    return e->key16==(b->hash_hi|1u)?e->score:NO_EVAL;
}

static int nearest(int h,int a,int beta,int supplied) {
    if (beta!=a+1) return supplied;
    if (supplied>=beta) return h>=beta?h:beta;
    return h<beta?h:a;
}

static int respond(const Board *b,int h,int a,int beta) {
    if (!cfg.model) return h;
    bool wide=beta!=a+1;
    unsigned idx=b->hash&EVAL_TT_MASK;
    assert(cached_eval(b)==h);
    bill.extra+=cfg.gate;
    bill.miss++;
    bill.q++;
    bill.wide+=wide;
    int before=adjustment[idx],lo=0,hi=0,raw=NO_EVAL;
    int result;
    if (before!=UNKNOWN) {
        ++read_known;
        result=nearest(h,a,beta,h+before);
    } else {
        bounds(b,h,&lo,&hi);
        if (!cfg.rule && !wide && (beta<=h+lo || beta>h+hi)) {
            result=nearest(h,a,beta,h+lo);
        } else {
            int value=acquire(b,h,lo,hi,&raw);
            if (lo!=hi) {
                bill.extra+=cfg.price;
                bill.buy++;
                bill.qbuy++;
                late+=!fresh;
            }
            adjustment[idx]=(int8_t)value;
            result=nearest(h,a,beta,h+value);
        }
    }
    if (shadow) {
        Reference r=shadow[idx];
        assert(r.h==h);
        bool different=r.hash!=b->hash || r.high!=b->hash_hi;
        bool clock=r.clock!=b->halfmove;
        if (before==UNKNOWN && adjustment[idx]!=UNKNOWN && adjustment[idx]!=r.saved) {
            assert(different || (cfg.model==USE_TEACHER && clock));
            shadow[idx].reason=different?1:2;
        }
        alias+=different;
        clock_diff+=!different && clock;
        int expect=nearest(h,a,beta,h+r.saved);
        if (result!=expect) {
            assert(different || shadow[idx].reason);
            ++bad;
            if (repair) {
                result=expect;
                ++amended;
            }
        }
    }
    bill.changed+=result!=h;
    if (audit) {
        int32_t item[]={b->phase,material(b),h,a,beta,fresh,before,lo,hi,raw,adjustment[idx],
                        result,(int32_t)b->hash,b->hash_hi};
        if (fwrite(item,sizeof item,1,audit)!=1) abort();
    }
    return result;
}

static int new_read(const Board *b,int a,int beta) {
    if (!cfg.model) return eval_position(b);
    if (b->phase<=6 && b->pwcount[0]<2 && b->pwcount[1]<2) {
        if (b->npcount[0]+b->npcount[1]==2 && b->pwcount[0]+b->pwcount[1]==1)
            return eval_position(b);
        if (!b->pwcount[0] && !b->pwcount[1]) {
            Score v;
            if (eval_pawnless_endgame(b,&v)) return v;
        }
    }
    fresh=false;
    request.q=true;
    int h=eval_position(b);
    request.q=false;
    return respond(b,h,a,beta);
}

static int old_read(const Board *b,int h,int a,int beta) {
    fresh=false;
    return respond(b,h,a,beta);
}

static void reset_observer(void) {
    alias=clock_diff=bad=amended=late=distinct=read_known=0;
}

static void diagnostic(void) {
    if (shadow) fprintf(stderr,"%u %u %u %u %u %u %u\n",distinct,late,read_known,
                        alias,clock_diff,bad,amended);
}
