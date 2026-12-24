/* The H64 tree is fixed. Only observation is allowed to materialize a
 * skipped NNUE evaluation. Restore the direct-mapped cache cell, and
 * check the complete search trace against an independent clean build. */
static uint32_t visits[26][26][3];

static int bucket(int excess)
{
    return excess < 0 ? 0 : excess >= 96 ? 25 : 1 + excess / 4;
}

static Score observe_bound(const Board *b, Score beta, int raw, int corrected)
{
    EvalEntry *slot = &g_eval_tt[b->hash & EVAL_TT_MASK];
    EvalEntry saved = *slot;
    Score actual = eval_position(b);
    if (slot->key16 != (b->hash_hi | 1u) || slot->score != actual) abort();
    uint32_t *row = visits[bucket(raw - beta)][bucket(corrected - beta)];
    row[0]++;
    row[1] += actual < beta;
    row[2] += actual <= beta - 100;
    if (corrected < beta + Q_MARGIN) return actual;
    *slot = saved;
    return beta;
}
