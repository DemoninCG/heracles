/* Only the remaining, genuine H neural misses after the 3.6 shortcuts.
 * Track actual numerical information received from the preceding move. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "policy.h"
#include "nnue.h"
#include "tt.c"
extern const int16_t MAT_SKIP_PC[16];

enum { LIMIT=16384, FROM_MAIN, FROM_RAZOR, FROM_Q, FROM_CHECK };
typedef struct {
    int16_t id,node,ply,phase,side,clock,beta,h,previous,mat,gain,mode,
            moved,from,to,capture,promoted,recap,pawn,dirty,back,answer,work,interrupted;
} Observation;
_Static_assert(sizeof(Observation)==48,"record");
typedef struct { HMove m; int gain,previous,mode; } Context;
static Context prior[MAX_PLY+1];
static Observation item[LIMIT];
static int id,writes,kept,slot[MAX_PLY+1];
static bool recording;
static int current,number,question;

static Context arrival(const Board *b,HMove m,int previous,int parent_mat,int mode) {
    int gain=(b->mat-parent_mat)*(b->side==BLACK?1:-1);
    if (m) {
        const NnueAcc *a=b->acc;
        assert(a && a>g_nnue_acc && a->mv_from==MV_FROM88(m) && a->mv_to==MV_TO88(m));
        int delta=abs(MAT_SKIP_PC[a->cap_pc])+abs(MAT_SKIP_PC[a->mv_to_pc])-abs(MAT_SKIP_PC[a->mv_pc]);
        assert(delta==gain);
    }
    assert(gain>=0);
    return (Context){m,gain,previous,mode};
}

static Observation features(const Board *b,int ply,int beta) {
    Context c=prior[ply];
    const NnueAcc *a=b->acc;
    int sq=c.m?MV_TO88(c.m):SQ_NONE;
    int cap=(c.m && a->cap_pc)?PC_TYPE(a->cap_pc):0;
    int promoted=(c.m && a->mv_to_pc!=a->mv_pc)?PC_TYPE(a->mv_to_pc):0;
    int piece=c.m?PC_TYPE(a->mv_pc):0;
    if (c.m) assert(a->mv_to_pc==b->sq[sq] && PC_COLOR(b->sq[sq])!=b->side);
    int previous_sq=ply>=2 && prior[ply-1].m?MV_TO88(prior[ply-1].m):-1;
    int same=cap && sq==previous_sq;
    int pawn=0;
    if (c.m) {
        int own=MAKE_PC(b->side,PT_PAWN);
        for (int inc=15;inc<=17;inc+=2) {
            int src=sq+(b->side?inc:-inc);
            if (!(src&0x88) && b->sq[src]==own) pawn=1;
        }
    }
    int back=0;
    for (const NnueAcc *acc=a;acc>g_nnue_acc && (acc->dirty_w || acc->dirty_b);--acc) ++back;
    return (Observation){.id=id,.node=number,.ply=ply,.phase=b->phase,.side=b->side,
        .clock=b->halfmove,.beta=beta,.previous=c.previous,.mat=material(b),.gain=c.gain,
        .mode=c.mode-FROM_MAIN,.moved=piece,.from=c.m?MV_FROM88(c.m):SQ_NONE,.to=sq,
        .capture=cap,.promoted=promoted,.recap=same,.pawn=pawn,
        .dirty=a->dirty_w+4*a->dirty_b,.back=back};
}

static int neural(const Board *b) {
    int which=-1;
    if (recording) {
        ++writes;
        if (current>=0) {
            assert(kept<LIMIT && slot[current]==-1);
            slot[current]=which=kept++;
            item[which]=features(b,current,question);
        }
    }
    int h=nnue_eval_board(b);
    if (which>=0) item[which].h=h;
    return h;
}
#define nnue_eval_board neural
#include "eval.c"
#undef nnue_eval_board
void clear_evaluation(void) { memset(g_eval_tt,0,sizeof g_eval_tt); }
int cached_eval(const Board *b) {
    const EvalEntry *e=&g_eval_tt[b->hash&EVAL_TT_MASK];
    return e->key16==(b->hash_hi|1u)?e->score:NO_EVAL;
}

static int reading(const Board *b,int alpha,int beta,int ply,int nodes) {
    if (!recording || alpha+1!=beta) return eval_position(b);
    current=ply;
    number=nodes;
    question=beta;
    int h=eval_position(b);
    current=-1;
    return h;
}
#define choose_move ordinary
#include "search.inc"
#undef choose_move
static int quiescence(Board *b,int a,int beta,int ply,bool check,bool frontier) {
    slot[ply]=-1;
    int result=body_q(b,a,beta,ply,check,frontier);
    if (slot[ply]>=0) {
        Observation *r=&item[slot[ply]];
        r->answer=result;
        r->work=turn.nodes-r->node+1;
        r->interrupted=turn.stopped;
        assert(r->work>=1);
        assert(r->h<beta || (result==r->h && r->work==1));
    }
    return result;
}

static Result original(Board *b,bool log) {
    new_game();
    current=-1;
    recording=log;
    prior[0]=(Context){MV_NONE,0,NO_EVAL,FROM_MAIN};
    assert(!b->acc);
    b->acc=g_nnue_acc;
    nnue_refresh_slot(b,b->acc);
    Result z=ordinary(b,LIMIT,0,NULL);
    assert(b->acc==g_nnue_acc);
    b->acc=NULL;
    return z;
}

int main(int argc,char **argv) {
    if (argc!=2) return 2;
    board_init_tables();
    if (!tt_init(1u<<20)) return 2;
    FILE *out=fopen(argv[1],"wb");
    if (!out) return 2;
    char buf[8192];
    while (fgets(buf,sizeof buf,stdin)) {
        id=atoi(buf);
        char *past=strchr(buf,'\t');
        if (!past || id<0 || id>32767) return 2;
        Board b;
        board_set_startpos(&b);
        for (char *s=strtok(past+1," \r\n");s;s=strtok(NULL," \r\n")) {
            HMove m=move_from_str(&b,s);
            Undo u;
            if (!m || !make_move(&b,m,&u)) abort();
        }
        kept=writes=0;
        Result r=original(&b,true),again=original(&b,false);
        assert(r.move==again.move && r.nodes==again.nodes && r.depth==again.depth && r.score==again.score);
        if (fwrite(item,sizeof(*item),kept,out)!=(size_t)kept) return 2;
        char move[8];
        move_to_str(r.move,move);
        printf("[%d,%u,%d,%d,%d,%d,\"%s\"]\n",id,(unsigned)r.nodes,writes,kept,r.depth,r.score,move);
    }
    tt_free();
    return ferror(stdin) || ferror(stdout) || fclose(out);
}
