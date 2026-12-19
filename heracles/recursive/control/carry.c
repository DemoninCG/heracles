/* R05 follow-up. Fork the actual side about to disagree across two legs.
 * The recorded position histories are identical. The two players' search
 * states need not be. All runs here are host-only, at the original cap. */
#include <stdio.h>
#include <string.h>
static int gate_now;
#include "host.c"

typedef struct {
    Board live;
    SearchCtx ctx;
    NnueAcc acc[MAX_PLY+4];
    TTBucket tt[sizeof slots/sizeof *slots];
    EvalEntry eval[EVAL_TT_SIZE];
    uint8_t age;
} Image;
static Image before[2];

static void capture(Image *p)
{
    p->live=live;
    p->ctx=g_ctx;
    p->age=g_age;
    memcpy(p->acc,g_nnue_acc,sizeof p->acc);
    memcpy(p->tt,slots,sizeof slots);
    memcpy(p->eval,g_eval_tt,sizeof p->eval);
}

static void mix(int mask)
{
    Image *rest=&before[!!(mask&8)];
    Image *ev=&before[!!(mask&4)];
    Image *tt=&before[!!(mask&2)];
    live=rest->live;
    g_ctx=rest->ctx;
    g_age=tt->age;
    memcpy(g_nnue_acc,rest->acc,sizeof rest->acc);
    memcpy(slots,tt->tt,sizeof slots);
    memcpy(g_eval_tt,ev->eval,sizeof ev->eval);
    gate_now=mask&1;
}

int main(void)
{
    char line[128],m[8];
    int info[3],cap=0;
    while (fgets(line,sizeof line,stdin)) {
        if (line[0]=='!') {
            assert(sscanf(line,"! %d %d",&gate_now,&cap)==2);
            assert((gate_now==0 || gate_now==1) && cap==1536);
            start_player();
        } else if (line[0]=='+') {
            assert(sscanf(line,"+ %7s",m)==1);
            play_uci(m);
        } else if (line[0]=='?') {
            int score,d,n;
            assert(sscanf(line,"? %7s %d %d %d",m,&score,&d,&n)==4);
            const char *got=choose_uci(cap,info);
            assert(!strcmp(m,got) && score==info[0] && d==info[1] && n==info[2]);
        } else {
            assert(line[0]=='*');
            capture(&before[gate_now]);
            if (!gate_now) continue;
            assert(before[0].age==before[1].age);
            assert(before[0].live.hash==before[1].live.hash);
            assert(before[0].live.hash_hi==before[1].live.hash_hi);
            printf("[");
            for (int j=0;j<16;j++) {
                mix(j);
                const char *move=choose_uci(cap,info);
                printf("%s[\"%s\",%d,%d,%d]",j ? "," : "",move,info[0],info[1],info[2]);
            }
            puts("]");
        }
    }
    return ferror(stdin) || ferror(stdout);
}
