/* Interpreter-only. Recompute both views from the board, without the move
 * directory, lazy sync, piece lists, packed clipping routine or cached scores. */
#ifdef __m68k__
static void slow_views(const Board *b, NnueAcc *a)
{
    a->dirty_w = a->dirty_b = 0;
    for (int view = 0; view < 2; ++view) {
        int32_t *dst = view ? a->b : a->w;
        int flip = view ? 0x70 : 0;
        for (int s = 0; s < 128; ++s)
            if (!(s & 8) && b->sq[s] == MAKE_PC(view, PT_KING) && (s & 4)) flip ^= 7;
        if (view) a->b_xor = flip;
        else a->w_xor = flip;
        memcpy(dst, g_nnue_b0, sizeof a->w);
        for (int s = 0; s < 128; ++s) {
            if (s & 8 || !b->sq[s]) continue;
            unsigned p = b->sq[s] ^ (view*8);
            int row = 6*(p >> 3)+(p & 7)-1;
            int sq = (s ^ flip) % 8 + 8*((s ^ flip) / 16);
            const int32_t *weight = g_nnue_w0[row][sq];
            for (int j = 0; j < NNUE_H2; ++j) dst[j] = (uint32_t)dst[j]+(uint32_t)weight[j];
        }
    }
}

static int slow_score(const Board *b, const NnueAcc *a)
{
    int bucket = NNUE_PHASE_BKT[b->phase > 24 ? 24 : b->phase];
    int32_t score = g_nnue_b1[bucket];
    for (int j = 0; j < NNUE_H; ++j) {
        uint32_t x = ((j >= NNUE_H2) ^ b->side ? a->b : a->w)[j % NNUE_H2];
        int low = (int16_t)x, high = (int16_t)((x-(uint32_t)low) >> 16);
        int lo = low <= 0 ? 0 : low >= 508 ? 127 : low/4;
        int hi = high <= 0 ? 0 : high >= 508 ? 127 : high/4;
        score += g_nnue_lut[bucket][j][lo][0] + g_nnue_lut[bucket][j][hi][1];
    }
    int result = score >= 0 ? score/16 : -((-score+15)/16);
    return (int16_t)(result + (b->side ? -b->mat : b->mat));
}

static unsigned visits, ordinary, crossings, others;

static int walk_views(Board *b, int depth)
{
    HMove moves[MV_STRIDE];
    int n = movegen_all(b, moves);
    NnueAcc before = *b->acc, correct;
    for (int i = 0; i < n; ++i) {
        Undo u;
        if (!make_move(b, moves[i], &u)) continue;
        NnueAcc *cur = b->acc;
        if (b->phase > 6) {
            slow_views(b, &correct);
            NnueAcc dirty = *cur;
            EvalEntry *slot = &g_eval_tt[b->hash & EVAL_TT_MASK];
            slot->key16 = b->hash_hi | 1;
            slot->score = -1234;
            if (eval_position(b) != -1234 || memcmp(&dirty, cur, sizeof dirty)) return 0;
            slot->key16 = 0;
            int expected = slow_score(b, &correct);
            if (eval_position(b) != expected || slot->score != expected ||
                slot->key16 != (b->hash_hi | 1) ||
                memcmp(cur, &correct, offsetof(NnueAcc, mv_pc)) ||
                memcmp(&cur->mv_pc, &dirty.mv_pc, sizeof dirty - offsetof(NnueAcc, mv_pc))) return 0;
            ++visits;
            if (dirty.dirty_w == 2 || dirty.dirty_b == 2) ++crossings;
            else if (dirty.rk_pc || dirty.cap_pc || dirty.mv_to_pc != dirty.mv_pc) ++others;
            else ++ordinary;
            if (depth > 1 && !walk_views(b, depth-1)) return 0;
        }
        unmake_move(b, &u);
        if (memcmp(&before, b->acc, sizeof before)) return 0;
        slow_views(b, &correct);
        if (memcmp(b->acc, &correct, offsetof(NnueAcc, mv_pc))) return 0;
    }
    return 1;
}

uint64_t check_views(Board *b, int depth)
{
    visits = ordinary = crossings = others = 0;
    b->acc = g_nnue_acc;
    nnue_refresh_slot(b, b->acc);
    int ok = walk_views(b, depth);
    b->acc = NULL;
    /* The mailbox transports only the low 32 bits of perft. */
    if (!ok || visits != ordinary+crossings+others || ordinary >= 4096 ||
        crossings >= 512 || others >= 2048) return 0;
    return ordinary | (crossings << 12) | (others << 21);
}
#endif
