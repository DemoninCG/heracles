/* Heracles 3.6 Simple with an evaluator re-fitted to the current game.
 *
 * The search, both caches and every per-node rule are unchanged. A few of the
 * positions the search evaluates anyway become lessons. Between iterations we
 * solve a small ridge regression and add the answer to the readout. On the
 * 68000 the answer would be added into the existing output table, so a node
 * would execute exactly the instructions of 3.6.
 *
 * Policies (argv[4]):  H | full | T:labels:ridge:decay | B:labels:ridge:decay
 *   T  lessons are Stockfish static scores (an offline instrument)
 *   B  lessons are the search's own backed-up scores (needs no teacher)
 *   P  as T, with 768 piece-square inputs beside the 224 activations
 *   Z  as T, but each lesson's error is drawn from another lesson (placebo)
 *   K  keep only :lanes for this root, compensated to imitate H (no teacher)
 *   L  the same narrow network, compensated toward the teacher
 *   I  :depth:gain. Stockfish judges each node searched to at least this depth.
 *      A descendant scores H + gain * (that ancestor's correction). Gain 0 is
 *      the control: the same calls, nothing carried.
 *      A trailing :uses grants the judge's score to some decisions only:
 *      1 whole-node pruning, 2 futility of single moves, 4 the stored value
 *      read by descendants ("improving", the quiet parent shortcut). Sum them.
 *      A further :sd adds fixed Gaussian noise (cp, keyed by position) to the
 *      judge, to find how accurate a main-node judge has to be.
 *   W  as I, judged by the envelope study's threat network W5a_T_3M, which was
 *      sized for the Plus (its README prices it at +14% time when used at
 *      every evaluation). W:0:0 uses it at every evaluation, as a reference.
 *   D  :lessons:ridge:decay. Main nodes use H. Quiescence uses its last main
 *      ancestor's score plus the change in a piece-square table fitted to H
 *      at main nodes of this and recent turns. No network at the leaves.
 *   E  the same leaves under main nodes judged by Stockfish.
 *   X  :depth:gain. As I, but the correction is gain * (the node's own earlier
 *      search result - its evaluation), taken from the table. No teacher.
 *   Q  :lessons:c:decay. Quiescence stand pats read the lanes in an order chosen
 *      for this root and stop once beta is c standard errors away. No teacher.
 *      The fifth output column is the mean number of lanes read there.
 *   R  as Q, but returns the near end of the interval instead of its middle
 *   F  as Q, with one order fixed in advance for every game (control)
 * dump:labels prints sampled evaluations instead of learning from them.
 */
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "policy.h"
#include "nnue.h"
#include "nnue_data_v33.h"

#include "../envelope/env_arch.h"

extern void open_teacher(const char *);
extern int teacher_raw(const char *);

enum { LANES = 224, SQUARES = 768, MOST = LANES + SQUARES + 2 };
static float *gram, theta[MOST];
static float shift;
static unsigned turn_nodes(void);
static int count, fresh, width = LANES + 2;
static bool fitted, full, learning;
static char kind = 'H';
static int labels;
static float ridge = 100, decay = .7f;
static unsigned bought, rate, tick, refits;
static int keep;               /* K, L: number of surviving lanes */
static uint8_t alive[LANES];
static bool dumping;
static double moved;
static unsigned scored;

static int teacher(const Board *b) {
    char fen[192];
    board_to_fen(b, fen, sizeof fen);
    size_t n = strlen(fen) - 3;
    snprintf(fen+n, sizeof fen - n, "%u %u", (unsigned)b->halfmove, b->ply / 2u + 1);
    return clamp(teacher_raw(fen) * 2 / 7, -20000, 20000);
}

static EnvNet other;
static int second_judge(const Board *b) {
    static const int bucket[25] = {0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7};
    uint8_t sq[32], pc[32];
    int n = 0, wk = 0, bk = 0;
    for (int s = 0; s < 64; ++s) {
        int p = b->sq[SQ_FROM_64(s)];
        if (!p) continue;
        sq[n] = (uint8_t)s;
        pc[n] = (uint8_t)(((p >> 3) & 1)*6 + (p & 7) - 1);
        if (pc[n] == 5) wk = s;
        if (pc[n] == 11) bk = s;
        ++n;
    }
    return clamp((int)lrintf(env_forward_stm(&other, sq, pc, n, b->side, wk, bk, bucket[clamp(b->phase, 0, 24)],
                                             b->mat, NULL)), -20000, 20000);
}

static unsigned mix(uint64_t x) {
    x += UINT64_C(0x9e3779b97f4a7c15);
    x = (x ^ (x >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
    x = (x ^ (x >> 27)) * UINT64_C(0x94d049bb133111eb);
    return (unsigned)(x ^ (x >> 31));
}

/* Mover's lanes, opponent's lanes, optional piece-square inputs seen from the
 * mover's side with the sign of the owner, then side and tempo constants. */
static bool light;             /* D, E: piece-square inputs only */
static void inputs(const Board *b, float *f) {
    const float unit = 4.f/127;
    for (int half = 0; half < 2 && !light; ++half) {
        const int32_t *v = (half ^ b->side) ? b->acc->b : b->acc->w;
        for (int i = 0; i < 56; ++i) {
            uint32_t x = (uint32_t)v[i];
            f[112*half + 2*i] = unit * clamp((int16_t)x >> 2, 0, 127);
            f[112*half + 2*i + 1] = unit * clamp((int16_t)((x + 32768u) >> 16) >> 2, 0, 127);
        }
    }
    int n = LANES;
    if (light) n = 0;
    if (width > LANES + 2) {
        memset(f+n, 0, SQUARES*sizeof *f);
        for (int s = 0; s < 64; ++s) {
            int p = b->sq[SQ_FROM_64(s)];
            if (!p) continue;
            int side = (p >> 3) & 1;
            f[n + 64*(6*side + (p & 7) - 1) + s] = side == b->side ? 1.f : -1.f;
        }
        n += SQUARES;
    }
    f[n] = b->side == WHITE ? 4.f : -4.f;
    f[n+1] = 4.f;
}

static double *lane_cov;
static void lane_lesson(const Board *, const float *);
static void lane_plan(void);

static float adjust(const float *f) {
    float s = shift;
    for (int i = 0; i < width; ++i) s += theta[i]*f[i];
    return s;
}

/* Sufficient statistics of all lessons so far, older turns discounted.
 * second = sum w f f', first = sum w f, etc. Adding a lesson is O(width^2). */
static struct { double weight, y; } sum;
static float *second, *cross, first[MOST], firsty[MOST], part1[LANES], part2[LANES];

static void add_lesson(const float *f, float y, float w, const float *part) {
    static float previous;
    y = y < -400 ? -400 : y > 400 ? 400 : y;
    if (kind == 'Z') { float t = previous; previous = y; y = t; }
    static int on[MOST];
    int m = 0;
    for (int i = 0; i < width; ++i) if (f[i] != 0) on[m++] = i;
    sum.weight += w;
    sum.y += w*y;
    if (m*3 > width) for (int a = 0; a < m; ++a) {
        float t = w*f[on[a]], *row = second + on[a]*width;
        for (int j = 0; j < width; ++j) row[j] += t*f[j];
    } else for (int a = 0; a < m; ++a) {
        float t = w*f[on[a]], *row = second + on[a]*width;
        for (int c = 0; c < m; ++c) row[on[c]] += t*f[on[c]];
    }
    for (int i = 0; i < width; ++i) { first[i] += w*f[i]; firsty[i] += w*y*f[i]; }
    if (keep) {
        for (int i = 0; i < LANES; ++i) { part1[i] += w*part[i]; part2[i] += w*part[i]*part[i]; }
        for (int a = 0; a < m; ++a) {
            float t = w*f[on[a]], *row = cross + on[a]*LANES;
            for (int i = 0; i < LANES; ++i) row[i] += t*part[i];
        }
    }
    ++count;
    ++fresh;
}

static void discount(float d) {
    sum.weight *= d;
    sum.y *= d;
    for (int i = 0; i < width*width; ++i) second[i] *= d;
    for (int i = 0; i < width; ++i) { first[i] *= d; firsty[i] *= d; }
    if (keep) {
        for (int i = 0; i < LANES; ++i) { part1[i] *= d; part2[i] *= d; }
        for (int i = 0; i < width*LANES; ++i) cross[i] *= d;
    }
}

static void wipe(void) {
    count = fresh = 0;
    fitted = false;
    if (second) { discount(0); memset(theta, 0, sizeof theta); shift = 0; }
}

/* The shipped readout, lane by lane, in cp. Mover's view first. */
static void addends(const Board *b, const float *f, float *part) {
    static const uint8_t bucket[25] = {0,1,1,1,2,2,2,3,3,3,4,4,4,5,5,5,6,6,6,6,7,7,7,7,7};
    int at = bucket[clamp(b->phase, 0, 24)]*LANES;
    for (int i = 0; i < LANES; ++i) {
        int q = (int)lrintf(f[i]*127/4), hinge = q > 64 ? q - 64 : 0;
        part[i] = (float)(NNUE_W1[at+i]*q*q + NNUE_U1[at+i]*128*q + NNUE_H1[at+i]*hinge*hinge)/262144.f;
    }
}

/* Lanes whose contribution varies most in this neighborhood. */
static void choose_lanes(void) {
    double var[LANES];
    for (int i = 0; i < LANES; ++i) {
        var[i] = part2[i]/sum.weight - pow(part1[i]/sum.weight, 2);
        alive[i] = 0;
    }
    for (int n = 0; n < keep; ++n) {
        int best = -1;
        for (int i = 0; i < LANES; ++i) if (!alive[i] && (best < 0 || var[i] > var[best])) best = i;
        alive[best] = 1;
    }
}

/* Ridge regression around the mean input. The two constants stay uncentered. */
static void refit(void) {
    if (lane_cov) { lane_plan(); return; }
    if (count < 24) return;
    if (keep) choose_lanes();
    const int n = width;
    static int use[MOST];
    static double rhs[MOST], mean[MOST];
    int m = 0;
    for (int i = 0; i < n; ++i) {
        if (keep && i < LANES && !alive[i]) continue;
        /* A square whose occupant never changed says nothing yet. */
        if (light && i < n-2 && second[i*n+i] - first[i]*first[i]/sum.weight < 1e-3*sum.weight) continue;
        use[m++] = i;
    }
    double y = sum.y;
    if (keep) for (int i = 0; i < LANES; ++i) if (!alive[i]) y += part1[i];
    for (int a = 0; a < m; ++a) {
        int i = use[a];
        mean[a] = i < n-2 ? first[i]/sum.weight : 0;
        rhs[a] = firsty[i];
        if (keep) for (int k = 0; k < LANES; ++k) if (!alive[k]) rhs[a] += cross[i*LANES+k];
        rhs[a] -= mean[a]*y;
        for (int c = 0; c <= a; ++c) {
            int j = use[c];
            double v = second[i*n+j] - mean[a]*first[j] - mean[c]*first[i] + mean[a]*mean[c]*sum.weight;
            gram[a*n+c] = (float)(v + (a == c ? ridge : 0));
        }
    }
    for (int i = 0; i < m; ++i) {       /* Cholesky, then two solves */
        float *gi = gram + i*n;
        for (int j = 0; j <= i; ++j) {
            const float *gj = gram + j*n;
            float s = gi[j];
            for (int k = 0; k < j; ++k) s -= gi[k]*gj[k];
            gi[j] = i == j ? sqrtf(s > 1e-3f ? s : 1e-3f) : s/gj[j];
        }
        for (int k = 0; k < i; ++k) rhs[i] -= gi[k]*rhs[k];
        rhs[i] /= gi[i];
    }
    for (int i = m-1; i >= 0; --i) {
        rhs[i] /= gram[i*n+i];
        for (int k = 0; k < i; ++k) rhs[k] -= gram[i*n+k]*rhs[i];
    }
    memset(theta, 0, sizeof theta);
    shift = 0;
    for (int a = 0; a < m; ++a) {
        theta[use[a]] = (float)rhs[a];
        shift -= (float)(rhs[a]*mean[a]);
    }
    fitted = true;
    fresh = 0;
    ++refits;
    clear_evaluation();
}
static Score base_eval(const Board *b) {
    if (full && !in_check(b, b->side)) { ++bought; return (Score)(other.w0 ? second_judge(b) : teacher(b)); }
    int h = nnue_eval_board(b);
    if (!labels || light) return (Score)h;
    bool lesson = learning && kind != 'B' && bought < (unsigned)labels*3/2 && !in_check(b, b->side)
                  && mix(b->hash ^ ((uint64_t)++tick << 32)) % rate == 0;
    if (dumping) {
        if (!lesson) return (Score)h;
        char fen[128];
        board_to_fen(b, fen, sizeof fen);
        ++bought;
        printf("%u\t%d\t%d\t%s\n", turn_nodes(), h, teacher(b), fen);
        return (Score)h;
    }
    if (!lesson && (!fitted || lane_cov)) return (Score)h;
    static float f[MOST];
    inputs(b, f);
    if (lesson) {
        ++bought;
        float part[LANES];
        if (lane_cov) {
            addends(b, f, part);
            lane_lesson(b, part);
            return (Score)h;
        }
        if (keep) addends(b, f, part);
        add_lesson(f, kind == 'K' ? 0 : (float)(teacher(b) - h), 1, part);
    }
    if (!fitted) return (Score)h;
    float d = adjust(f);
    if (keep) {
        float part[LANES];
        addends(b, f, part);
        for (int i = 0; i < LANES; ++i) if (!alive[i]) d -= part[i];
    }
    moved += d*d;
    ++scored;
    return (Score)clamp(h + (int)lrintf(d), -20000, 20000);
}

#include "tt.c"
#define nnue_eval_board base_eval
#include "eval.c"
#undef nnue_eval_board
#include "../simple/history.c"

void clear_evaluation(void) { memset(g_eval_tt, 0, sizeof g_eval_tt); }
int cached_eval(const Board *b) {
    const EvalEntry *entry = &g_eval_tt[b->hash & EVAL_TT_MASK];
    return entry->key16 == (b->hash_hi | 1u) ? entry->score : NO_EVAL;
}

/* The search's own opinion. A bound teaches only when the score violates it. */
static void backed_up(const Board *b, int depth, int best, int flag, int raw) {
    if (kind != 'B' || !learning || depth < 2 || abs(best) > 3000) return;
    if (bought >= (unsigned)labels*3/2 || mix(b->hash ^ ((uint64_t)++tick << 32)) % rate) return;
    if (b->pwcount[0] + b->pwcount[1] == 0) return;
    int h = nnue_eval_board(b);
    static float f[MOST];
    inputs(b, f);
    bool agrees = flag == TT_LOWER ? best <= raw : flag == TT_UPPER ? best >= raw : false;
    ++bought;
    add_lesson(f, (float)((agrees ? raw : best) - h), depth > 6 ? 1.f : depth/6.f, NULL);
}

static void between_iterations(void) {
    if (learning && !dumping && fresh >= 16) refit();
}

/* Corrections carried down a path, oriented to White. The shared even part
 * (the value of having the move) is estimated separately and left out, so a
 * correction can pass from a parent to a child of the other color. */
static int from_depth;
static float gain, debt[MAX_PLY + 4], tempo[2];
static struct { uint64_t key; int value; } *memo;
enum { MEMO = 1 << 18 };
static void pass_on(int ply) { debt[ply+1] = debt[ply]; }

static float judge_noise;
static float gaussian(uint64_t key) {       /* one fixed draw per position */
    double u = (mix(key ^ UINT64_C(0x5bd1e995)) + .5)/4294967296., v = mix(key ^ UINT64_C(0x1b873593))/4294967296.;
    return (float)(sqrt(-2*log(u))*cos(6.283185307179586*v));
}

static int ask(const Board *b) {
    uint64_t key = b->hash | ((uint64_t)b->hash_hi << 32);
    unsigned at = mix(key) & (MEMO-1);
    if (memo[at].key != key) {
        ++bought;
        memo[at].key = key;
        memo[at].value = other.w0 ? second_judge(b) : teacher(b);
        if (judge_noise > 0) memo[at].value += (int)lrintf(judge_noise*gaussian(key));
    }
    return memo[at].value;
}

static float lag(const Board *b, float r) {     /* remove the running tempo difference */
    tempo[b->side] += (clamp((int)r, -200, 200) - tempo[b->side])/256;
    return r - (tempo[0] + tempo[1])/2;
}

/* v is H. D and E pretend it was never computed below the main search. */
static int transport(const Board *b, int ply, int depth, int v) {
    static float f[MOST];
    int sign = b->side == WHITE ? 1 : -1;
    inputs(b, f);
    float cheap = (float)material(b) + adjust(f);
    if (depth > 0) {
        if (mix(b->hash ^ ((uint64_t)++tick << 32)) % rate == 0) add_lesson(f, (float)(v - material(b)), 1, NULL);
        float r = kind == 'E' ? lag(b, (float)(ask(b) - v)) : 0;
        debt[ply] = sign*((float)v + r - cheap);
        return v + (int)lrintf(r);
    }
    if (!fitted) return v;
    float d = cheap + sign*debt[ply];
    moved += (d - v)*(d - v);
    ++scored;
    return clamp((int)lrintf(d), -20000, 20000);
}

/* Q, F: statistics of the 224 addends, pooled within the side to move. */
enum { STAGES = 7 };
static const int stage_end[STAGES] = {0, 24, 48, 72, 96, 128, 160};
static int asked = NO_EVAL, uses = 7;
static double lane_w[2], lane_sum[2][LANES];
static int lane_order[LANES];
static float left_mean[STAGES][2], left_sd[STAGES];
static double lanes_read, stand_pats;
static const uint8_t fixed_order[LANES] = {
#include "fixed_order.inc"
};

static void lane_lesson(const Board *b, const float *part) {
    int m = b->side;
    lane_w[m] += 1;
    for (int i = 0; i < LANES; ++i) {
        lane_sum[m][i] += part[i];
        for (int j = 0; j < LANES; ++j) lane_cov[i*LANES+j] += part[i]*part[j];
    }
    ++count;
    ++fresh;
}

static void lane_plan(void) {
    if (lane_w[0] < 30 || lane_w[1] < 30) return;
    double w = lane_w[0] + lane_w[1], var[LANES];
    #define COV(i,j) ((lane_cov[(i)*LANES+(j)] - lane_sum[0][i]*lane_sum[0][j]/lane_w[0] \
                       - lane_sum[1][i]*lane_sum[1][j]/lane_w[1])/w)
    for (int i = 0; i < LANES; ++i) {
        var[i] = COV(i,i);
        lane_order[i] = kind == 'F' ? fixed_order[i] : i;
    }
    if (kind != 'F') for (int i = 0; i < LANES; ++i) {
        int best = i;
        for (int j = i+1; j < LANES; ++j) if (var[lane_order[j]] > var[lane_order[best]]) best = j;
        int t = lane_order[i]; lane_order[i] = lane_order[best]; lane_order[best] = t;
    }
    for (int k = 0; k < STAGES; ++k) {
        double v = 0, a[2] = {0, 0};
        for (int i = stage_end[k]; i < LANES; ++i) {
            for (int m = 0; m < 2; ++m) a[m] += lane_sum[m][lane_order[i]]/lane_w[m];
            for (int j = stage_end[k]; j < LANES; ++j) v += COV(lane_order[i], lane_order[j]);
        }
        left_mean[k][0] = (float)a[0];
        left_mean[k][1] = (float)a[1];
        left_sd[k] = (float)sqrt(v > 0 ? v : 0);
    }
    fitted = true;
    fresh = 0;
}

static int glance(const Board *b, int v) {
    static float f[MOST], part[LANES];
    ++stand_pats;
    if (!fitted || asked == NO_EVAL) { lanes_read += LANES; return v; }
    inputs(b, f);
    addends(b, f, part);
    float sum = 0;
    for (int i = 0; i < LANES; ++i) sum += part[i];
    /* What the shipped integers add beyond the unrounded lanes (bias, rounding). */
    float got = (float)v - sum;
    int k = 0;
    for (int i = 0; i < LANES; ++i) {
        if (k < STAGES && i == stage_end[k]) {
            float guess = got + left_mean[k][b->side];
            if (fabsf(guess - ((float)asked - .5f)) > ridge*left_sd[k]) {
                lanes_read += i;
                if (kind == 'R') guess += guess > asked ? -ridge*left_sd[k] : ridge*left_sd[k];
                moved += (guess - v)*(guess - v);
                ++scored;
                return (int)lrintf(guess);
            }
            ++k;
        }
        got += part[lane_order[i]];
    }
    lanes_read += LANES;
    return v;
}

static int inherit(const Board *b, int ply, int depth, int v) {
    if (kind == 'Q' || kind == 'F' || kind == 'R')
        return depth > 0 || abs(v) >= SCORE_MATE_IN_MAX || !(b->pwcount[0] + b->pwcount[1]) || b->phase <= 2 ? v : glance(b, v);
    if ((kind == 'D' || kind == 'E') && abs(v) < SCORE_MATE_IN_MAX && (b->pwcount[0] + b->pwcount[1]) && b->phase > 2)
        return transport(b, ply, depth, v);
    if (kind != 'I' && kind != 'X') return v;
    if (abs(v) >= SCORE_MATE_IN_MAX || !(b->pwcount[0] + b->pwcount[1]) || b->phase <= 2) return v;
    int sign = b->side == WHITE ? 1 : -1;
    bool own = false;
    if (depth >= from_depth && depth > 0) {
        float r = 0;
        bool known = false;
        if (kind == 'I') {
            r = lag(b, (float)(ask(b) - v));
            known = true;
        } else {
            const TTEntry *e = tt_probe(b->hash, b->hash_hi);
            if (e && e->depth >= from_depth - 1) {
                int s = tt_score_to_search(e->score, ply), flag = TT_FLAG(e);
                if (abs(s) < 2000 && (flag == TT_EXACT || (flag == TT_LOWER ? s > v : s < v))) {
                    r = gain*(float)(s - v);
                    known = true;
                    ++bought;
                }
            }
        }
        if (known) {
            debt[ply] = sign*clamp((int)r, -300, 300);
            own = true;
        }
    }
    float d = sign*debt[ply]*(kind == 'I' && !own ? gain : 1);
    moved += d*d;
    ++scored;
    return v + (int)lrintf(d);
}

#include "rootwise_search.inc"

static unsigned turn_nodes(void) { return turn.nodes; }

static void forget(void) {
    new_game();
    wipe();
    tempo[0] = tempo[1] = 0;
    if (lane_cov) {
        memset(lane_w, 0, sizeof lane_w);
        memset(lane_sum, 0, sizeof lane_sum);
        memset(lane_cov, 0, LANES*LANES*sizeof *lane_cov);
    }
    if (memo) memset(memo, 0, MEMO*sizeof *memo);
}

Result choose_move(Board *b, uint32_t nodes, int depth, void (*report)(Result)) {
    b->acc = &g_nnue_acc[0];
    nnue_refresh_slot(b, b->acc);
    bought = refits = tick = scored = 0;
    debt[0] = 0;
    lanes_read = stand_pats = 0;
    moved = 0;
    if (labels) {
        /* 0.39 neural writes per count; about 0.03 candidate backups per count. */
        double events = nodes*(kind == 'B' ? .03 : light ? .13 : .39);
        rate = events > labels ? (unsigned)(events/labels) : 1;
        learning = true;
        if (fresh >= 16) refit();       /* lessons after the last refit */
        if (second) discount(decay);
        if (lane_cov) {
            for (int m = 0; m < 2; ++m) { lane_w[m] *= decay; for (int i = 0; i < LANES; ++i) lane_sum[m][i] *= decay; }
            for (int i = 0; i < LANES*LANES; ++i) lane_cov[i] *= decay;
        }
    }
    Result r = body_choose(b, nodes, depth, report);
    learning = false;
    b->acc = NULL;
    return r;
}

static void configure(const char *name, const char *net) {
    full = !strcmp(name, "full");
    if (!strncmp(name, "dump:", 5)) {
        dumping = true;
        labels = atoi(name+5);
        kind = 'T';
        open_teacher(net);
        return;
    }
    if (name[0] == 'W') {
        const char *path = getenv("ROOTWISE_JUDGE");
        if (!path || !env_net_load(&other, path) || sscanf(name, "W:%d:%f", &from_depth, &gain) != 2) abort();
        if (!from_depth) { full = true; return; }
        kind = 'I';
        memo = calloc(MEMO, sizeof *memo);
        if (!memo) abort();
        return;
    }
    if (sscanf(name, "I:%d:%f:%d:%f", &from_depth, &gain, &uses, &judge_noise) >= 2 || sscanf(name, "X:%d:%f", &from_depth, &gain) == 2) {
        kind = name[0];
        memo = calloc(MEMO, sizeof *memo);
        if (!memo) abort();
        if (kind == 'I') open_teacher(net);
        return;
    }
    if (!full && strcmp(name, "H")) {
        kind = name[0];
        int got = sscanf(name+1, ":%d:%f:%f:%d", &labels, &ridge, &decay, &keep);
        if (!strchr("TBPZKLDEQFR", kind) || got != 3 + (kind == 'K' || kind == 'L')) abort();
        if (kind == 'P') width = MOST;
        if (kind == 'Q' || kind == 'F' || kind == 'R') lane_cov = calloc(LANES*LANES, sizeof *lane_cov);
        if (kind == 'D' || kind == 'E') {
            light = true;
            width = SQUARES + 2;
            memo = calloc(MEMO, sizeof *memo);
        }
        if (!labels) kind = 'H';
        second = calloc((size_t)width*width, sizeof *second);
        cross = calloc((size_t)width*LANES, sizeof *cross);
        gram = calloc((size_t)width*width, sizeof *gram);
        if (!second || !cross || !gram) abort();
    }
    if (full || !strchr("HBKDQFR", kind)) open_teacher(net);
}

static void load(Board *b, char *line) {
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

/* One FEN per line. Print H, S, and the capture search's full-window result
 * when every stand pat inside it is judged by H, then by S. Cold each time. */
static int settle(const char *net) {
    Board b;
    char line[256];
    open_teacher(net);
    if (getenv("ROOTWISE_JUDGE") && !env_net_load(&other, getenv("ROOTWISE_JUDGE"))) return 2;
    board_set_startpos(&b);
    if (!tt_init(1u << 16)) return 2;
    while (fgets(line, sizeof line, stdin)) {
        load(&b, line);
        b.acc = &g_nnue_acc[0];
        nnue_refresh_slot(&b, b.acc);
        int out[4];
        out[0] = nnue_eval_board(&b);
        out[1] = teacher(&b);
        for (int s = 0; s < 2; ++s) {
            full = s;
            tt_clear();
            clear_evaluation();
            turn = (Turn){0};
            out[2+s] = quiescence(&b, -SCORE_INF, SCORE_INF, 0, false, false);
        }
        full = false;
        printf("%d %d %d %d %d\n", out[0], out[1], out[2], out[3], other.w0 ? second_judge(&b) : 0);
        b.acc = NULL;
    }
    return 0;
}

/* player NET COUNTS POLICY, then "new" or "FEN<tab>moves" lines. */
int main(int argc, char **argv) {
    if (argc == 3 && !strcmp(argv[2], "settle")) return settle(argv[1]);
    if (argc != 4) return 2;
    unsigned cap = (unsigned)strtoul(argv[2], NULL, 10);
    if (!cap || cap % 64 || !tt_init(1u << 20)) return 2;
    configure(argv[3], argv[1]);
    Board b;
    board_set_startpos(&b);
    forget();
    char input[8192], text[8];
    printf("ready\n");
    fflush(stdout);
    while (fgets(input, sizeof input, stdin)) {
        if (!strncmp(input, "quit", 4)) break;
        if (!strncmp(input, "new", 3)) { forget(); printf("ready\n"); }
        else {
            load(&b, input);
            Result r = choose_move(&b, cap, 0, NULL);
            move_to_str(r.move, text);
            printf("[\"%s\",%d,%d,%u,%u,%.1f]\n", text, r.score, r.depth, (unsigned)r.nodes,
                   stand_pats ? (unsigned)(lanes_read/stand_pats) : bought,
                   scored ? sqrt(moved/scored) : 0.);
        }
        fflush(stdout);
    }
    return 0;
}
