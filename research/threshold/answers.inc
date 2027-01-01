/* Same narrow branch for a cheap classifier and for its privileged targets.
 * Do not store a corrected value in either cache on behalf of the helper. */
#include "predict.h"
enum { T_TAG=1, T_RAW, T_STAND, T_INFLUENCE, T_ANSWER, T_FIX, T_GHOST, T_BITS };
typedef struct {unsigned visits,probes,work,veto,grant;} BitStats;
static BitModel bits;
static BitStats bit_stats;

static void set_bit_mode(const char *name,const char *net) {
    const char *names[]={"","identity","raw","S","I","Y","F","ghost"};
    if (!strncmp(name,"bits:",5)) {
        load_bits(&bits,name+5);
        bit_model=T_BITS;
        return;
    }
    for (int k=1;k<T_BITS;k++) if (!strcmp(name,names[k])) bit_model=k;
    if (!bit_model) abort();
    if (bit_model!=T_TAG) {
        open_teacher(net);
        memo=calloc(MEMO_N,sizeof(*memo));
        if (!memo) abort();
    }
}

static bool counterfactual(const Board *b,int beta,int mode) {
    /* In the shadow position a missing accumulator directs the evaluator to
     * refresh scratch slot zero. Restore the real root's slot unconditionally. */
    NnueAcc save=g_nnue_acc[0];
    Board board=*b;
    board.acc=NULL;
    question_nodes=0;
    question_queries=0;
    bool c=has_reply(&board,beta,mode);
    bit_stats.work+=question_nodes;
    bit_stats.probes+=question_queries;
    g_nnue_acc[0]=save;
    return c;
}

static int answer_request(const Board *b,int h,int a,int beta,int ply) {
    if (!suitable(b,h,a,beta)) return h;
    ++bit_stats.visits;
    if (bit_model==T_TAG) return h;
    bool prediction;
    if (bit_model==T_BITS)
        prediction=predict(&bits,b->sq,b->side,tactical_in[ply],h,beta,b->phase,material(b));
    else {
        ++bit_stats.probes;
        int s=once(b);
        if (bit_model==T_GHOST) {
            (void)counterfactual(b,beta,ORD_H);
            (void)counterfactual(b,beta,ORD_S);
            return h;
        }
        if (bit_model==T_RAW) {
            bit_stats.veto+=h>=beta && s<beta;
            bit_stats.grant+=h<beta && s>=beta;
            return s;
        }
        prediction=s>=beta;
        if (bit_model==T_INFLUENCE && prediction!=(h>=beta) &&
            counterfactual(b,beta,ORD_S)) return h;
        if (bit_model==T_ANSWER || bit_model==T_FIX) {
            if (!prediction) prediction=counterfactual(b,beta,ORD_S);
            if (bit_model==T_FIX && prediction!=(h>=beta) &&
                counterfactual(b,beta,ORD_H)) return h;
        }
    }
    if (prediction==(h>=beta)) return h;
    if (prediction) {
        ++bit_stats.grant;
        return beta;
    }
    ++bit_stats.veto;
    return a;
}

static int bit_batch(const char *net,const char *budget,const char *mode) {
    unsigned cap=(unsigned)strtoul(budget,NULL,10);
    if (!cap || cap%64 || !tt_init(1u<<20)) return 2;
    set_bit_mode(mode,net);
    char text[8192];
    while (fgets(text,sizeof text,stdin)) {
        Board b;
        load(&b,text);
        bit_stats=(BitStats){0};
        Result r=cold(&b,cap);
        printf("[");
        print_mv(r.move);
        printf(",%d,%d,%u,%u,%u,%u,%u,%u]\n",r.score,r.depth,(unsigned)r.nodes,bit_stats.visits,
               bit_stats.probes,bit_stats.work,bit_stats.veto,bit_stats.grant);
    }
    free(memo);
    tt_free();
    return ferror(stdin)||ferror(stdout);
}
