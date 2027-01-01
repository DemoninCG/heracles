/* What carries over from earlier searches, and how it orders moves. */
#include <string.h>
#include "policy.h"

static struct {
    int quiet[2][64][64];      /* side, from, to */
    HMove counter[2][64][64];  /* side and squares of the preceding move */
    int capture[16][64][8];    /* attacker, destination, victim type */
    int continuation[2][32768];
    int pawn_error[32768], sequence_error[16384];
} memory;

void clear_history(void)
{
    memset(&memory, 0, sizeof memory);
}

void age_history(void)
{
    for (int side = 0; side < 2; ++side)
        for (int from = 0; from < 64; ++from)
            for (int to = 0; to < 64; ++to) {
                int *h = &memory.quiet[side][from][to];
                *h = (*h * T_AGE) >> 3;
            }
}

/* Main search learns systematic errors of the static evaluation. Rebuild
 * the pawn key from the board; the release stores its keys at square + 8. */
static int *pawn_error(const Board *b)
{
    int key = b->side;
    for (int side = 0; side < 2; ++side)
        for (int i = 0; i < b->pwcount[side]; ++i)
            key ^= PCSQ_TBL[MAKE_PC(side, PT_PAWN)][b->pwlist[side][i] + 8].pad;
    return &memory.pawn_error[key];
}

static int *sequence_error(int ply)
{
    int last = path[ply-1].destination, prev = path[ply-2].destination;
    if (!last || !prev) return NULL;
    return &memory.sequence_error[(last << 4) ^ prev];
}

int corrected(const Board *b, int ply, int raw)
{
    if (abs(raw) >= SCORE_MATE_IN_MAX) return raw;
    int *sequence = sequence_error(ply);
    int correction = *pawn_error(b) + (sequence ? *sequence : 0);
    return clamp(raw + ((correction * T_CORRG) >> 8),
                 1 - SCORE_MATE_IN_MAX, SCORE_MATE_IN_MAX - 1);
}

void learn_error(const Board *b, int ply, int depth, int error)
{
    int bonus = clamp(error * depth / 8, -256, 256);
    int *pawn = pawn_error(b), *sequence = sequence_error(ply);
    *pawn += bonus - ((*pawn * abs(bonus)) >> 10);
    if (sequence) *sequence += bonus - ((*sequence * abs(bonus)) >> 10);
}

int history(int side, HMove m)
{
    return memory.quiet[side][MV_FROM64(m)][MV_TO64(m)];
}

HMove counter_move(int side, HMove previous)
{
    return memory.counter[side][MV_FROM64(previous)][MV_TO64(previous)];
}

static int *capture_history(const Board *b, HMove m)
{
    return &memory.capture[b->sq[MV_FROM88(m)]][MV_TO64(m)][victim(b, m)];
}

/* Keep 3.6's indexing: a different pattern of collisions changes play. */
static int *continuation(const Board *b, int ply, HMove m, int back)
{
    extern uint16_t ch_prefix[1024]; /* generated in board.c */
    int previous = path[ply-back].destination;
    if (!previous) return NULL;
    int key = b->sq[MV_FROM88(m)] | (MV_TO88(m) << 7);
    return &memory.continuation[back-1][ch_prefix[previous] ^ key];
}

static void reward(int *cell, int bonus)
{
    if (cell) *cell = clamp(*cell + bonus - ((*cell * abs(bonus)) >> 13), -8000, 8000);
}

static void reward_quiet(const Board *b, int ply, HMove move, int bonus)
{
    reward(&memory.quiet[b->side][MV_FROM64(move)][MV_TO64(move)], bonus);
    for (int back = 1; back <= 2; ++back)
        reward(continuation(b, ply, move, back), bonus * T_CONTB / 4);
}

static int depth_bonus(int depth)
{
    return clamp(T_HBM * depth * depth, 0, T_HBX);
}

void learn_cutoff(const Board *b, int ply, int depth, HMove move, const Tried *tried)
{
    int bonus = depth_bonus(depth);
    if (!MV_IS_TACTICAL(move)) {
        HMove prev = path[ply-1].move;
        path[ply].killer = move;
        if (prev) memory.counter[b->side ^ 1][MV_FROM64(prev)][MV_TO64(prev)] = move;
        reward_quiet(b, ply, move, bonus);
        for (int i = 0; i < tried->nquiet; ++i)
            reward_quiet(b, ply, tried->quiet[i], -bonus * T_MALUS / 4);
    } else if (MV_IS_CAP(move)) {
        reward(capture_history(b, move), bonus);
    }
    for (int i = 0; i < tried->ncapture; ++i)
        reward(capture_history(b, tried->capture[i]), -bonus);
}

void credit_parent(int side, HMove previous, int depth)
{
    reward(&memory.quiet[side][MV_FROM64(previous)][MV_TO64(previous)],
           depth_bonus(depth) * T_PCM / 2);
}

/* Selection sort and the partition below preserve tie order, including
 * which moves are displaced by a swap. A stable sort changes the search. */
static void sort_moves(MoveList *list, int start, int end)
{
    for (int i = start; i < end; ++i) {
        int best = i;
        for (int j = i+1; j < end; ++j)
            if (list->score[j] > list->score[best]) best = j;
        HMove move = list->move[i];
        int score = list->score[i];
        list->move[i] = list->move[best];
        list->score[i] = list->score[best];
        list->move[best] = move;
        list->score[best] = score;
    }
}

void order_tactics(const Board *b, MoveList *list, HMove hash, bool evading)
{
    for (int i = 0; i < list->count; ++i) {
        HMove m = list->move[i];
        int score = 0;
        if (MV_IS_CAP(m))
            score = 256 * victim(b, m) - 8 * PC_TYPE(b->sq[MV_FROM88(m)])
                    + (*capture_history(b, m) >> 5);
        if (MV_IS_PROMO(m)) score += 256 * MV_PROMO_PT(m);
        if (evading)
            score = MV_IS_TACTICAL(m) ? 16000 + score : history(b->side, m);
        if (m == hash) score = evading ? 30000 : -30000;
        list->score[i] = score;
    }
    sort_moves(list, 0, list->count);
}

void order_quiets(const Board *b, MoveList *list, int ply)
{
    int positive = 0, negative = list->count;
    for (int i = 0; i < list->count; ++i) {
        HMove m = list->move[i];
        if (seventh_rank(b, m)) {
            list->move[i] = list->move[positive];
            list->move[positive] = m;
            list->score[positive++] = 10000;
        }
    }
    /* Group by sign. Unseen moves keep their order after partitioning. */
    for (int i = positive; i < negative; ) {
        HMove m = list->move[i];
        int score = 2 * history(b->side, m);
        for (int back = 1; back <= 2; ++back) {
            int *h = continuation(b, ply, m, back);
            if (h) score += *h;
        }
        score >>= 2;
        if (score > 0) {
            list->move[i++] = list->move[positive];
            list->move[positive] = m;
            list->score[positive++] = score;
        } else if (score < 0) {
            list->move[i] = list->move[--negative];
            list->move[negative] = m;
            list->score[negative] = score;
        } else ++i;
    }
    for (int i = positive; i < negative; ++i) list->score[i] = 0;
    sort_moves(list, 0, positive);
    sort_moves(list, negative, list->count);
}
