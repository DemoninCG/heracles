/* Offline native kernels. Form X'WX once, then fit leading groups of
 * columns. A separate set of predictions checks quantized deployment. */
#include "contact.h"
#include <string.h>

typedef struct {
    int16_t x[16];
    uint8_t pc[64];
} Visit;
_Static_assert(sizeof(Visit)==96,"visit layout");

void setup(int *v) {
    init_graph();
    const int limits[]={LEVEL,RISK,GUARD,ACTIVITY,SQUARES,EDGES};
    memcpy(v,limits,sizeof limits);
}

static inline void decode(const Visit *v,uint8_t *board) {
    for (int j=0;j<8;j++) memcpy(board+16*j,v->pc+8*j,8);
}

int expose(const Visit *v,uint16_t *out,int limit) {
    uint8_t pc[128];
    decode(v,pc);
    Terms t;
    graph(&t,pc,v->x[8],v->x[7],limit);
    memcpy(out,t.id,t.n*sizeof(uint16_t));
    return t.n;
}

void gram(int n,const Visit *data,const double *weights,const double *targets,
          double *A,double *rhs,uint64_t *stats) {
    uint8_t pc[128];
    for (int i=0;i<n;i++) {
        const Visit *v=data+i;
        const int16_t *x=v->x;
        decode(v,pc);
        Terms t;
        graph(&t,pc,x[8],x[7],EDGES);
        stats[0]+=t.pieces;
        stats[1]+=t.squares;
        stats[2]+=t.contacts;
        stats[3]+=t.attackers;
        stats[4]+=t.n;
        int b=3*phase_index[x[7]>24?24:x[7]];
        const double affine[]={1.,x[12]/256.,x[10]/256.};
        double w=weights[i], wy=w*targets[i];
        for (int j=0;j<3;j++) {
            rhs[b+j]+=wy*affine[j];
            for (int k=0;k<3;k++) A[(b+j)*EDGES+b+k]+=.5*w*affine[j]*affine[k];
        }
        for (int j=0;j<t.n;j++) {
            int z=t.id[j];
            rhs[z]+=wy;
            double *row=A+z*EDGES;
            for (int k=0;k<3;k++) row[b+k]+=w*affine[k];
            for (int k=0;k<j;k++) row[t.id[k]]+=w;
            row[z]+=.5*w;
        }
    }
}

/* All models use prefixes of the same feature vector. */
void predict(int n,const Visit *data,int m,const int16_t *params,const int *limits,
             int flipped,int16_t *out) {
    uint8_t pc[128];
    for (int i=0;i<n;i++) {
        const Visit *v=data+i;
        const int16_t *x=v->x;
        decode(v,pc);
        Terms t;
        graph(&t,pc,x[8]^flipped,x[7],EDGES);
        int h=flipped?x[14]:x[12],mat=flipped?-x[10]:x[10];
        for (int k=0;k<m;k++)
            out[i*m+k]=(int16_t)apply_terms(&t,x[7],h,mat,params+k*EDGES,limits[k]);
    }
}
