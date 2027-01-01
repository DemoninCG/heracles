/* Diagnostics in a private copy only. All recorded values are measured
 * before a hypothetical signed word store. Never feed a wrapped value back. */
#include <assert.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#define FIELDS(X) X(cv) X(gain_product) X(scaled) X(correction_score) X(learn_error) \
 X(learn_product) X(minor_product) X(nonpawn_product) X(pair_product) \
 X(corr_decay) X(hist_decay) X(quiet_sum) X(quiet_value) X(pawn_product) \
 X(lmr_log) X(lmr_hist) X(depth_sq) X(material) X(net_sum) X(net_score) X(raw) \
 X(zrt) X(corrected) X(null_gap) X(null_product) X(qneed) X(pv_width) \
 X(rfp_product) X(depth_seen) X(score_stored) X(tt_depth) X(phase)
#define ENUM(n) obs_##n,
enum { FIELDS(ENUM) total_fields };
#define NAME(n) #n,
static const char *labels[]={FIELDS(NAME)};
typedef struct { long long calls,beyond; int min,max,first; } Samples;
static Samples stats[total_fields];
static inline int record_value(int k,int64_t x) {
    assert(INT32_MIN<=x && x<=INT32_MAX);
    Samples *r=&stats[k];
    if (!r->calls || x<r->min) r->min=x;
    if (!r->calls || x>r->max) r->max=x;
    r->calls++;
    if (x<INT16_MIN || x>INT16_MAX) {
        if (!r->beyond) r->first=x;
        r->beyond++;
    }
    return (int)x;
}
#define WATCH(k,v) record_value(obs_##k,(v))
static void report(void) {
    for (int i=0;i<total_fields;i++) {
        Samples *r=&stats[i];
        fprintf(stderr,"%s %lld %d %d %lld %d\n",labels[i],r->calls,r->min,r->max,r->beyond,r->first);
    }
}
