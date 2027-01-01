/* Learned unary terms on an explicitly constructed attack graph.
 * The 0x88 position may have either side on move. Piece codes and ranks
 * are normalized only when forming the table indices. */
#ifndef REVISIT_CONTACT_H
#define REVISIT_CONTACT_H
#include <assert.h>
#include <stdint.h>

enum {
    LEVEL=24, RISK=LEVEL+200, GUARD=RISK+16*121,
    MOB_END=GUARD+16*32, ACTIVITY=MOB_END+2*81,
    SQUARES=ACTIVITY+16*32, EDGES=SQUARES+16*16*8,
    MAX_TERMS=384
};
typedef struct {
    uint16_t id[MAX_TERMS];
    int n, attackers, squares, contacts, pieces;
} Terms;

static const uint8_t phase_index[25]={0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7};
static const int cost_class[7]={0,1,2,2,3,4,5}, cost_value[6]={0,1,3,5,9,20};
static const int delta8[8]={1,-1,16,-16,17,15,-15,-17};
static const int jumps[8]={33,31,18,14,-14,-18,-31,-33};
static uint8_t compressed[64];

static void init_graph(void) {
    for (int mask=1;mask<64;mask++) {
        int k=0;
        while (!(mask&(1<<k))) k++;
        compressed[mask]=(uint8_t)(cost_class[k+1]+((mask&(mask-1)) ? 5 : 0));
    }
}

static inline void term(Terms *t,int index) {
    assert(index>=0 && index<EDGES && t->n<MAX_TERMS);
    t->id[t->n++]=(uint16_t)index;
}

static inline int rel_rank(int sq,int side) {
    return (sq>>4) ^ (side ? 7 : 0);
}

/* At most 32x8 occupied contacts, 32 guards and squares, 32 mobility
 * counts, two zones and one risk pair. The first three columns (affine
 * calibration) are kept separate throughout fitting and inference. */
static void graph(Terms *t,const uint8_t *pc,int side,int phase,int limit) {
    t->n=t->squares=t->contacts=t->attackers=t->pieces=0;
    if (limit<=LEVEL) return;
    uint16_t map[128]={0};
    uint8_t occupied[32];
    int n=0;
    for (int f=0;f<64;f++) {
        int s=(f&7)+((f&56)<<1);
        if (pc[s]) {
            assert(n<32 && (pc[s]&7)>0 && (pc[s]&7)<=6);
            occupied[n++]=(uint8_t)s;
        }
    }
    t->pieces=n;
    for (int i=0;i<n;i++) {
        int s=occupied[i], p=pc[s], relative=p^(side<<3), type=p&7;
        int step[2]={(p&8)?-15:15,(p&8)?-17:17};
        const int *delta=type==1 ? step : type==2 ? jumps : delta8;
        int start=type==3?4:0, end=type==1?2:type==4?4:8;
        int slide=(type>=3 && type<=5),mob=0;
        uint16_t bit=(uint16_t)(1u<<(p-1));
        for (int j=start;j<end;j++) {
            int u=s;
            do {
                u+=delta[j];
                if (u&0x88) break;
                ++t->squares;
                int victim=pc[u];
                map[u]|=bit;
                if (!victim || ((p^victim)&8)) ++mob;
                if (victim) {
                    ++t->contacts;
                    if (limit> SQUARES)
                        term(t,SQUARES+relative*128+(victim^(side<<3))*8+rel_rank(u,side));
                    break;
                }
            } while (slide);
        }
        if (limit>GUARD && type!=1 && type!=6)
            term(t,GUARD+32*relative+mob);
        if (limit>ACTIVITY) {
            int file=s&7;
            term(t,ACTIVITY+32*relative+4*rel_rank(s,side)+(file>3?7-file:file));
        }
    }
    int swing[2]={0,0};
    for (int i=0;i<n;i++) {
        int s=occupied[i], p=pc[s], o=p>>3, relative=p^(side<<3), type=p&7;
        int def=compressed[(map[s]>>(o*8))&63];
        int atk=compressed[(map[s]>>((1-o)*8))&63];
        if (limit>RISK && (atk || def))
            term(t,RISK+relative*121+atk*11+def);
        if (type!=6 && atk) {
            ++t->attackers;
            int gain=cost_value[cost_class[type]]-(def?cost_value[atk>5?atk-5:atk]:0);
            int which=1-(relative>>3);
            if (gain>swing[which]) swing[which]=gain;
        }
        if (limit>GUARD && type==6) {
            int attacked=0,exits=0;
            for (int j=0;j<8;j++) {
                int u=s+delta8[j];
                if (u&0x88) continue;
                if (map[u]&(63<<((1-o)*8))) ++attacked;
                else if (!pc[u] || ((pc[u]^p)&8)) ++exits;
            }
            term(t,MOB_END+(relative>>3)*81+9*attacked+exits);
        }
    }
    term(t,LEVEL+100*(phase>6)+10*swing[0]+swing[1]);
}

static inline int apply_terms(const Terms *t,int phase,int h,int mat,const int16_t *weights,int limit) {
    const int16_t *base=weights+3*phase_index[phase>24?24:phase];
    int sum=base[0]+((base[1]*h+base[2]*mat+128)>>8);
    for (int k=0;k<t->n;k++) if (t->id[k]<limit) sum+=weights[t->id[k]];
    /* Nearest cp, half ties toward +infinity. */
    int change=(sum+8)>>4;
    return change < -192 ? -192 : change > 192 ? 192 : change;
}
#endif
