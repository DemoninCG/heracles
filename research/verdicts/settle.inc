/* Exhaustive fixed answers at all five horizons and with either SEE rule.
 * Reuse this tree across estimators; no score here controls the move set. */
#include "../revisit/contact.h"
enum { SET_H, SET_S, SET_A, SET_BIAS, SET_C, SET_RAW, SET_U, SET_SCALE, SET_RISK,
       SET_GUARD, SET_EDGES, SET_NOISE, METHODS=SET_NOISE+8, TILES=224*128 };
static bool include_noise;
typedef struct { int score[METHODS]; } Judgment;
typedef struct { Judgment all[2][HEIGHT+1]; } Settled;
static int16_t readouts[3][8+8*TILES];
static int16_t relations[4][EDGES];
static unsigned nodes_settled,static_settled;

static void load_models(const char *file) {
    FILE *f=fopen(file,"rb");
    if (!f) abort();
    for (int i=0;i<7;i++) {
        int16_t *out=i<3?readouts[i]:relations[i-3];
        int n=i<3?8+8*TILES:EDGES;
        for (int j=0;j<n;j++) {
            int a=fgetc(f),b=fgetc(f);
            if (a==EOF || b==EOF) abort();
            out[j]=(int16_t)(a+256*b);
        }
    }
    assert(fgetc(f)==EOF);
    fclose(f);
    init_graph();
}

static Judgment common_value(int v) {
    Judgment r;
    for (int i=0;i<METHODS;i++) r.score[i]=v;
    return r;
}

static Judgment static_all(Board *b) {
    int pawns=b->pwcount[0]+b->pwcount[1];
    Score special;
    if (pawns==1 && b->npcount[WHITE]+b->npcount[BLACK]==2)
        return common_value(probe_kpk(b));
    if (!pawns && b->phase<=6 && eval_pawnless_endgame(b,&special)) return common_value(special);
    assert(!b->acc && !in_check(b,WHITE) && !in_check(b,BLACK));
    ++static_settled;
    Judgment answer;
    int *value=answer.score;
    int h=value[SET_H]=nnue_eval_board(b);
    value[SET_S]=once(b);
    value[SET_BIAS]=h+32;
    const int bucket=phase_index[b->phase>24?24:b->phase];
    for (int t=0;t<3;t++) value[SET_C+t]=readouts[t][bucket];
    for (int side=0;side<2;side++) {
        const int32_t *a=(b->side^side)?g_nnue_acc[0].b:g_nnue_acc[0].w;
        for (int j=0;j<56;j++) {
            uint32_t v=(uint32_t)a[j];
            int lo=clip128((int16_t)v),hi=clip128((int16_t)((v+32768u)>>16));
            int k=8+bucket*TILES+side*TILES/2+j*256;
            for (int t=0;t<3;t++) value[SET_C+t]+=readouts[t][k+lo]+readouts[t][k+128+hi];
        }
    }
    for (int t=0;t<3;t++) value[SET_C+t]=(value[SET_C+t]>>4)+material(b);
    Board alt=*b;
    alt.side^=1;
    alt.ep_sq=SQ_NONE;
    /* Call the teacher directly: alt shares the input's hash. */
    value[SET_A]=h+(value[SET_S]-h-teacher(&alt)+nnue_eval_board(&alt))/2;
    Terms terms;
    graph(&terms,b->sq,b->side,b->phase,EDGES);
    int limits[]={LEVEL,RISK,GUARD,EDGES};
    for (int j=0;j<4;j++)
        value[SET_SCALE+j]=h+apply_terms(&terms,b->phase,h,material(b),relations[j],limits[j]);
    for (int j=0;j<8;j++) {
        uint64_t seed=UINT64_C(2026122709)*(1+2*(j/2));
        int sign=(j&1)?-1:1;
        value[SET_NOISE+j]=h+((shuffle_key(key_of(b)^seed)&1)?sign:-sign);
    }
    return answer;
}

static Settled settle_table(Board *b,int ply) {
    ++nodes_settled;
    int checked=in_check(b,b->side);
    int draw=checked && is_repetition_or_fifty(b);
    int depth=HEIGHT-ply;
    Settled out={0};
    Judgment stand=checked?common_value(draw?0:-SCORE_MATE+ply):static_all(b);
    for (int k=0;k<2;k++) for (int d=0;d<=depth;d++) out.all[k][d]=stand;
    if (draw || (!depth && !checked)) return out;
    HMove moves[256];
    int n=movegen_all(b,moves), parent=material(b);
    for (int j=0;j<n;j++) {
        HMove m=moves[j];
        if (!checked && !MV_IS_TACTICAL(m)) continue;
        int bad=!checked && !MV_IS_PROMO(m) && losing_capture(b,m);
        Undo u;
        if (!make_move(b,m,&u)) continue;
        if (checked && out.all[0][0].score[0]==-SCORE_MATE+ply) {
            out.all[0][0]=out.all[1][0]=common_value(parent);
        }
        if (depth) {
            Settled child=settle_table(b,ply+1);
            for (int k=0;k<2-bad;k++)
                for (int d=0;d<depth;d++)
                    for (int j=0;j<METHODS;j++)
                        out.all[k][d+1].score[j]=largest(out.all[k][d+1].score[j],-child.all[k][d].score[j]);
        }
        unmake_move(b,&u);
        if (!depth) break;
    }
    return out;
}

static int settle(const char *net,const char *weights_file) {
    open_teacher(net);
    load_models(weights_file);
    board_init_tables();
    memo=calloc(MEMO_N,sizeof(*memo));
    if (!memo) abort();
    char buf[8192];
    while (fgets(buf,sizeof buf,stdin)) {
        Board b;
        load(&b,buf);
        assert(!b.acc && !in_check(&b,b.side));
        nodes_settled=static_settled=0;
        Settled result=settle_table(&b,0);
        printf("[%u,%u",nodes_settled,static_settled);
        for (int k=0;k<2;k++) for (int d=0;d<=HEIGHT;d++) {
            printf(",[");
            for (int i=0;i<(include_noise?METHODS:SET_NOISE);i++)
                printf("%s%d",i?",":"",result.all[k][d].score[i]);
            printf("]");
        }
        puts("]");
    }
    free(memo);
    return ferror(stdin)||ferror(stdout);
}
