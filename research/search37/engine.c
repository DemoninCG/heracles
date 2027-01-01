/* RC32+E with every search constant and several optional rules set at run time.
 *
 * With the defaults below it plays H+RC32+E of bigdata/pol_ram_play.py move for
 * move (match.py --verify). It is faster because the accumulator and the three
 * extra correction keys follow the moves instead of being rebuilt.
 *
 * Input:  new | set NAME VALUE | names | FEN[<tab>moves]
 * Output: ready | ok | ["move",score,depth,counts,misses]
 */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "board.c"
#include "movegen.c"
#include NETWORK        /* nnue.c, or a copy beside another network's tables */
#include <immintrin.h>

/* name, default. Comments give the use. */
#define PARAMETERS(P) \
    P(rc, 1)          /* 0 plays released 3.6 instead */ \
    /* quiet history */ \
    P(malus, 5) P(contb, 7) P(c4b, 3) P(c4w, 3) P(hdiv, 5) P(butter, 2) \
    P(lmrh, 10) P(hprune, 1107) P(hbm, 27) P(hbx, 1459) P(age, 3) P(pcm, 2) \
    /* correction */ \
    P(cgain, 256) P(wp, 15) P(wmi, 11) P(wnp, 13) P(wc2, 9) P(wc4, 9) P(cstep, 8) P(cclamp, 256) \
    /* margins */ \
    P(rfp, 99) P(rfpi, 45) P(nmpg, 20) P(nmpx, 5) P(lmrb, 145) P(lmrd, 659) P(lmpn, 0) P(lmpi, 0) \
    P(seeq, 36) P(seec, 87) P(qdelta, 240) P(qlz, 560) P(qmargin, 31) P(asp, 9) P(razor, 191) P(sed, 20) \
    /* rules, 0 = off */ \
    P(slot4, 1)       /* the continuation slot of four plies ago */ \
    P(qcorr, 1)       /* correct stand pat in quiescence too */ \
    P(frc, 0)         /* also correct a cached value returned at the frontier */ \
    P(cxm, 0)         /* reverse futility asks for this many eighths of |correction| more */ \
    P(cxl, 0)         /* reduce one ply less when |correction| reaches this many cp */ \
    P(evh, 0)         /* the change of static score teaches the last quiet move's history */ \
    P(hnd, 0)         /* depth follows how a reduced move turned out */ \
    P(lph, 0)         /* history of the first four plies of this search */ \
    P(spc, 0)         /* a table bound this far above beta cuts from four plies shallower */ \
    P(ph, 0)          /* history by pawn structure, 64 classes */ \
    P(lfl, 0)         /* learn corrections from fail-lows whose best move is a capture */ \
    P(rfpc, 0)        /* reverse futility: margin grows more slowly with depth, by this much per ply and ply */ \
    P(sib, 0)         /* eighths of an elder sibling's surprise given to later quiet moves */ \
    /* second round: more ways to correct the static score */ \
    P(transfer, 0)    /* rc32/transfer_rule.h: how much each cell learns depends on the result */ \
    P(wmaj, 0)        /* weight of a table keyed by rooks, queens and kings */ \
    P(wkk, 0)         /* ... by both king squares */ \
    P(wmat, 0)        /* ... by the material on the board */ \
    P(wone, 0)        /* ... by the last move alone */ \
    /* second round: search */ \
    P(fut, 0)         /* futility of single moves: its own margin, 0 = rfp */ \
    P(phw, 4)         /* weight of the pawn-structure history, quarters */ \
    P(nmpr, 3) P(nmpd, 5) P(semin, 6) P(sem, 4) \
    P(cutr, 1)        /* extra reduction where a cutoff is expected */ \
    P(ttcr, 0)        /* reduce more when the table move is a capture */ \
    P(capr, 0)        /* reduce losing captures by this much */ \
    P(iirc, 0)        /* expected cutoff, table entry this much too shallow: one ply less */ \
    /* third round */ \
    P(zrt, 0)         /* bigdata/zrt_eval_v2.h: pieces attacked by pawns and knights */ \
    P(probc, 0)       /* a capture that beats beta by this much in a much shallower search cuts */ \
    P(worse, 0)       /* reverse futility asks for this much less when the last move made the mover's score worse */ \
    P(sneg, 0)        /* singular test failed where a cutoff is expected: this many plies less for the table move */ \
    P(dser, 0)        /* a reduced move that beats the best by this much is searched a ply deeper, by under 8 a ply less */ \
    P(ccnt, 0)        /* reduce more after more than this many cutoffs among the children */ \
    P(tthb, 0)        /* a table cutoff rewards its quiet move, in quarters of a normal cutoff */ \
    P(refb, 0)        /* the full search of a reduced quiet move teaches its history, in quarters */ \
    /* last round: the network's scale (of 256) and offset in cp, by its head: 0-2, 3-5, 6-7 */ \
    P(gl, 256) P(gm, 256) P(gh, 256) P(ol, 0) P(om, 0) P(oh, 0) \
    P(qmc, 0)         /* quiescence tries at most this many captures */

static struct {
#define P(name, value) int name;
    PARAMETERS(P)
#undef P
} p = {
#define P(name, value) .name = value,
    PARAMETERS(P)
#undef P
};

/* nnue_eval_board, visiting only the lanes above zero. */
static Score network(const Board *b)
{
    const NnueAcc *acc = nnue_sync(b);
    int bucket = NNUE_PHASE_BKT[b->phase < 0 ? 0 : b->phase > 24 ? 24 : b->phase];
    int sum = NNUE_B1_RT(bucket);
    const __m256i zero = _mm256_setzero_si256(), top = _mm256_set1_epi32(NNUE_ACC_MAX), half = _mm256_set1_epi32(0x8000);
    for (int view = 0; view < 2; ++view) {
        const int32_t *v = (view ^ b->side) == WHITE ? acc->w : acc->b;
        const int16_t (*lut)[128][2] = &g_nnue_lut[bucket][view * NNUE_H2];
        for (int j = 0; j < NNUE_H2; j += 8) {
            __m256i x = _mm256_loadu_si256((const __m256i *)(v + j));
            __m256i lane[2] = {_mm256_srai_epi32(_mm256_slli_epi32(x, 16), 16), _mm256_srai_epi32(_mm256_add_epi32(x, half), 16)};
            for (int h = 0; h < 2; ++h) {
                unsigned on = _mm256_movemask_ps(_mm256_castsi256_ps(_mm256_cmpgt_epi32(lane[h], zero)));
                if (!on) continue;
                _Alignas(32) int at[8];
                _mm256_store_si256((__m256i *)at, _mm256_srai_epi32(_mm256_min_epi32(lane[h], top), 2));
                do {
                    int i = __builtin_ctz(on);
                    sum += lut[j + i][at[i]][h];
                } while (on &= on - 1);
            }
        }
    }
    return (Score)((sum >> 4) + (b->side == WHITE ? b->mat : -b->mat));
}
#include "../bigdata/zrt_eval_v2.h"

/* What eval.c caches. */
static Score static_score(const Board *b)
{
    int s = network(b), head = NNUE_PHASE_BKT[b->phase < 0 ? 0 : b->phase > 24 ? 24 : b->phase];
    int gain = head < 3 ? p.gl : head < 6 ? p.gm : p.gh, offset = head < 3 ? p.ol : head < 6 ? p.om : p.oh;
    if (gain != 256 || offset) {        /* the part on top of material, as in the heads' own weights */
        int mat = b->side == WHITE ? b->mat : -b->mat;
        s = mat + (s - mat) * gain / 256 + offset;
    }
    if (p.zrt) s += eval_zrt14(b, head);
    return (Score)s;
}
#include "eval_masked.inc"
#include "tt.c"
#include "policy.h"
#include "../rc32/transfer_rule.h"

static Ply stack[MAX_PLY + 8];
Ply *const path = stack + 6;

typedef struct {
    uint32_t nodes, limit;
    bool stopped;
    int iteration;
    HMove best, raised;
    int raised_score;
} Turn;
static Turn turn;

/* ---- memory ---- */

static struct {
    int quiet[2][64][64];
    HMove counter[2][64][64];
    int capture[16][64][8];
    int16_t cont[3][32768];
    int16_t pawn[2][16384], minor[2][16384], nonpawn[2][2][16384], pair[2][2][16384];
    int16_t pawn_hist[64][16][64];
    int16_t major[2][16384], kings[2][4096], material[2][4096], one[2][1024];
    int16_t low[4][64][64];
    /* released 3.6 */
    int old_cont[2][32768], old_pawn[32768], old_pair[16384];
} mem;

static uint32_t xor_prev[1024], xor_cur[1024];

static void memory_init(void)
{
    for (uint32_t i = 0; i < 1024; ++i) {
        uint32_t a = i * 2654435761u, b = i * 40503u;
        xor_prev[i] = (a ^ (a >> 15)) & 32767u;
        xor_cur[i] = (b ^ (b >> 15)) & 32767u;
    }
}

void clear_history(void) { memset(&mem, 0, sizeof mem); }
void clear_evaluation(void) { memset(g_eval_tt, 0, sizeof g_eval_tt); }
int cached_eval(const Board *b)
{
    const EvalEntry *e = &g_eval_tt[b->hash & EVAL_TT_MASK];
    return e->key16 == (b->hash_hi | 1u) ? e->score : NO_EVAL;
}

/* Keys of pawns, minors with kings, White's pieces, Black's pieces; one row per accumulator slot. */
enum { KEYS_N = 5 };        /* the fifth: rooks, queens and kings */
static uint32_t keys[MAX_PLY + 4][KEYS_N];
#define KEYS(b) keys[(b)->acc - g_nnue_acc]

static inline void toggle(uint32_t k[KEYS_N], int piece, int square)
{
    uint32_t z = PCSQ_TBL[piece][square].zob;
    int type = PC_TYPE(piece);
    if (type == PT_PAWN) { k[0] ^= z; return; }
    if (type == PT_KNIGHT || type == PT_BISHOP || type == PT_KING) k[1] ^= z;
    if (type >= PT_ROOK) k[4] ^= z;
    k[2 + (PC_COLOR(piece) == BLACK)] ^= z;
}

static void keys_scan(const Board *b, uint32_t k[KEYS_N])
{
    memset(k, 0, 4*KEYS_N);
    for (int side = 0; side < 2; ++side) {
        for (int i = 0; i < b->npcount[side]; ++i) toggle(k, b->sq[b->nplist[side][i]], b->nplist[side][i]);
        for (int i = 0; i < b->pwcount[side]; ++i) toggle(k, MAKE_PC(side, PT_PAWN), b->pwlist[side][i]);
    }
}

static inline int fold(uint32_t h) { return (h ^ (h >> 14)) & 16383u; }

static bool play(Board *b, HMove m, Undo *u)
{
    if (!make_move(b, m, u)) return false;
    const NnueAcc *a = b->acc;
    uint32_t *k = KEYS(b);
    memcpy(k, k - KEYS_N, 4*KEYS_N);
    toggle(k, a->mv_pc, a->mv_from);
    toggle(k, a->mv_to_pc, a->mv_to);
    if (a->cap_pc) toggle(k, a->cap_pc, a->cap_sq);
    if (a->rk_pc) { toggle(k, a->rk_pc, a->rk_from); toggle(k, a->rk_pc, a->rk_to); }
#ifdef CHECK_KEYS
    uint32_t t[KEYS_N];
    keys_scan(b, t);
    if (memcmp(t, k, sizeof t)) abort();
#endif
    return true;
}

static int evaluate(const Board *b)
{
#ifdef CHECK_KEYS
    { Board c = *b; c.acc = NULL; NnueAcc keep = g_nnue_acc[0]; int s = nnue_eval_board(&c); g_nnue_acc[0] = keep;
      if (b->pwcount[0] + b->pwcount[1] + b->npcount[0] + b->npcount[1] > 6 && (s != nnue_eval_board(b) || s != network(b))) abort(); }
#endif
    return eval_position(b);
}

/* ---- correction of the static score ---- */

static inline void gravity(int16_t *cell, int bonus, int limit, int shift)
{
    int v = *cell;
    v += bonus - ((v * abs(bonus)) >> shift);
    *cell = clamp(v, -limit, limit);
}

static int old_pawn_key(const Board *b)
{
    int key = b->side;
    for (int side = 0; side < 2; ++side)
        for (int i = 0; i < b->pwcount[side]; ++i)
            key ^= PCSQ_TBL[MAKE_PC(side, PT_PAWN)][b->pwlist[side][i] + 8].pad;
    return key;
}

/* The cells of the second round; NULL when switched off. */
static inline int king_pair(const Board *b) { return SQ64_TBL[b->nplist[WHITE][0]] << 6 | SQ64_TBL[b->nplist[BLACK][0]]; }
static inline int material_class(const Board *b)
{
    unsigned h = 0;
    for (int side = 0; side < 2; ++side) {
        int n[8] = {0};
        for (int i = 1; i < b->npcount[side]; ++i) ++n[PC_TYPE(b->sq[b->nplist[side][i]])];
        h = h * 9 + b->pwcount[side];
        for (int t = PT_KNIGHT; t <= PT_QUEEN; ++t) h = h * 5 + (n[t] > 4 ? 4 : n[t]);
    }
    h *= 2654435761u;
    return h >> 20;
}

/* centipawns to add */
static int correction(const Board *b, int ply)
{
    int last = path[ply-1].destination, p2 = path[ply-2].destination, p4 = path[ply-4].destination;
    if (!p.rc) {
        int sum = mem.old_pawn[old_pawn_key(b)] + (last && p2 ? mem.old_pair[(last << 4) ^ p2] : 0);
        return (sum * T_CORRG) >> 8;
    }
    int us = b->side;
    const uint32_t *k = KEYS(b);
    int cv = p.wp * mem.pawn[us][fold(k[0])] + p.wmi * mem.minor[us][fold(k[1])] +
             p.wnp * (mem.nonpawn[us][0][fold(k[2])] + mem.nonpawn[us][1][fold(k[3])]);
    if (last) {
        if (p2) cv += p.wc2 * mem.pair[0][us][((p2 << 4) ^ last) & 16383];
        if (p4) cv += p.wc4 * mem.pair[1][us][((p4 << 4) ^ last) & 16383];
    }
    if (p.wmaj) cv += p.wmaj * mem.major[us][fold(k[4])];
    if (p.wkk) cv += p.wkk * mem.kings[us][king_pair(b)];
    if (p.wmat) cv += p.wmat * mem.material[us][material_class(b)];
    if (p.wone && last) cv += p.wone * mem.one[us][last & 1023];
    if (p.cgain != 256) cv = cv * p.cgain / 256;
    return cv >> 8;
}

static inline int with(int raw, int add)
{
    if (abs(raw) >= SCORE_MATE_IN_MAX) return raw;
    return clamp(raw + add, 1 - SCORE_MATE_IN_MAX, SCORE_MATE_IN_MAX - 1);
}

/* change = corrected minus raw score on entry */
static void learn(const Board *b, int ply, int depth, int error, int change)
{
    int last = path[ply-1].destination, p2 = path[ply-2].destination, p4 = path[ply-4].destination;
    if (!p.rc) {
        int bonus = clamp(error * depth / 8, -256, 256);
        int *cell[2] = { &mem.old_pawn[old_pawn_key(b)], last && p2 ? &mem.old_pair[(last << 4) ^ p2] : NULL };
        for (int i = 0; i < 2; ++i)
            if (cell[i]) *cell[i] += bonus - ((*cell[i] * abs(bonus)) >> 10);
        return;
    }
    int us = b->side;
    const uint32_t *k = KEYS(b);
    int bonus = clamp(p.cstep == 8 ? error * (depth + 1) / 8 : error * (depth + 1) * p.cstep / 64, -p.cclamp, p.cclamp);
    if (p.wmaj) gravity(&mem.major[us][fold(k[4])], bonus, 1024, 10);
    if (p.wkk) gravity(&mem.kings[us][king_pair(b)], bonus, 1024, 10);
    if (p.wmat) gravity(&mem.material[us][material_class(b)], bonus, 1024, 10);
    if (p.wone && last) gravity(&mem.one[us][last & 1023], bonus, 1024, 10);
    if (p.transfer) {
        const uint8_t *m = transfer_row(depth, error, change, MV_IS_TACTICAL(path[ply-1].move));
        transfer_update(&mem.pawn[us][fold(k[0])], bonus, m[0]);
        transfer_update(&mem.minor[us][fold(k[1])], bonus * 150 / 128, m[1]);
        transfer_update(&mem.nonpawn[us][0][fold(k[2])], bonus * 186 / 128, m[2 + us]);
        transfer_update(&mem.nonpawn[us][1][fold(k[3])], bonus * 186 / 128, m[3 - us]);
        if (last && p2) transfer_update(&mem.pair[0][us][((p2 << 4) ^ last) & 16383], bonus * 140 / 128, m[4]);
        if (last && p4) transfer_update(&mem.pair[1][us][((p4 << 4) ^ last) & 16383], bonus * 140 / 128, m[5]);
        return;
    }
    gravity(&mem.pawn[us][fold(k[0])], bonus, 1024, 10);
    gravity(&mem.minor[us][fold(k[1])], bonus * 150 / 128, 1024, 10);
    gravity(&mem.nonpawn[us][0][fold(k[2])], bonus * 186 / 128, 1024, 10);
    gravity(&mem.nonpawn[us][1][fold(k[3])], bonus * 186 / 128, 1024, 10);
    if (last) {
        if (p2) gravity(&mem.pair[0][us][((p2 << 4) ^ last) & 16383], bonus * 140 / 128, 1024, 10);
        if (p4) gravity(&mem.pair[1][us][((p4 << 4) ^ last) & 16383], bonus * 140 / 128, 1024, 10);
    }
}

/* ---- history ---- */

void age_history(void)
{
    for (int *h = &mem.quiet[0][0][0]; h < &mem.quiet[0][0][0] + 8192; ++h) *h = (*h * p.age) >> 3;
    memset(mem.low, 0, sizeof mem.low);
}

int history(int side, HMove m) { return mem.quiet[side][MV_FROM64(m)][MV_TO64(m)]; }
static inline int *capture_history(const Board *b, HMove m)
{
    return &mem.capture[b->sq[MV_FROM88(m)]][MV_TO64(m)][victim(b, m)];
}

static void reward(int *cell, int bonus)
{
    *cell = clamp(*cell + bonus - ((*cell * abs(bonus)) >> 13), -8000, 8000);
}

/* The cell of a quiet move given the move `back` plies ago, or NULL. */
static const int BACK[3] = {1, 2, 4};
static inline int16_t *cont(const Board *b, int ply, HMove m, int slot)
{
    int prev = path[ply - BACK[slot]].destination;
    if (!prev) return NULL;
    unsigned cur = (b->sq[MV_FROM88(m)] << 6) | MV_TO64(m);
    return &mem.cont[slot][xor_prev[prev & 1023] ^ xor_cur[cur & 1023]];
}

static inline int *old_cont(const Board *b, int ply, HMove m, int back)
{
    extern uint16_t ch_prefix[1024];
    int prev = path[ply-back].destination;
    if (!prev) return NULL;
    return &mem.old_cont[back-1][ch_prefix[prev] ^ (b->sq[MV_FROM88(m)] | (MV_TO88(m) << 7))];
}

static inline int16_t *pawn_hist(const Board *b, HMove m)
{
    return &mem.pawn_hist[fold(KEYS(b)[0]) & 63][b->sq[MV_FROM88(m)] & 15][MV_TO64(m)];
}

static void reward_quiet(const Board *b, int ply, HMove m, int bonus)
{
    reward(&mem.quiet[b->side][MV_FROM64(m)][MV_TO64(m)], bonus);
    int cb = bonus * p.contb / 4;
    if (!p.rc) {
        for (int back = 1; back <= 2; ++back) {
            int *h = old_cont(b, ply, m, back);
            if (h) reward(h, cb);
        }
        return;
    }
    for (int slot = 0; slot < (p.slot4 ? 3 : 2); ++slot) {
        int16_t *c = cont(b, ply, m, slot);
        if (c) gravity(c, slot == 2 ? cb * p.c4b / 4 : cb, 8000, 13);
    }
    if (p.ph) gravity(pawn_hist(b, m), bonus, 8000, 13);
    if (p.lph && ply < 4) gravity(&mem.low[ply][MV_FROM64(m)][MV_TO64(m)], bonus, 8000, 13);
}

static inline int depth_bonus(int depth) { return clamp(p.hbm * depth * depth, 0, p.hbx); }

void learn_cutoff(const Board *b, int ply, int depth, HMove m, const Tried *t)
{
    int bonus = depth_bonus(depth);
    if (!MV_IS_TACTICAL(m)) {
        HMove prev = path[ply-1].move;
        path[ply].killer = m;
        if (prev) mem.counter[b->side ^ 1][MV_FROM64(prev)][MV_TO64(prev)] = m;
        reward_quiet(b, ply, m, bonus);
        for (int i = 0; i < t->nquiet; ++i) reward_quiet(b, ply, t->quiet[i], -bonus * p.malus / 4);
    } else if (MV_IS_CAP(m)) reward(capture_history(b, m), bonus);
    for (int i = 0; i < t->ncapture; ++i) reward(capture_history(b, t->capture[i]), -bonus);
}

/* ---- move order: ties and swaps as in 3.6 ---- */

/* One step of 3.6's selection sort. Taking the steps on demand gives the same order. */
static inline HMove pick(MoveList *l, int i, int end)
{
    int best = i;
    for (int j = i+1; j < end; ++j) if (l->score[j] > l->score[best]) best = j;
    HMove m = l->move[best];
    int s = l->score[best];
    l->move[best] = l->move[i]; l->score[best] = l->score[i];
    l->move[i] = m; l->score[i] = s;
    return m;
}

static void order_tactics_here(const Board *b, MoveList *l, HMove hash, bool evading)
{
    for (int i = 0; i < l->count; ++i) {
        HMove m = l->move[i];
        int s = 0;
        if (MV_IS_CAP(m)) s = 256 * victim(b, m) - 8 * PC_TYPE(b->sq[MV_FROM88(m)]) + (*capture_history(b, m) >> 5);
        if (MV_IS_PROMO(m)) s += 256 * MV_PROMO_PT(m);
        if (evading) s = MV_IS_TACTICAL(m) ? 16000 + s : history(b->side, m);
        if (m == hash) s = evading ? 30000 : -30000;
        l->score[i] = s;
    }
}

/* Scores and groups the moves; pick up to *end_good, then from *start_bad. Those between keep their order. */
static void order_quiets_here(const Board *b, MoveList *l, int ply, int *end_good, int *start_bad)
{
    int positive = 0, negative = l->count;
    for (int i = 0; i < l->count; ++i) {
        HMove m = l->move[i];
        if (seventh_rank(b, m)) {
            l->move[i] = l->move[positive];
            l->move[positive] = m;
            l->score[positive++] = 10000;
        }
    }
    const int16_t *base[3] = {NULL, NULL, NULL};
    if (p.rc) for (int s = 0; s < (p.slot4 ? 3 : 2); ++s) if (path[ply - BACK[s]].destination) base[s] = mem.cont[s];
    unsigned key[3] = {0, 0, 0};
    for (int s = 0; s < 3; ++s) key[s] = xor_prev[path[ply - BACK[s]].destination & 1023];
    for (int i = positive; i < negative; ) {
        HMove m = l->move[i];
        int s;
        if (p.rc) {
            unsigned cur = xor_cur[((b->sq[MV_FROM88(m)] << 6) | MV_TO64(m)) & 1023];
            s = p.butter * history(b->side, m);
            if (base[0]) s += base[0][key[0] ^ cur];
            if (base[1]) s += base[1][key[1] ^ cur];
            if (base[2]) s += (base[2][key[2] ^ cur] * p.c4w) >> 2;
            int div = p.slot4 ? p.hdiv : p.hdiv - 1;
            if (p.ph) { s += *pawn_hist(b, m) * p.phw / 4; ++div; }
            if (p.lph && ply < 4) s += 4 * mem.low[ply][MV_FROM64(m)][MV_TO64(m)] / (1 + ply);
            s /= div;
        } else {
            s = 2 * history(b->side, m);
            for (int back = 1; back <= 2; ++back) {
                int *h = old_cont(b, ply, m, back);
                if (h) s += *h;
            }
            s >>= 2;
        }
        if (s > 0) {
            l->move[i++] = l->move[positive];
            l->move[positive] = m;
            l->score[positive++] = s;
        } else if (s < 0) {
            l->move[i] = l->move[--negative];
            l->move[negative] = m;
            l->score[negative] = s;
        } else ++i;
    }
    for (int i = positive; i < negative; ++i) l->score[i] = 0;
    *end_good = positive;
    *start_bad = negative;
}

/* ---- search ---- */

static inline bool exhausted(void)
{
    ++turn.nodes;
    if (turn.limit && turn.nodes % 64 == 0 && turn.nodes >= turn.limit) turn.stopped = true;
    return turn.stopped;
}

static bool insufficient(const Board *b)
{
    if (b->pwcount[WHITE] || b->pwcount[BLACK]) return false;
    int total = b->npcount[WHITE] + b->npcount[BLACK];
    if (total == 2) return true;
    if (total != 3) return false;
    int side = b->npcount[WHITE] == 2 ? WHITE : BLACK;
    int piece = PC_TYPE(b->sq[b->nplist[side][1]]);
    return piece == PT_KNIGHT || piece == PT_BISHOP;
}

static inline bool proves_bound(const TTEntry *e, int score, int alpha, int beta)
{
    return TT_FLAG(e) == TT_EXACT || (TT_FLAG(e) == TT_LOWER && score >= beta) || (TT_FLAG(e) == TT_UPPER && score <= alpha);
}

static inline bool losing_capture(const Board *b, HMove m)
{
    return !MV_IS_PROMO(m) && victim(b, m) < PC_TYPE(b->sq[MV_FROM88(m)]) && !see_ge(b, m, 0);
}

/* Indexed by the parent's ply, about the child entered from it. */
static int sibling[MAX_PLY + 8];     /* what an elder sibling's result adds to its static score */
static int reduced[MAX_PLY + 8];     /* plies the child was reduced by */
static int cutoffs[MAX_PLY + 8];     /* among the nodes at this ply since their grandparent was entered */
static int child_eval[MAX_PLY + 8];  /* its corrected static score, if it was searched and not cut on it */

#ifdef TRACE
/* Would half of an elder sibling's surprise have cut this child, and was that right? */
static int ghost[MAX_PLY + 8], hit[MAX_PLY + 8];
static struct { unsigned long long n, wrong, nodes; } would[8], reverse[8];
static unsigned long long all_nodes, later, later_nodes;
/* Every child that missed reverse futility by less than 100 cp: depth 1, 2, 3+; how far it fell short, in
 * tens; and whether half of a sibling's surprise would have covered that (2), not covered it (1), or none was there (0). */
static struct { unsigned long long n, wrong, nodes; } near[3][10][3];
static int short_by[MAX_PLY + 8], short_depth[MAX_PLY + 8];
static int verify_at = -1;
static void verify_cut(Board *b, int alpha, int beta, int ply, int depth, bool cut, bool allow_pass);
#endif

static int stand_pat(const Board *b, int alpha, int beta, int ply, bool frontier)
{
    int mat = material(b);
    if (b->phase > 4 && (mat >= beta + p.qlz || mat <= alpha - p.qlz)) return mat;
    int extra = frontier && ply ? sibling[ply-1] : 0;
    if (frontier && b->phase > 6 && ply && beta == alpha + 1 && abs(beta) < SCORE_MATE_IN_MAX) {
        int cached = cached_eval(b);
        if (cached != NO_EVAL) return (p.frc ? with(cached, correction(b, ply)) : cached) + extra;
        const Ply *parent = &path[ply-1];
        int flags = MV_FLAGS(parent->move);
        if (parent->move && (flags == MF_QUIET || flags == MF_DBL_PAWN) && parent->eval != NO_EVAL &&
            -parent->eval + extra >= beta + p.qmargin) return beta;
    }
    int v = evaluate(b);
    if (p.rc && p.qcorr) v = with(v, correction(b, ply));
    if (frontier && ply) child_eval[ply-1] = v;
#ifdef TRACE
    if (frontier && ply && ghost[ply-1] && v < beta && v + ghost[ply-1] >= beta) hit[ply-1] = 1;
#endif
    return v + extra;
}

static int minimum_victim(int needed)
{
    if (needed > PIECE_VAL_MG[PT_QUEEN]) return PT_KING;
    if (needed > PIECE_VAL_MG[PT_ROOK]) return PT_QUEEN;
    if (needed > PIECE_VAL_MG[PT_BISHOP]) return PT_ROOK;
    if (needed > PIECE_VAL_MG[PT_PAWN]) return PT_KNIGHT;
    return PT_PAWN;
}

static int quiescence(Board *b, int alpha, int beta, int ply, bool check, bool frontier);

static int tactical_reply(Board *b, HMove m, int alpha, int beta, int ply, int stand)
{
    if (stand != -SCORE_INF && !MV_IS_PROMO(m) &&
        (stand + PIECE_VAL_MG[victim(b, m)] + p.qdelta < alpha || losing_capture(b, m))) return -SCORE_INF;
    Undo u;
    if (!play(b, m, &u)) return -SCORE_INF;
    if (p.rc) { path[ply].move = m; path[ply].destination = b->sq[MV_TO88(m)] * 64 + MV_TO64(m); }
    int score = -quiescence(b, -beta, -alpha, ply+1, in_check(b, b->side), false);
    unmake_move(b, &u);
    return score;
}

static int quiescence(Board *b, int alpha, int beta, int ply, bool check, bool frontier)
{
    if (exhausted()) return 0;
    if (ply >= MAX_PLY - 1) return evaluate(b);
    TTEntry *entry = tt_probe(b->hash, b->hash_hi);
    HMove hash = entry ? entry->move : MV_NONE;
    if (entry) {
        int score = tt_score_to_search(entry->score, ply);
        if (proves_bound(entry, score, alpha, beta)) return score;
    }
    int original = alpha, stand = -SCORE_INF, best = -SCORE_INF;
    HMove winner = MV_NONE;
    MoveList list;
    if (check) {
        if (is_repetition_or_fifty(b)) return 0;
        list.count = movegen_all(b, list.move);
    } else {
        stand = best = stand_pat(b, alpha, beta, ply, frontier);
        if (best >= beta) {
            if (frontier && ply) child_eval[ply-1] = NO_EVAL;
            return best;
        }
        if (best > alpha) alpha = best;
        if (MV_IS_TACTICAL(hash) && is_pseudo_legal(b, hash)) {
            int score = tactical_reply(b, hash, alpha, beta, ply, stand);
            if (turn.stopped) return 0;
            if (score > best) {
                winner = hash;
                best = score;
                if (score > alpha) alpha = score;
            }
        }
        if (best >= beta) {
            tt_store(b->hash, b->hash_hi, winner, best, 0, TT_LOWER, ply);
            return best;
        }
        list.count = movegen_tactical_q(b, list.move, minimum_victim((int16_t)(alpha - stand - p.qdelta)));
        if (!list.count) return best;
    }
    order_tactics_here(b, &list, hash, check);
    for (int i = 0; i < list.count; ++i) {
        HMove m = pick(&list, i, list.count);
        if (!check && m == hash) continue;
        if (p.qmc && !check && i >= p.qmc && best > -SCORE_MATE_IN_MAX) break;
        int score = tactical_reply(b, m, alpha, beta, ply, stand);
        if (turn.stopped) return 0;
        if (score > best) {
            best = score;
            winner = m;
            if (score > alpha) alpha = score;
            if (score >= beta) break;
        }
    }
    if (check && !winner) return -SCORE_MATE + ply;
    if (best > original) tt_store(b->hash, b->hash_hi, winner, best, 0, best >= beta ? TT_LOWER : TT_EXACT, ply);
    return best;
}

typedef struct {
    int ply, depth, alpha, beta, eval;
    bool pv, check, cut, improving, steady, tactical_hash;
    HMove hash, killer, counter, excluded;
    int extension;
    bool prune_quiets, end_quiets;
    int legal, best;
    HMove winner;
    int surprise;           /* of the last quiet child searched, from the child's side */
    HMove refutation;       /* the reply that refuted it */
    Tried tried;
} Node;

static int search(Board *b, int alpha, int beta, int ply, int depth, bool check, bool cut, bool allow_pass, HMove excluded);

static int reduction(const Node *n, HMove m, int hist, bool gives_check, bool cut)
{
    static const int log256[] = {
          0,   0, 177, 281, 355, 412, 459, 498, 532, 562, 589, 614, 636, 657, 676, 693,
        710, 725, 740, 754, 767, 779, 791, 803, 814, 824, 834, 844, 853, 862, 871, 879,
        887, 895, 903, 910, 917, 924, 931, 938, 944, 951, 957, 963, 969, 975, 980, 986,
        991, 996,1002,1007,1012,1017,1021,1026,1031,1035,1040,1044,1049,1053,1057,1061
    };
    if (n->depth < 3 || n->legal < 2) return 0;
    int d = clamp(n->depth, 0, 63), i = clamp(n->legal + 1, 0, 63);
    int r = clamp((p.lmrb + log256[d] * log256[i] / p.lmrd) >> 8, 1, d - 2);
    if (n->pv) --r;
    if (!n->improving) ++r;
    if (m == n->killer || m == n->counter) --r;
    r -= (hist * p.lmrh) >> 14;
    if (gives_check) --r;
    if (!n->pv && cut) r += p.cutr;
    if (n->steady) --r;     /* cxl */
    if (n->tactical_hash) ++r;
    if (p.ccnt && cutoffs[n->ply+1] > p.ccnt) ++r;
    return clamp(r, 0, n->depth - 2);
}

static inline bool can_prune(const Node *n)
{
    return !n->pv && !n->check && n->legal && n->best > -SCORE_MATE_IN_MAX;
}

static inline bool enough_quiets(const Node *n)
{
    static const int limit[2][5] = {
        {T_LMPN0, T_LMPN1, T_LMPN2, T_LMPN3, T_LMPN4}, {T_LMPI0, T_LMPI1, T_LMPI2, T_LMPI3, T_LMPI4}};
    return n->depth <= 4 && n->tried.nquiet >= limit[n->improving][n->depth] + (n->improving ? p.lmpi : p.lmpn);
}

static inline bool futile(int eval, int child_depth, int alpha)
{
    return child_depth <= 6 && eval + (child_depth ? child_depth * (p.fut ? p.fut : p.rfp) : p.qmargin) <= alpha;
}

static bool skip_quiet(const Board *b, Node *n, HMove m, int hist)
{
    int depth = n->depth;
    if (enough_quiets(n) || n->prune_quiets) { n->end_quiets = true; return true; }
    int child = depth - 1 - reduction(n, m, hist, false, false);
    if (futile(n->eval, child, n->alpha)) {
        int bound = child ? n->eval : n->alpha;
        if (bound > n->best) n->best = bound;
        n->end_quiets = true;
        return true;
    }
    if (depth <= 3 && n->legal >= 4 && hist < -depth * p.hprune) return true;
    return depth <= 4 && !see_ge(b, m, -depth * p.seeq);
}

/* Does the reply that refuted an elder sibling still stand after this move? */
static bool still_there(const Board *b, HMove m, HMove reply)
{
    if (!reply) return true;
    int from = MV_FROM88(m), to = MV_TO88(m), rf = MV_FROM88(reply), rt = MV_TO88(reply);
    return from != rt && to != rt && to != rf && b->sq[rf] && PC_TYPE(b->sq[from]) != PT_KING;
}

static bool try_move(Board *b, Node *n, HMove m, int hist, bool deferred)
{
    if (m == n->excluded) return false;
    bool ordinary = !MV_IS_TACTICAL(m) && !seventh_rank(b, m);
    int depth = n->depth, ply = n->ply;
    if (can_prune(n)) {
        if (ordinary && skip_quiet(b, n, m, hist)) return false;
        if (deferred && depth <= 4 && !see_ge(b, m, -depth * p.seec)) return false;
    }
    int extra = 0;
    if (p.sib && ordinary && n->surprise && !n->pv && !n->check && still_there(b, m, n->refutation))
        extra = n->surprise * p.sib / 8;
    Undo u;
    if (!play(b, m, &u)) return false;
    path[ply].move = m;
    path[ply].destination = b->sq[MV_TO88(m)] * 64 + MV_TO64(m);
    bool check = in_check(b, b->side);
    sibling[ply] = check ? 0 : extra;
    int alpha = n->alpha, beta = n->beta, score, full = depth-1, verdict = 0;
#ifdef TRACE
    unsigned before = turn.nodes;
    ghost[ply] = !check && ordinary && n->surprise && !n->pv && !n->check && still_there(b, m, n->refutation) ? n->surprise / 2 : 0;
    hit[ply] = 0;
    short_by[ply] = -1;
    if (ghost[ply]) ++later;
#endif
    if (!n->legal) {
        int extension = m == n->hash ? n->extension : 0;
        score = -search(b, -beta, -alpha, ply+1, depth-1+extension, check, !n->pv && !n->cut, true, MV_NONE);
    } else {
        int r = ordinary && !n->check ? reduction(n, m, hist, check, n->cut) : 0;
        if (p.capr && deferred && !n->check && depth >= 3) r = clamp(p.capr, 0, depth - 2);
        bool cut = n->pv || !n->cut;
        reduced[ply] = r;
        score = -search(b, -alpha-1, -alpha, ply+1, depth-1-r, check, r || cut, true, MV_NONE);
        reduced[ply] = 0;
#ifdef TRACE
        if (short_by[ply] >= 0 && !turn.stopped) {
            int d = short_depth[ply] > 3 ? 2 : short_depth[ply] - 1, i = short_by[ply] / 10;
            int k = ghost[ply] > short_by[ply] ? 2 : ghost[ply] ? 1 : 0;
            ++near[d][i][k].n;
            near[d][i][k].wrong += score > alpha;
            near[d][i][k].nodes += turn.nodes - before;
        }
        if (ghost[ply] && !turn.stopped) {
            unsigned cost = turn.nodes - before;
            later_nodes += cost;
            if (hit[ply]) {
                int d = clamp(hit[ply] - 1, 0, 7);
                ++would[d].n;
                would[d].wrong += score > alpha;
                would[d].nodes += cost;
            }
        }
        ghost[ply] = 0;
#endif
        if (!turn.stopped && r && score > alpha) {
            sibling[ply] = 0;
            if (p.dser) full += (score > n->best + p.dser && score < SCORE_MATE_IN_MAX) - (score < n->best + 8);
            if (full > depth-1-r) {
                score = -search(b, -alpha-1, -alpha, ply+1, full, check, cut, true, MV_NONE);
                verdict = score > alpha ? 1 : -1;
            }
        }
        if (!turn.stopped && score > alpha && score < beta) {
            sibling[ply] = 0;
            score = -search(b, -beta, -alpha, ply+1, full, check, false, true, MV_NONE);
        }
    }
    sibling[ply] = 0;
#ifdef TRACE
    const bool watch = true;
#else
    const bool watch = p.sib;
#endif
    /* A child cut on its static score says nothing new; keep what an earlier one showed. */
    if (watch && ordinary && !check && !turn.stopped && !n->pv && child_eval[ply] != NO_EVAL &&
        abs(score) < SCORE_MATE_IN_MAX) {
        int gap = -score - child_eval[ply];      /* from the child's side; score <= alpha makes it a lower bound */
        n->surprise = (score <= alpha ? gap > 0 : gap < 0) ? clamp(gap, -400, 400) : 0;
        TTEntry *e = tt_probe(b->hash, b->hash_hi);
        n->refutation = e ? e->move : MV_NONE;
    }
    unmake_move(b, &u);
    if (turn.stopped) return true;
    if (p.refb && verdict) reward_quiet(b, ply, m, verdict * depth_bonus(depth) * p.refb / 4);
    ++n->legal;
    if (score > n->best) {
        n->best = score;
        n->winner = m;
        if (!ply) turn.best = m;
        if (score > alpha) {
            n->alpha = score;
            if (!ply) { turn.raised = m; turn.raised_score = score; }
            if (score >= beta) { ++cutoffs[ply]; learn_cutoff(b, ply, depth, m, &n->tried); return true; }
            if (ply && depth > 3 && depth < 12 && abs(score) < SCORE_MATE_IN_MAX) --n->depth;
        }
    }
    Tried *t = &n->tried;
    if (!MV_IS_TACTICAL(m) && t->nquiet < 64) t->quiet[t->nquiet++] = m;
    if (MV_IS_CAP(m) && t->ncapture < 32) t->capture[t->ncapture++] = m;
    return false;
}

static void children(Board *b, Node *n)
{
    if (n->hash && is_pseudo_legal(b, n->hash) && try_move(b, n, n->hash, history(b->side, n->hash), false)) return;
    MoveList list;
    HMove deferred[32];
    int count = 0;
    list.count = movegen_tactical(b, list.move);
    order_tactics_here(b, &list, MV_NONE, false);
    for (int i = 0; i < list.count; ++i) {
        HMove m = pick(&list, i, list.count);
        if (m == n->hash) continue;
        if (losing_capture(b, m)) {
            if (count < 32) deferred[count++] = m;
        } else if (try_move(b, n, m, 0, false)) return;
    }
    HMove preferred[] = {n->killer, n->counter};
    for (int i = 0; i < 2; ++i) {
        HMove m = preferred[i];
        if (!m || m == n->hash || (i && m == n->killer) || MV_IS_TACTICAL(m)) continue;
        if (is_pseudo_legal(b, m) && try_move(b, n, m, history(b->side, m), false)) return;
    }
    bool only_pushes = can_prune(n) && (n->prune_quiets || enough_quiets(n));
    list.count = movegen_quiet(b, list.move);
    int good, bad;
    order_quiets_here(b, &list, n->ply, &good, &bad);
    n->end_quiets = false;
    for (int i = 0; i < list.count && !n->end_quiets; ++i) {
        HMove m = i < good ? pick(&list, i, good) : i >= bad ? pick(&list, i, list.count) : list.move[i];
        if (only_pushes && !seventh_rank(b, m)) break;
        if (m == n->hash || m == n->killer || m == n->counter) continue;
        if (try_move(b, n, m, list.score[i], false)) return;
    }
    if (n->prune_quiets && can_prune(n)) {
        int bound = n->depth == 1 ? n->alpha : n->eval;
        if (bound > n->best) n->best = bound;
    }
    for (int i = 0; i < count; ++i) if (try_move(b, n, deferred[i], 0, true)) return;
}

static int search(Board *b, int alpha, int beta, int ply, int depth, bool check, bool cut, bool allow_pass, HMove excluded)
{
    if (exhausted()) return 0;
    int original = alpha;
    bool pv = beta - alpha > 1;
    if (ply) {
        child_eval[ply-1] = NO_EVAL;
        if (is_repetition_or_fifty(b) || insufficient(b)) return 0;
        if (alpha < -SCORE_MATE + ply) alpha = -SCORE_MATE + ply;
        if (beta > SCORE_MATE - ply - 1) beta = SCORE_MATE - ply - 1;
        if (alpha >= beta) return alpha;
    }
    if (ply >= MAX_PLY - 1) return evaluate(b);
    if (check && ply < 2 * turn.iteration) ++depth;
    if (depth <= 0) return quiescence(b, alpha, beta, ply, check, !check);

    path[ply+1].killer = MV_NONE;
    cutoffs[ply+2] = 0;
    TTEntry *entry = tt_probe(b->hash, b->hash_hi);
    HMove hash = entry && !excluded ? entry->move : MV_NONE;
    int stored = entry ? tt_score_to_search(entry->score, ply) : SCORE_NONE;
    if (entry && !excluded && ply && !pv && entry->depth >= depth && proves_bound(entry, stored, alpha, beta)) {
        if (p.tthb && stored >= beta && hash && !MV_IS_TACTICAL(hash) && is_pseudo_legal(b, hash))
            reward_quiet(b, ply, hash, depth_bonus(depth) * p.tthb / 4);
        return stored;
    }

    int raw = SCORE_NONE, eval = SCORE_NONE, change = 0;
    int extra = ply && !excluded ? sibling[ply-1] : 0;
    bool improving = false;
    path[ply].eval = NO_EVAL;
    if (!check) {
        int pad = 542 + 60 * depth, mat = material(b);
        if (!pv && depth <= 4 && b->phase > 4 && (mat >= beta + pad || mat <= alpha - pad)) eval = mat;
        else {
            raw = evaluate(b);
            change = correction(b, ply);
            path[ply].eval = eval = with(raw, change);
            if (ply) child_eval[ply-1] = eval;
            improving = eval > path[ply-2].eval;
            int before = path[ply-1].eval;
            HMove prev = path[ply-1].move;
            if (p.evh && ply && prev && !excluded && before != NO_EVAL && !MV_IS_TACTICAL(prev))
                reward(&mem.quiet[b->side ^ 1][MV_FROM64(prev)][MV_TO64(prev)], clamp(-p.evh * (before + eval - 16), -800, 800));
            if (p.hnd && ply && !excluded && before != NO_EVAL) {
                if (reduced[ply-1] >= 3 && eval + before <= 0) ++depth;
                else if (reduced[ply-1] >= 2 && depth >= 2 && eval + before > 100) --depth;
            }
        }
    }

    if (!pv && !check && !excluded) {
        int estimate = eval + extra;
        if (entry && proves_bound(entry, stored, eval - 1, eval + 1)) estimate = stored;
        int margin = depth * p.rfp - depth * (depth-1) / 2 * p.rfpc - (improving ? p.rfpi : 0) + (p.cxm ? abs(change) * p.cxm / 8 : 0);
        if (p.worse && path[ply].eval != NO_EVAL && path[ply-1].move && path[ply-1].eval != NO_EVAL && eval + path[ply-1].eval > 0)
            margin -= p.worse;
        bool possible = depth <= 6 && abs(beta) < SCORE_MATE_IN_MAX;
#ifdef TRACE
        if (verify_at == ply) { possible = false; verify_at = -1; }
        if (possible && estimate - margin >= beta) {
            verify_cut(b, alpha, beta, ply, depth, cut, allow_pass);
        } else if (possible && ply && ghost[ply-1] && estimate == eval && estimate + ghost[ply-1] - margin >= beta)
            hit[ply-1] = depth + 1;
        if (possible && ply && estimate - margin < beta && beta + margin - estimate <= 100) {
            short_by[ply-1] = beta + margin - estimate - 1;
            short_depth[ply-1] = depth;
        }
#endif
        if (possible && estimate - margin >= beta) {
            if (ply) child_eval[ply-1] = NO_EVAL;
            return estimate;
        }
        if (depth <= 2 && alpha > -SCORE_MATE_IN_MAX && estimate + p.razor + 125*depth <= alpha) {
            int score = quiescence(b, alpha, beta, ply, false, false);
            if (turn.stopped || score <= alpha) return score;
        }
        if (allow_pass && depth >= 3 && estimate >= beta + p.nmpg && has_non_pawn_material(b, b->side)) {
            int more = clamp((estimate - beta) * p.nmpx / 1024, 0, 3);
            int r = p.nmpr + clamp(depth / p.nmpd, 0, 6) + more;
            int child = clamp(depth - 1 - r, 0, depth);
            path[ply].move = MV_NONE;
            path[ply].destination = 0;
            sibling[ply] = 0;
            Undo u;
            make_null_move(b, &u);
            int score = -search(b, -beta, 1-beta, ply+1, child, false, false, false, MV_NONE);
            unmake_null_move(b, &u);
            if (turn.stopped) return 0;
            if (score >= beta) return score >= SCORE_MATE_IN_MAX ? beta : score;
        }
        if (p.probc && depth >= 5 && abs(beta) < SCORE_MATE_IN_MAX) {
            int bar = beta + p.probc;
            if (!(entry && entry->depth >= depth - 3 && stored < bar)) {
                MoveList l;
                l.count = movegen_tactical(b, l.move);
                order_tactics_here(b, &l, MV_NONE, false);
                for (int i = 0; i < l.count; ++i) {
                    HMove m = pick(&l, i, l.count);
                    Undo u;
                    if (!see_ge(b, m, clamp(bar - eval, -30000, 30000)) || !play(b, m, &u)) continue;
                    path[ply].move = m;
                    path[ply].destination = b->sq[MV_TO88(m)] * 64 + MV_TO64(m);
                    sibling[ply] = 0;
                    bool gives = in_check(b, b->side);
                    int score = -quiescence(b, -bar, 1-bar, ply+1, gives, false);
                    if (!turn.stopped && score >= bar) score = -search(b, -bar, 1-bar, ply+1, depth-4, gives, !cut, true, MV_NONE);
                    unmake_move(b, &u);
                    if (turn.stopped) return 0;
                    if (score >= bar) {
                        tt_store(b->hash, b->hash_hi, m, score, depth-3, TT_LOWER, ply);
                        return score;
                    }
                }
                entry = tt_probe(b->hash, b->hash_hi);      /* the searches above may have replaced it */
            }
        }
        if (p.spc && entry && depth >= 3 && TT_FLAG(entry) != TT_UPPER && entry->depth >= depth - 4 &&
            abs(beta) < SCORE_MATE_IN_MAX) {
            int now = tt_score_to_search(entry->score, ply);
            if (now >= beta + p.spc && abs(now) < SCORE_MATE_IN_MAX) return beta + p.spc;
        }
    }
    if (depth >= 4 && !hash && !excluded) --depth;
    else if (p.iirc && cut && !pv && !excluded && depth >= 6 && entry && entry->depth + p.iirc <= depth) --depth;
    int extension = 0;
    if (entry) stored = tt_score_to_search(entry->score, ply);
    if (depth >= p.semin && hash && entry && ply && ply < 2 * turn.iteration &&
        (TT_FLAG(entry) == TT_LOWER || TT_FLAG(entry) == TT_EXACT) &&
        entry->depth >= depth - 3 && abs(stored) < SCORE_MATE_IN_MAX && is_pseudo_legal(b, hash)) {
        int target = stored - depth * p.sem / 2;
        int other = search(b, target-1, target, ply, (depth-1)/2, check, cut, false, hash);
        if (turn.stopped) return 0;
        if (other < target) extension = !pv && other < target - p.sed ? 2 : 1;
        else if (target >= beta) return target;
        else if (stored >= beta) extension = -2;
        else if (cut) extension = -p.sneg;
    }
    HMove previous = path[ply-1].move;
    Node n = {
        .ply = ply, .depth = depth, .alpha = alpha, .beta = beta, .eval = eval,
        .pv = pv, .check = check, .cut = cut, .improving = improving, .steady = p.cxl && abs(change) >= p.cxl,
        .tactical_hash = p.ttcr && hash && MV_IS_CAP(hash),
        .hash = hash, .excluded = excluded, .extension = extension,
        .killer = path[ply].killer, .counter = mem.counter[b->side ^ 1][MV_FROM64(previous)][MV_TO64(previous)],
        .prune_quiets = !pv && !check && futile(eval, depth-1, alpha), .best = -SCORE_INF
    };
    children(b, &n);
    if (turn.stopped) return 0;
    if (!n.legal) return excluded ? alpha : check ? -SCORE_MATE + ply : 0;
    if (excluded) return n.best;

    int flag = n.best <= original ? TT_UPPER : n.best >= beta ? TT_LOWER : TT_EXACT;
    if (raw != SCORE_NONE && abs(n.best) < SCORE_MATE_IN_MAX &&
        (!MV_IS_TACTICAL(n.winner) || (p.lfl && flag == TT_UPPER))) {
        int from = p.rc ? eval : raw;
        if (flag == TT_EXACT || (flag == TT_LOWER ? n.best > from : n.best < from)) learn(b, ply, n.depth, n.best - from, change);
    }
    if (flag == TT_UPPER && n.depth >= 2 && previous && !MV_IS_TACTICAL(previous))
        reward(&mem.quiet[b->side ^ 1][MV_FROM64(previous)][MV_TO64(previous)], depth_bonus(n.depth) * p.pcm / 2);
    tt_store(b->hash, b->hash_hi, n.winner, n.best, n.depth, flag, ply);
    return n.best;
}

#ifdef TRACE
/* Search one in 256 of the nodes that reverse futility cuts, on a copy of everything it could disturb. */
static void verify_cut(Board *b, int alpha, int beta, int ply, int depth, bool cut, bool allow_pass)
{
    static unsigned count;
    static bool busy;
    if (busy || !ply || ++count % 256) return;
    busy = true;
    static char *room;
    size_t tt = (size_t)g_nbuckets * sizeof(TTBucket), at = 0;
    struct { void *what; size_t size; } part[] = {
        {g_tt, tt}, {&mem, sizeof mem}, {g_eval_tt, sizeof g_eval_tt}, {stack, sizeof stack}, {&turn, sizeof turn},
        {sibling, sizeof sibling}, {reduced, sizeof reduced}, {child_eval, sizeof child_eval},
        {ghost, sizeof ghost}, {hit, sizeof hit}, {would, sizeof would}, {&later, sizeof later}, {&later_nodes, sizeof later_nodes},
        {g_nnue_acc, sizeof g_nnue_acc}, {keys, sizeof keys}, {&g_misses, sizeof g_misses}, {near, sizeof near}, {short_by, sizeof short_by}, {short_depth, sizeof short_depth}};
    enum { PARTS = sizeof part / sizeof *part };
    if (!room) { size_t all = 0; for (int i = 0; i < PARTS; ++i) all += part[i].size; room = malloc(all); }
    for (int i = 0; i < PARTS; ++i) { memcpy(room + at, part[i].what, part[i].size); at += part[i].size; }
    Board keep = *b;
    turn.limit = 0;
    verify_at = ply;
    int score = search(b, alpha, beta, ply, depth, false, cut, allow_pass, MV_NONE);
    verify_at = -1;
    ++reverse[depth].n;
    reverse[depth].wrong += score < beta;
    reverse[depth].nodes += turn.nodes;
    at = 0;
    for (int i = 0; i < PARTS; ++i) { memcpy(part[i].what, room + at, part[i].size); at += part[i].size; }
    reverse[depth].nodes -= turn.nodes;
    *b = keep;
    busy = false;
}
#endif

#ifdef REPLY
static HMove skipped;       /* a root move to leave out, for the second choice */
static bool resume;         /* go on from the previous search of this same position: no new age, start at its depth */
static Result previous;
#else
enum { skipped = MV_NONE, resume = false };
static const Result previous;
#endif

static Result choose(Board *b, uint32_t nodes)
{
    turn = (Turn){.limit = nodes};
    memset(stack, 0, sizeof stack);
    memset(sibling, 0, sizeof sibling);
    memset(reduced, 0, sizeof reduced);
    memset(cutoffs, 0, sizeof cutoffs);
    path[-1].eval = path[-2].eval = NO_EVAL;
    if (!resume) {
        tt_new_age();
        age_history();
    }
    HMove moves[256];
    int legal = movegen_legal(b, moves);
    bool check = in_check(b, b->side);
    if (!legal) return (Result){.score = check ? -SCORE_MATE : 0};
    if (legal == 1) return (Result){moves[0], evaluate(b), 1, 1};
    Result result = resume ? previous : (Result){.move = moves[0]};
    for (int d = resume ? clamp(previous.depth, 1, MAX_PLY - 1) : 1; d < MAX_PLY; ++d) {
        turn.iteration = d;
        turn.raised = MV_NONE;
        int delta = p.asp, alpha = -SCORE_INF, beta = SCORE_INF, score;
        if (d >= 4 && abs(result.score) < SCORE_MATE_IN_MAX) {
            alpha = result.score - delta;
            beta = result.score + delta;
        }
        for (;;) {
            score = search(b, alpha, beta, 0, d, check, false, true, skipped);
            if (turn.stopped || (score > alpha && score < beta)) break;
            int wider = delta * 2 + delta / 2;
            if (score <= alpha) alpha = wider > 1000 ? -SCORE_INF : alpha - delta;
            else beta = wider > 1000 ? SCORE_INF : beta + delta;
            delta = wider;
        }
        if (turn.stopped && d > 1) {
            if (turn.raised && turn.raised != result.move && turn.raised_score >= result.score) {
                result.move = turn.raised;
                result.score = turn.raised_score;
            }
            break;
        }
        if (turn.best) result = (Result){turn.best, score, d, turn.nodes};
        if (turn.stopped || abs(score) > SCORE_MATE_IN_MAX) break;
    }
    result.nodes = turn.nodes;
    return result;
}

static void forget(void) { tt_clear(); clear_evaluation(); clear_history(); }

static void load_line(Board *b, char *line)
{
    line[strcspn(line, "\r\n")] = 0;
    char *moves = strchr(line, '\t');
    if (moves) *moves++ = 0;
    if (!board_set_fen(b, line)) abort();
    if (moves) for (char *s = strtok(moves, " "); s; s = strtok(NULL, " ")) {
        Undo u;
        HMove m = move_from_str(b, s);
        if (!m || !make_move(b, m, &u)) abort();
    }
    nnue_refresh_slot(b, &g_nnue_acc[0]);
    g_nnue_acc[0].dirty_w = g_nnue_acc[0].dirty_b = 0;
    b->acc = g_nnue_acc;
    keys_scan(b, keys[0]);
}

static int *parameter(const char *name)
{
#define P(n, value) if (!strcmp(name, #n)) return &p.n;
    PARAMETERS(P)
#undef P
    return NULL;
}

int main(int argc, char **argv)
{
    unsigned cap = argc > 1 ? strtoul(argv[1], NULL, 10) : 0;
    if (!cap || cap % 64) return 1;
    board_init_tables();
    nnue_init();
    memory_init();
    if (!tt_init(1u << 20)) return 2;
    static Board b;
    board_set_startpos(&b);
    forget();
    static char input[16384];
    char text[8];
    printf("ready\n");
    fflush(stdout);
    while (fgets(input, sizeof input, stdin)) {
        if (!strncmp(input, "quit", 4)) break;
#ifdef TRACE
        if (!strncmp(input, "trace", 5)) {
            printf("{\"counts\":%llu,\"later\":%llu,\"later_nodes\":%llu", all_nodes, later, later_nodes);
            for (int k = 0; k < 2; ++k) {
                printf(k ? ",\"reverse\":[" : ",\"would\":[");
                for (int d = 0; d < 8; ++d)
                    printf("%s[%llu,%llu,%llu]", d ? "," : "", k ? reverse[d].n : would[d].n, k ? reverse[d].wrong : would[d].wrong,
                           k ? reverse[d].nodes : would[d].nodes);
                printf("]");
            }
            printf(",\"near\":[");
            for (int i = 0; i < 90; ++i) printf("%s[%llu,%llu,%llu]", i ? "," : "", near[i/30][i/3%10][i%3].n, near[i/30][i/3%10][i%3].wrong, near[i/30][i/3%10][i%3].nodes);
            printf("]}\n");
            fflush(stdout);
            continue;
        }
#endif
        if (!strncmp(input, "new", 3)) {
            forget();
            printf("ready\n");
#ifdef REPLY
        } else if (!strncmp(input, "limit ", 6)) {      /* counts for every search from now on */
            cap = strtoul(input + 6, NULL, 10);
            if (!cap || cap % 64) return 4;
            printf("ok\n");
        } else if (!strncmp(input, "resume", 6)) {      /* the next search only */
            resume = previous.move != MV_NONE;
            printf("ok\n");
        } else if (!strncmp(input, "skip ", 5)) {       /* skip MOVE FEN: the best other move */
            char *space = strchr(input + 5, ' ');
            *space = 0;
            load_line(&b, space + 1);
            skipped = move_from_str(&b, input + 5);
            Result r = skipped ? choose(&b, cap) : (Result){0};
            skipped = MV_NONE;
            move_to_str(r.move, text);
            printf("[\"%s\",%d,%d,%u]\n", text, r.score, r.depth, (unsigned)r.nodes);
#endif
        } else if (!strncmp(input, "set ", 4)) {
            char name[32];
            int value;
            int *where = sscanf(input + 4, "%31s %d", name, &value) == 2 ? parameter(name) : NULL;
            if (!where) { printf("unknown\n"); fflush(stdout); return 3; }
            *where = value;
            g_eval_mask = p.rc ? 65535u : 131071u;
            if (where == &p.rc && !p.rc) p.qcorr = 0;
            printf("ok\n");
        } else if (!strncmp(input, "names", 5)) {
#define P(n, value) printf(#n "=%d ", p.n);
            PARAMETERS(P)
#undef P
            printf("\n");
        } else {
            load_line(&b, input);
            g_misses = 0;
            Result r = choose(&b, cap);
#ifdef REPLY
            resume = false;
            previous = r;
#endif
#ifdef TRACE
            all_nodes += r.nodes;
#endif
            move_to_str(r.move, text);
#ifdef REPLY    /* also the reply it expects, taken as search.c takes res->ponder_move */
            char expected[8] = "-";
            Undo u;
            if (r.move && make_move(&b, r.move, &u)) {
                TTEntry *e = tt_probe(b.hash, b.hash_hi);
                if (e && e->move && is_pseudo_legal(&b, e->move)) move_to_str(e->move, expected);
                unmake_move(&b, &u);
            }
            printf("[\"%s\",%d,%d,%u,%u,\"%s\"]\n", text, r.score, r.depth, (unsigned)r.nodes, g_misses, expected);
#else
            printf("[\"%s\",%d,%d,%u,%u]\n", text, r.score, r.depth, (unsigned)r.nodes, g_misses);
#endif
        }
        fflush(stdout);
    }
    return 0;
}
