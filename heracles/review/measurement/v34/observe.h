/* Host only. Inserted after the search helpers in an isolated 3.3 unity
 * build. One process per side and opening. Output one record per search. */
#include <assert.h>
#include <stdio.h>

#ifndef HERACLES_SB
#include "pesto.h"
static int stand, misses, eligible, rounding[4], cuts[3][2][3];

static int taper(int mg, int eg, int phase)
{
    return (mg * phase + eg * (24-phase)) / 24;
}

static Score observe_q(const Board *b, Score alpha, Score beta, int ply, int mode)
{
    ++stand;
    int mat = b->side == WHITE ? b->mat : -b->mat;
    int hit = g_eval_tt[b->hash & EVAL_TT_MASK].key16 == (b->hash_hi | 1u);
    Score actual = eval_position_lazy(b, alpha, beta);
    if (b->phase <= 6 || hit || mat >= beta+450 || mat <= alpha-450) return actual;
    ++misses;
    if (mode || !ply || beta != alpha+1 || abs(beta) >= SCORE_MATE_IN_MAX) return actual;
    HMove m = g_ctx.move_stack[ply-1];
    int parent = g_ctx.eval_stack[ply-1];
    if (!m || MV_IS_TACTICAL(m) || (m & MF_CASTLE_K) || parent == SCORE_NONE) return actual;
    ++eligible;
    const NnueAcc *a = b->acc;
    assert(a && a->mv_from == MV_FROM88(m) && a->mv_to == MV_TO88(m));
    assert(!a->cap_pc && !a->rk_pc && a->mv_pc == a->mv_to_pc);
    int phase = b->phase > 24 ? 24 : b->phase;
    int flip = b->side == BLACK ? 56 : 0;  /* mover, not child */
    int p = PC_TYPE(a->mv_pc)-1, f = MV_FROM64(m)^flip, t = MV_TO64(m)^flip;
    int from = taper(pesto_pst[0][p][f], pesto_pst[1][p][f], phase);
    int to = taper(pesto_pst[0][p][t], pesto_pst[1][p][t], phase);
    /* Independent reference: rescan the board and truncate each complete
     * sum, as in the original pilot. Orient both sums to the mover. */
    int child[2] = {0}, prev[2];
    for (int i = 0; i < 64; ++i) {
        int pc = b->sq[SQ88_TBL[i]];
        if (!pc) continue;
        int sign = PC_COLOR(pc) == b->side ? -1 : 1;
        int sq = i ^ (PC_COLOR(pc) == WHITE ? 56 : 0);
        for (int k = 0; k < 2; ++k)
            child[k] += sign * pesto_pst[k][PC_TYPE(pc)-1][sq];
    }
    for (int k = 0; k < 2; ++k)
        prev[k] = child[k] + pesto_pst[k][p][f] - pesto_pst[k][p][t];
    int exact = taper(prev[0],prev[1],phase) - taper(child[0],child[1],phase);
    int error = abs(exact - (from-to));
    assert(error < 4);
    ++rounding[error];
    int guess[] = {-parent, -parent+from-to, -parent+exact};
    for (int j = 0; j < 3; ++j) {
        for (int k = 0; k < 2; ++k) {
            if (guess[j] < beta + (k ? 32 : 64)) continue;
            ++cuts[j][k][0];
            cuts[j][k][1] += actual < beta;
            cuts[j][k][2] += actual <= beta-100;
        }
    }
    return actual;
}

static void report(void)
{
    fprintf(stderr, "%d %d %d", stand, misses, eligible);
    for (int i = 0; i < 4; ++i) fprintf(stderr, " %d", rounding[i]);
    for (int j = 0; j < 3; ++j)
        for (int k = 0; k < 2; ++k)
            for (int s = 0; s < 3; ++s) fprintf(stderr, " %d", cuts[j][k][s]);
    fputc('\n', stderr);
    stand = misses = eligible = 0;
    memset(rounding, 0, sizeof rounding);
    memset(cuts, 0, sizeof cuts);
}

#else
/* Tags and last writers are diagnostic only. The predictor reads untagged
 * int16_t cells even on a collision, just as a 64 KiB port would. */
typedef struct {
    uint64_t key, board;
    int16_t value;
    int written;
} Cell;
typedef struct {
    int x[5], reuse[2];
    uint64_t key[2], board;
} AtEntry;
static Cell cells[2][2][8192];
static AtEntry entry[MAX_PLY];
static int reuse[2][4];
static int64_t sums[3][6][6]; /* all, exact, no identical-board last writer */
static int64_t mse[3];

static void observe_entry(const Board *b, int ply)
{
    AtEntry *e = &entry[ply];
    int stm = b->side, ci = corr_cont_idx(ply);
    e->board = ((uint64_t)b->hash_hi << 32) | b->hash;
    e->x[0] = 1;
    e->x[1] = g_sb.corr_pawn[stm][SB_PKEY(b, ply) & 16383];
    e->x[2] = ci < 0 ? 0 : g_sb.corr_cont[stm][ci];
    for (int j = 0; j < 2; ++j) {
        int color = stm ^ j;
        uint64_t key = 0;
        for (int i = 0; i < b->npcount[color]; ++i) {
            int sq = b->nplist[color][i], pc = b->sq[sq];
            const PcSqEntry *v = &PCSQ_TBL[pc][sq];
            key ^= ((uint64_t)v->zob_hi << 32) | v->zob;
        }
        e->key[j] = key;
        Cell *c = &cells[stm][color][key & 8191];
        e->x[3+j] = c->value;
        e->reuse[j] = !c->written ? 0 : c->key != key ? 1 : c->board != e->board ? 2 : 3;
    }
}

static void observe_update(const Board *b, int ply, int depth, int best, int raw, int corrected, int flag)
{
    const AtEntry *e = &entry[ply];
    assert(e->board == (((uint64_t)b->hash_hi << 32) | b->hash));
    assert(corrected == raw + ((e->x[1]+e->x[2]) >> 4));
    int x[6];
    memcpy(x, e->x, sizeof e->x);
    x[5] = best-raw;
    int residual = best-corrected;
    for (int k = 0; k < 3; ++k) {
        if (k == 1 && flag != TT_EXACT) continue;
        if (k == 2 && (e->reuse[0] == 3 || e->reuse[1] == 3)) continue;
        mse[k] += (int64_t)residual*residual;
        for (int i = 0; i < 6; ++i)
            for (int j = i; j < 6; ++j) sums[k][i][j] += (int64_t)x[i]*x[j];
    }
    int bonus = residual*depth/8;
    if (bonus > 256) bonus = 256;
    if (bonus < -256) bonus = -256;
    for (int j = 0; j < 2; ++j) {
        ++reuse[j][e->reuse[j]];
        Cell *c = &cells[b->side][b->side^j][e->key[j] & 8191];
        corr_grav(&c->value, bonus);
        c->key = e->key[j];
        c->board = e->board;
        c->written = 1;
    }
}

static void report(void)
{
    for (int i = 0; i < 2; ++i)
        for (int j = 0; j < 4; ++j) fprintf(stderr, "%d ", reuse[i][j]);
    for (int k = 0; k < 3; ++k) {
        fprintf(stderr, "%lld ", (long long)mse[k]);
        for (int i = 0; i < 6; ++i)
            for (int j = i; j < 6; ++j) fprintf(stderr, "%lld ", (long long)sums[k][i][j]);
    }
    fputc('\n', stderr);
    memset(reuse, 0, sizeof reuse);
    memset(sums, 0, sizeof sums);
    memset(mse, 0, sizeof mse);
}
#endif
