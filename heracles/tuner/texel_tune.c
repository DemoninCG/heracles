/* 12-thread Adam Texel Tuner for Heracles 68000 Tapered HCE.
 * Trains 844 integer-quantized (mg, eg) weights directly on Zurichess quiet-labeled.v7.epd
 * (1.428M positions), matching Heracles's exact 68000 eval features 1:1.
 *
 * Outputs heracles/engine/eval_weights.h.
 */

#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <math.h>
#include <pthread.h>
#include <time.h>

/* Feature indices (each index has a pair: MG and EG -> 2 * N_FEATS total weights) */
enum {
    /* 0..383: PSQT_OFF[pt-1][sq64] (L2-regularized toward prior!) */
    F_PSQT_BASE       = 0,
    /* 384..388: Separate MATERIAL[P,N,B,R,Q] (unregularized!) */
    F_MAT_BASE        = 384,
    F_PAWN_DOUBLED    = 389,
    F_PAWN_ISOLATED   = 390,
    F_PAWN_PHALANX    = 391, /* 6 entries: rel_rank 1..6 */
    F_PAWN_SUPPORTED  = 397, /* 6 entries: rel_rank 1..6 */
    F_PAWN_PASSED     = 403, /* 6 entries: rel_rank 1..6 */
    F_PASSED_OWN_K    = 409,
    F_PASSED_OPP_K    = 410,
    F_PASSED_BLOCKED  = 411,
    F_BISHOP_PAIR     = 412,
    F_ROOK_OPEN       = 413,
    F_ROOK_SEMIOPEN   = 414,
    F_ROOK_7TH        = 415,
    F_QUEEN_OPEN      = 416,
    F_KNIGHT_OUTPOST  = 417,
    F_BISHOP_OUTPOST  = 418,
    F_KING_TROPISM    = 419, /* 4 entries: N, B, R, Q (centered at dist 4 -> 4 - dist) */
    F_KING_SHIELD_1   = 423,
    F_KING_SHIELD_2   = 424,
    F_KING_OPEN_FILE  = 425,
    F_TEMPO           = 426,
    N_FEATS           = 427
};

typedef struct {
    uint16_t idx;
    int8_t   coeff; /* White count - Black count */
} FeatPair;

typedef struct {
    uint32_t offset;
    uint16_t count;
    uint8_t  phase32; /* 0..32 matching eval.c PHASE32[phase] */
    uint8_t  pad;
    float    target;  /* continuous target in [0, 1] (WDL or Patricia NNUE distilled!) */
} Sample;

static const uint8_t PHASE32[25] = {
     0,  1,  3,  4,  5,  7,  8,  9,
    11, 12, 13, 15, 16, 17, 19, 20,
    21, 23, 24, 25, 27, 28, 29, 31,
    32
};
static const uint8_t PHASE_WT[7] = { 0, 0, 1, 1, 2, 4, 0 };

static Sample   *g_samples = NULL;
static FeatPair *g_pairs   = NULL;
static size_t    g_nsamp   = 0;
static size_t    g_npairs  = 0;
static size_t    g_ntrain  = 0;

static inline int cheb_dist(int s1, int s2)
{
    int f1 = s1 & 7, r1 = s1 >> 3;
    int f2 = s2 & 7, r2 = s2 >> 3;
    int df = abs(f1 - f2), dr = abs(r1 - r2);
    return df > dr ? df : dr;
}

static int g_mode = 0; /* 0=full, 1=o1, 2=psqt_bp */

/* Parse FEN and extract exact sparse feature vector (White - Black) */
static int extract_fen(const char *line, int16_t *dense_out, uint8_t *out_p32, float *out_target, double K)
{
    uint8_t bd[64]; /* 0=empty, 1..6=W P..K, 9..14=B P..K */
    int rank = 7, file = 0;
    const char *p = line;
    int side = 0;
    float target = -1.0f;
    int phase = 0;
    int wk = -1, bk = -1;
    int fcnt[2][8];
    uint8_t fmask[2] = { 0, 0 };
    int bcnt[2] = { 0, 0 };
    int best_pass[2] = { -1, -1 };
    int best_pass_r[2] = { 0, 0 };
    int s;

    memset(bd, 0, sizeof(bd));
    memset(fcnt, 0, sizeof(fcnt));

    while (*p && *p != ' ') {
        char ch = *p++;
        if (ch == '/') { rank--; file = 0; }
        else if (ch >= '1' && ch <= '8') { file += (ch - '0'); }
        else {
            uint8_t pc = 0;
            switch (ch) {
            case 'P': pc = 1; break; case 'N': pc = 2; break; case 'B': pc = 3; break;
            case 'R': pc = 4; break; case 'Q': pc = 5; break; case 'K': pc = 6; break;
            case 'p': pc = 9; break; case 'n': pc = 10; break; case 'b': pc = 11; break;
            case 'r': pc = 12; break; case 'q': pc = 13; break; case 'k': pc = 14; break;
            default: return 0;
            }
            if (rank < 0 || file > 7) return 0;
            s = (rank << 3) | file;
            bd[s] = pc;
            if (pc == 6) wk = s;
            else if (pc == 14) bk = s;
            file++;
        }
    }
    if (wk < 0 || bk < 0) return 0;
    if (*p == ' ') p++;
    side = (*p == 'b') ? 1 : 0;

    /* Parse label: either Patricia-distilled " | <w_cp> | <wdl>" or Zurichess c9 "1-0" */
    {
        const char *bar = strchr(p, '|');
        if (bar) {
            int w_cp = 0, wdl = 1;
            if (sscanf(bar + 1, "%d | %d", &w_cp, &wdl) == 2) {
                double sig_nn = 1.0 / (1.0 + exp(-K * (double)w_cp));
                double wdl_f  = 0.5 * (double)wdl;
                target = (float)(0.85 * sig_nn + 0.15 * wdl_f);
            } else {
                return 0;
            }
        } else if (strstr(p, "1-0")) {
            target = 1.0f;
        } else if (strstr(p, "0-1")) {
            target = 0.0f;
        } else if (strstr(p, "1/2-1/2")) {
            target = 0.5f;
        } else {
            return 0;
        }
    }

    memset(dense_out, 0, sizeof(int16_t) * N_FEATS);

    /* Pass 1: PSQT, phase, pawn file counts */
    for (s = 0; s < 64; s++) {
        uint8_t pc = bd[s];
        if (!pc) continue;
        int c = pc >> 3;
        int pt = pc & 7;
        int s_pov = (c == 0) ? s : (s ^ 56);
        int sgn = (c == 0) ? 1 : -1;

        dense_out[F_PSQT_BASE + (pt - 1) * 64 + s_pov] += sgn;
        if (pt <= 5) dense_out[F_MAT_BASE + (pt - 1)] += sgn;
        phase += PHASE_WT[pt];
        if (pt == 1) {
            int f = s & 7;
            fcnt[c][f]++;
            fmask[c] |= (uint8_t)(1u << f);
        } else if (pt == 3) {
            bcnt[c]++;
        }
    }

    /* Pass 2: Pawn structure (exact match to Pawn Hash eval!) */
    if (g_mode < 2) for (s = 0; s < 64; s++) {
        uint8_t pc = bd[s];
        if ((pc & 7) != 1) continue;
        int c = pc >> 3;
        int them = c ^ 1;
        int sgn = (c == 0) ? 1 : -1;
        int f = s & 7;
        int r = s >> 3;
        int rel_r = (c == 0) ? r : (7 - r);
        uint8_t adj_mask = (uint8_t)(((f > 0) ? (1u << (f - 1)) : 0) | ((f < 7) ? (1u << (f + 1)) : 0));

        if (rel_r < 1 || rel_r > 6) continue;

        /* Doubled: count extra pawns beyond 1 -> check if another friendly pawn ahead on same file */
        {
            int rr, has_ahead = 0;
            if (c == 0) { for (rr = r + 1; rr < 7; rr++) if (bd[(rr << 3) | f] == 1) { has_ahead = 1; break; } }
            else        { for (rr = r - 1; rr > 0; rr--) if (bd[(rr << 3) | f] == 9) { has_ahead = 1; break; } }
            if (has_ahead) dense_out[F_PAWN_DOUBLED] += sgn;
        }

        /* Isolated */
        if ((fmask[c] & adj_mask) == 0) {
            dense_out[F_PAWN_ISOLATED] += sgn;
        }

        /* Phalanx (friendly pawn on adjacent file, same rank) */
        {
            int ph = 0;
            if (f > 0 && bd[s - 1] == pc) ph = 1;
            if (f < 7 && bd[s + 1] == pc) ph = 1;
            if (ph) dense_out[F_PAWN_PHALANX + (rel_r - 1)] += sgn;
        }

        /* Supported (defended by friendly pawn diagonally behind) */
        {
            int sup = 0;
            int br = (c == 0) ? (r - 1) : (r + 1);
            if (br >= 0 && br <= 7) {
                if (f > 0 && bd[(br << 3) | (f - 1)] == pc) sup = 1;
                if (f < 7 && bd[(br << 3) | (f + 1)] == pc) sup = 1;
            }
            if (sup) dense_out[F_PAWN_SUPPORTED + (rel_r - 1)] += sgn;
        }

        /* Passed pawn (no enemy pawn on same or adjacent files ahead) */
        {
            int passed = 1;
            int rr, ff;
            uint8_t epc = (uint8_t)((them << 3) | 1);
            int f_lo = (f > 0) ? (f - 1) : 0;
            int f_hi = (f < 7) ? (f + 1) : 7;
            if (c == 0) {
                for (rr = r + 1; rr <= 6 && passed; rr++)
                    for (ff = f_lo; ff <= f_hi; ff++)
                        if (bd[(rr << 3) | ff] == epc) { passed = 0; break; }
            } else {
                for (rr = r - 1; rr >= 1 && passed; rr--)
                    for (ff = f_lo; ff <= f_hi; ff++)
                        if (bd[(rr << 3) | ff] == epc) { passed = 0; break; }
            }
            if (passed) {
                dense_out[F_PAWN_PASSED + (rel_r - 1)] += sgn;
                if (rel_r > best_pass_r[c]) {
                    best_pass_r[c] = rel_r;
                    best_pass[c] = s;
                }
            }
        }
    }

    /* Best passed pawn king proximity & block */
    if (g_mode < 2) for (int c = 0; c < 2; c++) {
        if (best_pass[c] >= 0) {
            int ps = best_pass[c];
            int sgn = (c == 0) ? 1 : -1;
            int own_k = (c == 0) ? wk : bk;
            int opp_k = (c == 0) ? bk : wk;
            int ahead = (c == 0) ? (ps + 8) : (ps - 8);
            dense_out[F_PASSED_OWN_K] += sgn * (7 - cheb_dist(own_k, ps));
            dense_out[F_PASSED_OPP_K] += sgn * cheb_dist(opp_k, ps);
            if (ahead >= 0 && ahead < 64 && bd[ahead] != 0) {
                dense_out[F_PASSED_BLOCKED] += sgn;
            }
        }
    }

    /* Pass 3: Bishop pair (and optional non-pawn loop features when g_mode == 0) */
    if (bcnt[0] >= 2) dense_out[F_BISHOP_PAIR] += 1;
    if (bcnt[1] >= 2) dense_out[F_BISHOP_PAIR] -= 1;

    if (g_mode == 0) for (s = 0; s < 64; s++) {
        uint8_t pc = bd[s];
        int pt = pc & 7;
        if (pt < 2 || pt > 5) continue;
        int c = pc >> 3;
        int them = c ^ 1;
        int sgn = (c == 0) ? 1 : -1;
        int f = s & 7;
        int r = s >> 3;
        int rel_r = (c == 0) ? r : (7 - r);
        int opp_k = (c == 0) ? bk : wk;
        uint8_t fbit = (uint8_t)(1u << f);

        /* King tropism centered at dist=4 so piece material stays unshifted! */
        dense_out[F_KING_TROPISM + (pt - 2)] += sgn * (4 - cheb_dist(s, opp_k));

        if (pt == 4) { /* Rook */
            if (!(fmask[c] & fbit)) {
                if (!(fmask[them] & fbit)) dense_out[F_ROOK_OPEN] += sgn;
                else                       dense_out[F_ROOK_SEMIOPEN] += sgn;
            }
            if (rel_r == 6) dense_out[F_ROOK_7TH] += sgn;
        } else if (pt == 5) { /* Queen */
            if (!((fmask[0] | fmask[1]) & fbit)) dense_out[F_QUEEN_OPEN] += sgn;
        } else if ((pt == 2 || pt == 3) && rel_r >= 3 && rel_r <= 5) {
            /* Outpost: defended by own pawn */
            int br = (c == 0) ? (r - 1) : (r + 1);
            uint8_t own_p = (uint8_t)((c << 3) | 1);
            int sup = 0;
            if (f > 0 && bd[(br << 3) | (f - 1)] == own_p) sup = 1;
            if (f < 7 && bd[(br << 3) | (f + 1)] == own_p) sup = 1;
            if (sup) {
                dense_out[(pt == 2) ? F_KNIGHT_OUTPOST : F_BISHOP_OUTPOST] += sgn;
            }
        }
    }

    /* Pass 4: King pawn shield & open files near king (full mode only) */
    if (g_mode == 0) for (int c = 0; c < 2; c++) {
        int ksq = (c == 0) ? wk : bk;
        int kf = ksq & 7;
        int kr = ksq >> 3;
        int rel_kr = (c == 0) ? kr : (7 - kr);
        int sgn = (c == 0) ? 1 : -1;
        uint8_t own_p = (uint8_t)((c << 3) | 1);
        int f_lo = (kf > 0) ? (kf - 1) : 0;
        int f_hi = (kf < 7) ? (kf + 1) : 7;
        int ff;

        /* Fixed rank 2/3 (or 7/6 for Black) shelter when king is on back 2 ranks -> caches in PawnEntry[8]! */
        if (rel_kr <= 1) {
            int r1 = (c == 0) ? 1 : 6;
            int r2 = (c == 0) ? 2 : 5;
            for (ff = f_lo; ff <= f_hi; ff++) {
                if (bd[(r1 << 3) | ff] == own_p) dense_out[F_KING_SHIELD_1] += sgn;
                else if (bd[(r2 << 3) | ff] == own_p) dense_out[F_KING_SHIELD_2] += sgn;
                if (!(fmask[c] & (uint8_t)(1u << ff))) dense_out[F_KING_OPEN_FILE] += sgn;
            }
        }
    }

    /* Tempo */
    dense_out[F_TEMPO] = (side == 0) ? 1 : -1;

    if (phase > 24) phase = 24;
    *out_p32 = PHASE32[phase];
    *out_target = target;
    return 1;
}

/* ---- Multi-threaded gradient & loss evaluation ---- */
#define N_THREADS 12

static double g_w_mg[N_FEATS];
static double g_w_eg[N_FEATS];
static double g_K = 0.0062; /* tuned automatically before Adam! */

typedef struct {
    int    tid;
    size_t start;
    size_t end;
    double grad_mg[N_FEATS];
    double grad_eg[N_FEATS];
    double loss;
} ThreadArg;

static void *grad_worker(void *arg)
{
    ThreadArg *ta = (ThreadArg *)arg;
    double loss = 0.0;
    size_t i;

    memset(ta->grad_mg, 0, sizeof(ta->grad_mg));
    memset(ta->grad_eg, 0, sizeof(ta->grad_eg));

    for (i = ta->start; i < ta->end; i++) {
        const Sample *sp = &g_samples[i];
        const FeatPair *fp = &g_pairs[sp->offset];
        uint16_t cnt = sp->count;
        double mg = 0.0, eg = 0.0;
        double w_mg_scale = sp->phase32 * (1.0 / 32.0);
        double w_eg_scale = 1.0 - w_mg_scale;
        double eval, sig, target, diff, dloss;
        uint16_t j;

        for (j = 0; j < cnt; j++) {
            int idx = fp[j].idx;
            double c = (double)fp[j].coeff;
            mg += c * g_w_mg[idx];
            eg += c * g_w_eg[idx];
        }

        eval = mg * w_mg_scale + eg * w_eg_scale;
        sig = 1.0 / (1.0 + exp(-g_K * eval));
        target = (double)sp->target;
        diff = sig - target;
        loss += diff * diff;

        dloss = 2.0 * diff * sig * (1.0 - sig) * g_K;
        {
            double d_mg = dloss * w_mg_scale;
            double d_eg = dloss * w_eg_scale;
            for (j = 0; j < cnt; j++) {
                int idx = fp[j].idx;
                double c = (double)fp[j].coeff;
                ta->grad_mg[idx] += d_mg * c;
                ta->grad_eg[idx] += d_eg * c;
            }
        }
    }
    ta->loss = loss;
    return NULL;
}

static double eval_loss_range(size_t start, size_t end, double K)
{
    double loss = 0.0;
    for (size_t i = start; i < end; i++) {
        const Sample *sp = &g_samples[i];
        const FeatPair *fp = &g_pairs[sp->offset];
        double mg = 0.0, eg = 0.0;
        double wm = sp->phase32 * (1.0 / 32.0);
        for (uint16_t j = 0; j < sp->count; j++) {
            mg += fp[j].coeff * g_w_mg[fp[j].idx];
            eg += fp[j].coeff * g_w_eg[fp[j].idx];
        }
        double eval = mg * wm + eg * (1.0 - wm);
        double sig = 1.0 / (1.0 + exp(-K * eval));
        double d = sig - (double)sp->target;
        loss += d * d;
    }
    return loss / (double)(end - start);
}

static void export_header(const char *path)
{
    FILE *f = fopen(path, "w");
    double p_sum = 0.0, scale;
    if (!f) { perror("fopen"); exit(1); }

    /* Fold separate MATERIAL[pt] + PSQT_OFF[pt][s64] back into TUNED_PSQT_* for O(1) runtime! */
    {
        double q_avg = 0.5 * (g_w_mg[F_MAT_BASE + 4] + g_w_eg[F_MAT_BASE + 4]);
        scale = (q_avg > 100.0) ? (980.0 / q_avg) : 1.0;
    }
    (void)p_sum;
    g_w_mg[F_TEMPO] = 12.0 / scale;
    g_w_eg[F_TEMPO] = 10.0 / scale;
    printf("Scaling exported weights by %.4f (P=%.0f/%.0f N=%.0f/%.0f B=%.0f/%.0f R=%.0f/%.0f Q=%.0f/%.0f)\n",
           scale,
           g_w_mg[F_MAT_BASE+0]*scale, g_w_eg[F_MAT_BASE+0]*scale,
           g_w_mg[F_MAT_BASE+1]*scale, g_w_eg[F_MAT_BASE+1]*scale,
           g_w_mg[F_MAT_BASE+2]*scale, g_w_eg[F_MAT_BASE+2]*scale,
           g_w_mg[F_MAT_BASE+3]*scale, g_w_eg[F_MAT_BASE+3]*scale,
           g_w_mg[F_MAT_BASE+4]*scale, g_w_eg[F_MAT_BASE+4]*scale);

    /* Center King PSQT around 0 */
    {
        double km = 0.0, ke = 0.0;
        for (int s = 0; s < 64; s++) { km += g_w_mg[5 * 64 + s]; ke += g_w_eg[5 * 64 + s]; }
        km /= 64.0; ke /= 64.0;
        for (int s = 0; s < 64; s++) { g_w_mg[5 * 64 + s] -= km; g_w_eg[5 * 64 + s] -= ke; }
    }

    fprintf(f, "/* Auto-generated Texel-tuned Tapered HCE weights (scale=%.4f) */\n", scale);
    fprintf(f, "#ifndef HERACLES_EVAL_WEIGHTS_H\n#define HERACLES_EVAL_WEIGHTS_H\n\n");
    fprintf(f, "#include \"types.h\"\n\n");

    fprintf(f, "static const int16_t TUNED_PSQT_MG[7][64] = {\n    { 0 },\n");
    for (int pt = 1; pt <= 6; pt++) {
        double mat = (pt <= 5) ? g_w_mg[F_MAT_BASE + (pt - 1)] : 0.0;
        fprintf(f, "    { /* pt=%d */\n", pt);
        for (int r = 0; r < 8; r++) {
            fprintf(f, "        ");
            for (int fl = 0; fl < 8; fl++) {
                int s64 = r * 8 + fl;
                int v = (int)llround((mat + g_w_mg[(pt - 1) * 64 + s64]) * scale);
                if (pt == 1 && (r == 0 || r == 7)) v = 0;
                fprintf(f, "%4d%s", v, (s64 < 63) ? "," : "");
            }
            fprintf(f, "\n");
        }
        fprintf(f, "    }%s\n", (pt < 6) ? "," : "");
    }
    fprintf(f, "};\n\n");

    fprintf(f, "static const int16_t TUNED_PSQT_EG[7][64] = {\n    { 0 },\n");
    for (int pt = 1; pt <= 6; pt++) {
        double mat = (pt <= 5) ? g_w_eg[F_MAT_BASE + (pt - 1)] : 0.0;
        fprintf(f, "    { /* pt=%d */\n", pt);
        for (int r = 0; r < 8; r++) {
            fprintf(f, "        ");
            for (int fl = 0; fl < 8; fl++) {
                int s64 = r * 8 + fl;
                int v = (int)llround((mat + g_w_eg[(pt - 1) * 64 + s64]) * scale);
                if (pt == 1 && (r == 0 || r == 7)) v = 0;
                fprintf(f, "%4d%s", v, (s64 < 63) ? "," : "");
            }
            fprintf(f, "\n");
        }
        fprintf(f, "    }%s\n", (pt < 6) ? "," : "");
    }
    fprintf(f, "};\n\n");

    #define EMIT_S(name, idx) \
        fprintf(f, "#define W_%-18s S(%4d, %4d)\n", name, \
                (int)llround(g_w_mg[idx] * scale), (int)llround(g_w_eg[idx] * scale))

    EMIT_S("PAWN_DOUBLED",   F_PAWN_DOUBLED);
    EMIT_S("PAWN_ISOLATED",  F_PAWN_ISOLATED);
    EMIT_S("PASSED_OWN_K",   F_PASSED_OWN_K);
    EMIT_S("PASSED_OPP_K",   F_PASSED_OPP_K);
    EMIT_S("PASSED_BLOCKED", F_PASSED_BLOCKED);
    EMIT_S("BISHOP_PAIR",    F_BISHOP_PAIR);
    EMIT_S("ROOK_OPEN",      F_ROOK_OPEN);
    EMIT_S("ROOK_SEMIOPEN",  F_ROOK_SEMIOPEN);
    EMIT_S("ROOK_7TH",       F_ROOK_7TH);
    EMIT_S("QUEEN_OPEN",     F_QUEEN_OPEN);
    EMIT_S("KNIGHT_OUTPOST", F_KNIGHT_OUTPOST);
    EMIT_S("BISHOP_OUTPOST", F_BISHOP_OUTPOST);
    EMIT_S("KING_SHIELD_1",  F_KING_SHIELD_1);
    EMIT_S("KING_SHIELD_2",  F_KING_SHIELD_2);
    EMIT_S("KING_OPEN_FILE", F_KING_OPEN_FILE);
    EMIT_S("TEMPO",          F_TEMPO);
    fprintf(f, "\n");

    fprintf(f, "static const SScore W_PAWN_PHALANX[8] = { 0, ");
    for (int i = 0; i < 6; i++)
        fprintf(f, "S(%d,%d), ", (int)llround(g_w_mg[F_PAWN_PHALANX + i] * scale), (int)llround(g_w_eg[F_PAWN_PHALANX + i] * scale));
    fprintf(f, "0 };\n");

    fprintf(f, "static const SScore W_PAWN_SUPPORTED[8] = { 0, ");
    for (int i = 0; i < 6; i++)
        fprintf(f, "S(%d,%d), ", (int)llround(g_w_mg[F_PAWN_SUPPORTED + i] * scale), (int)llround(g_w_eg[F_PAWN_SUPPORTED + i] * scale));
    fprintf(f, "0 };\n");

    fprintf(f, "static const SScore W_PAWN_PASSED[8] = { 0, ");
    for (int i = 0; i < 6; i++)
        fprintf(f, "S(%d,%d), ", (int)llround(g_w_mg[F_PAWN_PASSED + i] * scale), (int)llround(g_w_eg[F_PAWN_PASSED + i] * scale));
    fprintf(f, "0 };\n");

    fprintf(f, "static const SScore W_KING_TROPISM[6] = { 0, 0, ");
    for (int i = 0; i < 4; i++)
        fprintf(f, "S(%d,%d)%s", (int)llround(g_w_mg[F_KING_TROPISM + i] * scale), (int)llround(g_w_eg[F_KING_TROPISM + i] * scale),
                (i < 3) ? ", " : "");
    fprintf(f, " };\n");

    fprintf(f, "\n#endif /* HERACLES_EVAL_WEIGHTS_H */\n");
    fclose(f);
    printf("Exported tuned weights to %s\n", path);
}

int main(int argc, char **argv)
{
    const char *epd_path = (argc > 1) ? argv[1] : "heracles/tuner/data/quiet-labeled.v7.epd";
    const char *out_path = (argc > 2) ? argv[2] : "heracles/engine/eval_weights.h";
    int epochs = (argc > 3) ? atoi(argv[3]) : 250;
    if (argc > 4 && strcmp(argv[4], "--o1") == 0) {
        g_mode = 1;
        printf("O(1) 68000-native mode enabled (PSQT + PawnHash + BishopPair + KingShield + Tempo)\n");
    } else if (argc > 4 && strcmp(argv[4], "--psqt") == 0) {
        g_mode = 2;
        printf("PSQT+BP zero-overhead mode enabled (PSQT + BishopPair + Tempo)\n");
    }
    FILE *fp;
    char line[512];
    size_t cap_s = 1500000, cap_p = 75000000;
    int16_t dense[N_FEATS];

    g_samples = (Sample *)malloc(cap_s * sizeof(Sample));
    g_pairs   = (FeatPair *)malloc(cap_p * sizeof(FeatPair));
    if (!g_samples || !g_pairs) { fprintf(stderr, "OOM\n"); return 1; }

    fp = fopen(epd_path, "r");
    if (!fp) { perror("fopen epd"); return 1; }

    g_K = log(10.0) / 400.0;
    printf("Loading and extracting features from %s...\n", epd_path);
    while (fgets(line, sizeof(line), fp)) {
        uint8_t p32;
        float target;
        if (!extract_fen(line, dense, &p32, &target, g_K)) continue;
        if (g_nsamp >= cap_s) break;

        uint32_t off = (uint32_t)g_npairs;
        uint16_t cnt = 0;
        for (int i = 0; i < N_FEATS; i++) {
            if (dense[i] != 0) {
                if (g_npairs >= cap_p) break;
                g_pairs[g_npairs].idx   = (uint16_t)i;
                g_pairs[g_npairs].coeff = (int8_t)dense[i];
                g_npairs++;
                cnt++;
            }
        }
        g_samples[g_nsamp].offset  = off;
        g_samples[g_nsamp].count   = cnt;
        g_samples[g_nsamp].phase32 = p32;
        g_samples[g_nsamp].target  = target;
        g_nsamp++;
    }
    fclose(fp);

    /* 95% train, 5% validation split */
    g_ntrain = (g_nsamp * 95) / 100;
    printf("Loaded %zu samples (%zu train, %zu val), %zu non-zero pairs (avg %.1f/pos)\n",
           g_nsamp, g_ntrain, g_nsamp - g_ntrain, g_npairs, (double)g_npairs / (double)g_nsamp);

    /* Initialize separate MATERIAL[P..Q] + gentle sane King MG prior for unseen ranks 5..8 */
    static double prior_mg[N_FEATS] = { 0 };
    static double prior_eg[N_FEATS] = { 0 };
    {
        static const double init_mg[5] = { 82, 330, 350, 480, 1000 };
        static const double init_eg[5] = { 95, 290, 310, 520,  950 };
        memset(g_w_mg, 0, sizeof(g_w_mg));
        memset(g_w_eg, 0, sizeof(g_w_eg));
        for (int i = 0; i < 5; i++) {
            g_w_mg[F_MAT_BASE + i] = init_mg[i];
            g_w_eg[F_MAT_BASE + i] = init_eg[i];
        }
        /* Sane middlegame king safety prior (ranks 3..8 penalized if rarely seen!) */
        for (int s = 0; s < 64; s++) {
            int r = s >> 3;
            if (r >= 2) {
                prior_mg[5 * 64 + s] = -40.0;
                g_w_mg[5 * 64 + s]   = -40.0;
            }
        }
        g_w_mg[F_TEMPO] = 10.0;
        g_w_eg[F_TEMPO] = 10.0;
    }

    printf("Initial MSE (K=%.6f): train=%.6f val=%.6f\n",
           g_K, eval_loss_range(0, g_ntrain, g_K), eval_loss_range(g_ntrain, g_nsamp, g_K));

    /* Adam optimizer with gentle L2 ONLY on PSQT offsets (shrinks unseen squares cleanly!) */
    double m_mg[N_FEATS] = { 0 }, v_mg[N_FEATS] = { 0 };
    double m_eg[N_FEATS] = { 0 }, v_eg[N_FEATS] = { 0 };
    double beta1 = 0.9, beta2 = 0.999, eps = 1e-8;
    double lr0 = 2.0;
    double psqt_l2 = 1.5e-8; /* tiny L2 ONLY on PSQT offsets (0 on Material & positional terms!) */
    pthread_t th[N_THREADS];
    ThreadArg ta[N_THREADS];

    for (int ep = 1; ep <= epochs; ep++) {
        size_t chunk = (g_ntrain + N_THREADS - 1) / N_THREADS;
        double tot_loss = 0.0;
        double grad_mg[N_FEATS] = { 0 };
        double grad_eg[N_FEATS] = { 0 };

        for (int t = 0; t < N_THREADS; t++) {
            ta[t].tid   = t;
            ta[t].start = t * chunk;
            ta[t].end   = (t + 1) * chunk;
            if (ta[t].start > g_ntrain) ta[t].start = g_ntrain;
            if (ta[t].end   > g_ntrain) ta[t].end   = g_ntrain;
            pthread_create(&th[t], NULL, grad_worker, &ta[t]);
        }
        for (int t = 0; t < N_THREADS; t++) {
            pthread_join(th[t], NULL);
            tot_loss += ta[t].loss;
            for (int i = 0; i < N_FEATS; i++) {
                grad_mg[i] += ta[t].grad_mg[i];
                grad_eg[i] += ta[t].grad_eg[i];
            }
        }

        double lr = lr0 * (0.1 + 0.9 * 0.5 * (1.0 + cos(3.14159265 * (double)ep / (double)epochs)));
        double b1c = 1.0 - pow(beta1, (double)ep);
        double b2c = 1.0 - pow(beta2, (double)ep);
        double inv_n = 1.0 / (double)g_ntrain;

        for (int i = 0; i < N_FEATS; i++) {
            double reg = (i < 384) ? psqt_l2 : 0.0;
            double g1 = grad_mg[i] * inv_n + reg * (g_w_mg[i] - prior_mg[i]);
            double g2 = grad_eg[i] * inv_n + reg * (g_w_eg[i] - prior_eg[i]);

            m_mg[i] = beta1 * m_mg[i] + (1.0 - beta1) * g1;
            v_mg[i] = beta2 * v_mg[i] + (1.0 - beta2) * g1 * g1;
            g_w_mg[i] -= lr * (m_mg[i] / b1c) / (sqrt(v_mg[i] / b2c) + eps);

            m_eg[i] = beta1 * m_eg[i] + (1.0 - beta1) * g2;
            v_eg[i] = beta2 * v_eg[i] + (1.0 - beta2) * g2 * g2;
            g_w_eg[i] -= lr * (m_eg[i] / b1c) / (sqrt(v_eg[i] / b2c) + eps);
        }

        /* Keep pawn rank 0 and 7 pinned to 0, and King Shield MG-only (cached in int8_t PawnEntry!) */
        for (int f = 0; f < 8; f++) {
            g_w_mg[f] = g_w_eg[f] = 0.0;
            g_w_mg[56 + f] = g_w_eg[56 + f] = 0.0;
        }
        g_w_eg[F_KING_SHIELD_1]  = 0.0;
        g_w_eg[F_KING_SHIELD_2]  = 0.0;
        g_w_eg[F_KING_OPEN_FILE] = 0.0;

        if (ep % 25 == 0 || ep == 1 || ep == epochs) {
            double val_mse = eval_loss_range(g_ntrain, g_nsamp, g_K);
            printf("Epoch %3d/%d | lr=%.2f | train_mse=%.6f | val_mse=%.6f | BP=(%.0f,%.0f) R7=(%.0f,%.0f) Nout=(%.0f,%.0f)\n",
                   ep, epochs, lr, tot_loss * inv_n, val_mse,
                   g_w_mg[F_BISHOP_PAIR], g_w_eg[F_BISHOP_PAIR],
                   g_w_mg[F_ROOK_7TH], g_w_eg[F_ROOK_7TH],
                   g_w_mg[F_KNIGHT_OUTPOST], g_w_eg[F_KNIGHT_OUTPOST]);
            fflush(stdout);
        }
    }

    export_header(out_path);
    free(g_samples);
    free(g_pairs);
    return 0;
}
