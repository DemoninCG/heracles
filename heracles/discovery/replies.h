/* D27. This file is included only in a temporary host unity build.
 * Put an explicit beta-cut move beside the return, never in the TT.
 * A call that merely read an entry publishes nothing. */
#include <assert.h>

static HMove cut_move[MAX_PLY];
static char cut_source[MAX_PLY];
static int forking, verify_at = -1;
static unsigned serial, discards, explicit_cuts, witnesses;
static unsigned long total_work;

typedef struct {
    HMove sibling, answer;
    char source;
    unsigned id;
} Reply;

static Score alphabeta(Board *, int, Score, Score, int, int, int);

static void publish(int ply, HMove move, char source)
{
    if (!forking) {
        cut_move[ply] = move;
        cut_source[ply] = source;
    }
}

static void remember_capture(Reply *r, const Board *b, HMove m, int ply)
{
    HMove reply = cut_move[ply+1];
    if (MV_FLAGS(reply) != MF_CAPTURE) return;
    assert(!g_ctx.stopped && cut_source[ply+1]);
    ++explicit_cuts;
    int pc = b->sq[MV_TO88(reply)];
    if (PC_COLOR(pc) == b->side && PC_TYPE(pc) >= PT_KNIGHT && PC_TYPE(pc) <= PT_QUEEN) {
        r->sibling = m;
        r->answer = reply;
        r->source = cut_source[ply+1];
        ++witnesses;
    }
}

/* The live TT is never written. Give the nominal trial a private full
 * copy, the persistence probes no table at all. Stock and all proposals
 * see the same eval table, proof, history and lazy stack at the fork. */
static TTBucket trial_tt[65536];
static EvalEntry saved_eval[131072];
static SearchCtx saved_ctx;
static NnueAcc saved_acc[MAX_PLY+4];
static uint16_t saved_proof[MAX_PLY];

static void trial(const Board *src, HMove m, int depth, int ply, Score alpha, Score beta)
{
    int see = see_ge(src, m, 0);
    Board b = *src;
    Undo u;
    int mk = see ? make_move_search(&b, m, &u, 0) : 0;
    fprintf(stderr,"T %u %d %d",m,see,mk);
    if (mk) {
        TTBucket *base = g_tt;
        assert(base && g_nbuckets == 65536);
        memcpy(trial_tt,base,sizeof trial_tt);
        g_tt = trial_tt;
        for (int extra=0; extra<=2; extra++) {
            if (extra) {
                g_tt = NULL;
                verify_at = ply+1;
            }
            g_ctx.lim = (SearchLimits){.max_nodes=8192};
            g_ctx.move_stack[ply] = m;
            g_ctx.nodes = 0;
            g_ctx.stopped = 0;
            Score sc = -alphabeta(&b,depth-1+extra,-beta,-alpha,ply+1,1,mk-1);
            assert(g_ctx.nodes && g_ctx.nodes <= 8192);
            fprintf(stderr," %d %u %d",sc,g_ctx.nodes,g_ctx.stopped);
            total_work += g_ctx.nodes;
            int no_audit = !extra && (sc < beta || g_ctx.stopped);
            verify_at = -1;
            memcpy(g_eval_tt,saved_eval,sizeof saved_eval);
            memcpy(tt_proof,saved_proof,sizeof saved_proof);
            g_ctx = saved_ctx;
            if (no_audit || extra==2) break;
            memcpy(g_nnue_acc,saved_acc,sizeof saved_acc);
            b = *src;
            assert(make_move_search(&b,m,&u,0)==mk);
        }
        g_tt = base;
    }
    memcpy(g_nnue_acc,saved_acc,sizeof saved_acc);
    fputc('\n',stderr);
}

static void offer(Reply *r, const Board *b, int depth, int ply, Score alpha, Score beta,
                  HMove *suffix, int n, HMove tt, HMove k0, HMove k1, HMove cm,
                  int threat, int lmp)
{
    if (forking || !g_ctx.lim.soft_ticks || depth>2 || ply>59 ||
        alpha<=-SCORE_MATE_IN_MAX || beta>=SCORE_MATE_IN_MAX) return;
    ++discards;
    if (!r->answer) return;
    assert(!r->id && ply>0 && depth>=1 && beta==alpha+1 && threat==SQ_NONE && n>0);
    int target = MV_TO88(r->answer), attacker = MV_FROM88(r->answer);
    int king = b->nplist[b->side^1][0];
    HMove moves[5] = {suffix[0]};
    int high[5] = {0,-10000,-10000,-10000,-10000};
    r->id = ++serial;
    fprintf(stderr,"A %u %u %d %d %d %d %u %u %u %u %u %u %d %u %u %c ",
            r->id,g_ctx.nodes,depth,ply,beta,lmp,r->sibling,r->answer,tt,k0,k1,cm,
            b->side,b->halfmove,b->castle,r->source);
    for (int i=0;i<64;++i) fprintf(stderr,"%x",b->sq[SQ88_TBL[i]]);
    for (int i=0;i<ply;++i) fprintf(stderr," %u",g_ctx.move_stack[i]);
    fputc('\n',stderr);
    fprintf(stderr,"S");
    for (int i=0;i<n;++i) {
        HMove m = suffix[i];
        int h = g_ctx.history[b->side][MV_FROM64(m)][MV_TO64(m)];
        int from = MV_FROM88(m), to = MV_TO88(m), pc = b->sq[from];
        fprintf(stderr," %u %d",m,h);
        if (MV_IS_TACTICAL(m) || m==tt || m==k0 || m==k1 || m==cm ||
            (PC_TYPE(pc)==PT_PAWN && (SQ_RANK(to)==1 || SQ_RANK(to)==6))) {
            assert(i);
            continue;
        }
        int mask = PC_ATK_BIT[pc];
        int hit[] = {0,from==target,from!=target && (DELTA_ATK[128+target-to]&mask),
                     DELTA_ATK[128+attacker-to]&mask,DELTA_ATK[128+king-to]&mask};
        for (int j=1;j<5;++j)
            if (hit[j] && h>high[j]) {
                moves[j] = m;
                high[j] = h;
            }
    }
    fprintf(stderr,"\nL %u %u %u %u %u\n",moves[0],moves[1],moves[2],moves[3],moves[4]);
    forking = 1;
    saved_ctx = g_ctx;
    memcpy(saved_acc,g_nnue_acc,sizeof saved_acc);
    memcpy(saved_eval,g_eval_tt,sizeof saved_eval);
    memcpy(saved_proof,tt_proof,sizeof saved_proof);
    for (int j=0;j<5;++j) {
        int seen = !moves[j];
        for (int i=0;i<j;++i) seen |= moves[j]==moves[i];
        if (!seen) trial(b,moves[j],depth,ply,alpha,beta);
    }
    forking = 0;
}

static void account(const SearchResult *res)
{
    total_work += res->nodes;
    fprintf(stderr,"R %u %u %u %u %lu\n",serial,discards,explicit_cuts,witnesses,total_work);
    assert(total_work<=100000000 && !forking && verify_at==-1);
    serial=discards=explicit_cuts=witnesses=0;
}
