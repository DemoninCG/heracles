/* Q2: in a null window only, return beta instead of evaluating a real
 * quiet child. Do not store the prediction in the cache or the TT. */
#ifdef Q_TABLE
#include "pesto.h"
static int16_t delta_pst[25][6][64];

static void init_delta(void)
{
    static int ready;
    if (ready) return;
    for (int phase = 0; phase <= 24; ++phase)
        for (int p = 0; p < 6; ++p)
            for (int i = 0; i < 64; ++i)
                delta_pst[phase][p][i] = (phase * pesto_pst[0][p][i] +
                                          (24-phase) * pesto_pst[1][p][i]) / 24;
    ready = 1;
}
#endif

static inline Score quiet_stand(const Board *b, Score alpha, Score beta, int ply, int mode)
{
    if (b->phase > 4) {
        Score mat = b->side == WHITE ? b->mat : -b->mat;
        if (mat >= beta+450 || mat <= alpha-450) return mat;
    }
    if (!mode && b->phase > 6 && ply && beta == alpha+1 &&
        beta < SCORE_MATE_IN_MAX && beta > -SCORE_MATE_IN_MAX) {
        const EvalEntry *e = &g_eval_tt[b->hash & EVAL_TT_MASK];
        if (e->key16 == (b->hash_hi | 1u)) return e->score;
        HMove m = g_ctx.move_stack[ply-1];
        Score parent = g_ctx.eval_stack[ply-1];
        if (m && !(m & (MF_CAPTURE | MF_PROMO_N | MF_CASTLE_K)) && parent != SCORE_NONE) {
            int score = -parent;
#ifdef Q_TABLE
            /* All PeSTO positional entries lie within [-167,187]. */
            if (score >= beta + Q_MARGIN + 354) return beta;
            if (score < beta + Q_MARGIN - 354) return eval_position(b);
            int flip = b->side == BLACK ? 56 : 0;
            int piece = PC_TYPE(b->acc->mv_pc)-1;
            const int16_t *pst = delta_pst[b->phase > 24 ? 24 : b->phase][piece];
            score += pst[MV_FROM64(m)^flip] - pst[MV_TO64(m)^flip];
#endif
            if (score >= beta + Q_MARGIN) return beta;
        }
    }
    return eval_position(b);
}
