/* Independent proxy for one real 68000 branch. Only the distinct promotion
 * experiment reads writer tags for its decisions. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "policy.h"
#include "nnue.h"
#include "tt.c"
#include "contact.h"

extern void open_teacher(const char *);
extern int teacher_raw(const char *);

enum { ORDINARY, TAG, BIAS, TEACH, GATHER, BRANCH, PROMOTE, QWRITES, ALLWRITES };
static int scheme;
static unsigned visits, queries, distinct, from_q, q_unique, q_read, q_first;
static bool source_q;
static int q_alpha,q_beta;
static uint8_t tags[131072];
static int16_t weights[EDGES];
static int limit;
enum { FULL_GRAPH, BAND, DELTA, ABOVE, BELOW, OPEN_ONLY, NO_GRAPH };
static int policy, band;

static bool use_graph(int h) {
    if (policy==FULL_GRAPH) return true;
    if (policy==NO_GRAPH) return false;
    if (q_beta!=q_alpha+1) return true;
    if (policy==ABOVE) return h>=q_beta;
    if (policy==BELOW) return h<q_beta;
    if (policy==OPEN_ONLY) return false;
    if (h>=q_beta-band && h<q_beta+band) return true;
    if (policy==DELTA) for (int j=PT_PAWN;j<=PT_QUEEN;j++) {
        int k=q_alpha-T_QDELTA-PIECE_VAL_MG[j];
        if (h>=k-band && h<k+band) return true;
    }
    return false;
}

static int graph_score(const Board *b,int h) {
    Terms t;
    graph(&t,b->sq,b->side,b->phase,limit);
    ++queries;
    int result=h+apply_terms(&t,b->phase,h,material(b),weights,limit);
    assert(abs(result)<SCORE_MATE_IN_MAX);
    return result;
}

static void configure(const char *path) {
    FILE *f=fopen(path,"rb");
    if (!f) {perror(path);exit(2);}
    int j;
    for (j=0;j<EDGES;j++) {
        int lo=fgetc(f);
        if (lo==EOF) break;
        int hi=fgetc(f);
        if (hi==EOF) abort();
        weights[j]=(int16_t)(lo+(hi<<8));
    }
    if (fgetc(f)!=EOF || ferror(f) || fclose(f)) abort();
    if (j!=LEVEL && j!=RISK && j!=GUARD && j!=ACTIVITY && j!=SQUARES && j!=EDGES) abort();
    limit=j;
    init_graph();
}

static int marked(const Board *b) {
    tags[b->hash&131071]=source_q;
    int h=nnue_eval_board(b);
    if (scheme==ALLWRITES || (source_q && scheme==QWRITES && use_graph(h))) return graph_score(b,h);
    return h;
}
#define nnue_eval_board marked
#include "eval.c"
#undef nnue_eval_board
_Static_assert(sizeof tags==EVAL_TT_SIZE,"raw table size");
void clear_evaluation(void) {
    memset(g_eval_tt,0,sizeof g_eval_tt);
    memset(tags,0,sizeof tags);
}
int cached_eval(const Board *b) {
    const EvalEntry *e = &g_eval_tt[b->hash & EVAL_TT_MASK];
    return e->key16==(b->hash_hi|1u)?e->score:NO_EVAL;
}

static int teacher(const Board *b) {
    char fen[192];
    board_to_fen(b,fen,sizeof fen);
    size_t n=strlen(fen)-3;
    assert(!strcmp(fen+n,"0 1"));
    snprintf(fen+n,sizeof fen-n,"%u %u",(unsigned)b->halfmove,b->ply/2u+1);
    ++queries;
    return clamp(teacher_raw(fen)*2/7,-20000,20000);
}

static int second_opinion(const Board *,int,bool,int,int,int,int);
#define choose_move search_core
#include "search.inc"
#undef choose_move

Result choose_move(Board *b,uint32_t cap,int depth,void (*report)(Result)) {
    assert(!b->acc);
    b->acc=&g_nnue_acc[0];
    nnue_refresh_slot(b,b->acc);
    visits=queries=distinct=from_q=q_unique=q_read=q_first=0;
    Result r=search_core(b,cap,depth,report);
    assert(b->acc==&g_nnue_acc[0]);
    b->acc=NULL;
    return r;
}

typedef struct {
    int16_t x[16];
    uint8_t board[64];
} Sample;
_Static_assert(sizeof(Sample)==96,"layout");
static FILE *output_file;
static int sample_id;

static int second_opinion(const Board *b,int h,bool use,int depth,int ply,int alpha,int beta) {
    if (scheme==ORDINARY) return h;
    /* Non-neural endings do not use the regular evaluation cache. */
    if (b->phase<=6 && b->pwcount[0]<2 && b->pwcount[1]<2) {
        if (b->npcount[0]+b->npcount[1]==2 && b->pwcount[0]+b->pwcount[1]==1) return h;
        if (!b->pwcount[0] && !b->pwcount[1]) {
            Score v;
            if (eval_pawnless_endgame(b,&v)) return h;
        }
    }
    uint8_t *slot=tags+(b->hash&EVAL_TT_MASK);
    int old=*slot;
    int q=old&1;
    q_read+=q;
    q_first+=q && !(old&2);
    *slot|=2;
    if (scheme==PROMOTE && q && !(old&2)) {
        assert(h==cached_eval(b));
        int changed=graph_score(b,h);
        g_eval_tt[b->hash&EVAL_TT_MASK].score=(int16_t)changed;
        return changed;
    }
    if (!use) return h;
    assert(h==cached_eval(b));
    ++visits;
    distinct+=!(old&4);
    from_q+=q;
    q_unique+=q && !(old&4);
    *slot|=4;
    if (scheme==BIAS) return h+32;
    if (scheme==TEACH) return teacher(b);
    if (scheme==BRANCH) return graph_score(b,h);
    if (scheme==GATHER) {
        assert(!in_check(b,WHITE) && !in_check(b,BLACK));
        Board other=*b;
        other.ep_sq=SQ_NONE;
        other.side^=1;
        Sample r={.x={sample_id,turn.nodes,turn.iteration,depth,ply,alpha,beta,
                     b->phase,b->side,b->halfmove,material(b),old,h,teacher(b),
                     nnue_eval_board(&other),teacher(&other)}};
        for (int j=0;j<64;j++) r.board[j]=b->sq[SQ88_TBL[j]];
        if (fwrite(&r,sizeof r,1,output_file)!=1) abort();
    }
    return h;
}

static void load_board(Board *b,char *line) {
    line[strcspn(line,"\r\n")]=0;
    char *moves=strchr(line,'\t');
    if (moves) *moves++=0;
    if (!board_set_fen(b,line)) abort();
    if (moves) for (char *s=strtok(moves," ");s;s=strtok(NULL," ")) {
        Undo u;
        HMove m=move_from_str(b,s);
        if (!m || !make_move(b,m,&u)) abort();
    }
}

static void show(Result r,bool extra) {
    char m[8];
    move_to_str(r.move,m);
    printf("[\"%s\",%d,%d,%u,%u,%u",m,r.score,r.depth,(unsigned)r.nodes,queries,(unsigned)r.nodes);
    if (extra) printf(",%u,%u,%u,%u,%u,%u",visits,distinct,from_q,q_unique,q_read,q_first);
    puts("]");
    fflush(stdout);
}

#define main uci_main
#include "uci.c"
#undef main

int main(int argc,char **argv) {
    board_init_tables();
    if (argc<2 || !strcmp(argv[1],"--trace")) {
        const char *model=getenv("HERACLES_BRANCH");
        if (model) {
            scheme=BRANCH;
            configure(model);
        }
        if ((model=getenv("HERACLES_QWRITE"))) {
            scheme=QWRITES;
            configure(model);
        }
        if ((model=getenv("HERACLES_Q48"))) {
            scheme=QWRITES;
            policy=BAND;
            band=48;
            configure(model);
        }
        if ((model=getenv("HERACLES_EVERY"))) {
            scheme=ALLWRITES;
            configure(model);
        }
        return uci_main(argc,argv);
    }
    if (argc!=5) return 2;
    const unsigned cap=(unsigned)strtoul(argv[2],NULL,10);
    if (!cap || cap%64 || !tt_init(1u<<20)) return 2;
    bool extra=strcmp(argv[3],"play")!=0;
    bool persistent=!extra || !strcmp(argv[3],"audit");
    if (!strcmp(argv[3],"gather")) {
        if (cap>=32768) return 2;
        scheme=GATHER;
        output_file=fopen(argv[4],"wb");
        if (!output_file) return 2;
    } else if (!strcmp(argv[4],"H")) scheme=ORDINARY;
    else if (!strcmp(argv[4],"tag")) scheme=TAG;
    else if (!strcmp(argv[4],"plus32")) scheme=BIAS;
    else if (!strcmp(argv[4],"miss")) scheme=TEACH;
    else if (!strncmp(argv[4],"branch:",7)) scheme=BRANCH;
    else if (!strncmp(argv[4],"promo:",6)) scheme=PROMOTE;
    else if (!strncmp(argv[4],"qwrite:",7)) scheme=QWRITES;
    else if (argv[4][0]=='q' && strchr(argv[4],':')) {
        const char *k=argv[4]+1;
        scheme=QWRITES;
        if (!strncmp(k,"high:",5)) policy=ABOVE;
        else if (!strncmp(k,"low:",4)) policy=BELOW;
        else if (!strncmp(k,"wide:",5)) policy=OPEN_ONLY;
        else if (!strncmp(k,"off:",4)) policy=NO_GRAPH;
        else if (!strncmp(k,"delta:",6)) {
            policy=DELTA;band=192;
        } else {
            char *end;
            band=(int)strtol(k,&end,10);
            if (*end!=':' || band<=0 || band>65536) return 2;
            policy=BAND;
        }
    }
    else if (!strncmp(argv[4],"every:",6)) scheme=ALLWRITES;
    else return 2;
    if (scheme==TEACH || scheme==GATHER) open_teacher(argv[1]);
    if (scheme>=BRANCH) configure(strchr(argv[4],':')+1);
    if (persistent) {
        puts("ready");
        fflush(stdout);
    }
    Board b;
    char line[8192];
    while (fgets(line,sizeof line,stdin)) {
        if (!strncmp(line,"quit",4)) break;
        if (!strncmp(line,"new",3)) {
            new_game();
            puts("ready");
            fflush(stdout);
            continue;
        }
        if (!persistent) new_game();
        char *cmd=line;
        if (scheme==GATHER) {
            cmd=strchr(line,'\t');
            if (!cmd) abort();
            *cmd++=0;
            sample_id=atoi(line);
        }
        load_board(&b,cmd);
        Result r=choose_move(&b,cap,0,NULL);
        show(r,extra);
        if (scheme==GATHER) {
            scheme=ORDINARY;
            new_game();
            Result a=choose_move(&b,cap,0,NULL);
            assert(a.move==r.move && a.score==r.score && a.depth==r.depth && a.nodes==r.nodes);
            scheme=GATHER;
        }
    }
    if (output_file && fclose(output_file)) return 2;
    tt_free();
    return ferror(stdin)||ferror(stdout);
}
