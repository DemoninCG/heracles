/* C++20 bridge exposing BigNetC (.bignet) loading and evaluation to C11 play_big.c.
 * Shares big_features.h identically with binpack_loader.cpp for 100% bit-exact features. */
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>

#include "big_arch.h"
#include "big_features.h"

static BigNetC g_big;
static BigNetC g_pk;

extern "C" {

int big_load(const char *path) { return g_big.load(path) ? 1 : 0; }
int pk_load(const char *path) { return g_pk.load(path) ? 1 : 0; }

int big_eval_raw(const uint8_t sq[], const uint8_t pc[], int nf, int side, int wk, int bk, int bkt, int mat_white) {
    uint8_t att[2][64];
    if (g_big.feat_mode & (4 | 8 | 32)) env_attack_maps(sq, pc, nf, att);
    int32_t us[160], th[160];
    int nu = big_extract_view(g_big.feat_mode, side, sq, pc, nf, wk, bk, att, us, 160);
    int nt = big_extract_view(g_big.feat_mode, side ^ 1, sq, pc, nf, wk, bk, att, th, 160);
    float mat_stm = (float)(side ? -mat_white : mat_white);
    float val = g_big.forward_from_indices(us, nu, th, nt, bkt, mat_stm);
    int v = (int)lrintf(val);
    return v < -20000 ? -20000 : (v > 20000 ? 20000 : v);
}

int pk_eval_raw(const uint8_t sq[], const uint8_t pc[], int nf, int side, int wk, int bk, int bkt) {
    uint8_t att[2][64];
    int32_t us[64], th[64];
    int nu = big_extract_view(g_pk.feat_mode, side, sq, pc, nf, wk, bk, att, us, 64);
    int nt = big_extract_view(g_pk.feat_mode, side ^ 1, sq, pc, nf, wk, bk, att, th, 64);
    float val = g_pk.forward_from_indices(us, nu, th, nt, bkt, 0.0f);
    int v = (int)lrintf(val);
    return v < -2000 ? -2000 : (v > 2000 ? 2000 : v);
}

}
