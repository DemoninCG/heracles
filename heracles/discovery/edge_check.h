/* D28 diagnostic disk. The oracle reads the original dense rows, never
 * the new directory, its indices or sign. Seed packed values close to
 * carry, sign and wrap boundaries. Also check all slot nonwrites. */
#include "../engine/nnue.h"
extern void nnue_apply_both_m68k(const NnueAcc *, NnueAcc *);
extern uint8_t *g_nnue_wrow[16];

static const int32_t *dense_row(int pc, int s)
{
    int index = 8*(s/16)+s%8;
    return (const int32_t *)(g_nnue_wrow[pc]+96*index);
}

static int compare_edge(int pc, int f, int placed, int t, int cap, int at, int mirror)
{
    NnueAcc pair[2], before[2];
    static const uint32_t seed[] = {
        0x80000000,0xffffffff,0x7fffffff,0xfffe0000,0x0000ffff,0,0x00008000,0xffff7fff
    };
    memset(pair,0xa5,sizeof pair);
    for (int j=0; j<24; ++j) {
        pair[0].w[j] = seed[(f+j)&7];
        pair[0].b[j] = seed[(t+j)&7] ^ 0x5a5afffc;
    }
    pair[0].w_xor = (mirror&1) ? 7 : 0;
    pair[0].b_xor = (mirror&2) ? 119 : 112;
    pair[0].dirty_w = pair[0].dirty_b = 0;
    pair[1].dirty_w = pair[1].dirty_b = 1;
    pair[1].mv_pc = pc;
    pair[1].mv_from = f;
    pair[1].mv_to_pc = placed;
    pair[1].mv_to = t;
    pair[1].cap_pc = cap;
    pair[1].cap_sq = cap ? at : 0xee;
    pair[1].rk_pc = 0;
    memcpy(before,pair,sizeof pair);
    nnue_apply_both_m68k(pair,pair+1);
    if (memcmp(pair,before,sizeof pair[0])) return 0;
    before[1].w_xor = before[0].w_xor;
    before[1].b_xor = before[0].b_xor;
    before[1].dirty_w = before[1].dirty_b = 0;
    for (int i=0; i<2; ++i) {
        int flip = i*8, mask = i ? before[0].b_xor : before[0].w_xor;
        const int32_t *depart = dense_row(pc^flip,f^mask);
        const int32_t *arrive = dense_row(placed^flip,t^mask);
        const int32_t *victim = cap ? dense_row(cap^flip,at^mask) : NULL;
        int32_t *out = i ? before[1].b : before[1].w;
        const int32_t *prev = i ? before[0].b : before[0].w;
        for (int j=0; j<24; ++j) {
            uint32_t value = (uint32_t)prev[j] - (uint32_t)depart[j] + (uint32_t)arrive[j];
            out[j] = (int32_t)(value-(victim ? (uint32_t)victim[j] : 0));
        }
    }
    return !memcmp(pair,before,sizeof pair);
}

static uint32_t check_edges(int mirror)
{
    uint32_t n = 0;
    for (int side=0; side<2; ++side) {
        int opponent = 8*(1-side);
        for (int f=0; f<120; ++f) if (!(f&8)) {
            for (int t=0; t<120; ++t) if (!(t&8) && f!=t) {
                int x = t%16-f%16, y = t/16-f/16;
                int dx = x<0 ? -x : x, dy = y<0 ? -y : y;
                int diag = dx==dy, line = !dx || !dy;
                int victim = opponent+2+(f+t+mirror)%4;
                for (int k=2; k<=6; ++k) {
                    int hit = (k==2 && dx*dy==2) || (k==3 && diag) ||
                              (k==4 && line) || (k==5 && (diag || line)) ||
                              (k==6 && dx<=1 && dy<=1);
                    int pc = k+8*side;
                    if (hit) {
                        if (!compare_edge(pc,f,pc,t,0,t,mirror)) return n;
                        ++n;
                        if (!compare_edge(pc,f,pc,t,victim,t,mirror)) return n;
                        ++n;
                    }
                }
                if (f<16 || f>=112 || dx>1) continue;
                int ahead = side ? -y : y;
                if (ahead!=1 && !(ahead==2 && !dx && f/16==(side ? 6 : 1))) continue;
                int pawn = 1+side*8;
                if (t<16 || t>=112) {
                    for (int k=2; k<=5; ++k) {
                        if (!compare_edge(pawn,f,k+side*8,t,dx?victim:0,t,mirror)) return n;
                        ++n;
                    }
                } else {
                    if (!compare_edge(pawn,f,pawn,t,dx?victim:0,t,mirror)) return n;
                    ++n;
                    if (dx && f/16==(side ? 3 : 4)) {
                        if (!compare_edge(pawn,f,pawn,t,opponent+1,t-16*y,mirror)) return n;
                        ++n;
                    }
                }
            }
        }
    }
    return n;
}
