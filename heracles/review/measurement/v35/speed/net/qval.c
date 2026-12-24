/* qval HEADER-compiled: validation loss of the integer network as the engine computes it. Usage: qval big20.bin */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "rowdata.h"
typedef struct { uint16_t f[32]; uint8_t nf, stm, bkt, flip; int16_t mat; uint16_t pad; float t; } Pos;
int main(int ac, char **av)
{
    static int L[8][2][112][128]; for (int b = 0; b < 8; b++) for (int v = 0; v < 2; v++) for (int j = 0; j < 112; j++) for (int q = 0; q < 128; q++) { int x = q > 64 ? q - 64 : 0, n = Q_W1[b][v][j] * q * q + Q_U1[b][v][j] * (q << 7) + Q_H1[b][v][j] * x * x; L[b][v][j][q] = n >= 0 ? (n + 8192) >> 14 : -((-n + 8192) >> 14); }
    FILE *f = fopen(av[1], "rb"); fseek(f, 0, SEEK_END); size_t N = ftell(f) / sizeof(Pos), NT = N * 95 / 100, n = N - NT; Pos *P = malloc(n * sizeof(Pos)); fseek(f, NT * sizeof(Pos), SEEK_SET); if (fread(P, sizeof(Pos), n, f) != n) return 1;
    double s = 0, sb[8] = { 0 }; long nb[8] = { 0 };
#pragma omp parallel for reduction(+ : s, sb[:8], nb[:8]) num_threads(2)
    for (size_t i = 0; i < n; i++) {
        const Pos *p = &P[i]; int a[2][112]; for (int v = 0; v < 2; v++) for (int j = 0; j < 112; j++) a[v][j] = Q_B0[j];
        for (int k = 0; k < p->nf; k++) { int x = p->f[k], c = x / 384, pt = x / 64 % 6, sq = x & 63; if (p->flip & 1) sq ^= 7; int y = ((c ^ 1) * 6 + pt) * 64 + ((sq ^ 56) ^ (p->flip & 2 ? 7 : 0)); for (int j = 0; j < 112; j++) a[0][j] += Q_W0[x][j], a[1][j] += Q_W0[y][j]; }
        int o = Q_B1[p->bkt]; for (int v = 0; v < 2; v++) for (int j = 0; j < 112; j++) { int q = a[v ^ p->stm][j]; o += L[p->bkt][v][j][q < 0 ? 0 : q > 127 ? 127 : q]; }
        double cp = (o >> 4) / 1.57; if (p->stm) cp = -cp; double d = 1 / (1 + exp(-0.005756462732 * (cp + p->mat))) - p->t; s += d * d; sb[p->bkt] += d * d; nb[p->bkt]++;
    }
    printf("%.6f |", s / n); for (int b = 0; b < 8; b++) printf(" %.6f", sb[b] / nb[b]); puts(""); return 0;
}
