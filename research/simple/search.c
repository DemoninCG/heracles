/* Heracles 3.6, fixed work only. Read from choose_move() up:
 * iterative deepening -> search -> children -> try_move -> search. */
#include <string.h>
#include "policy.h"

static Ply stack[MAX_PLY + 2];
Ply *const path = stack + 2;

typedef struct {
    uint32_t nodes, limit;
    bool stopped;
    int iteration;
    HMove best, raised;
    int raised_score;
} Turn;
static Turn turn;

void new_game(void)
{
    tt_clear();
    clear_evaluation();
    clear_history();
}

/* Count both main and quiescence entries, including both at the boundary.
 * The release checks for exhaustion only on multiples of 64. */
static bool exhausted(void)
{
    ++turn.nodes;
    if (turn.limit && turn.nodes % 64 == 0 && turn.nodes >= turn.limit)
        turn.stopped = true;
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

static bool proves_bound(const TTEntry *entry, int score, int alpha, int beta)
{
    return TT_FLAG(entry) == TT_EXACT ||
           (TT_FLAG(entry) == TT_LOWER && score >= beta) ||
           (TT_FLAG(entry) == TT_UPPER && score <= alpha);
}

static bool losing_capture(const Board *b, HMove m)
{
    return !MV_IS_PROMO(m) && victim(b, m) < PC_TYPE(b->sq[MV_FROM88(m)]) &&
           !see_ge(b, m, 0);
}

static int stand_pat(const Board *b, int alpha, int beta, int ply, bool frontier)
{
    int mat = material(b);
    if (b->phase > 4 && (mat >= beta + T_QLZ || mat <= alpha - T_QLZ)) return mat;
    /* At a narrow frontier a quiet move can inherit a bound from its
     * parent. A cached evaluation takes precedence over this prediction. */
    if (frontier && b->phase > 6 && ply && beta == alpha + 1 && abs(beta) < SCORE_MATE_IN_MAX) {
        int cached = cached_eval(b);
        if (cached != NO_EVAL) return cached;
        Ply parent = path[ply-1];
        int flags = MV_FLAGS(parent.move);
        if (parent.move && (flags == MF_QUIET || flags == MF_DBL_PAWN) &&
            parent.eval != NO_EVAL && -parent.eval >= beta + Q_MARGIN)
            return beta;
    }
    return eval_position(b);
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

static int tactical_reply(Board *b, HMove move, int alpha, int beta, int ply, int stand)
{
    /* There is no stand-pat score in check. Every evasion must be tried. */
    if (stand != -SCORE_INF && !MV_IS_PROMO(move) &&
        (stand + PIECE_VAL_MG[victim(b, move)] + T_QDELTA < alpha || losing_capture(b, move)))
        return -SCORE_INF;
    Undo undo;
    if (!make_move(b, move, &undo)) return -SCORE_INF;
    int score = -quiescence(b, -beta, -alpha, ply+1, in_check(b, b->side), false);
    unmake_move(b, &undo);
    return score;
}

static int quiescence(Board *b, int alpha, int beta, int ply, bool check, bool frontier)
{
    if (exhausted()) return 0;
    if (ply >= MAX_PLY - 1) return eval_position(b);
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
        if (best >= beta) return best;
        if (best > alpha) alpha = best;
        /* The cached capture can raise the threshold for generating others. */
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
        int min = minimum_victim((int16_t)(alpha - stand - T_QDELTA));
        list.count = movegen_tactical_q(b, list.move, min);
        if (!list.count) return best;
    }
    order_tactics(b, &list, hash, check);
    for (int i = 0; i < list.count; ++i) {
        HMove move = list.move[i];
        if (!check && move == hash) continue;
        int score = tactical_reply(b, move, alpha, beta, ply, stand);
        if (turn.stopped) return 0;
        if (score > best) {
            best = score;
            winner = move;
            if (score > alpha) alpha = score;
            if (score >= beta) break;
        }
    }
    if (check && !winner) return -SCORE_MATE + ply;
    if (best > original)
        tt_store(b->hash, b->hash_hi, winner, best, 0, best >= beta ? TT_LOWER : TT_EXACT, ply);
    return best;
}

typedef struct {
    int ply, depth, alpha, beta, eval;
    bool pv, check, cut, improving;
    HMove hash, killer, counter, excluded;
    int extension;
    bool prune_quiets, end_quiets;
    int legal, best;
    HMove winner;
    Tried tried;
} Node;

static int search(Board *b, int alpha, int beta, int ply, int depth,
                  bool check, bool cut, bool allow_pass, HMove excluded);

/* How much less depth should we spend on a late quiet move? Use 3.6's
 * rounded integer logs to keep the reduction independent of libm. */
static int reduction(const Node *n, HMove move, int hist, bool gives_check, bool cut)
{
    static const int log256[] = {
          0,   0, 177, 281, 355, 412, 459, 498, 532, 562, 589, 614, 636, 657, 676, 693,
        710, 725, 740, 754, 767, 779, 791, 803, 814, 824, 834, 844, 853, 862, 871, 879,
        887, 895, 903, 910, 917, 924, 931, 938, 944, 951, 957, 963, 969, 975, 980, 986,
        991, 996,1002,1007,1012,1017,1021,1026,1031,1035,1040,1044,1049,1053,1057,1061
    };
    if (n->depth < 3 || n->legal < 2) return 0;
    int d = clamp(n->depth, 0, 63), m = clamp(n->legal + 1, 0, 63);
    int r = (T_LMRB + log256[d] * log256[m] / T_LMRD) >> 8;
    r = clamp(r, 1, d - 2);
    if (n->pv) --r;
    if (!n->improving) ++r;
    if (move == n->killer || move == n->counter) --r;
    r -= (hist * T_LMRH) >> 14;
    if (gives_check) --r;
    if (!n->pv && cut) ++r;
    return clamp(r, 0, n->depth - 2);
}

static bool can_prune(const Node *n)
{
    return !n->pv && !n->check && n->legal && n->best > -SCORE_MATE_IN_MAX;
}

static bool enough_quiets(const Node *n)
{
    static const int limit[2][5] = {
        {T_LMPN0, T_LMPN1, T_LMPN2, T_LMPN3, T_LMPN4},
        {T_LMPI0, T_LMPI1, T_LMPI2, T_LMPI3, T_LMPI4}
    };
    return n->depth <= 4 && n->tried.nquiet >= limit[n->improving][n->depth];
}

static bool futile(int eval, int child_depth, int alpha)
{
    int margin = child_depth ? child_depth * T_RFP : T_QMARGIN;
    return child_depth <= 6 && eval + margin <= alpha;
}

static bool skip_quiet(const Board *b, Node *n, HMove m, int hist)
{
    int depth = n->depth;
    if (enough_quiets(n) || n->prune_quiets) {
        n->end_quiets = true;
        return true;
    }
    int child = depth - 1 - reduction(n, m, hist, false, false);
    if (futile(n->eval, child, n->alpha)) {
        int bound = child ? n->eval : n->alpha;
        if (bound > n->best) n->best = bound;
        n->end_quiets = true;
        return true;
    }
    if (depth <= 3 && n->legal >= 4 && hist < -depth * T_HPRUNE) return true;
    return depth <= 4 && !see_ge(b, m, -depth * T_SEEQ);
}

/* Return true on a cutoff or interruption. The first legal move gets
 * a full window. Later moves must earn a full search by beating alpha. */
static bool try_move(Board *b, Node *n, HMove move, int hist, bool deferred)
{
    if (move == n->excluded) return false;
    bool ordinary = !MV_IS_TACTICAL(move) && !seventh_rank(b, move);
    int depth = n->depth, ply = n->ply;
    if (can_prune(n)) {
        if (ordinary && skip_quiet(b, n, move, hist)) return false;
        if (deferred && depth <= 4 && !see_ge(b, move, -depth * T_SEEC)) return false;
    }
    Undo undo;
    if (!make_move(b, move, &undo)) return false;
    path[ply].move = move;
    path[ply].destination = b->sq[MV_TO88(move)] * 64 + MV_TO64(move);
    bool check = in_check(b, b->side);
    int alpha = n->alpha, beta = n->beta, score;
    if (!n->legal) {
        int extension = move == n->hash ? n->extension : 0;
        score = -search(b, -beta, -alpha, ply+1, depth-1+extension, check,
                        !n->pv && !n->cut, true, MV_NONE);
    } else {
        int r = ordinary && !n->check ? reduction(n, move, hist, check, n->cut) : 0;
        bool cut = n->pv || !n->cut;
        score = -search(b, -alpha-1, -alpha, ply+1, depth-1-r, check, r || cut, true, MV_NONE);
        if (!turn.stopped && r && score > alpha)
            score = -search(b, -alpha-1, -alpha, ply+1, depth-1, check, cut, true, MV_NONE);
        if (!turn.stopped && score > alpha && score < beta)
            score = -search(b, -beta, -alpha, ply+1, depth-1, check, false, true, MV_NONE);
    }
    unmake_move(b, &undo);
    if (turn.stopped) return true;
    ++n->legal;
    if (score > n->best) {
        n->best = score;
        n->winner = move;
        if (!ply) turn.best = move;
        if (score > alpha) {
            n->alpha = score;
            if (!ply) {
                turn.raised = move;
                turn.raised_score = score;
            }
            if (score >= beta) {
                learn_cutoff(b, ply, depth, move, &n->tried);
                return true;
            }
            if (ply && depth > 3 && depth < 12 && abs(score) < SCORE_MATE_IN_MAX)
                --n->depth; /* Spend one ply less on remaining siblings. */
        }
    }
    Tried *t = &n->tried;
    if (!MV_IS_TACTICAL(move) && t->nquiet < 64) t->quiet[t->nquiet++] = move;
    if (MV_IS_CAP(move) && t->ncapture < 32) t->capture[t->ncapture++] = move;
    return false;
}

static void children(Board *b, Node *n)
{
    /* Generate each group after searching the preceding one. The
     * earlier searches can change the history used to order this one. */
    if (n->hash && is_pseudo_legal(b, n->hash) &&
        try_move(b, n, n->hash, history(b->side, n->hash), false)) return;

    MoveList list;
    HMove deferred[32];
    int count = 0;
    list.count = movegen_tactical(b, list.move);
    order_tactics(b, &list, MV_NONE, false);
    for (int i = 0; i < list.count; ++i) {
        HMove m = list.move[i];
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

    /* Only ordinary quiets use combined history. The quiet generator
     * also contains underpromotions; keep them in their original group. */
    bool only_pushes = can_prune(n) && (n->prune_quiets || enough_quiets(n));
    list.count = movegen_quiet(b, list.move);
    order_quiets(b, &list, n->ply);
    n->end_quiets = false;
    for (int i = 0; i < list.count && !n->end_quiets; ++i) {
        HMove m = list.move[i];
        if (only_pushes && !seventh_rank(b, m)) break;
        if (m == n->hash || m == n->killer || m == n->counter) continue;
        if (try_move(b, n, m, list.score[i], false)) return;
    }
    if (n->prune_quiets && can_prune(n)) {
        int bound = n->depth == 1 ? n->alpha : n->eval;
        if (bound > n->best) n->best = bound;
    }
    for (int i = 0; i < count; ++i)
        if (try_move(b, n, deferred[i], 0, true)) return;
}

static int search(Board *b, int alpha, int beta, int ply, int depth,
                  bool check, bool cut, bool allow_pass, HMove excluded)
{
    if (exhausted()) return 0;
    int original = alpha;
    bool pv = beta - alpha > 1;
    if (ply) {
        if (is_repetition_or_fifty(b) || insufficient(b)) return 0;
        if (alpha < -SCORE_MATE + ply) alpha = -SCORE_MATE + ply;
        if (beta > SCORE_MATE - ply - 1) beta = SCORE_MATE - ply - 1;
        if (alpha >= beta) return alpha;
    }
    if (ply >= MAX_PLY - 1) return eval_position(b);
    if (check && ply < 2 * turn.iteration) ++depth;
    if (depth <= 0) return quiescence(b, alpha, beta, ply, check, !check);

    path[ply+1].killer = MV_NONE;
    TTEntry *entry = tt_probe(b->hash, b->hash_hi);
    HMove hash = entry && !excluded ? entry->move : MV_NONE;
    int stored = entry ? tt_score_to_search(entry->score, ply) : SCORE_NONE;
    if (entry && !excluded && ply && !pv && entry->depth >= depth &&
        proves_bound(entry, stored, alpha, beta)) return stored;

    int raw = SCORE_NONE, eval = SCORE_NONE;
    bool improving = false;
    path[ply].eval = NO_EVAL;
    if (!check) {
        int pad = 542 + 60 * depth;
        int mat = material(b);
        if (!pv && depth <= 4 && b->phase > 4 && (mat >= beta + pad || mat <= alpha - pad))
            eval = mat;
        else {
            raw = eval_position(b);
            path[ply].eval = eval = corrected(b, ply, raw);
            improving = eval > path[ply-2].eval;
        }
    }

    if (!pv && !check && !excluded) {
        /* For whole-node pruning a relevant TT bound can improve on the static estimate. */
        int estimate = eval;
        if (entry && proves_bound(entry, stored, eval - 1, eval + 1)) estimate = stored;
        int margin = depth * T_RFP - (improving ? T_RFPI : 0);
        if (depth <= 6 && abs(beta) < SCORE_MATE_IN_MAX && estimate - margin >= beta)
            return estimate;
        if (depth <= 2 && alpha > -SCORE_MATE_IN_MAX && estimate + 191 + 125*depth <= alpha) {
            int score = quiescence(b, alpha, beta, ply, false, false);
            if (turn.stopped || score <= alpha) return score;
        }
        if (allow_pass && depth >= 3 && estimate >= beta + T_NMPG && has_non_pawn_material(b, b->side)) {
            int extra = clamp((estimate - beta) * T_NMPX / 1024, 0, 3);
            int reduction = 3 + clamp(depth / 5, 0, 6) + extra;
            int child = clamp(depth - 1 - reduction, 0, depth);
            path[ply].move = MV_NONE;
            path[ply].destination = 0;
            Undo undo;
            make_null_move(b, &undo);
            int score = -search(b, -beta, 1-beta, ply+1, child, false, false, false, MV_NONE);
            unmake_null_move(b, &undo);
            if (turn.stopped) return 0;
            if (score >= beta) return score >= SCORE_MATE_IN_MAX ? beta : score;
        }
    }

    /* With no preferred move, reduce depth. With a convincing one,
     * try excluding it to find out whether it deserves extra depth. */
    if (depth >= 4 && !hash && !excluded) --depth;
    int extension = 0;
    /* A pass search can replace the entry. Re-read the bound, retaining
     * the original ordering move as in the release. */
    if (entry) stored = tt_score_to_search(entry->score, ply);
    if (depth >= 6 && hash && ply && ply < 2 * turn.iteration &&
        (TT_FLAG(entry) == TT_LOWER || TT_FLAG(entry) == TT_EXACT) &&
        entry->depth >= depth - 3 && abs(stored) < SCORE_MATE_IN_MAX && is_pseudo_legal(b, hash)) {
        int target = stored - 2 * depth;
        int other = search(b, target-1, target, ply, (depth-1)/2, check, cut, false, hash);
        if (turn.stopped) return 0;
        if (other < target) extension = !pv && other < target - 20 ? 2 : 1;
        else if (target >= beta) return target;
        else if (stored >= beta) extension = -2;
    }

    HMove previous = path[ply-1].move;
    Node n = {
        .ply = ply, .depth = depth, .alpha = alpha, .beta = beta, .eval = eval,
        .pv = pv, .check = check, .cut = cut, .improving = improving,
        .hash = hash, .excluded = excluded, .extension = extension,
        .killer = path[ply].killer, .counter = counter_move(b->side ^ 1, previous),
        .prune_quiets = !pv && !check && futile(eval, depth-1, alpha),
        .best = -SCORE_INF
    };
    children(b, &n);
    if (turn.stopped) return 0;
    if (!n.legal) {
        if (excluded) return alpha;
        return check ? -SCORE_MATE + ply : 0;
    }
    if (excluded) return n.best;

    int flag = n.best <= original ? TT_UPPER : n.best >= beta ? TT_LOWER : TT_EXACT;
    if (raw != SCORE_NONE && !MV_IS_TACTICAL(n.winner) && abs(n.best) < SCORE_MATE_IN_MAX &&
        (flag == TT_EXACT || (flag == TT_LOWER ? n.best > raw : n.best < raw)))
        learn_error(b, ply, n.depth, n.best - raw);
    if (flag == TT_UPPER && n.depth >= 2 && previous && !MV_IS_TACTICAL(previous))
        credit_parent(b->side ^ 1, previous, n.depth);
    tt_store(b->hash, b->hash_hi, n.winner, n.best, n.depth, flag, ply);
    return n.best;
}

Result choose_move(Board *b, uint32_t nodes, int depth, void (*report)(Result))
{
    turn = (Turn){.limit = nodes};
    memset(stack, 0, sizeof stack);
    path[-1].eval = path[-2].eval = NO_EVAL;
    tt_new_age();
    age_history();

    HMove moves[256];
    int legal = movegen_legal(b, moves);
    bool check = in_check(b, b->side);
    if (!legal) return (Result){.score = check ? -SCORE_MATE : 0};
    if (legal == 1 && !depth) return (Result){moves[0], eval_position(b), 1, 1};

    Result result = {.move = moves[0]};
    if (!depth || depth >= MAX_PLY) depth = MAX_PLY - 1;
    for (int d = 1; d <= depth; ++d) {
        turn.iteration = d;
        turn.raised = MV_NONE;
        int delta = T_ASP, alpha = -SCORE_INF, beta = SCORE_INF;
        if (d >= 4 && abs(result.score) < SCORE_MATE_IN_MAX) {
            alpha = result.score - delta;
            beta = result.score + delta;
        }
        int score;
        for (;;) {
            score = search(b, alpha, beta, 0, d, check, false, true, MV_NONE);
            if (turn.stopped || (score > alpha && score < beta)) break;
            int wider = delta * 2 + delta / 2;
            if (score <= alpha) alpha = wider > 1000 ? -SCORE_INF : alpha - delta;
            else beta = wider > 1000 ? SCORE_INF : beta + delta;
            delta = wider;
        }
        if (turn.stopped && d > 1) {
            /* A completed root child from a partial iteration can replace
             * the previous choice. Keep the last completed depth. */
            if (turn.raised && turn.raised != result.move && turn.raised_score >= result.score) {
                result.move = turn.raised;
                result.score = turn.raised_score;
            }
            break;
        }
        if (turn.best) result = (Result){turn.best, score, d, turn.nodes};
        if (report) report((Result){result.move, result.score, d, turn.nodes});
        if (turn.stopped || abs(score) > SCORE_MATE_IN_MAX) break;
    }
    result.nodes = turn.nodes;
    return result;
}
