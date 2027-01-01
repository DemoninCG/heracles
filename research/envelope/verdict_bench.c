/* Evaluate up to 16 .envnet models (+ Heracles 3.6 H as index 0) on the exact 4-ply
 * SEE tactical tree from research/verdicts/settle.inc. */
#include <assert.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "board.h"
#include "eval.h"
#include "movegen.h"
#include "nnue.h"
#include "env_arch.h"

#define MAX_M 16
#define HEIGHT 4

static EnvNet g_nets[MAX_M];
static int g_n_nets = 0;

/* Reuse shipped H112 from play_env / research/simple */
#include "nnue_data_v33.h"
static int32_t g_nnue_w0[12][64][NNUE_H2];
static uint8_t *g_nnue_wrow[16];
#define NNUE_PACK S
#include "rice.h"
static int16_t h_weight[16][64][NNUE_H];

void nnue_init(void) {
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

static inline int clampi(int x, int lo, int hi) { return x < lo ? lo : (x > hi ? hi : x); }

static int h_persp(const Board *b, int side, int offset) {
    int flip = (side == BLACK ? 56 : 0) ^ (SQ_FILE(b->nplist[side][0]) >= 4 ? 7 : 0);
    int hidden[NNUE_H];
    for (int i = 0; i < NNUE_H; ++i) hidden[i] = NNUE_B0[i];
    for (int sq = 0; sq < 64; ++sq) {
        int piece = b->sq[SQ_FROM_64(sq)];
        if (!piece) continue;
        if (side == BLACK) piece ^= 8;
        for (int i = 0; i < NNUE_H; ++i) hidden[i] += h_weight[piece][sq ^ flip][i];
    }
    int sum = 0;
    for (int i = 0; i < NNUE_H; ++i) {
        int j = offset + i;
        int q = clampi(hidden[i], 0, 127);
        int hinge = q > 64 ? q - 64 : 0;
        int val = NNUE_W1[j] * q * q + NNUE_U1[j] * 128 * q + NNUE_H1[j] * hinge * hinge;
        sum += (val + (val < 0 ? -8192 : 8192)) / 16384;
    }
    return sum;
}

Score nnue_eval_board(const Board *b) {
    static const int bucket[25] = {0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7};
    int bkt = bucket[clampi(b->phase, 0, 24)];
    int off = bkt * 2 * NNUE_H;
    int sum = NNUE_B1[bkt] + h_persp(b, b->side, off) + h_persp(b, b->side ^ 1, off + NNUE_H);
    int mat = b->side == WHITE ? b->mat : -b->mat;
    return (Score)(mat + (sum >> 4));
}

#include "eval.c"

typedef struct { int s[MAX_M]; } J;
typedef struct { J d[HEIGHT + 1]; } S4;

static J common_j(int v) {
    J r;
    for (int i = 0; i < g_n_nets; ++i) r.s[i] = v;
    return r;
}

static J eval_all(const Board *b) {
    int pawns = b->pwcount[WHITE] + b->pwcount[BLACK];
    Score sp;
    if (pawns == 1 && b->npcount[WHITE] + b->npcount[BLACK] == 2) return common_j(probe_kpk(b));
    if (!pawns && b->phase <= 6 && eval_pawnless_endgame(b, &sp)) return common_j(sp);

    J r;
    r.s[0] = nnue_eval_board(b);
    if (g_n_nets > 1) {
        static const int bucket[25] = {0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7};
        int bkt = bucket[clampi(b->phase, 0, 24)];
        uint8_t sq[32], pc[32];
        int nf = 0, wk = 0, bk = 0;
        for (int s = 0; s < 64; ++s) {
            int p = b->sq[SQ_FROM_64(s)];
            if (!p) continue;
            int c = (p >> 3) & 1, pt = (p & 7) - 1;
            sq[nf] = (uint8_t)s; pc[nf] = (uint8_t)(c * 6 + pt);
            if (c == 0 && pt == 5) wk = s;
            if (c == 1 && pt == 5) bk = s;
            ++nf;
        }
        for (int i = 1; i < g_n_nets; ++i) {
            float sc = env_forward_stm(&g_nets[i], sq, pc, nf, b->side, wk, bk, bkt, b->mat, NULL);
            r.s[i] = clampi((int)lrintf(sc), -20000, 20000);
        }
    }
    return r;
}

static bool losing_cap(const Board *b, HMove m) {
    if (MV_IS_PROMO(m)) return false;
    int vic = (MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)]);
    int att = PC_TYPE(b->sq[MV_FROM88(m)]);
    return vic < att && !see_ge(b, m, 0);
}

static S4 settle4(Board *b, int ply) {
    int chk = in_check(b, b->side);
    int draw = chk && is_repetition_or_fifty(b);
    int depth = HEIGHT - ply;
    S4 out;
    J stand = chk ? common_j(draw ? 0 : -SCORE_MATE + ply) : eval_all(b);
    for (int d = 0; d <= depth; ++d) out.d[d] = stand;
    if (draw || (!depth && !chk)) return out;

    HMove moves[256];
    int n = movegen_all(b, moves);
    int parent_mat = b->side == WHITE ? b->mat : -b->mat;
    for (int i = 0; i < n; ++i) {
        HMove m = moves[i];
        if (!chk && !MV_IS_TACTICAL(m)) continue;
        if (!chk && losing_cap(b, m)) continue; /* SEE=True branch */
        Undo u;
        if (!make_move(b, m, &u)) continue;
        if (chk && out.d[0].s[0] == -SCORE_MATE + ply) out.d[0] = common_j(parent_mat);
        if (depth) {
            S4 ch = settle4(b, ply + 1);
            for (int d = 0; d < depth; ++d)
                for (int k = 0; k < g_n_nets; ++k) {
                    int v = -ch.d[d].s[k];
                    if (v > out.d[d + 1].s[k]) out.d[d + 1].s[k] = v;
                }
        }
        unmake_move(b, &u);
        if (!depth) break;
    }
    return out;
}

int main(int argc, char **argv) {
    board_init_tables();
    eval_init_tables();
    g_n_nets = 1; /* slot 0 = Heracles 3.6 H112 */
    for (int i = 1; i < argc && g_n_nets < MAX_M; ++i) {
        if (!env_net_load(&g_nets[g_n_nets], argv[i])) {
            fprintf(stderr, "Cannot load %s\n", argv[i]);
            return 2;
        }
        ++g_n_nets;
    }
    char buf[8192];
    while (fgets(buf, sizeof buf, stdin)) {
        buf[strcspn(buf, "\r\n")] = '\0';
        char *tab = strchr(buf, '\t');
        if (!tab) continue;
        *tab = '\0';
        Board b;
        if (!board_set_fen(&b, buf)) { fprintf(stderr, "Bad FEN: %s\n", buf); return 3; }
        for (char *tok = strtok(tab + 1, " "); tok; tok = strtok(NULL, " ")) {
            HMove m = move_from_str(&b, tok);
            Undo u;
            if (!m || !make_move(&b, m, &u)) { fprintf(stderr, "Bad move: %s\n", tok); return 4; }
        }
        S4 r = settle4(&b, 0);
        printf("[");
        for (int d = 0; d <= HEIGHT; ++d) {
            printf("%s[", d ? "," : "");
            for (int k = 0; k < g_n_nets; ++k) printf("%s%d", k ? "," : "", r.d[d].s[k]);
            printf("]");
        }
        printf("]\n");
    }
    for (int i = 1; i < g_n_nets; ++i) env_net_free(&g_nets[i]);
    return 0;
}
