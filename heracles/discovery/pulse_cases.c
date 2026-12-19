/* D63. Compile once on P, then on the host twin of each new schedule. */
#include <stdio.h>
#include <assert.h>
#include "engine_unity.c"

#ifndef READ_NODES
#define READ_NODES() g_ctx.nodes
#endif

static void seed_count(uint32_t n)
{
#if PULSE_BYTE
    g_ctx.nodes = n & ~63u;
    pulse_phase = PULSE_DOWN ? 64u-(n&63u) : 4u*(n&63u);
#else
    g_ctx.nodes = n;
#endif
    assert(READ_NODES()==n);
}

static int step(void)
{
#ifdef PULSE_AUDIT
    return pulse_charge();
#else
    ++g_ctx.nodes;
    check_time();
    return g_ctx.stopped;
#endif
}

static unsigned times,aborts;
static int expired,kill;
static uint32_t next_n;

static uint32_t ticks(void)
{
    assert(READ_NODES()==next_n && !times && !aborts);
    ++times;
    return g_ctx.start_ticks + (expired ? 20u : 19u);
}

static int cancel(void)
{
    assert(READ_NODES()==next_n && times==1 && !aborts);
    ++aborts;
    return kill;
}

static void edges(void)
{
    unsigned tests=0, stops=0;
    memset(&g_ctx,0,sizeof g_ctx);
    g_ctx.lim.hard_ticks=20;
    g_ctx.start_ticks=0xfffffff0u;
    g_ctx.lim.ticks_fn=ticks;
    g_ctx.lim.poll_fn=cancel;
    for (int i=-512;i<512;++i) {
        next_n=(uint32_t)i+1u;
        uint32_t cap[]={0,next_n-1,next_n,next_n+1};
        for (int j=0;j<4;++j) for (expired=0;expired<2;++expired) for (kill=0;kill<2;++kill) {
            seed_count((uint32_t)i);
            g_ctx.stopped=times=aborts=0;
            g_ctx.lim.max_nodes=cap[j];
            int stop=step();
            assert(READ_NODES()==next_n && stop==g_ctx.stopped);
            int poll=(next_n%64u)==0;
            int limited=poll && cap[j] && next_n>=cap[j];
            assert(times==(unsigned)(poll && !limited));
            assert(aborts==(unsigned)(times && !expired && next_n%512u==0));
            assert(stop==(limited || (times && expired) || (aborts && kill)));
            ++tests;
            stops+=stop;
        }
    }
    printf("edges %u %u\n",tests,stops);
}

/* Log every observer with deterministic ticks, including completed root
   effort before soft-time decisions. A 32-bit tick wrap is intentional. */
static uint32_t clock_now(void)
{
    uint32_t n=READ_NODES();
    printf("T %u\n",n);
    return 0xfffffff0u + n/11u;
}

static int abort_now(void)
{
    assert(!(READ_NODES() & 511u));
    printf("A %u\n",READ_NODES());
    return kill && READ_NODES()>=1536;
}

static void report(int d,Score s,uint32_t n,uint32_t t,HMove m)
{
    assert(n==READ_NODES());
    printf("I %d %d %u %u %u %u\n",d,s,n,t,m,g_ctx.root_best_nodes);
}

int main(void)
{
    edges();
    board_init_tables();
    assert(tt_init(2097152));
    for (int i=0;i<12;++i) {
        Board b;
        SearchLimits lim={0};
        SearchResult r;
        assert(board_set_fen(&b,"rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"));
        search_clear_state();
        tt_clear();
        lim.ticks_fn=clock_now;
        lim.poll_fn=abort_now;
        lim.info_fn=report;
        lim.max_depth=i<6 ? i+1 : 12;
        lim.max_nodes=i==6 ? 65 : i==7 ? 513 : 16384;
        lim.hard_ticks=i==8 ? 125 : 2400;
        lim.soft_ticks=i==10 ? 110 : 0;
        kill=i==9;
        search_go(&b,&lim,&r);
        assert(READ_NODES()==r.nodes);
        printf("R %d %d %d %u %u %u %d %u\n",i,r.depth,r.score,r.best_move,r.ponder_move,
               r.nodes,r.stopped,g_ctx.root_best_nodes);
    }
    tt_free();
    return 0;
}
