/* Host-only integer forward pass, floating master gradients. The two sides
 * of a contrast are actual PV leaves with their own phase and side to move. */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>

typedef struct {
    uint8_t q[96], bucket, side;
    int16_t mat, raw, eval, label, result;
} Row;
typedef struct {
    float w[8][96], b[8], d[8][96][4];
} Head;

static int16_t table[8][96][128];
static int bias[8];
static float coeff[128][5];

void expand(const Head *model)
{
    for (int q = 0; q < 128; q++) {
        int h = q < 32 ? 16 : 32, i = q < 32 ? q/16 : 1+q/32;
        int t = q % h;
        coeff[q][0] = q*q/16384.f;
        if (i) coeff[q][i] = 1 - (float)t/h;
        if (i < 4) coeff[q][i+1] = (float)t/h;
    }
    for (int k = 0; k < 8; k++) {
        bias[k] = lrintf(model->b[k]);
        for (int j = 0; j < 96; j++) {
            int w = lrintf(model->w[k][j]);
            int d[6] = {0};
            for (int i = 0; i < 4; i++) d[i+1] = lrintf(model->d[k][j][i]);
            for (int q = 0; q < 128; q++) {
                int h = q < 32 ? 16 : 32, i = q < 32 ? q/16 : 1+q/32;
                int t = q % h;
                int v = w*q*q + (16384/h)*((h-t)*d[i]+t*d[i+1]);
                table[k][j][q] = v < 0 ? -((-v+8192)>>14) : (v+8192)>>14;
            }
        }
    }
}

static int score(const Row *r)
{
    const int16_t (*t)[128] = table[r->bucket];
    int sum = bias[r->bucket];
    for (int j = 0; j < 96; j++) sum += t[j][r->q[j]];
    return (sum >> 4) + r->mat;
}

static void back(const Row *r, float v, Head *g)
{
    int k = r->bucket;
    v *= 1.f/16;
    g->b[k] += v;
    for (int j = 0; j < 96; j++) {
        float *c = coeff[r->q[j]];
        g->w[k][j] += v*c[0];
        for (int i = 0; i < 4; i++) g->d[k][j][i] += v*c[i+1];
    }
}

double point(const Row *rows, const float *target, int n, Head *g)
{
    const float scale = logf(10.f) / 628.f;
    double loss = 0;
    for (int i = 0; i < n; i++) {
        float pred = 1.f / (1.f + expf(-scale * score(rows+i)));
        float diff = pred - target[i];
        loss += diff*diff;
        back(rows+i, 2*diff*pred*(1-pred)*scale/n, g);
    }
    return loss/n;
}

double contrast(const Row *rows, const float *y, int n, Head *g)
{
    double loss = 0;
    for (int i = 0; i < n; i++, rows += 2, y += 4) {
        /* y: parity * teacher sign for A, negative parity * sign for B,
         * requested margin and capped reliability weight. */
        float gap = y[2] - (score(rows)*y[0] + score(rows+1)*y[1]);
        if (gap <= 0) continue;
        loss += y[3]*gap*gap/2500;
        float v = -2*y[3]*gap/(2500*n);
        back(rows, v*y[0], g);
        back(rows+1, v*y[1], g);
    }
    return loss/n;
}
