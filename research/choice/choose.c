/* Decide only on genuine neural writes. Bill the decision and selected
 * calculation on the trajectory they induce. No writer tags or extra cache. */
#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "policy.h"
#include "nnue.h"
#include "tt.c"
#include "../revisit/contact.h"

extern void open_teacher(const char *);
extern int teacher_raw(const char *);

enum { H_ONLY, USE_RISK, USE_GUARD, USE_TEACHER };
enum { ALWAYS, ON_Q, BOARD_GATE, QBOARD, CONTEXT, NEAR_Q, COIN, QCOIN, ORACLE, EARLY, LATE };
enum { CELLS=2048, GAPS=18 };
typedef struct {
    uint32_t magic,model,rule,price,gate,rate,bytes,seed;
} Config;
typedef struct { bool q; int a,b; } Window;
typedef struct {
    unsigned extra,miss,q,buy,qbuy,wide,queries,changed;
} Bill;
static Config cfg;
static uint8_t table[CELLS*GAPS];
static int16_t weights[GUARD];
static int graph_size,root_phase;
static Window request;
static Bill bill;
static FILE *audit;

static void setup(const char *name,const char *net) {
    if (!strcmp(name,"H")) return;
    FILE *f=fopen(name,"rb");
    if (!f || fread(&cfg,sizeof cfg,1,f)!=1) abort();
    assert(cfg.magic==0x20261227 && cfg.model<=USE_TEACHER && cfg.rule<=LATE);
    unsigned n=cfg.rule==CONTEXT?CELLS*GAPS:
               cfg.rule==BOARD_GATE || cfg.rule==QBOARD?CELLS:0;
    assert(n==cfg.bytes && cfg.rate<=65536 && cfg.price<=2048 && cfg.gate<=32);
    if (fread(table,1,n,f)!=n) abort();
    if (cfg.model==USE_GUARD || cfg.model==USE_RISK) {
        graph_size=cfg.model==USE_GUARD?GUARD:RISK;
        if (fread(weights,sizeof(*weights),graph_size,f)!=(size_t)graph_size) abort();
        init_graph();
    }
    if (fgetc(f)!=EOF || ferror(f) || fclose(f)) abort();
    if (cfg.model==USE_TEACHER) open_teacher(net);
}

static int stronger(const Board *b,int h) {
    bill.queries++;
    if (cfg.model!=USE_TEACHER) {
        Terms t;
        graph(&t,b->sq,b->side,b->phase,graph_size);
        return h+apply_terms(&t,b->phase,h,material(b),weights,graph_size);
    }
    /* Only the forced-move and emergency return paths can be in check. */
    if (in_check(b,b->side)) return h;
    char fen[192];
    board_to_fen(b,fen,sizeof fen);
    size_t n=strlen(fen)-3;
    assert(!strcmp(fen+n,"0 1"));
    snprintf(fen+n,sizeof fen-n,"%u %u",(unsigned)b->halfmove,b->ply/2u+1);
    return clamp(teacher_raw(fen)*2/7,-20000,20000);
}

static unsigned chance(const Board *b) {
    uint64_t x=(b->hash|((uint64_t)b->hash_hi<<32))^cfg.seed;
    x+=UINT64_C(0x9e3779b97f4a7c15);
    x=(x^(x>>30))*UINT64_C(0xbf58476d1ce4e5b9);
    x=(x^(x>>27))*UINT64_C(0x94d049bb133111eb);
    return (unsigned)(x^(x>>31))&65535u;
}

static int select_upgrade(const Board *b,int h) {
    int q=request.q,wide=request.b!=request.a+1;
    int gap=h-request.b;
    switch (cfg.rule) {
    case ALWAYS: return cfg.model!=H_ONLY;
    case ON_Q: case ORACLE: return q;
    case NEAR_Q: return q && (wide || (gap>=-64 && gap<64));
    case COIN: return chance(b)<cfg.rate;
    case QCOIN: return q && chance(b)<cfg.rate;
    case EARLY: return root_phase>6;
    case LATE: return root_phase<=6;
    }
    if (cfg.rule!=BOARD_GATE && !q) return 0;
    int index=256*phase_index[b->phase>24?24:b->phase]
             +16*clamp((h>>6)+8,0,15)+clamp(((material(b)-h)>>6)+8,0,15);
    if (cfg.rule==CONTEXT) return wide || table[GAPS*index+clamp((gap>>4)+9,0,17)];
    return table[index];
}

static int routed(const Board *b) {
    int h=nnue_eval_board(b);
    bool wide=request.q && request.b!=request.a+1;
    bill.extra+=cfg.gate;
    bill.miss++;
    bill.q+=request.q;
    bill.wide+=wide;
    int buy=select_upgrade(b,h),v=h;
    if (buy) {
        v=stronger(b,h);
        if (cfg.rule==ORACLE && !wide && ((v>=request.b)==(h>=request.b))) {
            buy=0;
            v=h;
        }
    }
    if (buy) {
        bill.buy++;
        bill.qbuy+=request.q;
        bill.extra+=cfg.price;
        bill.changed+=v!=h;
    }
    if (audit) {
        int32_t record[]={b->phase,material(b),h,request.q,request.a,request.b,
                          root_phase,buy,v,(int32_t)b->hash,b->hash_hi};
        if (fwrite(record,sizeof record,1,audit)!=1) abort();
    }
    assert(abs(v)<SCORE_MATE_IN_MAX);
    return v;
}
#define nnue_eval_board routed
#include "eval.c"
#undef nnue_eval_board
void clear_evaluation(void) { memset(g_eval_tt,0,sizeof g_eval_tt); }
int cached_eval(const Board *b) {
    const EvalEntry *e=&g_eval_tt[b->hash&EVAL_TT_MASK];
    return e->key16==(b->hash_hi|1u)?e->score:NO_EVAL;
}
#define choose_move search_core
#include "search.inc"
#undef choose_move

static void play(Board *b,unsigned cap) {
    assert(!b->acc);
    root_phase=b->phase;
    request=(Window){0};
    bill=(Bill){0};
    b->acc=&g_nnue_acc[0];
    nnue_refresh_slot(b,b->acc);
    Result r=search_core(b,cap,0,NULL);
    assert(b->acc==&g_nnue_acc[0] && !request.q);
    b->acc=NULL;
    unsigned total=32*r.nodes+bill.extra;
    assert(total<32*cap+cfg.price+cfg.gate+32);
    assert(bill.buy<=bill.miss && bill.miss<=r.nodes);
    assert(bill.extra==bill.buy*cfg.price+bill.miss*cfg.gate);
    char move[8];
    move_to_str(r.move,move);
    printf("[\"%s\",%d,%d,%u,%u,%u,%u,%u,%u,%u,%u,%u,%d]\n",
           move,r.score,r.depth,(unsigned)r.nodes,bill.buy,total,bill.miss,bill.q,
           bill.qbuy,bill.wide,bill.queries,bill.changed,root_phase);
    fflush(stdout);
}

int main(int argc,char **argv) {
    if ((argc!=5 && argc!=6) || strcmp(argv[3],"play")) return 2;
    unsigned cap=(unsigned)strtoul(argv[2],NULL,10);
    if (cap<64 || cap%64 || cap>1048576) return 2;
    board_init_tables();
    if (!tt_init(1u<<20)) return 2;
    setup(argv[4],argv[1]);
    if (argc==6 && !(audit=fopen(argv[5],"wb"))) return 2;
    puts("ready");
    fflush(stdout);
    char line[8192];
    while (fgets(line,sizeof line,stdin)) {
        if (!strncmp(line,"quit",4)) break;
        if (!strncmp(line,"new",3)) {
            new_game();
            puts("ready");
            fflush(stdout);
            continue;
        }
        line[strcspn(line,"\r\n")]=0;
        char *rest=strchr(line,'\t');
        if (rest) *rest++=0;
        Board b;
        if (!board_set_fen(&b,line)) abort();
        if (rest) for (char *m=strtok(rest," ");m;m=strtok(NULL," ")) {
            HMove move=move_from_str(&b,m);
            Undo undo;
            if (!move || !make_move(&b,move,&undo)) abort();
        }
        play(&b,cap);
    }
    if (audit && fclose(audit)) return 2;
    tt_free();
    return ferror(stdin)||ferror(stdout);
}
