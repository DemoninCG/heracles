/* Live Heracles 3.6 player with our ~38 KiB, +4.2%-clock 68000-Native Quiet-Move Policy Network
 * (P1_Policy68k, .pol68k) that REUSES Heracles 3.6's own already-maintained H112 accumulator!
 *
 * Modes (argv[3]):
 *   H               : exact Heracles 3.6 baseline (verified bit-exact)
 *   POL:<d>[+C]     : pure P1_Policy68k quiet-move ordering at depth >= d
 *   POLLMR:<d>[+C]  : P1_Policy68k quiet-move ordering + policy-guided LMR/LMP at depth >= d
 *   POLB:<d>:<w>[+C]: blend P1_Policy68k score * w + Heracles history at depth >= d
 */
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "policy.h"
#include "nnue.h"
#include "nnue_data_v33.h"

extern int pol68k_load(const char *path);
extern void pol68k_score_quiets(
    const float au[112], const float at[112],
    const uint8_t sq[], const uint8_t pc[], int nf,
    int stm, int wk, int bk, int bkt,
    const uint8_t mv_pt[], const uint8_t mv_fr[], const uint8_t mv_to[],
    int n_moves, int out_scores[]
);

static bool g_has_pol = false;
static int g_pol_mode = 0;   /* 0=H, 1=POL, 2=POLLMR, 3=POLB */
static int g_pol_depth = 2;
static int g_pol_weight = 2; /* For POLB: hist + pol_score * weight */
int g_ram_mode = 0;          /* 0=H3.6, 1=RAM1, 4=RAM1C (+RC: collision-free 131K 1/2/4-ply cont + 5tbl-C) */
static unsigned g_pol_calls = 0;

static int g_cur_pol_rank[MAX_PLY + 8];
static bool g_cur_has_pol[MAX_PLY + 8];

#include "tt.c"
#include "eval.c"
#include "ramhist_history.inc"

void clear_evaluation(void) { memset(g_eval_tt, 0, sizeof g_eval_tt); }
int cached_eval(const Board *b) {
    const EvalEntry *entry = &g_eval_tt[b->hash & EVAL_TT_MASK];
    return entry->key16 == (b->hash_hi | 1u) ? entry->score : NO_EVAL;
}
static void forget(void) { tt_clear(); clear_evaluation(); clear_history(); }

static void order_quiets_pol68k(Board *b, MoveList *list, int ply, int depth, bool check, bool only_pushes) {
    g_cur_has_pol[ply] = false;
    if (!g_pol_mode || !g_has_pol || check || only_pushes || depth < g_pol_depth || list->count <= 1) {
        order_quiets(b, list, ply);
        return;
    }
    ++g_pol_calls;
    g_cur_has_pol[ply] = true;

    /* Read Heracles 3.6's H112 accumulator (refresh into local tmp if search didn't bind b->acc) */
    NnueAcc tmp_acc;
    const NnueAcc *acc = b->acc;
    if (!acc) {
        nnue_refresh_slot(b, &tmp_acc);
        acc = &tmp_acc;
    } else if (acc->dirty_w || acc->dirty_b) {
        (void)nnue_eval_board(b);
    }
    /* Exact bijective mapping from x1_check.envnet neuron order -> Heracles 3.6 nnue_data_v33.h order
     * (verified corr=0.9979, mean diff=0.0029 across all 112 neurons; on real 68000 folded into w_ctx!) */
    static const uint8_t H36_PERM[112] = {
        1, 3, 5, 6, 9, 11, 12, 14, 16, 19, 21, 22, 25, 26, 18, 4,
        28, 13, 31, 32, 34, 37, 39, 35, 27, 40, 43, 44, 46, 47, 30, 49,
        51, 53, 50, 55, 56, 59, 60, 63, 64, 66, 69, 71, 72, 74, 77, 38,
        23, 79, 42, 81, 80, 83, 84, 86, 89, 90, 52, 78, 93, 88, 65, 8,
        62, 20, 76, 54, 94, 29, 36, 17, 96, 2, 99, 101, 10, 103, 104, 91,
        82, 41, 106, 15, 98, 97, 108, 57, 70, 107, 100, 7, 102, 73, 24, 109,
        33, 85, 111, 67, 105, 87, 58, 45, 95, 75, 48, 110, 61, 92, 68, 0
    };
    float raw_u[112], raw_t[112], au[112], at[112];
    const float unit = 1.0f / 128.0f;
    for (int half = 0; half < 2; ++half) {
        const int32_t *v = (half ^ b->side) ? acc->b : acc->w;
        float *dst = half ? raw_t : raw_u;
        for (int i = 0; i < 56; ++i) {
            uint32_t x = (uint32_t)v[i];
            dst[2 * i]     = unit * clamp((int16_t)x >> 2, 0, 127);
            dst[2 * i + 1] = unit * clamp((int16_t)((x + 32768u) >> 16) >> 2, 0, 127);
        }
    }
    for (int i = 0; i < 112; ++i) {
        au[i] = raw_u[H36_PERM[i]];
        at[i] = raw_t[H36_PERM[i]];
    }

    static const int bucket[25] = {0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7};
    uint8_t sq[32], pc[32];
    int nf = 0, wk = 0, bk = 0;
    for (int side = 0; side < 2; ++side) {
        int base = side * 6;
        for (int i = 0; i < b->npcount[side]; ++i) {
            uint8_t s88 = b->nplist[side][i];
            int s64 = ((s88 & 0x70) >> 1) | (s88 & 7);
            int c = base + (b->sq[s88] & 7) - 1;
            sq[nf] = (uint8_t)s64; pc[nf] = (uint8_t)c;
            if (c == 5) wk = s64;
            else if (c == 11) bk = s64;
            ++nf;
        }
        for (int i = 0; i < b->pwcount[side]; ++i) {
            uint8_t s88 = b->pwlist[side][i];
            int s64 = ((s88 & 0x70) >> 1) | (s88 & 7);
            sq[nf] = (uint8_t)s64; pc[nf] = (uint8_t)base;
            ++nf;
        }
    }

    order_quiets(b, list, ply);
    int n = list->count;
    uint8_t mv_pt[256], mv_fr[256], mv_to[256];
    int hist_sc[256], pol_sc[256];
    for (int i = 0; i < n; ++i) {
        HMove m = list->move[i];
        hist_sc[i] = list->score[i];
        mv_pt[i] = (uint8_t)((b->sq[MV_FROM88(m)] & 7) - 1);
        mv_fr[i] = (uint8_t)MV_FROM64(m);
        mv_to[i] = (uint8_t)MV_TO64(m);
    }
    pol68k_score_quiets(au, at, sq, pc, nf, b->side, wk, bk, bucket[clamp(b->phase, 0, 24)],
                        mv_pt, mv_fr, mv_to, n, pol_sc);

    /* Zero-reference logits to best normal quiet move, and handle castling cleanly
     * (castling was excluded from normal quiet training targets, so give safe castling a mild top prior) */
    int best_p = -1000000;
    for (int i = 0; i < n; ++i) {
        uint16_t fl = MV_FLAGS(list->move[i]);
        if (fl != MF_CASTLE_K && fl != MF_CASTLE_Q && pol_sc[i] > best_p) best_p = pol_sc[i];
    }
    if (best_p <= -999999) best_p = 0;
    for (int i = 0; i < n; ++i) {
        uint16_t fl = MV_FLAGS(list->move[i]);
        if (fl == MF_CASTLE_K || fl == MF_CASTLE_Q) pol_sc[i] = -300;
        else pol_sc[i] -= best_p;
    }

    if (g_pol_mode == 3) {
        for (int i = 0; i < n; ++i) pol_sc[i] = hist_sc[i] + pol_sc[i] * g_pol_weight;
    }
    /* Keep seventh-rank pushes (hist_sc == 10000) boosted */
    for (int i = 0; i < n; ++i) {
        if (hist_sc[i] >= 10000) pol_sc[i] += 100000;
    }

    for (int i = 1; i < n; ++i) {
        HMove mv = list->move[i];
        int ps = pol_sc[i], hs = hist_sc[i];
        int j = i - 1;
        while (j >= 0 && pol_sc[j] < ps) {
            list->move[j + 1] = list->move[j];
            pol_sc[j + 1] = pol_sc[j];
            hist_sc[j + 1] = hist_sc[j];
            --j;
        }
        list->move[j + 1] = mv;
        pol_sc[j + 1] = ps;
        hist_sc[j + 1] = hs;
    }
    for (int i = 0; i < n; ++i) list->score[i] = hist_sc[i];
}

static int policy_lmr_adjust(int ply, int depth, int r) {
    if (g_pol_mode != 2 || !g_cur_has_pol[ply]) return r;
    int rk = g_cur_pol_rank[ply];
    if (rk < 0) return r;
    if (rk <= 1) r -= 1;
    else if (rk >= 12) r += 2;
    else if (rk >= 5) r += 1;
    return clamp(r, 0, depth - 2);
}

static bool policy_lmp_override(int ply, bool base_enough) {
    if (g_pol_mode != 2 || !g_cur_has_pol[ply]) return base_enough;
    int rk = g_cur_pol_rank[ply];
    if (rk >= 0 && rk <= 1) return false;
    return base_enough;
}

#include "pol68k_search.inc"

static void load_line(Board *b, char *line) {
    line[strcspn(line, "\r\n")] = 0;
    char *history = strchr(line, '\t');
    if (history) *history++ = 0;
    if (!board_set_fen(b, line)) abort();
    if (history) for (char *s = strtok(history, " "); s; s = strtok(NULL, " ")) {
        Undo undo;
        HMove m = move_from_str(b, s);
        if (!m || !make_move(b, m, &undo)) abort();
    }
}

int main(int argc, char **argv) {
    if (argc < 4) {
        fprintf(stderr, "Usage: play_policy68k <model.pol68k|none> <nodes> <H|POL:d|POLLMR:d|POLB:d:w>[+C]\n");
        return 1;
    }
    nnue_init();
    if (strcmp(argv[1], "none") != 0) {
        if (!pol68k_load(argv[1])) { fprintf(stderr, "Failed to load %s\n", argv[1]); return 2; }
        g_has_pol = true;
    }
    unsigned cap = (unsigned)strtoul(argv[2], NULL, 10);
    if (!cap || cap % 64 || !tt_init(1u << 20)) return 2;

    char mbuf[128];
    strncpy(mbuf, argv[3], sizeof(mbuf) - 1);
    mbuf[sizeof(mbuf) - 1] = 0;
    char *plus_rc = strstr(mbuf, "+RC");
    char *plus_r  = strstr(mbuf, "+R");
    if (plus_rc) { g_ram_mode = 4; *plus_rc = 0; }
    else if (plus_r) { g_ram_mode = 1; *plus_r = 0; }
    if (strncmp(mbuf, "POLLMR:", 7) == 0) { g_pol_mode = 2; g_pol_depth = atoi(mbuf + 7); }
    else if (strncmp(mbuf, "POLB:", 5) == 0) { g_pol_mode = 3; sscanf(mbuf, "POLB:%d:%d", &g_pol_depth, &g_pol_weight); }
    else if (strncmp(mbuf, "POL:", 4) == 0) { g_pol_mode = 1; g_pol_depth = atoi(mbuf + 4); }
    else { g_pol_mode = 0; }

    Board b;
    board_set_startpos(&b);
    forget();
    char input[8192], text[8];
    printf("ready\n");
    fflush(stdout);
    while (fgets(input, sizeof input, stdin)) {
        if (!strncmp(input, "quit", 4)) break;
        if (!strncmp(input, "new", 3)) {
            forget();
            printf("ready\n");
        } else {
            load_line(&b, input);
            memset(g_cur_has_pol, 0, sizeof g_cur_has_pol);
            g_pol_calls = 0;
            Result r = body_choose(&b, cap, 0, NULL);
            move_to_str(r.move, text);
            printf("[\"%s\",%d,%d,%u,%u]\n", text, r.score, r.depth, (unsigned)r.nodes, g_pol_calls);
        }
        fflush(stdout);
    }
    return 0;
}
