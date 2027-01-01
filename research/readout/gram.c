/* Small host-only matrix-free least-squares kernel. Compress away inactive
 * lanes once. A nonzero code is 128 * view-lane + activation, so each row
 * acts directly on an interpolated table of 28,672 doubles per bucket. */
#include <stdint.h>
#include <stddef.h>
#include <assert.h>

enum { LANES = 224, TABLE = 224*128 };

uint32_t compress_rows(int n, const uint8_t *r, int stride, uint32_t *ptr,
                       uint16_t *codes, uint32_t capacity) {
    uint32_t k = 0;
    ptr[0] = 0;
    for (int i = 0; i < n; ++i, r += stride) {
        for (int j = 0; j < LANES; ++j) {
            if (r[j]) {
                if (k >= capacity || r[j] >= 128) return UINT32_MAX;
                codes[k++] = 128*j+r[j];
            }
        }
        ptr[i+1] = k;
    }
    return k;
}

/* mode 0: weighted Gram action, mode 1: weighted transpose times labels,
 * mode 2: transpose times weights, mode 3: forward action into pred.
 * Tables start with eight intercepts, followed by eight pairs of views. */
void multiply(int n, const uint32_t *ptr, const uint16_t *codes,
              const uint8_t *buckets, const int8_t *sign, const int16_t *id,
              const double *w, const double *labels, double rho, int mode,
              const double *model, double *out, double *pred) {
    int i = 0;
    while (i < n) {
        int start = i;
        double total = 0, divisor = 0;
        do {
            int b = buckets[i];
            double v;
            if (mode == 1) v = labels[i];
            else if (mode == 2) v = 1;
            else {
                const double *t = model + 8+b*TABLE;
                v = model[b];
                for (uint32_t k = ptr[i]; k < ptr[i+1]; ++k) v += t[codes[k]];
            }
            pred[i] = v;
            total += sign[i]*w[i]*v;
            divisor += w[i];
            ++i;
        } while (i<n && id[i] == id[start]);
        if (mode==3) continue;
        double center = mode==2 || !divisor ? 0 : rho*total/divisor;
        for (int j = start; j<i; ++j) {
            int b = buckets[j];
            double z = w[j]*(pred[j]-sign[j]*center);
            out[b] += z;
            double *t = out + 8+b*TABLE;
            for (uint32_t k = ptr[j]; k<ptr[j+1]; ++k) t[codes[k]] += z;
        }
    }
}
