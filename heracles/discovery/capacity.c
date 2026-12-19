/* D23. Host training kernel. The only data carried between positions
 * are decoded integer parameters and their exact lookup expansion. */
#include <math.h>
#include <stdint.h>
#include <string.h>

typedef struct {
    uint16_t x[2][32];
    uint8_t bucket, side;
    int16_t mat, ref, label, result;
    uint16_t root;
    int16_t kind, beta;
} BoardInput;
typedef char input_size[sizeof(BoardInput)==144 ? 1 : -1];

#define PARAMETERS(T) struct { T row[768][48], b0[48], head[8][96][5], b1[8]; }
typedef PARAMETERS(int16_t) Net;
typedef PARAMETERS(float) Grad;

static int16_t value[8][96][128];
static float slope[8][96][128], coeff[128][5];

void expand(const Net *p, int16_t *copy)
{
    for (int q=0; q<128; ++q) {
        int h = q<32 ? 16 : 32, j = q<32 ? q/16 : 1+q/32;
        coeff[q][0] = q*q/16384.f;
        if (j) coeff[q][j] = 1.f-(q%h)/(float)h;
        if (j<4) coeff[q][j+1] = (q%h)/(float)h;
    }
    for (int k=0; k<8; ++k) for (int i=0; i<96; ++i) {
        const int16_t *head = p->head[k][i];
        int d[] = {0,head[1],head[2],head[3],head[4],0};
        for (int q=0; q<128; ++q) {
            int h = q<32 ? 16 : 32, j = q<32 ? q/16 : 1+q/32;
            int z = head[0]*q*q + ((h-q%h)*d[j]+(q%h)*d[j+1])*(16384/h);
            value[k][i][q] = z<0 ? -((-z+8192)/16384) : (z+8192)/16384;
            slope[k][i][q] = q>0 && q<127 ?
                head[0]*q/8192.f + (d[j+1]-d[j])/(float)h : 0.f;
        }
    }
    if (copy) memcpy(copy,value,sizeof value);
}

static int forward(const Net *p, const BoardInput *r, uint8_t *q)
{
    int k = r->bucket, sum = p->b1[k];
    for (int side=0; side<2; ++side) {
        int acc[48];
        for (int j=0; j<48; ++j) acc[j] = p->b0[j];
        for (int i=0; i<32; ++i) {
            unsigned id = r->x[side][i];
            if (id==768) break;
            for (int j=0; j<48; ++j) acc[j] += p->row[id][j];
        }
        for (int j=0; j<48; ++j)
            q[side*48+j] = acc[j]<0 ? 0 : acc[j]>127 ? 127 : acc[j];
    }
    for (int j=0; j<96; ++j) sum += value[k][j][q[j]];
    return (sum>>4)+r->mat;
}

void evaluate(const Net *p, const BoardInput *rows, int n, uint8_t *q, int32_t *cp)
{
    for (int i=0; i<n; ++i) cp[i] = forward(p,rows+i,q+96*i);
}

static void back(const BoardInput *r, const uint8_t *q, float u, Grad *g)
{
    int k = r->bucket;
    g->b1[k] += u;
    for (int side=0; side<2; ++side) {
        float hidden[48];
        for (int j=0; j<48; ++j) {
            int i = side*48+j;
            for (int d=0; d<5; ++d) g->head[k][i][d] += u*coeff[q[i]][d];
            hidden[j] = u*slope[k][i][q[i]];
            g->b0[j] += hidden[j];
        }
        for (int i=0; i<32; ++i) {
            unsigned id = r->x[side][i];
            if (id==768) break;
            for (int j=0; j<48; ++j) g->row[id][j] += hidden[j];
        }
    }
}

double loss(const Net *p, const BoardInput *rows, const float *targets, int n, Grad *g)
{
    const float scale = logf(10.f)/628.f;
    double total = 0;
    for (int i=0; i<n; ++i) {
        uint8_t q[96];
        int cp = forward(p,rows+i,q);
        float y = 1.f/(1.f+expf(-scale*cp)), diff = y-targets[i];
        total += diff*diff;
        if (g) back(rows+i,q,2*diff*y*(1-y)*scale/(16*n),g);
    }
    return total/n;
}
