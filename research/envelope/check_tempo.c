/* Measure phase-bucket positional std, tempo, correlation, and optionally calibrate
 * a model's per-bucket (cal_gain, cal_tempo) to match Heracles 3.6's exact search scale
 * (identical to heracles/review/measurement/v35/speed/net/net8.py: scale ONLY the
 * positional output to match H3.6's positional std, never material, and match H3.6's tempo). */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "env_format.h"
#include "env_arch.h"

/* Exact H3.6 cold evaluation for both sides on val boards (to measure H3.6's true tempo!) */
#include "nnue_data_v33.h"
#include "types.h"
static int32_t g_nnue_w0[12][64][NNUE_H2];
static uint8_t *g_nnue_wrow[16];
#define NNUE_PACK S
#include "rice.h"
static int16_t h_weight[16][64][NNUE_H];

static void h_init(void) {
    rice_unpack();
    for (int row = 0; row < 12; ++row) {
        int piece = MAKE_PC(row / 6, row % 6 + 1);
        for (int sq = 0; sq < 64; ++sq) {
            for (int i = 0; i < NNUE_H2; ++i) {
                int32_t pair = g_nnue_w0[row][sq][i];
                h_weight[piece][sq][2 * i] = mg_val(pair) / 4;
                h_weight[piece][sq][2 * i + 1] = eg_val(pair) / 4;
            }
        }
    }
}

static int h_persp(const EnvPos *r, int side, int offset) {
    int ksq = side == 0 ? r->wk : r->bk;
    int flip = (side == 1 ? 56 : 0) ^ ((ksq & 7) >= 4 ? 7 : 0);
    int hidden[NNUE_H];
    for (int i = 0; i < NNUE_H; ++i) hidden[i] = NNUE_B0[i];
    for (int i = 0; i < r->nf; ++i) {
        int c = r->pc[i] / 6, pt = r->pc[i] % 6 + 1;
        int piece = MAKE_PC(c ^ side, pt);
        int msq = r->sq[i] ^ flip;
        for (int j = 0; j < NNUE_H; ++j) hidden[j] += h_weight[piece][msq][j];
    }
    int sum = 0;
    for (int i = 0; i < NNUE_H; ++i) {
        int j = offset + i;
        int q = hidden[i] < 0 ? 0 : (hidden[i] > 127 ? 127 : hidden[i]);
        int hinge = q > 64 ? q - 64 : 0;
        int val = NNUE_W1[j] * q * q + NNUE_U1[j] * 128 * q + NNUE_H1[j] * hinge * hinge;
        sum += (val + (val < 0 ? -8192 : 8192)) / 16384;
    }
    return sum;
}

static int h_eval_stm(const EnvPos *r, int stm) {
    int off = r->bkt * 2 * NNUE_H;
    int sum = NNUE_B1[r->bkt] + h_persp(r, stm, off) + h_persp(r, stm ^ 1, off + NNUE_H);
    int mat = stm ? -r->mat : r->mat;
    return mat + (sum >> 4);
}

int main(int argc, char **argv) {
    if (argc < 3) {
        fprintf(stderr, "Usage: check_tempo <env_data.bin> <model.envnet> [out_cal.envnet]\n");
        return 1;
    }
    h_init();
    EnvNet net;
    if (!env_net_load(&net, argv[2])) { fprintf(stderr, "Cannot load %s\n", argv[2]); return 2; }
    FILE *f = fopen(argv[1], "rb");
    if (!f) { perror(argv[1]); return 3; }
    fseek(f, 0, SEEK_END);
    size_t N = (size_t)ftell(f) / sizeof(EnvPos);
    rewind(f);

    /* Reset calibration if writing a newly calibrated model, otherwise inspect current model as-is */
    int do_cal = (argc >= 4);
    if (do_cal) {
        for (int b = 0; b < ENV_NB; ++b) { net.cal_gain[b] = 1.0f; net.cal_tempo[b] = 0.0f; }
    }

    double n[ENV_NB] = {0};
    double sp_m[ENV_NB] = {0}, sp2_m[ENV_NB] = {0}, st_m[ENV_NB] = {0};
    double sp_h[ENV_NB] = {0}, sp2_h[ENV_NB] = {0}, st_h[ENV_NB] = {0};
    double sp_s[ENV_NB] = {0}, sp2_s[ENV_NB] = {0};
    double sm_s[ENV_NB] = {0}, sm_h[ENV_NB] = {0};
    double sum_act = 0, tot = 0;

    EnvPos buf[4096];
    size_t left = N;
    while (left > 0) {
        size_t chunk = left > 4096 ? 4096 : left;
        if (fread(buf, sizeof(EnvPos), chunk, f) != chunk) break;
        left -= chunk;
        for (size_t i = 0; i < chunk; ++i) {
            const EnvPos *r = &buf[i];
            if (!r->split) continue;
            int act = 0;
            double mw = env_forward_stm(&net, r->sq, r->pc, r->nf, 0, r->wk, r->bk, r->bkt, r->mat, &act);
            double mb = env_forward_stm(&net, r->sq, r->pc, r->nf, 1, r->wk, r->bk, r->bkt, r->mat, NULL);
            double hw = (double)h_eval_stm(r, 0);
            double hb = (double)h_eval_stm(r, 1);

            double pm = 0.5 * (mw - mb) - r->mat;
            double tm = 0.5 * (mw + mb);
            double ph = 0.5 * (hw - hb) - r->mat;
            double th = 0.5 * (hw + hb);
            double ps = 0.75 * (double)r->sf_eval - r->mat;

            int b = r->bkt;
            n[b] += 1.0;
            sp_m[b] += pm; sp2_m[b] += pm * pm; st_m[b] += tm;
            sp_h[b] += ph; sp2_h[b] += ph * ph; st_h[b] += th;
            sp_s[b] += ps; sp2_s[b] += ps * ps;
            sm_s[b] += pm * ps; sm_h[b] += pm * ph;
            sum_act += act; tot += 1.0;
        }
    }
    fclose(f);

    printf("Val boards: %.0f  mean active L1: %.2f / %d (%.1f%% sparse)\n",
           tot, sum_act / tot, 2 * net.H, 100.0 * (1.0 - (sum_act / tot) / (2 * net.H)));
    printf("bkt      n  std(M) std(H) std(SF)  t(M)   t(H)   r(M,SF) r(M,H)  cal_g   cal_t\n");
    for (int b = 0; b < ENV_NB; ++b) {
        if (n[b] < 2) continue;
        double mm = sp_m[b] / n[b], mh = sp_h[b] / n[b], ms = sp_s[b] / n[b];
        double vm = fmax(1e-6, sp2_m[b] / n[b] - mm * mm);
        double vh = fmax(1e-6, sp2_h[b] / n[b] - mh * mh);
        double vs = fmax(1e-6, sp2_s[b] / n[b] - ms * ms);
        double sm = sqrt(vm), sh = sqrt(vh), ss = sqrt(vs);
        double r_ms = (sm_s[b] / n[b] - mm * ms) / (sm * ss);
        double r_mh = (sm_h[b] / n[b] - mm * mh) / (sm * sh);
        double tm = st_m[b] / n[b], th = st_h[b] / n[b];
        double g = sh / sm;
        /* After scaling positional output (which includes raw tempo tm) by g, tempo becomes g*tm,
         * so additive cal_tempo = th - g * tm restores exact H3.6 tempo th! */
        double dt = th - g * tm;
        printf("  %d %6.0f  %6.1f %6.1f  %6.1f  %+5.1f  %+5.1f   %.4f  %.4f  %.3f  %+6.2f\n",
               b, n[b], sm, sh, ss, tm, th, r_ms, r_mh, g, dt);
        if (do_cal) {
            net.cal_gain[b] = (float)g;
            net.cal_tempo[b] = (float)dt;
        }
    }
    if (do_cal) {
        if (!env_net_save(&net, argv[3])) { fprintf(stderr, "Failed to save %s\n", argv[3]); return 4; }
        printf("Saved H3.6-calibrated model -> %s\n", argv[3]);
    }
    env_net_free(&net);
    return 0;
}
