#ifndef SIMPLE_POLICY_H
#define SIMPLE_POLICY_H

#include <stdbool.h>
#include <stdlib.h>
#include "player.h"
#include "eval.h"
#include "movegen.h"
#include "tt.h"
#include "tune.h"

static inline int clamp(int x, int low, int high)
{
    return x < low ? low : x > high ? high : x;
}

static inline int material(const Board *b)
{
    return b->side == WHITE ? b->mat : -b->mat;
}

static inline int victim(const Board *b, HMove move)
{
    return MV_FLAGS(move) == MF_EP ? PT_PAWN : PC_TYPE(b->sq[MV_TO88(move)]);
}

static inline bool seventh_rank(const Board *b, HMove move)
{
    return PC_TYPE(b->sq[MV_FROM88(move)]) == PT_PAWN &&
           REL_RANK(b->side, MV_TO88(move)) == 6;
}

/* path[-1] and path[-2] are empty before the root. */
enum { NO_EVAL = 32767 };
typedef struct {
    HMove move, killer;
    int destination;  /* piece after moving * 64 + square; 0 for a pass */
    int eval;
} Ply;
extern Ply *const path;

/* Release limits on the moves that participate in history updates. */
typedef struct {
    HMove quiet[64], capture[32];
    int nquiet, ncapture;
} Tried;

void clear_evaluation(void);
int cached_eval(const Board *b);
void clear_history(void);
void age_history(void);
int corrected(const Board *b, int ply, int raw);
void learn_error(const Board *b, int ply, int depth, int error);
int history(int side, HMove m);
HMove counter_move(int side, HMove previous);
void learn_cutoff(const Board *b, int ply, int depth, HMove move, const Tried *tried);
void credit_parent(int side, HMove previous, int depth);

typedef struct {
    HMove move[256];
    int score[256];
    int count;
} MoveList;

void order_tactics(const Board *b, MoveList *list, HMove hash, bool evading);
void order_quiets(const Board *b, MoveList *list, int ply);

#endif
