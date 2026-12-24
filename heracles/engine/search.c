#include "search.h"
#include "movegen.h"
#include "nnue.h"
#include "eval.h"
#include "tt.h"
#include "book.h"
#include "core.h"
#include <string.h>

#ifdef __m68k__
static __inline__ __attribute__((always_inline)) int p8_call_make_move_search(Board * x0, HMove x1, Undo * x2, int x3)
{
    register int result __asm__("d0");
    register Board * r0 __asm__("a0") = x0;
    register Undo * r2 __asm__("a1") = x2;
    register uint16_t r3 __asm__("d1") = x3;
    __asm__ volatile ("jsr p8_regs_make_move_search"
        : "=d"(result), "+a"(r0), "+a"(r2), "+d"(r3)
        : "0"((uint16_t)x1)
        : "cc", "memory");
    return result;
}
static __inline__ __attribute__((always_inline)) void p8_call_unmake_move(Board * x0, const Undo * x1)
{
    register int result __asm__("d0");
    register Board * r0 __asm__("a0") = x0;
    register const Undo * r1 __asm__("a1") = x1;
    __asm__ volatile ("jsr p8_regs_unmake_move"
        : "=d"(result), "+a"(r0), "+a"(r1)
        :
        : "cc", "memory", "d1");
}
static __inline__ __attribute__((always_inline)) int p8_call_see_ge(const Board * x0, HMove x1, int16_t x2)
{
    register int result __asm__("d0");
    register const Board * r0 __asm__("a0") = x0;
    register uint16_t r2 __asm__("d1") = x2;
    __asm__ volatile ("jsr p8_regs_see_ge"
        : "=d"(result), "+a"(r0), "+d"(r2)
        : "0"((uint16_t)x1)
        : "cc", "memory", "a1");
    return result;
}
#else
#define p8_call_make_move_search make_move_search
#define p8_call_unmake_move unmake_move
#define p8_call_see_ge see_ge
#endif

#if defined(__GNUC__)
#define S_NOINLINE __attribute__((noinline))
#else
#define S_NOINLINE
#endif

#define MV_STRIDE 256

/* The 68000 core (mac/core68k.S) references these data and helpers, so they
 * need external linkage there; otherwise AB_LINK is plain `static`. */
#ifdef __m68k__
#define AB_LINK
#else
#define AB_LINK static
#endif

/* Small search locals. SEARCH_I16 makes them 16-bit for the 68000 (values are
 * move counts, stages and flags well inside int16_t); default keeps int. */
#if defined(SEARCH_I16) || defined(__m68k__)
typedef int16_t sint;
#define PLY_PARAM ply_arg
#define PLY_LOCAL const sint ply = (sint)ply_arg;
#else
typedef int sint;
#define PLY_PARAM ply
#define PLY_LOCAL
#endif

typedef struct {
    SearchLimits lim;
    uint32_t     start_ticks;
    uint32_t     nodes;
    int          stopped;
    int16_t      quiet_hist[16384];   /* histories and countermoves, see HISTORY() */
    int16_t      cap_hist[16][64][8]; /* [att_pc 0..15][to64][vic_pt 0..7] = 16 KB, power-of-2 stride! */
    Score        last_move_score;     /* Previous turn root score (for score-trend TM) */
    HMove        root_best;
    Score        root_score;
    HMove        root_best_ok;
    Score        root_score_ok;
    uint32_t     root_best_nodes;
    int          root_depth;
    int16_t      sc_buf[MAX_PLY][MV_STRIDE];
    HMove        mv_buf[MAX_PLY][MV_STRIDE];
} SearchCtx;
_Static_assert(offsetof(SearchCtx, mv_buf) - offsetof(SearchCtx, sc_buf) == 32768,
               "partition_ch signed score displacement");

/* Both tables are indexed by the squares as a move holds them, to88 << 7 | from88.
 * Bit 3 of a square is always clear: there the side (origin) and the table
 * (destination) are chosen, which fills the 32 KB without a hole. */
#define HC_IDX(m)     ((((m) & 0x7700) >> 1) | ((m) & 0x77))
#define HISTORY(s, m) g_ctx.quiet_hist[HC_IDX(m) | (s) << 3]
#define COUNTER(s, m) g_ctx.quiet_hist[HC_IDX(m) | (s) << 3 | 0x400]

#ifdef HERACLES_TUNE
/* Host-only SPSA build: every constant below becomes a variable rebuilt by
 * search_tune_apply(). With defaults it must reproduce X01 exactly. */
#define TP(n, d) int tp_##n = d;
#include "tune_params.h"
#undef TP
static int16_t RFP_MARGIN[7], RAZOR_MARGIN[3], FUT_MARGIN[5], HIST_PRUNE_LIM[4];
static int16_t SEE_Q_MARGIN[5], SEE_C_MARGIN[5], LAZY_PAD[5], LMP_IMP[5], LMP_NOIMP[5];
static int16_t HIST_BONUS[16];
static uint8_t NMP_BASE_R[32];
#define RFP_IMP_BONUS tp_rfp_imp
#define NMP_EXTRA_CAP tp_nmp_extracap
#define ASP_DELTA     tp_asp_delta
#define Q_DELTA       tp_q_delta
#else
#include "tune.h"
#define RFP_IMP_BONUS T_RFPI
#define NMP_EXTRA_CAP 3
#define ASP_DELTA     T_ASP
#define Q_DELTA       T_QDELTA
/* Tuned tables: SPSA (3.5 section 16), then the factorial match R5 (tune.h). */
#define BY_PLY(m) { 0, m, 2*(m), 3*(m), 4*(m), 5*(m), 6*(m) }
AB_LINK const int16_t RFP_MARGIN[7]     = BY_PLY(T_RFP);
AB_LINK const int16_t RAZOR_MARGIN[3]   = { 191, 316, 441 };
AB_LINK const int16_t HIST_PRUNE_LIM[4] = { 0, -T_HPRUNE, -2*T_HPRUNE, -3*T_HPRUNE };
AB_LINK const int16_t SEE_Q_MARGIN[5]   = { 0, -T_SEEQ, -2*T_SEEQ, -3*T_SEEQ, -4*T_SEEQ };
AB_LINK const int16_t SEE_C_MARGIN[5]   = { 0, -T_SEEC, -2*T_SEEC, -3*T_SEEC, -4*T_SEEC };
/* A quiet move is not made when its child would return at once on this node's
 * evaluation: at depth 0 by the parent margin of quiescence, deeper by reverse
 * futility. The first such move ends the quiet stage. Index: depth of the child.
 * The moves skipped are worth at most alpha at depth 0 (quiescence returns beta)
 * and about the evaluation deeper. */
AB_LINK const int16_t R1_MARGIN[7]      = { T_QMARGIN, T_RFP, 2*T_RFP, 3*T_RFP, 4*T_RFP, 5*T_RFP, 6*T_RFP };
#define R1_VALUE(d) ((d) ? static_eval : alpha)
AB_LINK const int16_t LAZY_PAD[5]       = { 542, 602, 662, 722, 782 };
AB_LINK const int16_t LMP_IMP[5]        = { T_LMPI0, T_LMPI1, T_LMPI2, T_LMPI3, T_LMPI4 };
AB_LINK const int16_t LMP_NOIMP[5]      = { T_LMPN0, T_LMPN1, T_LMPN2, T_LMPN3, T_LMPN4 };
#define HB(d) (T_HBM*(d)*(d) < T_HBX ? T_HBM*(d)*(d) : T_HBX)
AB_LINK const int16_t HIST_BONUS[16]    = {
    HB(0), HB(1), HB(2), HB(3), HB(4), HB(5), HB(6), HB(7), HB(8), HB(9), HB(10), HB(11), HB(12), HB(13), HB(14), HB(15)
};
AB_LINK const uint8_t NMP_BASE_R[32]    = {
    3, 3, 3, 3, 3, 4, 4, 4, 4, 4, 5, 5, 5, 5, 5, 6, 6, 6, 6, 6, 7, 7, 7, 7, 7, 8, 8, 8, 8, 8, 9, 9
};
#endif

AB_LINK SearchCtx g_ctx;
AB_LINK PlyRec ply_rec[PLY_RECS];
AB_LINK int16_t continuation[2][32768];
#ifdef __m68k__
CoreArea core_area;
_Static_assert(offsetof(SearchCtx, nodes) == 0x24 && offsetof(SearchCtx, stopped) == 0x28 &&
               offsetof(SearchCtx, quiet_hist) == 0x2c &&
               offsetof(SearchCtx, cap_hist) == 0x802c, "core68k.S context");
#endif

static void ply_reset(void)
{
    for (int p = 0; p < PLY_RECS; p++) {
        ply_rec[p].killer = MV_NONE;
        ply_rec[p].ply = p - 2;
#ifdef __m68k__
        ply_rec[p].deep = p - 2 >= 63 ? -1 : 0;
        ply_rec[p].list = g_ctx.mv_buf[p < 2 || p >= MAX_PLY+2 ? 0 : p-2];
#endif
    }
    PLY(-1).ev = PLY(-2).ev = EV_NONE;
    PLY(-1).move = PLY(-2).move = MV_NONE;
    PLY(-1).dest = PLY(-2).dest = 0;
}

#ifdef C3
#include "correction.h"
#endif

/* Re-checks of written-off ideas (docs/RECURSIVE_REVIEW.md Part 2); all off by default. */
#ifdef HERACLES_SB
#ifdef HERACLES_SWITCHBOARD
/* Host-only switchboard (heracles/review/measurement/method): each re-check
 * idea is a runtime switch, so one build plays any combination. All off
 * reproduces X01; one on reproduces that idea's own compile-time build. */
uint32_t g_sw = 0;
#define SW_IS(bit)      ((g_sw & (bit)) != 0u)
#else
/* A fixed feature set (HERACLES_FEATURES, e.g. Heracles 3.3 in version.h):
 * the same code with constant switches, for the host and the Mac. */
#define SW_IS(bit)      ((((uint32_t)(HERACLES_FEATURES)) & (bit)) != 0u)
#endif
#define RC_SPC_ON       SW_IS(SW_SPC)
#define RC_LMRDS_ON     SW_IS(SW_LMRDS)
#define RC_ALPHARED1_ON SW_IS(SW_ALPHARED1)
#define RC_DRAW_SCORE   (SW_IS(SW_DRAW) ? (Score)((int)(node_count() & 2u) - 1) : (Score)0)
#else
#define RC_SPC_ON       1
#define RC_LMRDS_ON     1
#define RC_ALPHARED1_ON 1
#ifdef RC_DRAW
#define RC_DRAW_SCORE ((Score)((int)(node_count() & 2u) - 1))  /* EXP_DRAW: +-1 draw jitter */
#else
#define RC_DRAW_SCORE 0
#endif
#endif

/* Precomputed LMR reduction table [depth 0..63][move_idx 0..63] */
AB_LINK uint8_t LMR_TBL[64][64];
static int lmr_ready = 0;

static int16_t ilog256(int x)
{
    static const int16_t LN256[64] = {
          0,    0,  177,  281,  355,  412,  459,  498,
        532,  562,  589,  614,  636,  657,  676,  693,
        710,  725,  740,  754,  767,  779,  791,  803,
        814,  824,  834,  844,  853,  862,  871,  879,
        887,  895,  903,  910,  917,  924,  931,  938,
        944,  951,  957,  963,  969,  975,  980,  986,
        991,  996, 1002, 1007, 1012, 1017, 1021, 1026,
       1031, 1035, 1040, 1044, 1049, 1053, 1057, 1061
    };
    if (x < 1) return 0;
    if (x > 63) x = 63;
    return LN256[x];
}

static void init_lmr_table(void)
{
    int d, m;
    if (lmr_ready) return;
    lmr_ready = 1;
    for (d = 0; d < 64; d++) {
        for (m = 0; m < 64; m++) {
            if (d < 3 || m < 2) {
                LMR_TBL[d][m] = 0;
            } else {
                int32_t prod = (int32_t)ilog256(d) * (int32_t)ilog256(m);
#ifdef HERACLES_TUNE
                int32_t r = (tp_lmr_base + (prod / (tp_lmr_div > 1 ? tp_lmr_div : 1))) >> 8;
#else
                int32_t r = (T_LMRB + (prod / T_LMRD)) >> 8;
#endif
                if (r < 1) r = 1;
                if (r > d - 2) r = d - 2;
                LMR_TBL[d][m] = (uint8_t)r;
            }
        }
    }
}

#ifdef HERACLES_TUNE
static int16_t clamp16(long v, long lo, long hi) { return (int16_t)(v < lo ? lo : v > hi ? hi : v); }

static int tune_applied = 0;

void search_tune_apply(void)
{
    int d;
    tune_applied = 1;
    for (d = 0; d < 7; d++) RFP_MARGIN[d] = clamp16((long)tp_rfp_mul * d, 0, 20000);
    for (d = 0; d < 3; d++) RAZOR_MARGIN[d] = clamp16(tp_razor_base + (long)tp_razor_mul * d, 0, 20000);
    for (d = 0; d < 5; d++) FUT_MARGIN[d] = clamp16(tp_fut_base + (long)tp_fut_mul * d, 0, 20000);
    for (d = 0; d < 4; d++) HIST_PRUNE_LIM[d] = clamp16(-(long)tp_histprune_mul * d, -8001, 0);
    for (d = 0; d < 5; d++) {
        SEE_Q_MARGIN[d] = clamp16(-(long)tp_seeq_mul * d, -5000, 0);
        SEE_C_MARGIN[d] = clamp16(-(long)tp_seec_mul * d, -5000, 0);
        LAZY_PAD[d] = clamp16(tp_lazy_base + (long)tp_lazy_mul * d, 0, 20000);
    }
    LMP_IMP[0] = 3; LMP_NOIMP[0] = 2;
    LMP_IMP[1] = clamp16(tp_lmpi1, 1, 64); LMP_IMP[2] = clamp16(tp_lmpi2, 1, 64);
    LMP_IMP[3] = clamp16(tp_lmpi3, 1, 64); LMP_IMP[4] = clamp16(tp_lmpi4, 1, 64);
    LMP_NOIMP[1] = clamp16(tp_lmpn1, 1, 64); LMP_NOIMP[2] = clamp16(tp_lmpn2, 1, 64);
    LMP_NOIMP[3] = clamp16(tp_lmpn3, 1, 64); LMP_NOIMP[4] = clamp16(tp_lmpn4, 1, 64);
    for (d = 0; d < 16; d++) HIST_BONUS[d] = clamp16((long)tp_hb_mul * d * d, 0, tp_hb_max < 8000 ? tp_hb_max : 8000);
    for (d = 0; d < 32; d++) {
        long r = tp_nmp_base + d / (tp_nmp_div > 0 ? tp_nmp_div : 1);
        NMP_BASE_R[d] = (uint8_t)(r < 1 ? 1 : r > 40 ? 40 : r);
    }
    lmr_ready = 0;
    init_lmr_table();
}

int search_tune_set(const char *name, int value)
{
#define TP(n, d) if (!strcmp(name, #n)) { tp_##n = value; search_tune_apply(); return 1; }
#include "tune_params.h"
#undef TP
#ifdef HERACLES_SWITCHBOARD
    {
        static const struct { const char *name; uint32_t bit; } SW[] = {
            { "SW_SPC", SW_SPC }, { "SW_LMRDS", SW_LMRDS },
            { "SW_ALPHARED1", SW_ALPHARED1 }, { "SW_DRAW", SW_DRAW },
            { "SW_QSMC", SW_QSMC }, { "SW_CORR", SW_CORR }, { "SW_CONTH", SW_CONTH },
            { "SW_SE", SW_SE }, { "SW_R50", SW_R50 }, { "SW_HIND", SW_HIND },
            { "SW_THREAT", SW_THREAT }
        };
        unsigned i;
        for (i = 0; i < sizeof SW / sizeof SW[0]; i++) {
            if (!strcmp(name, SW[i].name)) {
                g_sw = value ? (g_sw | SW[i].bit) : (g_sw & ~SW[i].bit);
                return 1;
            }
        }
    }
#endif
    return 0;
}
#endif

#ifdef HERACLES_SB
/* F2 state (defined with the F2 ports), cleared with the histories, as the
 * original EXP_* tables were in search_clear_state(). */
static void sb_clear(void);
#endif

#ifdef __m68k__
__attribute__((optimize("Os")))
#endif
void search_clear_state(void)
{
#ifdef HERACLES_TUNE
    if (!tune_applied) search_tune_apply();
#endif
    init_lmr_table();
    ply_reset();
    memset(g_ctx.quiet_hist, 0, sizeof(g_ctx.quiet_hist));
    memset(continuation, 0, sizeof continuation);
    memset(g_ctx.cap_hist, 0, sizeof(g_ctx.cap_hist));
    g_ctx.last_move_score = SCORE_NONE;
#ifdef C3
    memset(&correction, 0, sizeof correction);
#ifdef __m68k__
    corr_scale_init();
#endif
#endif
#ifdef HERACLES_SB
    sb_clear();
#endif
}

#ifdef HERACLES_SWITCHBOARD
/* The per-game reset of recursive/control/host.c start_player(), for UCI. */
void search_full_reset(void)
{
    memset(&g_ctx, 0, sizeof(g_ctx));
    search_clear_state();
}
#endif

#ifdef __m68k__
__attribute__((optimize("Os")))
#endif
void search_alloc_time(uint32_t rem_ticks, uint32_t inc_ticks, int moves_to_go,
                       uint32_t fixed_ticks, uint32_t *out_soft, uint32_t *out_hard)
{
    uint32_t soft, hard;

    if (fixed_ticks > 0u) {
        /* Fixed time per move: soft = 125% so 72% predictive cutoff spends ~90% of budget */
        soft = fixed_ticks + (fixed_ticks >> 2);
        hard = fixed_ticks;
        if (soft < 12u) soft = 12u;
        if (hard < 12u) hard = 12u;
    } else if (moves_to_go > 0) {
        /* Cyclic tournament clock (e.g., 40/2): reserve safety margin and divide evenly */
        uint32_t buf = rem_ticks >> 4;
        uint32_t usable;
        if (buf > 120u) buf = 120u;
        usable = (rem_ticks > buf) ? (rem_ticks - buf) : rem_ticks;
        soft = usable / (uint32_t)(moves_to_go + 2) + (inc_ticks * 3u) / 4u;
        hard = soft * 2u;
        if (hard > (usable * 3u) / 5u) hard = (usable * 3u) / 5u;
        if (soft < 12u) soft = 12u;
        if (hard < soft) hard = soft;
    } else {
        /* Sudden death / Fischer clock (e.g., Game/15m) */
        uint32_t max_soft = (rem_ticks * 35u) / 100u;
        uint32_t max_hard = (rem_ticks * 65u) / 100u;
        soft = rem_ticks / 26u + (inc_ticks * 3u) / 4u;
        if (soft > max_soft) soft = max_soft;
        if (soft < 12u) soft = 12u;
        hard = soft * 2u;
        if (hard > max_hard) hard = max_hard;
        if (hard < 18u) hard = 18u;
        if (hard < soft) hard = soft;
    }

    if (out_soft) *out_soft = soft;
    if (out_hard) *out_hard = hard;
}

AB_LINK S_NOINLINE void check_time_slow(void)
{
    if (g_ctx.lim.max_nodes && g_ctx.nodes >= g_ctx.lim.max_nodes) {
        g_ctx.stopped = 1;
        return;
    }
    if (g_ctx.lim.hard_ticks && g_ctx.lim.ticks_fn) {
        uint32_t elapsed = g_ctx.lim.ticks_fn() - g_ctx.start_ticks;
        if (elapsed >= g_ctx.lim.hard_ticks) {
            g_ctx.stopped = 1;
            return;
        }
    }
    if ((g_ctx.nodes & 511u) == 0 && g_ctx.lim.poll_fn && g_ctx.lim.poll_fn()) {
        g_ctx.stopped = 1;
    }
}

/* Every entry charges once. No recursive call is made after a stop.
 * On the Plus, only commit complete blocks of 64. The slow path always
 * sees an exact count; other readers include the pending block. */
#ifdef __m68k__
#define pulse_phase core_area.pulse
static inline __attribute__((always_inline)) int charge_node(void)
{
    __asm__ goto ("subq.b #1,core_area+3528\n\tbeq.w %l[poll]" : : : "cc", "memory" : poll);
    return 0;
poll:
    pulse_phase = 64;
    g_ctx.nodes += 64u;
    check_time_slow();
    return g_ctx.stopped;
}

static inline uint32_t node_count(void) { return g_ctx.nodes + (64u - pulse_phase); }
#else
static inline int charge_node(void)
{
    if ((++g_ctx.nodes & 63u) == 0) check_time_slow();
    return g_ctx.stopped;
}

static inline uint32_t node_count(void) { return g_ctx.nodes; }
#endif

static inline void save_bound(const Board *b, HMove m, Score s, int depth, uint8_t flag, int ply)
{
#ifdef __m68k__
    extern void imprint(const Board *, HMove, Score, uint16_t, uint16_t);
    imprint(b, m, s, (uint16_t)((depth << 8) | flag), (uint16_t)ply);
#else
    tt_store(b->hash, b->hash_hi, m, s, depth, flag, ply);
#endif
}

/* History gravity update using 16-bit MULS.W on 68000 */
#ifdef SOFT_CHECK
static inline void update_history(int16_t *h, int16_t bonus)
{
    int16_t hv = *h;
    int16_t abs_b = (bonus < 0) ? (int16_t)(-bonus) : bonus;
    int32_t val = (int32_t)hv + (int32_t)bonus - (((int32_t)hv * abs_b) >> 13);
    if (val > 8000) val = 8000;
    else if (val < -8000) val = -8000;
    *h = (int16_t)val;
}

#endif
static inline int16_t h_decay(int16_t h, int16_t factor)
{
#ifdef __m68k__
    /* Scratch Dn only. MULS consumes the low word and defines all 32
     * bits. The C result observes only the low word; CCR is dead. */
    __asm__ ("muls.w %1,%0\n\tswap %0" : "+d"(h) : "d"(factor) : "cc");
    return h;
#else
    return (int16_t)(((int32_t)h * factor) >> 16);
#endif
}

static inline void history_cell(int16_t *cell, int16_t bonus, int16_t factor, int reward)
{
    int16_t value = (int16_t)(*cell + bonus - h_decay(*cell, factor));
    if (reward) {
        if (value > 8000) value = 8000;
    } else if (value < -8000) value = -8000;
#ifdef SOFT_CHECK
    int16_t expected = *cell;
    update_history(&expected, bonus);
    if (value != expected) abort();
#endif
    *cell = value;
}

static int is_insufficient_material(const Board *b)
{
    if (b->pwcount[WHITE] || b->pwcount[BLACK]) return 0;
    {
        int total = (int)b->npcount[WHITE] + (int)b->npcount[BLACK];
        if (total == 2) return 1;
        if (total == 3) {
            int c = (b->npcount[WHITE] == 2) ? WHITE : BLACK;
            uint8_t pt = PC_TYPE(b->sq[b->nplist[c][1]]);
            if (pt == PT_KNIGHT || pt == PT_BISHOP) return 1;
        }
    }
    return 0;
}

#include "continuation.h"

static inline int16_t score_tactical(const Board *b, HMove m)
{
    int16_t sc = 0;
    if (MV_IS_CAP(m)) {
        uint8_t att_pc = b->sq[MV_FROM88(m)];
        uint8_t att_pt = PC_TYPE(att_pc);
        uint8_t to88   = MV_TO88(m);
        uint8_t vic_pt = (MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[to88]);
        sc = (int16_t)(((int16_t)vic_pt << 8) - ((int16_t)att_pt << 3));
        sc = (int16_t)(sc + (g_ctx.cap_hist[att_pc][SQ64_TBL[to88]][vic_pt] >> 5));
    }
    if (MV_IS_PROMO(m)) {
        sc = (int16_t)(sc + (int16_t)((int16_t)MV_PROMO_PT(m) << 8));
    }
    return sc;
}


#ifdef __m68k__
int16_t *const n1_history = &g_ctx.cap_hist[0][0][0];
extern int n1_gen(const Board *, HMove *, int);
extern int n1_gen_q(const Board *, HMove *, int, int);
int movegen_tactical(const Board *b, HMove *moves) { return n1_gen(b, moves, -1); }

#else

static inline void first_tactical(const Board *b, HMove *moves, int16_t *scores, int n, HMove skip)
{
    int best = 0;
    int16_t high = -32768;
    for (int j = 0; j < n; ++j) {
        int16_t value = moves[j] == skip ? -30000 : score_tactical(b, moves[j]);
        scores[j] = value;
        if (value > high) {
            high = value;
            best = j;
        }
    }
    if (best) {
        HMove m = moves[best];
        moves[best] = moves[0];
        moves[0] = m;
        scores[best] = scores[0];
        scores[0] = high;
    }
}

#endif

#ifdef __m68k__
extern HMove    pick_best_move_m68k(HMove *moves, int16_t *scores, int n, int start);
extern uint32_t score_quiets_part_m68k(HMove *moves, int16_t *scores, int cnt, const int16_t *hist_us);
/* P2: only the four SearchCtx sites. The public routine remains independent. */
static __inline__ __attribute__((always_inline))
HMove pick_best_move(HMove *moves, int16_t *scores, int n, int start)
{
    HMove * m = moves;
    int16_t r = (int16_t)start;
    int16_t c = (int16_t)n;
    uint32_t w;
    int16_t * s;
    (void)scores;
    __asm__ volatile (
        "sub.w %[r],%[c]\n\t"
        "add.w %[r],%[r]\n\t"
        "adda.w %[r],%[m]\n\t"
        "subq.w #2,%[c]\n\t"
        "bmi.s .P%=keep\n\t"
        "lea -32768(%[m]),%[s]\n\t"
        "move.w (%[s])+,%[r]\n\t"
        "moveq #0,%[w]\n\t"
        ".P%=loop:\n\t"
        "cmp.w (%[s])+,%[r]\n\t"
        "dblt %[c],.P%=loop\n\t"
        "bge.s .P%=done\n\t"
        "move.w -2(%[s]),%[r]\n\t"
        "move.l %[s],%[w]\n\t"
        "dbra %[c],.P%=loop\n\t"
        ".P%=done:\n\t"
        "tst.l %[w]\n\t"
        "bne.s .P%=change\n\t"
        ".P%=keep:\n\t"
        "move.w (%[m]),%[r]\n\t"
        "bra.s .P%=exit\n\t"
        ".P%=change:\n\t"
        "move.l %[w],%[s]\n\t"
        "lea 32766(%[s]),%[s]\n\t"
        "move.w -32768(%[m]),-32768(%[s])\n\t"
        "move.w %[r],-32768(%[m])\n\t"
        "move.w (%[s]),%[r]\n\t"
        "move.w (%[m]),(%[s])\n\t"
        "move.w %[r],(%[m])\n\t"
        ".P%=exit:"
        : [m] "+&a"(m), [r] "+&d"(r), [c] "+&d"(c), [w] "=&d"(w), [s] "=&a"(s)
        : : "cc", "memory");
    return (HMove)r;
}
#define score_quiets_part score_quiets_part_m68k
#else
static inline HMove pick_best_move(HMove *moves, int16_t *scores, int n, int start)
{
    int best_i = start;
    int16_t best_s = scores[start];
    int i;
    HMove tmp_m;
    int16_t tmp_s;

    for (i = start + 1; i < n; i++) {
        if (scores[i] > best_s) {
            best_s = scores[i];
            best_i = i;
        }
    }
    if (best_i != start) {
        tmp_m = moves[start]; moves[start] = moves[best_i]; moves[best_i] = tmp_m;
        tmp_s = scores[start]; scores[start] = scores[best_i]; scores[best_i] = tmp_s;
    }
    return moves[start];
}

static uint32_t score_quiets_part(HMove *moves, int16_t *scores, int cnt, const int16_t *hist_us)
{
    int pos_end = 0;
    int neg_start = cnt;
    int i = 0;
    while (i < neg_start) {
        HMove qm = moves[i];
        int16_t sc = hist_us[(MV_FROM64(qm) << 6) | MV_TO64(qm)];
        if (sc > 0) {
            if (i != pos_end) {
                moves[i] = moves[pos_end];
                moves[pos_end] = qm;
            }
            scores[pos_end++] = sc;
            i++;
        } else if (sc < 0) {
            neg_start--;
            moves[i] = moves[neg_start];
            moves[neg_start] = qm;
            scores[neg_start] = sc;
        } else {
            i++;
        }
    }
    return ((uint32_t)neg_start << 16) | (uint32_t)pos_end;
}
#endif

#ifdef HERACLES_SB
/* ---- F2 ports: review/search-ideas (fcc35c7) EXP_* ideas as runtime switches ----
 * Each helper copies the original's arithmetic. State that 3.2 dropped is
 * rebuilt here: a pawn-structure key (computed per call) and the piece that
 * now stands on each ply's destination square. Host-only; never on the Mac. */
typedef struct {
    HMove   excluded[MAX_PLY];        /* SE: move excluded at this ply */
    int8_t  red[MAX_PLY];             /* HIND: reduction given to the child of this ply */
    uint8_t pc[MAX_PLY];              /* CORR/CONTH: piece on MV_TO88(move_stack[ply]) after it */
#ifdef KEY16
    uint16_t pkey[MAX_PLY + 1];
#else
    uint32_t pkey[MAX_PLY + 1];       /* CORR: sb_pawn_key() of the position at each ply, kept incrementally */
#endif
    int16_t corr_pawn[2][16384];      /* CORR: [stm][pawn key], 1/1024 units, applied >> 4 */
    int16_t corr_cont[2][16384];      /* CORR: [stm][(piece,to) at ply-1 and ply-2] */
    int16_t conth[2][32768];          /* CONTH: [ply-1 / ply-2][hash(prev pc,to ; cur pc,to)] */
} SbCtx;
static SbCtx g_sb;
static int16_t SB_R50F[128];
#ifdef KEY16
typedef uint16_t PawnKey;
#else
typedef uint32_t PawnKey;
#endif
static PawnKey SB_PZ[2][128];
static int sb_ready = 0;

static void sb_init(void)
{
    int h, c, s;
    uint32_t x = 0x9E3779B9u;
    if (sb_ready) return;
    sb_ready = 1;
    for (h = 0; h < 128; h++) SB_R50F[h] = (int16_t)((256 * (200 - (h > 100 ? 100 : h))) / 200);
    for (c = 0; c < 2; c++) {
        for (s = 0; s < 128; s++) {
            x ^= x << 13; x ^= x >> 17; x ^= x << 5;   /* xorshift32 */
            SB_PZ[c][s] = x;
        }
    }
}

static void sb_clear(void)
{
    sb_init();
    memset(&g_sb, 0, sizeof(g_sb));
}

static PawnKey sb_pawn_key(const Board *b)
{
    PawnKey k = 0u;
    int c, i;
    for (c = 0; c < 2; c++)
        for (i = 0; i < (int)b->pwcount[c]; i++)
            k ^= SB_PZ[c][b->pwlist[c][i] & 127u];
    return k;
}

/* sb_pawn_key() after move m, from the key before it (m not yet made). The
 * key is an XOR over (colour, square) values, so updating only the pawns
 * that move, promote or are captured gives exactly the rescanned value. */
static PawnKey sb_pawn_key_after(const Board *b, HMove m, PawnKey k)
{
    uint8_t from = MV_FROM88(m), to = MV_TO88(m);
    int us = b->side;
    if (MV_FLAGS(m) == MF_EP) {
        k ^= SB_PZ[us][from & 127u] ^ SB_PZ[us][to & 127u];
        return k ^ SB_PZ[us ^ 1][(us == WHITE ? to - 16 : to + 16) & 127u];
    }
    if (PC_TYPE(b->sq[to]) == PT_PAWN) k ^= SB_PZ[us ^ 1][to & 127u];
    if (PC_TYPE(b->sq[from]) == PT_PAWN) {
        k ^= SB_PZ[us][from & 127u];
        if (!MV_IS_PROMO(m)) k ^= SB_PZ[us][to & 127u];
    }
    return k;
}

#ifdef SB_CHECK_PKEY
#include <stdlib.h>
#define SB_PKEY(b, ply) (g_sb.pkey[ply] == sb_pawn_key(b) ? g_sb.pkey[ply] : (abort(), 0u))
#else
#define SB_PKEY(b, ply) (g_sb.pkey[ply])
#endif

/* EXP_CORR: pawn + continuation correction history of the static evaluation */
static int corr_cont_idx(int ply)
{
    HMove m1, m2;
    unsigned a, c;
    if (ply < 2) return -1;
    m1 = PLY(ply - 1).move; m2 = PLY(ply - 2).move;
    if (m1 == MV_NONE || m2 == MV_NONE) return -1;
    a = ((unsigned)(g_sb.pc[ply - 1] & 15u) << 6) | MV_TO64(m1);
    c = ((unsigned)(g_sb.pc[ply - 2] & 15u) << 6) | MV_TO64(m2);
    return (int)(((a << 4) ^ c) & 16383u);
}
static Score corr_apply(const Board *b, int ply, Score raw)
{
    int side = b->side, ci = corr_cont_idx(ply);
    int c = g_sb.corr_pawn[side][SB_PKEY(b, ply) & 16383u];
    int v;
    if (ci >= 0) c += g_sb.corr_cont[side][ci];
    if (raw >= SCORE_MATE_IN_MAX || raw <= -SCORE_MATE_IN_MAX) return raw;
    v = (int)raw + (c >> 4);
    if (v > SCORE_MATE_IN_MAX - 1) v = SCORE_MATE_IN_MAX - 1;
    if (v < -SCORE_MATE_IN_MAX + 1) v = -SCORE_MATE_IN_MAX + 1;
    return (Score)v;
}
static void corr_grav(int16_t *e, int bonus)
{
    int ab = bonus < 0 ? -bonus : bonus;
    int32_t v = (int32_t)*e + bonus - (((int32_t)*e * ab) >> 10);
    if (v > 1024) v = 1024; else if (v < -1024) v = -1024;
    *e = (int16_t)v;
}
static void corr_update(const Board *b, int ply, int depth, Score best, Score raw)
{
    int side = b->side, ci = corr_cont_idx(ply);
    int bonus = ((int)best - (int)raw) * depth / 8;
    if (bonus > 256) bonus = 256; else if (bonus < -256) bonus = -256;
    corr_grav(&g_sb.corr_pawn[side][SB_PKEY(b, ply) & 16383u], bonus);
    if (ci >= 0) corr_grav(&g_sb.corr_cont[side][ci], bonus);
}

/* EXP_CONTH: two-ply continuation history summed into the quiet ordering value */
static int ch_prevkey(int ply, int k)
{
    HMove pm;
    if (ply < k) return -1;
    pm = PLY(ply - k).move;
    if (pm == MV_NONE) return -1;
    return (int)((((unsigned)(g_sb.pc[ply - k] & 15u) << 6) | MV_TO64(pm)) << 5);
}
static int ch_idx(int pk, uint8_t pc, HMove m)
{
    return (int)(((unsigned)pk ^ (((unsigned)(pc & 15u) << 6) | MV_TO64(m))) & 32767u);
}
static void ch_update(const Board *b, int k1, int k2, HMove m, int16_t bonus)
{
    /* k1, k2 = ch_prevkey(ply, 1), ch_prevkey(ply, 2), computed once per cutoff */
    uint8_t pc = b->sq[MV_FROM88(m)];
    if (k1 >= 0) update_history(&g_sb.conth[0][ch_idx(k1, pc, m)], bonus);
    if (k2 >= 0) update_history(&g_sb.conth[1][ch_idx(k2, pc, m)], bonus);
}

/* EXP_THREAT: move pieces out of pawn attacks first, and not into them */
static int pawn_attacks_sq(const Board *b, int s, int by)
{
    int t1, t2;
    uint8_t pawn = MAKE_PC(by, PT_PAWN);
    if (by == WHITE) { t1 = s - 15; t2 = s - 17; }
    else             { t1 = s + 15; t2 = s + 17; }
    return (!(t1 & 0x88) && b->sq[t1] == pawn) || (!(t2 & 0x88) && b->sq[t2] == pawn);
}
static int threat_bonus(const Board *b, HMove m)
{
    int from = MV_FROM88(m), to = MV_TO88(m), them = b->side ^ 1, v = 0;
    uint8_t pt = PC_TYPE(b->sq[from]);
    if (pt < PT_KNIGHT || pt > PT_QUEEN) return 0;
    if (pawn_attacks_sq(b, from, them)) v += 4000;
    if (pawn_attacks_sq(b, to, them))   v -= 4000;
    return v;
}

/* score_quiets_part's contract (positives first, zeros, negatives last) on the
 * combined CONTH / THREAT value, as the original score_quiets_ch. */
static uint32_t score_quiets_sb(const Board *b, int ply, HMove *moves, int16_t *scores, int cnt,
                                const int16_t *hist_us)
{
    int pos_end = 0, neg_start = cnt, i = 0;
    /* ch_combined() with its two previous-move keys hoisted out of the loop
     * (they depend only on ply): identical values, fewer 68000 cycles. */
    int k1 = SW_IS(SW_CONTH) ? ch_prevkey(ply, 1) : -1;
    int k2 = SW_IS(SW_CONTH) ? ch_prevkey(ply, 2) : -1;
    while (i < neg_start) {
        HMove qm = moves[i];
        int32_t v = hist_us[(MV_FROM64(qm) << 6) | MV_TO64(qm)];
        int16_t sc;
        if (SW_IS(SW_CONTH)) {
            uint8_t pc = b->sq[MV_FROM88(qm)];
            int32_t c = 2 * (int32_t)(int16_t)v;
            if (k1 >= 0) c += g_sb.conth[0][ch_idx(k1, pc, qm)];
            if (k2 >= 0) c += g_sb.conth[1][ch_idx(k2, pc, qm)];
            v = (int16_t)(c >> 2);
        }
        if (SW_IS(SW_THREAT)) {
            v += threat_bonus(b, qm);
            if (v > 16000) v = 16000; else if (v < -16000) v = -16000;
        }
        sc = (int16_t)v;
        if (sc > 0) {
            if (i != pos_end) { moves[i] = moves[pos_end]; moves[pos_end] = qm; }
            scores[pos_end++] = sc; i++;
        } else if (sc < 0) {
            neg_start--; moves[i] = moves[neg_start]; moves[neg_start] = qm; scores[neg_start] = sc;
        } else {
            i++;
        }
    }
    return ((uint32_t)neg_start << 16) | (uint32_t)pos_end;
}

/* EXP_R50: 50-move damping v - v*r50/200 through a 1/256 table */
static Score r50_damp(const Board *b, Score v)
{
    int hm = b->halfmove;
    if (hm < 4 || v >= SCORE_MATE_IN_MAX || v <= -SCORE_MATE_IN_MAX) return v;
    if (hm > 127) hm = 127;
    return (Score)(((int32_t)v * SB_R50F[hm]) >> 8);
}

/* Static-evaluation adjustments in the original order: R50, then CORR. */
static Score sb_adjust(const Board *b, int ply, Score v)
{
    if (SW_IS(SW_R50)) v = r50_damp(b, v);
    if (SW_IS(SW_CORR)) v = corr_apply(b, ply, v);
    return v;
}
#endif

/* Both entry points share the first four arguments. On the 68000 the
 * two following words alias Q's mode. Only unchecked depth zero (never
 * a root) can skip the large alpha-beta frame. Checked nodes may extend. */
S_NOINLINE Score ab_entry(Board *, Score, Score, int, int16_t, int16_t, int);
S_NOINLINE Score q_entry(Board *, Score, Score, int, int);
#ifdef __m68k__
/* mac/core68k.S: ordinary zero-window nodes go to the core, the rest come back. */
extern Score via_gate(Board *, Score, Score, int, int16_t, int16_t, int);
extern Score q_gate(Board *, Score, Score, int, int);
#else
#define q_gate q_entry
static inline Score via_gate(Board *b, Score a, Score z, int ply, int16_t d, int16_t check, int allow)
{
    if (!d && !check) return q_entry(b, a, z, ply, 0);
    return ab_entry(b, a, z, ply, d, check, allow);
}
#endif

#include "quiet.h"
#ifdef __m68k__
S_NOINLINE uint8_t find_lva(const uint8_t *occ, const Board *b, int sq, int side, uint8_t *out_pt)
{
    int16_t sq16 = (int16_t)sq;
    const uint8_t *atk_row = DELTA_ATK + 128 - sq16;
    uint8_t best_sq = SQ_NONE;
    uint8_t best_pt = 7;

    /* 1. Pawn attackers (cheapest -> immediate return! 0x80 sentinel avoids SQ_OFFBOARD) */
    if (side == WHITE) {
        if (occ[sq16 - 17] == WP) { *out_pt = PT_PAWN; return (uint8_t)(sq16 - 17); }
        if (occ[sq16 - 15] == WP) { *out_pt = PT_PAWN; return (uint8_t)(sq16 - 15); }
    } else {
        if (occ[sq16 + 17] == BP) { *out_pt = PT_PAWN; return (uint8_t)(sq16 + 17); }
        if (occ[sq16 + 15] == BP) { *out_pt = PT_PAWN; return (uint8_t)(sq16 + 15); }
    }

    /* 2. Non-pawns: scan nplist[side], pick smallest piece type */
    {
        const uint8_t *np = b->nplist[side];
        int16_t cnt = (int16_t)b->npcount[side];
        while (--cnt >= 0) {
            int16_t psq = (int16_t)(*np++);
            uint8_t mask = atk_row[psq];
            if (mask) {
                uint8_t pc = occ[psq];
                if (pc != PC_EMPTY && (mask & PC_ATK_BIT[pc])) {
                    uint8_t pt = PC_TYPE(pc);
                    if (pt < best_pt) {
                        if (IS_SLIDER(pt)) {
                            int8_t step = DELTA_STEP[128 + sq16 - psq];
                            int16_t cur = (int16_t)(psq + step);
                            while (cur != sq16) {
                                if (occ[cur] != PC_EMPTY) goto see_blocked;
                                cur = (int16_t)(cur + step);
                            }
                        }
                        best_pt = pt;
                        best_sq = (uint8_t)psq;
                        if (best_pt == PT_KNIGHT) break; /* Can't beat Knight now that pawns checked */
                    }
                }
            }
        see_blocked: ;
        }
    }

    *out_pt = best_pt;
    return best_sq;
}

#endif
#ifndef EARLY_EVASIONS
#define EARLY_EVASIONS 2
#endif
static inline int impossible_evasion(const Board *b, HMove m, int *checker)
{
#if EARLY_EVASIONS
    int king = b->nplist[b->side][0], to = MV_TO88(m);
    if (MV_FROM88(m) == king || MV_FLAGS(m) == MF_EP) return 0;
#if EARLY_EVASIONS == 1
    (void)checker;
    return !(DELTA_ATK[128 + to - king] & (ATK_N | ATK_B | ATK_R));
#else
    if (*checker < 0) {
        uint8_t pt;
        *checker = find_lva(b->sq, b, king, b->side ^ 1, &pt);
    }
    if (*checker == SQ_NONE || to == *checker) return 0;
    if (!IS_SLIDER(PC_TYPE(b->sq[*checker]))) return 1;
    return DELTA_STEP[128 + to - king] != DELTA_STEP[128 + *checker - king] ||
           (*checker > king ? to > *checker : to < *checker);
#endif
#else
    (void)b; (void)m; (void)checker;
    return 0;
#endif
}


#ifdef __m68k__
_Static_assert(MAX_GAME_HIST == 512, "P3 history");
static int __attribute__((noinline)) p3_again(const Board *brd)
{
    return is_repetition_or_fifty(brd);
}
static inline __attribute__((always_inline)) int p3_rep(const Board *brd)
{
    uint16_t h = brd->halfmove, p = brd->ply;
    if ((h < ((uint16_t)4))) {
return 0;
} else {
if ((((uint16_t)100) <= h)) {
return 1;
} else {
if ((((uint16_t)(p - ((uint16_t)4))) < ((uint16_t)512))) {
if ((h <= p)) {
uint16_t first = ((uint16_t)(p - ((uint16_t)4)));
    uint16_t cnt = (uint16_t)(((uint16_t)(((uint16_t)(h - ((uint16_t)2))) >> ((uint16_t)1)))-1);
    uint8_t found;
    const uint16_t *v0 = &brd->hist_hash_hi[first]+0;
    __asm__ volatile (
        ".K%=next:\n\t"
        "cmp.w (%[v0]),%[k0]\n\t"
        "subq.l #4,%[v0]\n\t"
        "dbeq %[cnt],.K%=next\n\t"
        "seq %[found]"
        : [found] "=&d"(found), [cnt] "+&d"(cnt), [v0] "+&a"(v0)
        : [k0] "d"(brd->hash_hi)
        : "cc", "memory");
    return found && p3_again(brd);
} else {
return p3_again(brd);
}
} else {
return p3_again(brd);
}
}
}
}
_Static_assert(MAX_PLY == 64 && SCORE_MATE == 29000 && sizeof(Score) == 2, "P3 limits");
static inline __attribute__((always_inline)) int p3_window(Score *pa, Score *pb, uint16_t d)
{
    uint16_t a = (uint16_t)*pa, b = (uint16_t)*pb;
    if (((((uint16_t)(a + ((uint16_t)1))) == b) && (((uint16_t)(a + ((uint16_t)28937))) < ((uint16_t)57873)))) {
return 0;
} else {
Score lo = (Score)(d-29000), hi = (Score)(28999-d);
    if (*pa < lo) *pa = lo;
    if (*pb > hi) *pb = hi;
    return *pa >= *pb;
}
}
#else
#define p3_rep is_repetition_or_fifty
#endif
/* Modes 1 and 2 are make_move_search's legal / gives-check results. */
Score q_entry(Board *b, Score alpha, Score beta, int PLY_PARAM, int mode)
{
    PLY_LOCAL
    int checker = -1;
    sint q_in_chk = mode == 2;
    Score stand_pat = -SCORE_INF, best = -SCORE_INF, sc;
    Score orig_alpha = alpha;
    TTEntry *tte;
    HMove tt_move = MV_NONE;
    HMove best_move = MV_NONE;
    HMove *moves;
    int16_t *scores;
    sint n, i, legal = 0;
    Undo u;
#ifdef HERACLES_SB
    sint q_tt_done = 0;   /* EXP_QSMC: the TT move was searched before the loop */
#endif

    if (!mode) {
        /* Preserve AB's first poll, early returns and mate clamp. The Q
         * window starts AFTER the clamp, and Q still has its own poll. */
        if (charge_node()) return 0;
        if (p3_rep(b) || is_insufficient_material(b)) return RC_DRAW_SCORE;
#ifdef __m68k__
        if (p3_window(&alpha, &beta, ply)) return alpha;
#else
        Score mate_lo = (Score)(-SCORE_MATE + ply);
        Score mate_hi = (Score)(SCORE_MATE - ply - 1);
        if (alpha < mate_lo) alpha = mate_lo;
        if (beta > mate_hi) beta = mate_hi;
        if (alpha >= beta) return alpha;
#endif
        if (ply >= MAX_PLY - 1) return eval_position(b);
        orig_alpha = alpha;
    }
    if (charge_node()) return 0;

    if (ply >= MAX_PLY - 1) return eval_position(b);

    tte = tt_probe(b->hash, b->hash_hi);
    if (tte) {
        Score ts = tt_score_to_search(tte->score, ply);
        uint8_t fl = TT_FLAG(tte);
        tt_move = tte->move;
        if (fl == TT_EXACT) return ts;
        if (fl == TT_LOWER && ts >= beta) return ts;
        if (fl == TT_UPPER && ts <= alpha) return ts;
    }

    moves  = g_ctx.mv_buf[ply];
    scores = g_ctx.sc_buf[ply];

    if (q_in_chk) {
        if (p3_rep(b)) return 0;
        n = movegen_all(b, moves);
        if (n == 0) return (Score)(-SCORE_MATE + ply);
        if (n > 1) {
            uint8_t us = b->side;
            for (i = 0; i < n; i++) {
                HMove m = moves[i];
                if (m == tt_move) scores[i] = 30000;
                else if (MV_IS_TACTICAL(m)) scores[i] = (int16_t)(16000 + score_tactical(b, m));
                else scores[i] = HISTORY(us, m);
            }
        }
    } else {
#if defined(C3) && C3 != 3
        stand_pat = corr_stand(b, ply, alpha, beta);
#else
        stand_pat = quiet_stand(b, alpha, beta, ply, mode);
#endif
#ifdef HERACLES_SB
        stand_pat = sb_adjust(b, ply, stand_pat);   /* EXP_R50, EXP_CORR */
#endif
        if (stand_pat >= beta) return stand_pat;
        if (stand_pat > alpha) alpha = stand_pat;
        best = stand_pat;

        /* Fast path: try tactical TT move BEFORE generating all captures! */
        if (tt_move != MV_NONE && MV_IS_TACTICAL(tt_move) && is_pseudo_legal(b, tt_move)) {
            sint ok_tt = 1;
            if (!MV_IS_PROMO(tt_move)) {
                uint8_t vic_pt = (MV_FLAGS(tt_move) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(tt_move)]);
                if (stand_pat + PIECE_VAL_MG[vic_pt] + Q_DELTA < alpha) {
                    ok_tt = 0;
                } else {
                    uint8_t att_pt = PC_TYPE(b->sq[MV_FROM88(tt_move)]);
                    if (vic_pt < att_pt && !p8_call_see_ge(b, tt_move, 0)) ok_tt = 0;
                }
            }
            if (ok_tt) {
#ifdef HERACLES_SB
                PawnKey sb_ck = SW_IS(SW_CORR) ? sb_pawn_key_after(b, tt_move, g_sb.pkey[ply]) : 0u;
#endif
                sint mk = p8_call_make_move_search(b, tt_move, &u, 0);
                if (mk) {
#if defined(C3) && C3 != 3
                    corr_push(b, ply);
#endif
#ifdef HERACLES_SB
                    q_tt_done = 1;
                    if (SW_IS(SW_CORR)) g_sb.pkey[ply + 1] = sb_ck;
                    if (SW_IS(SW_QSMC) || SW_IS(SW_CORR)) {
                        PLY(ply).move = tt_move;
                        g_sb.pc[ply] = b->sq[MV_TO88(tt_move)];
                    }
#endif
                    sc = (Score)(-q_gate(b, (Score)(-beta), (Score)(-alpha), ply + 1, mk));
                    p8_call_unmake_move(b, &u);
                    if (g_ctx.stopped) return 0;
                    if (sc > best) {
                        best = sc;
                        best_move = tt_move;
                        if (sc > alpha) {
                            alpha = sc;
                            if (alpha >= beta) {
                                save_bound(b, best_move, best, 0, TT_LOWER, ply);
                                return best;
                            }
                        }
                    }
                }
            }
        }

        {
            /* Determine minimum victim piece type that could possibly beat alpha (delta filter!) */
            int16_t need = (int16_t)(alpha - stand_pat - Q_DELTA);
            sint min_vic = PT_PAWN;
            if (need > PIECE_VAL_MG[PT_QUEEN])      min_vic = PT_KING;  /* promos only! */
            else if (need > PIECE_VAL_MG[PT_ROOK])  min_vic = PT_QUEEN;
            else if (need > PIECE_VAL_MG[PT_BISHOP]) min_vic = PT_ROOK;
            else if (need > PIECE_VAL_MG[PT_PAWN])  min_vic = PT_KNIGHT;

            n = movegen_tactical_q(b, moves, min_vic);
        }
        if (n == 0) return best;

        if (n > 1) {
            for (i = 0; i < n; i++) {
                scores[i] = (moves[i] == tt_move) ? -30000 : score_tactical(b, moves[i]);
            }
        }
    }

    for (i = 0; i < n; i++) {
        HMove m = (n > 1) ? pick_best_move(moves, scores, n, i) : moves[0];
        if (!q_in_chk && m == tt_move) continue;

        if (!q_in_chk && !MV_IS_PROMO(m)) {
            uint8_t vic_pt = (MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)]);
            if (stand_pat + PIECE_VAL_MG[vic_pt] + Q_DELTA < alpha) continue;
            {
                uint8_t att_pt = PC_TYPE(b->sq[MV_FROM88(m)]);
                if (vic_pt < att_pt && !p8_call_see_ge(b, m, 0)) continue;
            }
        }

        {
#ifdef HERACLES_SB
            PawnKey sb_ck = SW_IS(SW_CORR) ? sb_pawn_key_after(b, m, g_sb.pkey[ply]) : 0u;
#endif
            if (q_in_chk && impossible_evasion(b, m, &checker)) continue;
            sint mk = p8_call_make_move_search(b, m, &u, q_in_chk);
            if (!mk) continue;
            legal++;
#if defined(C3) && C3 != 3
            corr_push(b, ply);
#endif
#ifdef HERACLES_SB
            if (SW_IS(SW_CORR)) g_sb.pkey[ply + 1] = sb_ck;
            /* EXP_QSMC: after two moves, only recaptures and checks */
            if (SW_IS(SW_QSMC) && !q_in_chk && legal + q_tt_done > 2 && mk != 2 &&
                best > -SCORE_MATE_IN_MAX &&
                (ply == 0 || MV_TO64(m) != MV_TO64(PLY(ply - 1).move))) {
                p8_call_unmake_move(b, &u);
                continue;
            }
            if (SW_IS(SW_QSMC) || SW_IS(SW_CORR)) {
                PLY(ply).move = m;
                g_sb.pc[ply] = b->sq[MV_TO88(m)];
            }
#endif
            sc = (Score)(-q_gate(b, (Score)(-beta), (Score)(-alpha), ply + 1, mk));
        }
        p8_call_unmake_move(b, &u);

        if (g_ctx.stopped) return 0;
        if (sc > best) {
            best = sc;
            best_move = m;
            if (sc > alpha) {
                alpha = sc;
                if (alpha >= beta) {
                    save_bound(b, best_move, best, 0, TT_LOWER, ply);
                    return best;
                }
            }
        }
    }

    if (q_in_chk && legal == 0) {
        return (Score)(-SCORE_MATE + ply);
    }

    if (best > orig_alpha) {
        save_bound(b, best_move, best, 0, TT_EXACT, ply);
    }
    return best;
}

/* Staged MovePicker helper for alphabeta */
enum {
    STG_TT = 0,
    STG_GEN_TACT,
    STG_GOOD_TACT,
    STG_KILLER,
    STG_COUNTERMOVE,
    STG_GEN_QUIET,
    STG_QUIET,
    STG_BAD_TACT,
    STG_DONE
};

#if !(defined(AB_ASM) && defined(__m68k__))
Score ab_entry(Board *b, Score alpha, Score beta, int PLY_PARAM, int16_t depth, int16_t in_chk, int allow_null)
{
    PLY_LOCAL
    int checker = -1;
    sint pv_node = (beta - alpha > 1);
    sint improving;
    Score orig_alpha = alpha;
    Score static_eval, eval;
#ifdef C3
    Score raw_eval = SCORE_NONE;
#endif
    TTEntry *tte;
    HMove tt_move = MV_NONE;
    HMove best_move = MV_NONE;
    HMove k0 = MV_NONE, cm = MV_NONE;
    Score best_score = -SCORE_INF;
    HMove *moves = g_ctx.mv_buf[ply];
    int16_t *scores = g_ctx.sc_buf[ply];
    HMove bad_caps[32];
    sint n_bad = 0, bad_i = 0;
    HMove quiets_tried[64];
    sint n_quiets = 0;
    HMove tacts_tried[32];
    uint8_t tacts_att[32];
    uint8_t tacts_vic[32];
    sint n_tacts = 0;
#if defined(__m68k__) || defined(P6_NATIVE)
    void *stage = &&P6_STG_TT;
    sint idx = 0, cnt = 0;
    sint q_pos_end = 0, q_neg_start = 0, q_spec_end = 0;
#else
    sint stage = STG_TT;
    sint idx = 0, cnt = 0;
    sint q_pos_end = 0, q_neg_start = 0, q_spec_end = 0;
#endif
    sint legal = 0;
#if !defined(__m68k__) && !defined(P6_NATIVE)
    sint skip_quiets = 0;
#endif
    sint r1_all = 0;            /* every ordinary quiet move is futile */
    Score r1_best = -SCORE_INF;
    Undo u;
    HMove excl = (uint32_t)allow_null >> 16;
    int8_t cut = PLY(ply).cut;
    int16_t se_ext = 0;
#ifdef HERACLES_SB
    HMove excl = SW_IS(SW_SE) ? g_sb.excluded[ply] : MV_NONE;   /* EXP_SE */
    sint se_ext = 0;
    Score raw_eval = SCORE_NONE;                                 /* EXP_CORR */
#endif

    if (charge_node()) return 0;

    if (ply > 0) {
        if (p3_rep(b) || is_insufficient_material(b)) return RC_DRAW_SCORE;
        {
#ifdef __m68k__
            if (p3_window(&alpha, &beta, ply)) return alpha;
#else
            Score mate_lo = (Score)(-SCORE_MATE + ply);
            Score mate_hi = (Score)(SCORE_MATE - ply - 1);
            if (alpha < mate_lo) alpha = mate_lo;
            if (beta > mate_hi) beta = mate_hi;
            if (alpha >= beta) return alpha;
#endif
        }
    }

    if (ply >= MAX_PLY - 1) return eval_position(b);

    if (in_chk && ply < g_ctx.root_depth * 2) depth++;

    if (depth <= 0) {
        return q_entry(b, alpha, beta, ply, in_chk + 1);
    }

    if (ply + 1 < MAX_PLY) {
        PLY(ply + 1).killer = MV_NONE;
    }

    tte = tt_probe(b->hash, b->hash_hi);
    if (tte) {
#ifdef HERACLES_SB
        tt_move = (excl != MV_NONE) ? MV_NONE : tte->move;
        if (ply > 0 && !pv_node && excl == MV_NONE && tte->depth >= depth) {
#else
        tt_move = excl ? MV_NONE : tte->move;
        if (!excl && ply > 0 && !pv_node && tte->depth >= depth) {
#endif
            Score ts = tt_score_to_search(tte->score, ply);
            uint8_t fl = TT_FLAG(tte);
            if (fl == TT_EXACT) return ts;
            if (fl == TT_LOWER && ts >= beta) return ts;
            if (fl == TT_UPPER && ts <= alpha) return ts;
        }
    }

    if (in_chk) {
        static_eval = SCORE_NONE;
        eval = SCORE_NONE;
        PLY(ply).ev = EV_NONE;
        improving = 0;
    } else {
        sint was_lazy = 0;
        if (!pv_node && depth <= 4 && b->phase > 4) {
            int16_t mat_stm = (b->side == WHITE) ? b->mat : (int16_t)(-b->mat);
            int16_t pad = LAZY_PAD[depth];
            if (mat_stm >= beta + pad || mat_stm <= alpha - pad) {
                static_eval = (Score)mat_stm;
                was_lazy = 1;
            }
        }
        if (!was_lazy) {
            static_eval = eval_position(b);
#ifdef C3
            raw_eval = static_eval;
            static_eval = corr_read(b, ply, raw_eval);
#endif
#ifdef HERACLES_SB
            if (SW_IS(SW_R50)) static_eval = r50_damp(b, static_eval);     /* EXP_R50 */
            raw_eval = static_eval;
            if (SW_IS(SW_CORR)) static_eval = corr_apply(b, ply, static_eval);  /* EXP_CORR */
#endif
            PLY(ply).ev = static_eval;
            improving = static_eval > PLY(ply - 2).ev;
        } else {
            PLY(ply).ev = EV_NONE;
            improving = 0;
        }
        eval = static_eval;
        if (tte) {
            Score ts = tt_score_to_search(tte->score, ply);
            uint8_t fl = TT_FLAG(tte);
            if (fl == TT_EXACT || (fl == TT_LOWER && ts > eval) || (fl == TT_UPPER && ts < eval)) {
                eval = ts;
            }
        }
    }

#ifdef HERACLES_SB
    /* EXP_HIND: hindsight depth from the parent's reduction and the eval swing */
    if (SW_IS(SW_HIND) && !pv_node && !in_chk && excl == MV_NONE && ply > 0 &&
        PLY(ply).ev != EV_NONE && PLY(ply - 1).ev != EV_NONE) {
        int pr = g_sb.red[ply - 1];
        int diff = (int)PLY(ply).ev + (int)PLY(ply - 1).ev;
        if (pr >= 3 && diff <= 0) depth++;
        else if (pr >= 1 && depth >= 2 && diff > 100) depth--;
    }
#endif
    /* Whole-node pruning (ZERO MULS on 68000!) */
#ifdef HERACLES_SB
    if (!pv_node && !in_chk && excl == MV_NONE) {
#else
    if (!pv_node && !in_chk && !excl) {
#endif
        if (depth <= 6 && beta < SCORE_MATE_IN_MAX && beta > -SCORE_MATE_IN_MAX) {
            int16_t rfp_margin = (int16_t)(RFP_MARGIN[depth] - (improving ? RFP_IMP_BONUS : 0));
            if (eval - rfp_margin >= beta) {
                return eval;
            }
        }

        if (depth <= 2 && alpha > -SCORE_MATE_IN_MAX && eval + RAZOR_MARGIN[depth] <= alpha) {
            Score qsc = q_entry(b, alpha, beta, ply, 1);
            if (g_ctx.stopped) return 0;
            if (qsc <= alpha) return qsc;
        }

        if (allow_null && depth >= 3 && eval >= beta + T_NMPG && has_non_pawn_material(b, b->side)) {
            sint extra = ((int32_t)(eval - beta) * T_NMPX) >> 10;
            sint R;
            sint nd;
            Score nsc;
            if (extra > NMP_EXTRA_CAP) extra = NMP_EXTRA_CAP;
            R = (int)NMP_BASE_R[depth < 32 ? depth : 31] + extra;
            nd = depth - 1 - R;
            if (nd < 0) nd = 0;

            PLY(ply).move = MV_NONE;
#ifdef C3
            PLY(ply).dest = 0;
#endif
#ifdef HERACLES_SB
            g_sb.red[ply] = 0;
            g_sb.pkey[ply + 1] = g_sb.pkey[ply];
#endif
            make_null_move(b, &u);
            PLY(ply + 1).cut = 0;
            nsc = (Score)(-via_gate(b, (Score)(-beta), (Score)(-beta + 1), ply + 1, nd, 0, 0));
            unmake_null_move(b, &u);

            if (g_ctx.stopped) return 0;
            if (nsc >= beta) {
                if (nsc >= SCORE_MATE_IN_MAX) nsc = beta;
                return nsc;
            }
        }
    }

#if defined(RC_SPC) || defined(HERACLES_SB)
    /* Re-check of EXP_SPC (small ProbCut via a shallower TT lower bound).
     * Switchboard: never inside an EXP_SE excluded search (no-op unless SE is on). */
    if (RC_SPC_ON && tte && !pv_node && (TT_FLAG(tte) == TT_LOWER || TT_FLAG(tte) == TT_EXACT) && tte->depth >= depth - 4 &&
#ifdef HERACLES_SB
        excl == MV_NONE &&
#endif
        beta > -SCORE_MATE_IN_MAX && beta < SCORE_MATE_IN_MAX - 400) {
        Score ts = tt_score_to_search(tte->score, ply);
        if (ts < SCORE_MATE_IN_MAX && ts >= beta + 200) return (Score)(beta + 200);
    }
#endif
    /* IIR */
#ifdef HERACLES_SB
    if (depth >= 4 && tt_move == MV_NONE && excl == MV_NONE) {
#else
    if (depth >= 4 && tt_move == MV_NONE && !excl) {
#endif
        depth--;
    }
    /* EXP_SE: singular extension, multi-cut and negative extension of the TT move */
    if (depth >= 6 && tt_move != MV_NONE && ply > 0 &&
        (TT_FLAG(tte) == TT_LOWER || TT_FLAG(tte) == TT_EXACT) && tte->depth >= depth - 3 &&
        ply < g_ctx.root_depth * 2) {
        Score ts = tt_score_to_search(tte->score, ply);
        if (ts < SCORE_MATE_IN_MAX && ts > -SCORE_MATE_IN_MAX && is_pseudo_legal(b, tt_move)) {
            Score sbeta = (Score)(ts - 2 * depth);
            Score v;
            v = via_gate(b, (Score)(sbeta - 1), sbeta, ply, (int16_t)((depth - 1) / 2),
                         in_chk, (int)((uint32_t)tt_move << 16));
            if (g_ctx.stopped) return 0;
            if (v < sbeta) se_ext = (!pv_node && v < sbeta - 20) ? 2 : 1;
            else if (sbeta >= beta) return sbeta;           /* multi-cut */
            else if (ts >= beta) se_ext = -2;               /* negative extension */
        }
    }

    k0 = PLY(ply).killer;
    if (ply > 0 && PLY(ply - 1).move != MV_NONE) {
        HMove pm = PLY(ply - 1).move;
        cm = (HMove)COUNTER(b->side ^ 1u, pm);
    }

    if (!pv_node && !in_chk && depth >= 1 && depth <= 7 &&
        static_eval + R1_MARGIN[depth - 1] <= alpha) {
        r1_all = 1;
        r1_best = R1_VALUE(depth - 1);
    }
/* Once, when the quiet moves are over: what the skipped ones are worth. */
#define R1_END() do { \
        if (r1_best > best_score && legal > 0 && best_score > -SCORE_MATE_IN_MAX) best_score = r1_best; \
        r1_best = -SCORE_INF; } while (0)
    /* Staged move loop */
    for (;;) {
        HMove m = MV_NONE;
#if defined(__m68k__) || defined(P6_NATIVE)
        int16_t m_hist = 0;
#else
        sint is_bad_cap = 0;
        int16_t m_hist = 0;
        sint have_hist = 0;
#endif

        /* Pick next move from current stage */
#if defined(__m68k__) || defined(P6_NATIVE)
        while (m == MV_NONE) {
            goto *stage;
        P6_STG_TT: {
                stage = &&P6_STG_GEN_TACT;
                if (tt_move != MV_NONE && is_pseudo_legal(b, tt_move)) {
                    m = tt_move;
                }
            }
            continue;
        P6_STG_GEN_TACT: {
#ifdef __m68k__
                cnt = n1_gen(b, moves, 2);
#else
                cnt = movegen_tactical(b, moves);
                if (cnt) first_tactical(b, moves, scores, cnt, MV_NONE);
#endif
                idx = 0;
                stage = &&P6_STG_GOOD_TACT;
            }
            continue;
        P6_STG_GOOD_TACT: {
                if (idx >= cnt) {
                    stage = &&P6_STG_KILLER;
                } else {
                    HMove cand = idx ? pick_best_move(moves, scores, cnt, idx) : moves[0];
                    ++idx;
                    if (cand == tt_move) continue;
                    /* Lazy SEE: only check when victim < attacker and not promotion */
                    if (!MV_IS_PROMO(cand)) {
                        uint8_t att_pt = PC_TYPE(b->sq[MV_FROM88(cand)]);
                        uint8_t vic_pt = (MV_FLAGS(cand) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(cand)]);
                        if (vic_pt < att_pt && !p8_call_see_ge(b, cand, 0)) {
                            if (n_bad < 32) bad_caps[n_bad++] = cand;
                            continue;
                        }
                    }
                    m = cand;
                }
            }
            continue;
        P6_STG_KILLER: {
                stage = &&P6_STG_COUNTERMOVE;
                if (k0 != MV_NONE && k0 != tt_move &&
                    !MV_IS_TACTICAL(k0) && is_pseudo_legal(b, k0)) {
                    m = k0;
                }
            }
            continue;
        P6_STG_COUNTERMOVE: {
                stage = &&P6_STG_GEN_QUIET;
                if (cm != MV_NONE && cm != tt_move && cm != k0 &&
                    !MV_IS_TACTICAL(cm) && is_pseudo_legal(b, cm)) {
                    m = cm;
                }
            }
            continue;
        P6_STG_GEN_QUIET: {
                sint prune_quiets = 0;
                if (!pv_node && !in_chk && legal > 0 &&
                    depth <= 4 && best_score > -SCORE_MATE_IN_MAX) {
                    sint lmp_lim = improving ? (int)LMP_IMP[depth] : (int)LMP_NOIMP[depth];
                    if (n_quiets >= lmp_lim) prune_quiets = 1;
                }
                if (r1_all && legal > 0 && best_score > -SCORE_MATE_IN_MAX) prune_quiets = 1;
                if (prune_quiets) {
                    /* Fast path: skip movegen_quiet unless a 7th-rank pawn push may exist */
                    uint8_t us_c = b->side;
                    uint8_t rank6 = (us_c == WHITE) ? 0x50u : 0x20u;
                    sint pi, has_r6 = 0;
                    for (pi = 0; pi < (int)b->pwcount[us_c]; pi++) {
                        if ((b->pwlist[us_c][pi] & 0x70u) == rank6) { has_r6 = 1; break; }
                    }
                    if (!has_r6) {
                        stage = &&P6_STG_BAD_TACT;
                    } else {
                        sint ti, n_sp = 0;
                        cnt = movegen_quiet(b, moves);
                        for (ti = 0; ti < cnt; ti++) {
                            HMove qm = moves[ti];
                            uint8_t f88 = MV_FROM88(qm);
                            uint8_t t88 = MV_TO88(qm);
                            if (PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u)) {
                                moves[n_sp] = qm;
                                scores[n_sp++] = 10000;
                            }
                        }
                        cnt = n_sp;
                        q_spec_end = n_sp;
                        q_pos_end = n_sp;
                        q_neg_start = n_sp;
                        idx = 0;
                        stage = (cnt > 0) ? &&P6_STG_QUIET : &&P6_STG_BAD_TACT;
                    }
                } else {
                    uint8_t us = b->side;
                    q_spec_end = 0;
                    cnt = movegen_quiet(b, moves);
                    if (cnt > 0) {
                        uint8_t rank6 = (us == WHITE) ? 0x50u : 0x20u;
                        sint pi, has_r6 = 0;
                        for (pi = 0; pi < (int)b->pwcount[us]; pi++) {
                            if ((b->pwlist[us][pi] & 0x70u) == rank6) { has_r6 = 1; break; }
                        }
                        if (has_r6) {
                            /* Pull special quiets (7th-rank pushes) to [0..q_spec_end-1] BEFORE DNF partition! */
                            sint ti;
                            for (ti = 0; ti < cnt; ti++) {
                                HMove qm = moves[ti];
                                uint8_t f88 = MV_FROM88(qm);
                                uint8_t t88 = MV_TO88(qm);
                                if (PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u)) {
                                    moves[ti] = moves[q_spec_end];
                                    moves[q_spec_end] = qm;
                                    scores[q_spec_end++] = 10000;
                                }
                            }
                        }
                        if (cnt > q_spec_end) {
#ifdef HERACLES_SB
                            /* EXP_CONTH / EXP_THREAT: combined ordering value */
                            uint32_t part = (SW_IS(SW_CONTH) || SW_IS(SW_THREAT))
                                ? score_quiets_sb(b, ply, moves + q_spec_end, scores + q_spec_end,
                                                  cnt - q_spec_end, &g_ctx.quiet_hist[us << 3])
                                : score_quiets_part(moves + q_spec_end, scores + q_spec_end,
                                                    cnt - q_spec_end, &g_ctx.quiet_hist[us << 3]);
#else
                            uint32_t part = order_quiets(b, ply, moves + q_spec_end, scores + q_spec_end,
                                                              cnt - q_spec_end, &g_ctx.quiet_hist[us << 3]);
#endif
                            q_pos_end   = q_spec_end + (int)(part & 0xFFFFu);
                            q_neg_start = q_spec_end + (int)(part >> 16);
                        } else {
                            q_pos_end   = q_spec_end;
                            q_neg_start = q_spec_end;
                        }
                    } else {
                        q_pos_end = 0;
                        q_neg_start = 0;
                    }
                    idx = 0;
                    stage = &&P6_STG_QUIET;
                }
            }
            continue;
        P6_STG_QUIET: {
                if (idx >= cnt) {
                    stage = &&P6_STG_BAD_TACT;
                } else {
                    HMove cand;
                    if (idx < q_pos_end) {
                        cand = pick_best_move(moves, scores, q_pos_end, idx);
                        m_hist = scores[idx++];
                    } else if (idx < q_neg_start) {
                        cand = moves[idx++];
                        m_hist = 0;
                    } else {
                        cand = pick_best_move(moves, scores, cnt, idx);
                        m_hist = scores[idx++];
                    }
                    if (cand == tt_move || cand == k0 || cand == cm) continue;
                    m = cand;
                }
            }
            continue;
        P6_STG_BAD_TACT: {
                R1_END();
                if (bad_i >= n_bad) {
                    stage = &&P6_STG_DONE;
                    break;
                }
                m = bad_caps[bad_i++];
            }
            continue;
        P6_STG_DONE:
            break;
        }

#else
        while (m == MV_NONE) {
            if (stage == STG_TT) {
                stage = STG_GEN_TACT;
                if (tt_move != MV_NONE && is_pseudo_legal(b, tt_move)) {
                    m = tt_move;
                }
            } else if (stage == STG_GEN_TACT) {
#ifdef __m68k__
                cnt = n1_gen(b, moves, 2);
#else
                cnt = movegen_tactical(b, moves);
                if (cnt) first_tactical(b, moves, scores, cnt, MV_NONE);
#endif
                idx = 0;
                stage = STG_GOOD_TACT;
            } else if (stage == STG_GOOD_TACT) {
                if (idx >= cnt) {
                    stage = STG_KILLER;
                } else {
                    HMove cand = idx ? pick_best_move(moves, scores, cnt, idx) : moves[0];
                    ++idx;
                    if (cand == tt_move) continue;
                    /* Lazy SEE: only check when victim < attacker and not promotion */
                    if (!MV_IS_PROMO(cand)) {
                        uint8_t att_pt = PC_TYPE(b->sq[MV_FROM88(cand)]);
                        uint8_t vic_pt = (MV_FLAGS(cand) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(cand)]);
                        if (vic_pt < att_pt && !p8_call_see_ge(b, cand, 0)) {
                            if (n_bad < 32) bad_caps[n_bad++] = cand;
                            continue;
                        }
                    }
                    m = cand;
                }
            } else if (stage == STG_KILLER) {
                stage = STG_COUNTERMOVE;
                if (!skip_quiets && k0 != MV_NONE && k0 != tt_move &&
                    !MV_IS_TACTICAL(k0) && is_pseudo_legal(b, k0)) {
                    m = k0;
                }
            } else if (stage == STG_COUNTERMOVE) {
                stage = STG_GEN_QUIET;
                if (!skip_quiets && cm != MV_NONE && cm != tt_move && cm != k0 &&
                    !MV_IS_TACTICAL(cm) && is_pseudo_legal(b, cm)) {
                    m = cm;
                }
            } else if (stage == STG_GEN_QUIET) {
                sint prune_quiets = 0;
                if (!skip_quiets && !pv_node && !in_chk && legal > 0 &&
                    depth <= 4 && best_score > -SCORE_MATE_IN_MAX) {
                    sint lmp_lim = improving ? (int)LMP_IMP[depth] : (int)LMP_NOIMP[depth];
                    if (n_quiets >= lmp_lim) prune_quiets = 1;
                }
                if (r1_all && legal > 0 && best_score > -SCORE_MATE_IN_MAX) prune_quiets = 1;
                if (skip_quiets) {
                    stage = STG_BAD_TACT;
                } else if (prune_quiets) {
                    /* Fast path: skip movegen_quiet unless a 7th-rank pawn push may exist */
                    uint8_t us_c = b->side;
                    uint8_t rank6 = (us_c == WHITE) ? 0x50u : 0x20u;
                    sint pi, has_r6 = 0;
                    for (pi = 0; pi < (int)b->pwcount[us_c]; pi++) {
                        if ((b->pwlist[us_c][pi] & 0x70u) == rank6) { has_r6 = 1; break; }
                    }
                    if (!has_r6) {
                        skip_quiets = 1;
                        stage = STG_BAD_TACT;
                    } else {
                        sint ti, n_sp = 0;
                        cnt = movegen_quiet(b, moves);
                        for (ti = 0; ti < cnt; ti++) {
                            HMove qm = moves[ti];
                            uint8_t f88 = MV_FROM88(qm);
                            uint8_t t88 = MV_TO88(qm);
                            if (PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u)) {
                                moves[n_sp] = qm;
                                scores[n_sp++] = 10000;
                            }
                        }
                        cnt = n_sp;
                        q_spec_end = n_sp;
                        q_pos_end = n_sp;
                        q_neg_start = n_sp;
                        idx = 0;
                        stage = (cnt > 0) ? STG_QUIET : STG_BAD_TACT;
                    }
                } else {
                    uint8_t us = b->side;
                    q_spec_end = 0;
                    cnt = movegen_quiet(b, moves);
                    if (cnt > 0) {
                        uint8_t rank6 = (us == WHITE) ? 0x50u : 0x20u;
                        sint pi, has_r6 = 0;
                        for (pi = 0; pi < (int)b->pwcount[us]; pi++) {
                            if ((b->pwlist[us][pi] & 0x70u) == rank6) { has_r6 = 1; break; }
                        }
                        if (has_r6) {
                            /* Pull special quiets (7th-rank pushes) to [0..q_spec_end-1] BEFORE DNF partition! */
                            sint ti;
                            for (ti = 0; ti < cnt; ti++) {
                                HMove qm = moves[ti];
                                uint8_t f88 = MV_FROM88(qm);
                                uint8_t t88 = MV_TO88(qm);
                                if (PC_TYPE(b->sq[f88]) == PT_PAWN && ((t88 & 0x70u) == 0x60u || (t88 & 0x70u) == 0x10u)) {
                                    moves[ti] = moves[q_spec_end];
                                    moves[q_spec_end] = qm;
                                    scores[q_spec_end++] = 10000;
                                }
                            }
                        }
                        if (cnt > q_spec_end) {
#ifdef HERACLES_SB
                            /* EXP_CONTH / EXP_THREAT: combined ordering value */
                            uint32_t part = (SW_IS(SW_CONTH) || SW_IS(SW_THREAT))
                                ? score_quiets_sb(b, ply, moves + q_spec_end, scores + q_spec_end,
                                                  cnt - q_spec_end, &g_ctx.quiet_hist[us << 3])
                                : score_quiets_part(moves + q_spec_end, scores + q_spec_end,
                                                    cnt - q_spec_end, &g_ctx.quiet_hist[us << 3]);
#else
                            uint32_t part = order_quiets(b, ply, moves + q_spec_end, scores + q_spec_end,
                                                              cnt - q_spec_end, &g_ctx.quiet_hist[us << 3]);
#endif
                            q_pos_end   = q_spec_end + (int)(part & 0xFFFFu);
                            q_neg_start = q_spec_end + (int)(part >> 16);
                        } else {
                            q_pos_end   = q_spec_end;
                            q_neg_start = q_spec_end;
                        }
                    } else {
                        q_pos_end = 0;
                        q_neg_start = 0;
                    }
                    idx = 0;
                    stage = STG_QUIET;
                }
            } else if (stage == STG_QUIET) {
                if (idx >= cnt || skip_quiets) {
                    stage = STG_BAD_TACT;
                } else {
                    HMove cand;
                    if (idx < q_pos_end) {
                        cand = pick_best_move(moves, scores, q_pos_end, idx);
                        m_hist = scores[idx++];
                    } else if (idx < q_neg_start) {
                        cand = moves[idx++];
                        m_hist = 0;
                    } else {
                        cand = pick_best_move(moves, scores, cnt, idx);
                        m_hist = scores[idx++];
                    }
                    have_hist = 1;
                    if (cand == tt_move || cand == k0 || cand == cm) continue;
                    m = cand;
                }
            } else if (stage == STG_BAD_TACT) {
                R1_END();
                if (bad_i >= n_bad) {
                    stage = STG_DONE;
                    break;
                }
                m = bad_caps[bad_i++];
                is_bad_cap = 1;
            } else {
                break;
            }
        }

#endif
#if defined(__m68k__) || defined(P6_NATIVE)
#define P6_IN_QUIET (stage == &&P6_STG_QUIET)
#define P22_HISTORY P6_IN_QUIET
#define P22_DEFERRED (stage == &&P6_STG_BAD_TACT)
#else
#define P6_IN_QUIET (stage == STG_QUIET)
#define P22_HISTORY have_hist
#define P22_DEFERRED is_bad_cap
#endif
        if (m == MV_NONE) break;
        if (m == excl) continue;
#ifdef HERACLES_SB
        if (excl != MV_NONE && m == excl) continue;   /* EXP_SE */
#endif

        {
            sint is_tact = MV_IS_TACTICAL(m);
            uint8_t moved_pc = b->sq[MV_FROM88(m)];
            sint is_special_quiet = !is_tact && PC_TYPE(moved_pc) == PT_PAWN &&
                ((MV_TO88(m) & 0x70u) == 0x60u || (MV_TO88(m) & 0x70u) == 0x10u);
            Score sc;

            /* Move-loop pruning (non-PV, not in check, after >= 1 legal move) */
            if (!pv_node && !in_chk && legal > 0 && best_score > -SCORE_MATE_IN_MAX) {
                if (!is_tact) {
                    if (!is_special_quiet && depth <= 4) {
                        sint lmp_lim = improving ? (int)LMP_IMP[depth] : (int)LMP_NOIMP[depth];
                        if (n_quiets >= lmp_lim) {
                            if (P6_IN_QUIET && idx > q_spec_end) {
#if defined(__m68k__) || defined(P6_NATIVE)
                                stage = &&P6_STG_BAD_TACT;
#else
                                skip_quiets = 1;
#endif
                            }
                            continue;
                        }
                    }
                    if (!is_special_quiet) {
                        sint dc = depth - 1;        /* depth of the child unless it gives check */
                        if (!r1_all && depth >= 3 && legal >= 2) {
                            sint r1 = (int)LMR_TBL[(depth < 64) ? depth : 63][(legal + 1 < 64) ? legal + 1 : 63];
                            if (!improving) r1++;
                            if (m == k0 || m == cm) r1--;
                            r1 -= (int)((P22_HISTORY ? m_hist : HISTORY(b->side, m)) * T_LMRH >> 14);
                            if (r1 < 0) r1 = 0;
                            if (r1 > depth - 2) r1 = depth - 2;
                            dc -= r1;
                        }
                        if (r1_all || (dc <= 6 && static_eval + R1_MARGIN[dc] <= alpha)) {
                            if (!r1_all && best_score < R1_VALUE(dc)) best_score = R1_VALUE(dc);
                            if (P6_IN_QUIET && idx > q_spec_end) {
#if defined(__m68k__) || defined(P6_NATIVE)
                                stage = &&P6_STG_BAD_TACT;
#else
                                skip_quiets = 1;
#endif
                            }
                            continue;
                        }
                    }
                    if (!is_special_quiet && depth <= 4) {
                        if (depth <= 3 && legal >= 4) {
                            int16_t hval = P22_HISTORY ? m_hist : HISTORY(b->side, m);
                            if (hval < HIST_PRUNE_LIM[depth]) continue;
                        }
                        if (!p8_call_see_ge(b, m, SEE_Q_MARGIN[depth])) {
                            continue;
                        }
                    }
                } else if (P22_DEFERRED && depth <= 4) {
                    if (!p8_call_see_ge(b, m, SEE_C_MARGIN[depth])) continue;
                }
            }

            {
                uint8_t cap_vic = MV_IS_CAP(m) ? ((MV_FLAGS(m) == MF_EP) ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(m)])) : 0;
                uint32_t nodes_before = (ply == 0) ? node_count() : 0u;
#ifdef HERACLES_SB
                PawnKey sb_ck = SW_IS(SW_CORR) ? sb_pawn_key_after(b, m, g_sb.pkey[ply]) : 0u;
#endif
                if (in_chk && impossible_evasion(b, m, &checker)) continue;
                sint mk = p8_call_make_move_search(b, m, &u, in_chk);
                if (!mk) continue;
                legal++;
                PLY(ply).move = m;
#ifdef C3
                corr_push(b, ply);
#endif
#ifdef HERACLES_SB
                g_sb.pc[ply] = b->sq[MV_TO88(m)];
                if (SW_IS(SW_CORR)) g_sb.pkey[ply + 1] = sb_ck;
#endif
                {
                    sint child_chk = mk - 1;
                    if (legal == 1) {
                        PLY(ply + 1).cut = pv_node ? 0 : ~cut;
#ifdef HERACLES_SB
                        g_sb.red[ply] = 0;
                        sc = (Score)(-via_gate(b, (Score)(-beta), (Score)(-alpha), ply + 1,
                                               (int16_t)(depth - 1 + (m == tt_move ? se_ext : 0)), child_chk, 1));
#else
                        sc = (Score)(-via_gate(b, (Score)(-beta), (Score)(-alpha), ply + 1,
                                               depth - 1 + (m == tt_move ? se_ext : 0), child_chk, 1));
#endif
                    } else {
                        sint R = 0;
                        if (depth >= 3 && legal >= 3 && !is_tact && !in_chk && !is_special_quiet) {
                            sint d_idx = (depth < 64) ? depth : 63;
                            sint m_idx = (legal < 64) ? legal : 63;
                            R = (int)LMR_TBL[d_idx][m_idx];
                            if (pv_node) R--;
                            if (!improving) R++;
                            if (m == k0 || m == cm) R--;
                            /* History-modulated LMR (shift by 11 = /2048, zero division!) */
                            {
                                int16_t hval = P22_HISTORY ? m_hist : HISTORY(b->side ^ 1u, m);
                                R -= (int)((hval * T_LMRH) >> 14);
                            }
                            if (child_chk) R--;
                            if (!pv_node) R -= cut;
                            if (R < 0) R = 0;
                            if (R > depth - 2) R = depth - 2;
                        }
                        PLY(ply + 1).cut = R > 0 || pv_node ? -1 : ~cut;

#ifdef HERACLES_SB
                        g_sb.red[ply] = (int8_t)R;   /* EXP_HIND */
#endif
                        sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1 - R, child_chk, 1));
#ifdef HERACLES_SB
                        g_sb.red[ply] = 0;
#endif

                        if (R > 0 && sc > alpha && !g_ctx.stopped) {
                            PLY(ply + 1).cut = pv_node ? -1 : ~cut;
#if defined(RC_LMRDS) || defined(HERACLES_SB)
                            if (RC_LMRDS_ON) {
                            /* Re-check of EXP_LMRDS: deeper/shallower re-search after a reduced fail-high. */
                            sint nd = depth - 1 + ((sc > best_score + 40) ? 1 : 0) - ((sc < best_score + 5) ? 1 : 0);
                            if (nd > depth - 1 - R)
                                sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, nd, child_chk, 1));
                            } else
#endif
                            sc = (Score)(-via_gate(b, (Score)(-alpha - 1), (Score)(-alpha), ply + 1, depth - 1, child_chk, 1));
                        }
                        if (sc > alpha && sc < beta && !g_ctx.stopped) {
                            PLY(ply + 1).cut = 0;
                            sc = (Score)(-via_gate(b, (Score)(-beta), (Score)(-alpha), ply + 1, depth - 1, child_chk, 1));
                        }
                    }
                }

                p8_call_unmake_move(b, &u);
                if (g_ctx.stopped) return 0;

                if (sc > best_score) {
                    best_score = sc;
                    best_move = m;
                    if (ply == 0) {
                        g_ctx.root_best = m;
                        g_ctx.root_score = sc;
                        g_ctx.root_best_nodes = node_count() - nodes_before;
                        if (sc > alpha) {
                            g_ctx.root_best_ok = m;
                            g_ctx.root_score_ok = sc;
                        }
                    }
                    if (sc > alpha) {
                        alpha = sc;
                        if (alpha >= beta) {
                            int16_t bonus = HIST_BONUS[depth < 16 ? depth : 15];
                            sint q;
                            if (!is_tact) {
                                PLY(ply).killer = m;
                                if (ply > 0 && PLY(ply - 1).move != MV_NONE) {
                                    HMove pm = PLY(ply - 1).move;
                                    COUNTER(b->side ^ 1u, pm) = (int16_t)m;
                                }
                                learn_quiets(b, ply, m, quiets_tried, n_quiets, bonus);
                            } else if (cap_vic >= PT_PAWN && cap_vic <= PT_KING) {
                                history_cell(&g_ctx.cap_hist[moved_pc][MV_TO64(m)][cap_vic], bonus, bonus << 3, 1);
                            }
                            for (q = 0; q < n_tacts; q++) {
                                history_cell(&g_ctx.cap_hist[tacts_att[q]][MV_TO64(tacts_tried[q])][tacts_vic[q]], -bonus, bonus << 3, 0);
                            }
                            break;
                        }
#if defined(RC_ALPHARED1) || defined(HERACLES_SB)
                        /* Re-check of EXP_ALPHARED1: one ply less for siblings after alpha rises. */
                        if (RC_ALPHARED1_ON && ply > 0 && depth > 3 && depth < 12 && sc < SCORE_MATE_IN_MAX && sc > -SCORE_MATE_IN_MAX)
                            depth -= 1;
#endif
                    }
                }

                if (!is_tact) {
                    if (n_quiets < 64) quiets_tried[n_quiets++] = m;
                } else if (cap_vic >= PT_PAWN && cap_vic <= PT_KING && n_tacts < 32) {
                    tacts_tried[n_tacts] = m;
                    tacts_att[n_tacts] = moved_pc;
                    tacts_vic[n_tacts] = cap_vic;
                    n_tacts++;
                }
            }
        }
    }

#undef P22_HISTORY
#undef P22_DEFERRED
#undef P6_IN_QUIET
    if (legal == 0) {
        if (excl) return alpha;
#ifdef HERACLES_SB
        if (excl != MV_NONE) return alpha;   /* EXP_SE: only the excluded move */
#endif
        return in_chk ? (Score)(-SCORE_MATE + ply) : 0;
    }

#ifdef HERACLES_SB
    if (excl == MV_NONE) {   /* EXP_SE: excluded searches store nothing */
        uint8_t flag;
        if (best_score <= orig_alpha) flag = TT_UPPER;
        else if (best_score >= beta)  flag = TT_LOWER;
        else                          flag = TT_EXACT;
        /* EXP_CORR: learn from non-tactical results that bound the raw static eval */
        if (SW_IS(SW_CORR) && !in_chk && raw_eval != SCORE_NONE &&
            !(best_move != MV_NONE && MV_IS_TACTICAL(best_move)) &&
            best_score < SCORE_MATE_IN_MAX && best_score > -SCORE_MATE_IN_MAX &&
            (flag == TT_EXACT || (flag == TT_LOWER && best_score > raw_eval) ||
             (flag == TT_UPPER && best_score < raw_eval))) {
            corr_update(b, ply, depth, best_score, raw_eval);
        }
        save_bound(b, best_move, best_score, depth, flag, ply);
    }
#else
    if (!excl) {
        uint8_t flag;
        if (best_score <= orig_alpha) flag = TT_UPPER;
        else if (best_score >= beta)  flag = TT_LOWER;
        else                          flag = TT_EXACT;
#ifdef C3
        if (raw_eval != SCORE_NONE && !MV_IS_TACTICAL(best_move) &&
            best_score < SCORE_MATE_IN_MAX && best_score > -SCORE_MATE_IN_MAX &&
            (flag == TT_EXACT || (flag == TT_LOWER ? best_score > raw_eval : best_score < raw_eval)))
            corr_learn(b, ply, depth, best_score, raw_eval);
#endif
        /* No move here is good enough: credit the quiet move that led here. */
        if (T_PCM && flag == TT_UPPER && depth >= 2 && ply > 0 && PLY(ply - 1).move != MV_NONE && !MV_IS_TACTICAL(PLY(ply - 1).move)) {
            int16_t pb = HIST_BONUS[depth < 16 ? depth : 15] * T_PCM / 2;
            history_cell(&HISTORY(b->side ^ 1u, PLY(ply - 1).move), pb, pb << 3, 1);
        }
        save_bound(b, best_move, best_score, depth, flag, ply);
    }
#endif

    return best_score;
}
#endif

#ifdef __m68k__
__attribute__((optimize("Os")))
#endif
void search_go(Board *b, const SearchLimits *lim, SearchResult *res)
{
    int d, max_d;
    HMove legal_moves[MAX_MOVES];
    int n_legal;
    Score prev_score = 0;
    HMove prev_best = MV_NONE;
    int stable_iters = 0;

#ifdef HERACLES_TUNE
    if (!tune_applied) search_tune_apply();
#endif
    init_lmr_table();
    memset(res, 0, sizeof(*res));

    /* Instant GM Opening Book probe when enabled */
    if (lim->use_book) {
        HMove bm = book_probe(b);
        if (bm != MV_NONE) {
            res->best_move = bm;
            res->score = 0;
            res->depth = 0;
            res->nodes = 0;
            res->from_book = 1;
            return;
        }
    }
#ifdef __m68k__
    core_area.b = *b;
    b = &core_area.b;
#endif
    g_ctx.lim = *lim;
    g_ctx.nodes = 0;
#ifdef __m68k__
    pulse_phase = 64;
#endif
    g_ctx.stopped = 0;
    g_ctx.root_best = MV_NONE;
    g_ctx.root_score = 0;
    g_ctx.start_ticks = lim->ticks_fn ? lim->ticks_fn() : 0;

    tt_new_age();
#ifdef HERACLES_SB
    /* Root pawn key for CORR. sb_init() also runs in search_clear_state();
     * calling it here keeps the key table valid if no new game was announced. */
    sb_init();
    if (SW_IS(SW_CORR)) g_sb.pkey[0] = sb_pawn_key(b);
#endif

    {
        int i, j;
        for (i = 0; i < 16384; i += 2048)       /* skip the countermoves */
            for (j = 0; j < 1024; j++)
                g_ctx.quiet_hist[i + j] = (g_ctx.quiet_hist[i + j] * T_AGE) >> 3;
    }
    ply_reset();

    n_legal = movegen_legal(b, legal_moves);
    if (n_legal == 0) {
        res->best_move = MV_NONE;
        res->score = in_check(b, b->side) ? (Score)(-SCORE_MATE) : 0;
        return;
    }
    res->best_move = legal_moves[0];
    if (n_legal == 1 && lim->max_depth == 0) {
        res->score = eval_position(b);
        res->depth = 1;
        res->nodes = 1;
        return;
    }

    max_d = (lim->max_depth > 0 && lim->max_depth < MAX_PLY) ? lim->max_depth : (MAX_PLY - 1);

    /* Activate lazy 68K-NNUE accumulator stack at root ply 0 */
    b->acc = &g_nnue_acc[0];
    nnue_refresh_slot(b, b->acc);
#ifdef C3
    b->acc->pawn_key = corr_rescan(b);
#endif
#ifdef __m68k__
    core_area.tt = g_tt;
    core_area.mask = g_mask;
    core_area.ok = g_tt && b->ply + MAX_PLY < MAX_GAME_HIST;
    if (core_area.ok) {
        for (int p = 0; p < MAX_PLY + 2; p++) {
            PLY(p).gply = b->ply + p;
            PLY(p).hist_hi = core_area.b.hist_hash_hi + b->ply + p;
            PLY(p).hist_lo = core_area.b.hist_hash + b->ply + p;
        }
    }
#endif

    for (d = 1; d <= max_d; d++) {
        Score alpha = -SCORE_INF;
        Score beta  =  SCORE_INF;
        Score delta = ASP_DELTA;
        Score sc;
        uint32_t elapsed;
        uint32_t soft_lim = lim->soft_ticks;
        int failed_low = 0;
        g_ctx.root_depth = d;
#ifdef __m68k__
        core_area.xply = 2*d;
#endif
        g_ctx.root_best_ok = MV_NONE;
        g_ctx.root_score_ok = -SCORE_INF;
        g_ctx.root_best_nodes = 0;
        {
        uint32_t iter_nodes_start = node_count();

        if (d >= 4 && prev_score > -SCORE_MATE_IN_MAX && prev_score < SCORE_MATE_IN_MAX) {
            alpha = (Score)(prev_score - delta);
            beta  = (Score)(prev_score + delta);
        }

        {
            int root_chk = in_check(b, b->side);
            for (;;) {
                sc = via_gate(b, alpha, beta, 0, d, root_chk, 1);
                if (g_ctx.stopped) break;

                if (sc <= alpha) {
                    failed_low = 1;
                    alpha = (Score)(alpha - delta);
                    if (alpha < -SCORE_INF) alpha = -SCORE_INF;
                    delta = (Score)(delta * 2 + delta / 2);
                    if (delta > 1000) alpha = -SCORE_INF;
                } else if (sc >= beta) {
                    beta = (Score)(beta + delta);
                    if (beta > SCORE_INF) beta = SCORE_INF;
                    delta = (Score)(delta * 2 + delta / 2);
                    if (delta > 1000) beta = SCORE_INF;
                } else {
                    break;
                }
            }
        }

        elapsed = lim->ticks_fn ? (lim->ticks_fn() - g_ctx.start_ticks) : 0;

        if (g_ctx.stopped && d > 1) {
            /* Salvage partial iteration if a new root move completed and beat prev_score */
            if (g_ctx.root_best_ok != MV_NONE && g_ctx.root_best_ok != res->best_move &&
                g_ctx.root_score_ok >= prev_score) {
                res->best_move = g_ctx.root_best_ok;
                res->score = g_ctx.root_score_ok;
            }
            break;
        }

        if (g_ctx.root_best != MV_NONE) {
            Score tm_prev = prev_score;
            int score_drop = (d >= 3 && sc + 25 < prev_score);
            if (g_ctx.root_best == prev_best && !score_drop && !failed_low) {
                stable_iters++;
            } else {
                stable_iters = 0;
            }
            prev_best = g_ctx.root_best;
            res->best_move = g_ctx.root_best;
            res->score = sc;
            res->depth = d;
            prev_score = sc;

            /* Dynamic soft time limit: fail-low / stability / root best-move node dominance + score trend! */
            if (soft_lim > 0 && d >= 4) {
                uint32_t iter_nodes = node_count() - iter_nodes_start;
                if (failed_low || score_drop) {
                    soft_lim = (soft_lim * (uint32_t)T_TFL) >> 7; /* longer on fail-low / score drop */
                    if (lim->hard_ticks && soft_lim > lim->hard_ticks) soft_lim = lim->hard_ticks;
                } else if (d >= 5 && iter_nodes > 256u && g_ctx.root_best_nodes * 4u >= iter_nodes * 3u && stable_iters >= 2) {
                    soft_lim = (soft_lim * (uint32_t)T_TDOM) >> 7;  /* shorter with an easy/dominant bestmove */
                } else if (stable_iters >= 3) {
                    soft_lim = (soft_lim * 96u) >> 7;  /* -25% stable bestmove */
                } else if (d >= 5 && iter_nodes > 256u && g_ctx.root_best_nodes * 5u < iter_nodes * 2u) {
                    soft_lim = (soft_lim * 154u) >> 7; /* +20% contested root moves */
                    if (lim->hard_ticks && soft_lim > lim->hard_ticks) soft_lim = lim->hard_ticks;
                }
                /* Score-trend multiplier (Obsidian/Alexandria, 32-bit shift math, 0 extra search cycles) */
                if (sc < SCORE_MATE_IN_MAX && sc > -SCORE_MATE_IN_MAX) {
                    int32_t lastm = (g_ctx.last_move_score != SCORE_NONE) ? (int32_t)g_ctx.last_move_score : (int32_t)sc;
                    int32_t f = 110 + ((((int32_t)tm_prev - sc) * 41) >> 5) + (((lastm - sc) * T_TTR2) >> 4);
                    if (f < 104) f = 104;
                    else if (f > 192) f = 192;
                    soft_lim = (soft_lim * (uint32_t)f) >> 7;
                    if (lim->hard_ticks && soft_lim > lim->hard_ticks) soft_lim = lim->hard_ticks;
                }
            }
        }

        if (lim->info_fn) {
            lim->info_fn(d, res->score, node_count(), elapsed, res->best_move);
        }

        if (g_ctx.stopped) break;
        if (sc > SCORE_MATE_IN_MAX || sc < -SCORE_MATE_IN_MAX) break;
        /* Predictive stop: ~2.2x branching per ply -> stop past ~72% soft to avoid wasting hard limit */
        if (soft_lim) {
            uint32_t cutoff = (d >= 3 && !failed_low) ? ((soft_lim * (uint32_t)T_TCUT) >> 7) : soft_lim;
            if (elapsed >= cutoff) break;
        }
        }
    }

    b->acc = NULL;
    g_ctx.last_move_score = (res->score < SCORE_MATE_IN_MAX && res->score > -SCORE_MATE_IN_MAX) ? res->score : SCORE_NONE;

    res->nodes = node_count();
    res->elapsed_ticks = lim->ticks_fn ? (lim->ticks_fn() - g_ctx.start_ticks) : 0;
    res->stopped = g_ctx.stopped;

    if (res->best_move != MV_NONE) {
        Undo u;
        if (make_move(b, res->best_move, &u)) {
            TTEntry *tte = tt_probe(b->hash, b->hash_hi);
            if (tte && tte->move != MV_NONE) {
                res->ponder_move = tte->move;
            }
            p8_call_unmake_move(b, &u);
        }
    }
}
