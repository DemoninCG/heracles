"""Step 1 (Round 2): Common-Reply / Shared-Objection Search (independent/README.md Sec. 4 #1)
+ Exact 8 KiB Zero-MULS XOR-Table RAM1C (independent/AUDIT.md).

Pure search architecture — ZERO extra floppy weights, ZERO extra RAM (without +RC),
ZERO speculative/unsound pruning!

Arms:
  H       Exact unmodified Heracles 3.6 baseline (bit-exact parity verified)
  SIB     Simple Control A: inject failed-NMP / failing-quiet-sibling refutation r first in child
  SIBQ    SIB + sound pre-stand_pat quiescence refutation probe (if V(r) >= beta, skip eval_position!)
  VIC     Simple Control B: SIBQ + 32-bit MC68000 longword mask boosting victim escapes, ray blocks,
          defenders, and checks to the front of remaining quiets; inject r only into surviving children
  OBJ     Ambitious 2-objection search: carry up to 2 discovered objections (r1, r2) via two 32-bit
          longword masks, prioritizing moves that escape both and routing each surviving objection
  OBJ_P   OBJ + cheap see_ge(80) pass-capture seed at d=1..2 when no NMP/sibling objection exists yet

Optional suffix: +RC+S (exact 8 KiB XOR-table RAM1C + halved TT/eval cache for 4 MiB Mac Plus RAM).
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import chess
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BIG = ROOT / "research/bigdata"
REF = ROOT / "research/referee"
ENGINE = ROOT / "heracles/engine"
SIMPLE = ROOT / "research/simple"
OUT = BIG / "build"
EXE = OUT / "common_reply.exe"

sys.path.insert(0, str(BIG))
from match_big import cluster_ci, elo  # noqa: E402


def make_incs():
    """Generate clean search/history/eval includes from research/simple/ without touching simple/."""
    OUT.mkdir(exist_ok=True)

    # 1. Sized eval.c with g_net_all counter (identical to famv2_eval_sized.inc)
    ev = (ENGINE / "eval.c").read_text(encoding="utf8")
    ev = ev.replace(
        "#define EVAL_TT_MASK (EVAL_TT_SIZE - 1u)",
        "static uint32_t g_eval_mask = EVAL_TT_SIZE - 1u;\n#define EVAL_TT_MASK g_eval_mask",
    )
    ev = ev.replace(
        "Score sc = nnue_eval_board(b);",
        "extern unsigned g_net_all;\n        ++g_net_all;\n        Score sc = nnue_eval_board(b);",
    )
    (OUT / "cr_eval.inc").write_text(ev, encoding="utf8")

    # 2. Exact 8 KiB Zero-MULS XOR-Table RAM1C history (bit-exact with ramhist_history.inc, 1,048,576/1,048,576!)
    h = (OUT / "ramhist_history.inc").read_text(encoding="utf8")
    xor_code = r"""
static uint32_t rc_xor_prev[1024], rc_xor_cur[1024];
static int rc_xor_ready = 0;
static void rc_init_xor(void) {
    if (rc_xor_ready) return;
    rc_xor_ready = 1;
    for (uint32_t i = 0; i < 1024u; ++i) {
        uint32_t a = i * 2654435761u, b = i * 40503u;
        rc_xor_prev[i] = (a ^ (a >> 15)) & 131071u;
        rc_xor_cur[i]  = (b ^ (b >> 15)) & 131071u;
    }
}
static inline int16_t *ram_cont(const Board *b, int ply, HMove m, int slot) {
    static const int BACKS[3] = {1, 2, 4};
    int prev = path[ply - BACKS[slot]].destination;
    if (!prev) return NULL;
    uint32_t cur = (uint32_t)((b->sq[MV_FROM88(m)] << 6) | MV_TO64(m));
    return &ram_mem.cont[slot][rc_xor_prev[prev & 1023] ^ rc_xor_cur[cur & 1023]];
}"""
    old_rc = """static int16_t *ram_cont(const Board *b, int ply, HMove m, int slot) {
    static const int BACKS[3] = {1, 2, 4};
    int prev = path[ply - BACKS[slot]].destination;
    if (!prev) return NULL;
    uint32_t cur = (uint32_t)((b->sq[MV_FROM88(m)] << 6) | MV_TO64(m));
    uint32_t h = ((uint32_t)prev * 2654435761u) ^ (cur * 40503u);
    return &ram_mem.cont[slot][(h ^ (h >> 15)) & 131071u];
}"""
    h = h.replace("\r\n", "\n")
    assert h.count(old_rc) == 1
    h = h.replace(old_rc, xor_code)
    h = h.replace(
        "void clear_history(void)\n{\n    memset(&memory, 0, sizeof memory);",
        "void clear_history(void)\n{\n    rc_init_xor();\n    memset(&memory, 0, sizeof memory);",
    )
    (OUT / "cr_history.inc").write_text(h, encoding="utf8")


DRIVER_C = r"""
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "policy.h"
#include "nnue.h"
#include "nnue_data_v33.h"

/* Modes:
 *   0 = H    : exact unmodified Heracles 3.6
 *   1 = SIB  : failed-NMP + sibling refutation r tried first in child (search & post-stand_pat qsearch)
 *   2 = SIBQ : SIB + sound pre-stand_pat quiescence probe on tactical r passing see_ge(0)
 *   3 = VIC  : SIBQ + 32-bit MC68000 longword mask boosting moves interacting with r to front of quiets;
 *              inject r ONLY into surviving (!interact) quiet children
 *   4 = OBJ  : VIC extended to up to 2 active objections (r1, r2) with 2 x 32-bit survival masks
 *   5 = OBJ_P: OBJ + cheap see_ge(80) pass-capture seed at d=1..2 when no objection exists yet
 */
static int g_cr_mode = 0;
int g_ram_mode = 0;
unsigned g_net_all = 0;

/* Instrumentation counters (reset each search turn) */
static unsigned g_q_probe_try = 0, g_q_probe_cut = 0;
static unsigned g_s_hint_try = 0, g_s_hint_cut = 0;
static unsigned g_mask_builds = 0, g_pass_probes = 0;

/* Per-ply objection / refutation communication between parent and child:
 *   g_hint[ply]  : injected common reply for child at `ply` to try first (MV_NONE if none)
 *   g_ref[ply]   : refutation move returned by child at `ply` when it failed high (MV_NONE if stand-pat/none)
 */
static HMove g_hint[MAX_PLY + 8];
static HMove g_ref[MAX_PLY + 8];

#include "tt.c"
#include "cr_eval.inc"
#include "cr_history.inc"

void clear_evaluation(void) { memset(g_eval_tt, 0, sizeof g_eval_tt); }
int cached_eval(const Board *b) {
    const EvalEntry *entry = &g_eval_tt[b->hash & EVAL_TT_MASK];
    return entry->key16 == (b->hash_hi | 1u) ? entry->score : NO_EVAL;
}
static void forget(void) { tt_clear(); clear_evaluation(); clear_history(); }

/* --- Search implementation directly adapted from research/simple/search.c --- */
static Ply stack[MAX_PLY + 4];
Ply *const path = stack + 4;

typedef struct {
    uint32_t nodes, limit;
    bool stopped;
    int iteration;
    HMove best, raised;
    int raised_score;
} Turn;
static Turn turn;

static bool exhausted(void) {
    ++turn.nodes;
    if (turn.limit && turn.nodes % 64 == 0 && turn.nodes >= turn.limit) turn.stopped = true;
    return turn.stopped;
}

static bool insufficient(const Board *b) {
    if (b->pwcount[WHITE] || b->pwcount[BLACK]) return false;
    int total = b->npcount[WHITE] + b->npcount[BLACK];
    if (total == 2) return true;
    if (total != 3) return false;
    int side = b->npcount[WHITE] == 2 ? WHITE : BLACK;
    int piece = PC_TYPE(b->sq[b->nplist[side][1]]);
    return piece == PT_KNIGHT || piece == PT_BISHOP;
}

static bool proves_bound(const TTEntry *entry, int score, int alpha, int beta) {
    return TT_FLAG(entry) == TT_EXACT ||
           (TT_FLAG(entry) == TT_LOWER && score >= beta) ||
           (TT_FLAG(entry) == TT_UPPER && score <= alpha);
}

static bool losing_capture(const Board *b, HMove m) {
    return !MV_IS_PROMO(m) && victim(b, m) < PC_TYPE(b->sq[MV_FROM88(m)]) && !see_ge(b, m, 0);
}

static int stand_pat(const Board *b, int alpha, int beta, int ply, bool frontier) {
    int mat = material(b);
    if (b->phase > 4 && (mat >= beta + T_QLZ || mat <= alpha - T_QLZ)) return mat;
    if (frontier && b->phase > 6 && ply && beta == alpha + 1 && abs(beta) < SCORE_MATE_IN_MAX) {
        int cached = cached_eval(b);
        if (cached != NO_EVAL) return cached;
        Ply parent = path[ply-1];
        int flags = MV_FLAGS(parent.move);
        if (parent.move && (flags == MF_QUIET || flags == MF_DBL_PAWN) &&
            parent.eval != NO_EVAL && -parent.eval >= beta + Q_MARGIN)
            return beta;
    }
    int vq = eval_position(b);
    return g_ram_mode ? corrected(b, ply, vq) : vq;
}

static int minimum_victim(int needed) {
    if (needed > PIECE_VAL_MG[PT_QUEEN]) return PT_KING;
    if (needed > PIECE_VAL_MG[PT_ROOK]) return PT_QUEEN;
    if (needed > PIECE_VAL_MG[PT_BISHOP]) return PT_ROOK;
    if (needed > PIECE_VAL_MG[PT_PAWN]) return PT_KNIGHT;
    return PT_PAWN;
}

static int quiescence(Board *b, int alpha, int beta, int ply, bool check, bool frontier);

static int tactical_reply(Board *b, HMove move, int alpha, int beta, int ply, int stand) {
    if (stand != -SCORE_INF && !MV_IS_PROMO(move) &&
        (stand + PIECE_VAL_MG[victim(b, move)] + T_QDELTA < alpha || losing_capture(b, move)))
        return -SCORE_INF;
    Undo undo;
    if (!make_move(b, move, &undo)) return -SCORE_INF;
    if (g_ram_mode) { path[ply].move = move; path[ply].destination = b->sq[MV_TO88(move)] * 64 + MV_TO64(move); }
    g_hint[ply + 1] = MV_NONE;
    int score = -quiescence(b, -beta, -alpha, ply+1, in_check(b, b->side), false);
    unmake_move(b, &undo);
    return score;
}

static int quiescence(Board *b, int alpha, int beta, int ply, bool check, bool frontier) {
    g_ref[ply] = MV_NONE;
    if (exhausted()) return 0;
    if (ply >= MAX_PLY - 1) return eval_position(b);
    TTEntry *entry = tt_probe(b->hash, b->hash_hi);
    HMove hash = entry ? entry->move : MV_NONE;
    if (entry) {
        int score = tt_score_to_search(entry->score, ply);
        if (proves_bound(entry, score, alpha, beta)) {
            if (score >= beta && hash) g_ref[ply] = hash;
            return score;
        }
    }

    int original = alpha, stand = -SCORE_INF, best = -SCORE_INF;
    HMove winner = MV_NONE;
    HMove tried_hint = MV_NONE;
    MoveList list;
    if (check) {
        if (is_repetition_or_fifty(b)) return 0;
        list.count = movegen_all(b, list.move);
    } else {
        /* Sound pre-stand_pat common-reply probe (SIBQ / VIC / OBJ):
         * Because qsearch = max(stand_pat, max_c V(c)), if a single legal tactical
         * reply r already achieves V(r) >= beta, then max(...) >= beta is 100% sound
         * WITHOUT calling eval_position(b) or movegen_tactical_q! */
        HMove hint = (g_cr_mode >= 2) ? g_hint[ply] : MV_NONE;
        if (hint && MV_IS_TACTICAL(hint) && is_pseudo_legal(b, hint) && see_ge(b, hint, 0)) {
            ++g_q_probe_try;
            int score = tactical_reply(b, hint, alpha, beta, ply, -SCORE_INF);
            if (turn.stopped) return 0;
            tried_hint = hint;
            if (score > best) {
                winner = hint;
                best = score;
                if (score > alpha) alpha = score;
            }
            if (best >= beta) {
                ++g_q_probe_cut;
                g_ref[ply] = winner;
                tt_store(b->hash, b->hash_hi, winner, best, 0, TT_LOWER, ply);
                return best;
            }
        }

        stand = stand_pat(b, alpha, beta, ply, frontier);
        if (stand > best) {
            best = stand;
            if (best >= beta) return best;
            if (best > alpha) alpha = best;
        }
        /* SIB mode (g_cr_mode == 1): try hint right after stand_pat (before TT/movegen) */
        if (g_cr_mode == 1) {
            HMove h1 = g_hint[ply];
            if (h1 && MV_IS_TACTICAL(h1) && h1 != hash && is_pseudo_legal(b, h1)) {
                ++g_q_probe_try;
                int score = tactical_reply(b, h1, alpha, beta, ply, stand);
                if (turn.stopped) return 0;
                tried_hint = h1;
                if (score > best) {
                    winner = h1;
                    best = score;
                    if (score > alpha) alpha = score;
                }
                if (best >= beta) {
                    ++g_q_probe_cut;
                    g_ref[ply] = winner;
                    tt_store(b->hash, b->hash_hi, winner, best, 0, TT_LOWER, ply);
                    return best;
                }
            }
        }
        if (MV_IS_TACTICAL(hash) && hash != tried_hint && is_pseudo_legal(b, hash)) {
            int score = tactical_reply(b, hash, alpha, beta, ply, stand);
            if (turn.stopped) return 0;
            if (score > best) {
                winner = hash;
                best = score;
                if (score > alpha) alpha = score;
            }
        }
        if (best >= beta) {
            g_ref[ply] = winner;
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
        if (!check && (move == hash || move == tried_hint)) continue;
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
    if (best >= beta && winner) g_ref[ply] = winner;
    if (best > original)
        tt_store(b->hash, b->hash_hi, winner, best, 0, best >= beta ? TT_LOWER : TT_EXACT, ply);
    return best;
}

typedef struct {
    int ply, depth, alpha, beta, eval;
    bool pv, check, cut, improving, prune_quiets, end_quiets;
    HMove hash, excluded, killer, counter, winner;
    HMove nmp_ref;
    int extension, best, legal;
    Tried tried;
} Node;

static int search(Board *b, int alpha, int beta, int ply, int depth,
                  bool check, bool cut, bool allow_pass, HMove excluded);

static int reduction(const Node *n, HMove move, int hist, bool gives_check, bool cut) {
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
static bool can_prune(const Node *n) {
    return !n->pv && !n->check && n->legal && n->best > -SCORE_MATE_IN_MAX;
}
static bool enough_quiets(const Node *n) {
    static const int limit[2][5] = {
        {T_LMPN0, T_LMPN1, T_LMPN2, T_LMPN3, T_LMPN4},
        {T_LMPI0, T_LMPI1, T_LMPI2, T_LMPI3, T_LMPI4}
    };
    return n->depth <= 4 && n->tried.nquiet >= limit[n->improving][n->depth];
}
static bool futile(int eval, int child_depth, int alpha) {
    int margin = child_depth ? child_depth * T_RFP : T_QMARGIN;
    return child_depth <= 6 && eval + margin <= alpha;
}
static bool skip_quiet(const Board *b, Node *n, HMove m, int hist) {
    int depth = n->depth;
    if (enough_quiets(n) || n->prune_quiets) { n->end_quiets = true; return true; }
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

/* MC68000-native O(1) objection-interaction helper (uses ONLY existing DELTA_STEP / DELTA_ATK tables!).
 * Given opponent reply r (r_fr -> r_to) and our quiet move m (m_fr -> m_to), returns true iff
 * m plausibly disrupts or answers r (escapes victim, moves to r_fr/r_to, interposes on slider ray,
 * adds a direct defender to r_to, directly checks enemy king, or moves own king). */
typedef struct {
    HMove mv;
    uint8_t fr88, to88;
    int8_t step;       /* non-zero iff r is a slider move along a ray */
    uint8_t ray_mask_n;
    uint8_t ray_sq[6]; /* intermediate 0x88 squares between fr88 and to88 */
} ObjInfo;

static void init_obj(ObjInfo *o, const Board *b, HMove r) {
    o->mv = r;
    o->fr88 = MV_FROM88(r);
    o->to88 = MV_TO88(r);
    o->step = 0;
    o->ray_mask_n = 0;
    int diff = (int)o->to88 - (int)o->fr88 + 128;
    int8_t st = DELTA_STEP[diff];
    uint8_t pt = PC_TYPE(b->sq[o->fr88]);
    if (st && (pt == PT_BISHOP || pt == PT_ROOK || pt == PT_QUEEN)) {
        o->step = st;
        uint8_t s = (uint8_t)(o->fr88 + st);
        while (s != o->to88 && o->ray_mask_n < 6) {
            o->ray_sq[o->ray_mask_n++] = s;
            s = (uint8_t)(s + st);
        }
    }
}

static inline bool quiet_interacts(const Board *b, const ObjInfo *o, HMove m) {
    uint8_t mfr = MV_FROM88(m), mto = MV_TO88(m);
    if (mfr == o->to88 || mto == o->fr88 || mto == o->to88) return true;
    /* Exact slider ray interposition (0 false positives!) */
    for (int k = 0; k < o->ray_mask_n; ++k) if (mto == o->ray_sq[k]) return true;
    /* Pawn / Knight direct defense of r_to (no blockers possible!) */
    uint8_t pc = b->sq[mfr];
    uint8_t pt = PC_TYPE(pc);
    if (pt == PT_PAWN || pt == PT_KNIGHT) {
        if (DELTA_ATK[(int)o->to88 - (int)mto + 128] & PC_ATK_BIT[pc]) return true;
    }
    return false;
}

/* Build a 32-bit MC68000 longword mask over list[start .. start+len-1]: bit k = 1 iff move interacts with o. */
static uint32_t build_interact_mask(const Board *b, const ObjInfo *o, const HMove *moves, int start, int len) {
    ++g_mask_builds;
    uint32_t mask = 0;
    for (int k = 0; k < len; ++k) {
        if (quiet_interacts(b, o, moves[start + k])) mask |= (1u << k);
    }
    return mask;
}

/* Optional cheap pass-capture seed at d=1..2 (OBJ_P mode only): highest victim capture passing see_ge(80). */
static HMove find_pass_threat(Board *b) {
    ++g_pass_probes;
    Undo u;
    make_null_move(b, &u);
    HMove caps[64];
    int nc = movegen_tactical(b, caps);
    HMove best_r = MV_NONE;
    int best_v = 0;
    for (int i = 0; i < nc; ++i) {
        HMove m = caps[i];
        if (!MV_IS_CAP(m) || MV_IS_PROMO(m)) continue;
        int v = PC_TYPE(b->sq[MV_TO88(m)]);
        if (v > best_v && see_ge(b, m, 80)) {
            best_v = v;
            best_r = m;
        }
    }
    unmake_null_move(b, &u);
    return best_r;
}

static bool try_move(Board *b, Node *n, HMove move, int hist, bool deferred, HMove child_hint) {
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
    g_hint[ply + 1] = check ? MV_NONE : child_hint;
    int alpha = n->alpha, beta = n->beta, score;
    if (!n->legal) {
        int extension = move == n->hash ? n->extension : 0;
        score = -search(b, -beta, -alpha, ply+1, depth-1+extension, check,
                        !n->pv && !n->cut, true, MV_NONE);
    } else {
        int r = ordinary && !n->check ? reduction(n, move, hist, check, n->cut) : 0;
        bool cut = n->pv || !n->cut;
        score = -search(b, -alpha-1, -alpha, ply+1, depth-1-r, check, r || cut, true, MV_NONE);
        if (!turn.stopped && r && score > alpha) {
            g_hint[ply + 1] = MV_NONE;
            score = -search(b, -alpha-1, -alpha, ply+1, depth-1, check, cut, true, MV_NONE);
        }
        if (!turn.stopped && score > alpha && score < beta) {
            g_hint[ply + 1] = MV_NONE;
            score = -search(b, -beta, -alpha, ply+1, depth-1, check, false, true, MV_NONE);
        }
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
            if (!ply) { turn.raised = move; turn.raised_score = score; }
            if (score >= beta) {
                learn_cutoff(b, ply, depth, move, &n->tried);
                return true;
            }
            if (ply && depth > 3 && depth < 12 && abs(score) < SCORE_MATE_IN_MAX)
                --n->depth;
        }
    }
    Tried *t = &n->tried;
    if (!MV_IS_TACTICAL(move) && t->nquiet < 64) t->quiet[t->nquiet++] = move;
    if (MV_IS_CAP(move) && t->ncapture < 32) t->capture[t->ncapture++] = move;
    return false;
}

static void children(Board *b, Node *n) {
    if (n->hash && is_pseudo_legal(b, n->hash) &&
        try_move(b, n, n->hash, history(b->side, n->hash), false, MV_NONE)) return;

    /* Common-reply hint injected by parent (SIB / SIBQ / VIC / OBJ):
     * - If tactical (capture/promo): try right after TT move (before movegen_tactical!).
     * - If quiet: defer to the killer/counter slot so we never try a quiet ahead of winning captures! */
    HMove injected_tac = MV_NONE, injected_q = MV_NONE;
    if (g_cr_mode >= 1) {
        HMove h = g_hint[n->ply];
        if (h && h != n->hash && is_pseudo_legal(b, h)) {
            if (MV_IS_TACTICAL(h)) {
                ++g_s_hint_try;
                injected_tac = h;
                if (try_move(b, n, h, 0, false, MV_NONE)) { ++g_s_hint_cut; return; }
            } else {
                injected_q = h;
            }
        }
    }

    MoveList list;
    HMove deferred[32];
    int count = 0;
    list.count = movegen_tactical(b, list.move);
    order_tactics(b, &list, MV_NONE, false);
    for (int i = 0; i < list.count; ++i) {
        HMove m = list.move[i];
        if (m == n->hash || m == injected_tac) continue;
        if (losing_capture(b, m)) {
            if (count < 32) deferred[count++] = m;
        } else if (try_move(b, n, m, 0, false, MV_NONE)) return;
    }

    HMove preferred[] = {injected_q, n->killer, n->counter};
    for (int i = 0; i < 3; ++i) {
        HMove m = preferred[i];
        if (!m || m == n->hash || MV_IS_TACTICAL(m)) continue;
        if (i == 1 && m == injected_q) continue;
        if (i == 2 && (m == injected_q || m == n->killer)) continue;
        if (is_pseudo_legal(b, m)) {
            if (i == 0) ++g_s_hint_try;
            if (try_move(b, n, m, history(b->side, m), false, MV_NONE)) {
                if (i == 0) ++g_s_hint_cut;
                return;
            }
        }
    }
    HMove injected = injected_q;

    bool only_pushes = can_prune(n) && (n->prune_quiets || enough_quiets(n));
    list.count = movegen_quiet(b, list.move);
    order_quiets(b, &list, n->ply);
    n->end_quiets = false;

    /* --- Quiet loop: plain for H, or Common-Reply / Shared-Objection for SIB/SIBQ/VIC/OBJ --- */
    if (g_cr_mode == 0 || n->check || only_pushes || list.count <= 1) {
        for (int i = 0; i < list.count && !n->end_quiets; ++i) {
            HMove m = list.move[i];
            if (only_pushes && !seventh_rank(b, m)) break;
            if (m == n->hash || m == injected || m == n->killer || m == n->counter) continue;
            if (try_move(b, n, m, list.score[i], false, MV_NONE)) return;
        }
    } else if (g_cr_mode <= 2) {
        /* SIB / SIBQ: zero masks — just pass latest refutation r into subsequent quiet siblings */
        HMove cur_ref = n->nmp_ref;
        for (int i = 0; i < list.count && !n->end_quiets; ++i) {
            HMove m = list.move[i];
            if (m == n->hash || m == injected || m == n->killer || m == n->counter) continue;
            int prev_alpha = n->alpha;
            if (try_move(b, n, m, list.score[i], false, cur_ref)) return;
            /* If this quiet failed low and its child found a tactical/check refutation, adopt it */
            if (n->alpha == prev_alpha && g_ref[n->ply + 1]) cur_ref = g_ref[n->ply + 1];
        }
    } else {
        /* VIC (1 objection) / OBJ (up to 2 objections) / OBJ_P (+ pass-capture seed at d=1..2) */
        int max_obj = (g_cr_mode >= 4) ? 2 : 1;
        ObjInfo objs[2];
        int n_obj = 0;

        /* Filter skipped moves into compact working array (<= 64 quiets, 32-bit mask per chunk!) */
        HMove qmv[128];
        int qsc[128];
        int qn = 0;
        for (int i = 0; i < list.count && qn < 128; ++i) {
            HMove m = list.move[i];
            if (m == n->hash || m == injected || m == n->killer || m == n->counter) continue;
            qmv[qn] = m; qsc[qn] = list.score[i]; ++qn;
        }
        /* Seed objection 0 from failed NMP (tactical or check threat!), or optional pass-capture probe at d=1..2 (OBJ_P) */
        if (n->nmp_ref && MV_IS_TACTICAL(n->nmp_ref)) {
            init_obj(&objs[n_obj++], b, n->nmp_ref);
        } else if (g_cr_mode == 5 && n->depth <= 2 && qn >= 4) {
            HMove pr = find_pass_threat(b);
            if (pr) init_obj(&objs[n_obj++], b, pr);
        }

        /* Process remaining quiets in 32-move chunks using 32-bit MC68000 longword masks! */
        for (int base = 0; base < qn && !n->end_quiets; base += 32) {
            int len = qn - base;
            if (len > 32) len = 32;
            uint32_t avail = (len == 32) ? 0xFFFFFFFFu : ((1u << len) - 1u);
            uint32_t inter[2] = {0, 0};
            for (int oi = 0; oi < n_obj; ++oi)
                inter[oi] = build_interact_mask(b, &objs[oi], qmv, base, len);

            while (avail && !n->end_quiets) {
                /* Pick earliest (highest-history!) quiet move that escapes ALL active tactical objections;
                 * if none escape all, pick earliest escaping at least one; else earliest remaining! */
                uint32_t pool = avail;
                if (n_obj == 1) {
                    uint32_t esc = avail & inter[0];
                    if (esc) pool = esc;
                } else if (n_obj == 2) {
                    uint32_t esc2 = avail & inter[0] & inter[1];
                    if (esc2) pool = esc2;
                    else {
                        uint32_t esc1 = avail & (inter[0] | inter[1]);
                        if (esc1) pool = esc1;
                    }
                }
                int k = __builtin_ctz(pool);
                avail &= ~(1u << k);

                /* Route a surviving objection (if any!) directly into the child */
                HMove hint = MV_NONE;
                for (int oi = 0; oi < n_obj; ++oi) {
                    if (!(inter[oi] & (1u << k))) { hint = objs[oi].mv; break; }
                }
                int prev_alpha = n->alpha;
                if (try_move(b, n, qmv[base + k], qsc[base + k], false, hint)) return;
                if (n->alpha == prev_alpha && g_ref[n->ply + 1] && MV_IS_TACTICAL(g_ref[n->ply + 1]) && n_obj < max_obj) {
                    HMove nr = g_ref[n->ply + 1];
                    bool dup = false;
                    for (int oi = 0; oi < n_obj; ++oi) if (objs[oi].mv == nr) dup = true;
                    if (!dup && avail) {
                        init_obj(&objs[n_obj], b, nr);
                        inter[n_obj] = build_interact_mask(b, &objs[n_obj], qmv, base, len);
                        ++n_obj;
                    }
                }
            }
        }
    }

    if (n->prune_quiets && can_prune(n)) {
        int bound = n->depth == 1 ? n->alpha : n->eval;
        if (bound > n->best) n->best = bound;
    }
    for (int i = 0; i < count; ++i)
        if (try_move(b, n, deferred[i], 0, true, MV_NONE)) return;
}

static int search(Board *b, int alpha, int beta, int ply, int depth,
                  bool check, bool cut, bool allow_pass, HMove excluded) {
    g_ref[ply] = MV_NONE;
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
        proves_bound(entry, stored, alpha, beta)) {
        if (stored >= beta && hash) g_ref[ply] = hash;
        return stored;
    }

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

    HMove nmp_ref = MV_NONE;
    if (!pv && !check && !excluded) {
        int estimate = eval;
        if (entry && proves_bound(entry, stored, eval - 1, eval + 1)) estimate = stored;
        int margin = depth * T_RFP - (improving ? T_RFPI : 0);
        if (depth <= 6 && abs(beta) < SCORE_MATE_IN_MAX && estimate - margin >= beta)
            return estimate;
        if (depth <= 2 && alpha > -SCORE_MATE_IN_MAX && estimate + 191 + 125*depth <= alpha) {
            g_hint[ply] = MV_NONE;
            int score = quiescence(b, alpha, beta, ply, false, false);
            if (turn.stopped || score <= alpha) return score;
        }
        if (allow_pass && depth >= 3 && estimate >= beta + T_NMPG && has_non_pawn_material(b, b->side)) {
            int extra = clamp((estimate - beta) * T_NMPX / 1024, 0, 3);
            int reduction = 3 + clamp(depth / 5, 0, 6) + extra;
            int child = clamp(depth - 1 - reduction, 0, depth);
            path[ply].move = MV_NONE;
            path[ply].destination = 0;
            g_hint[ply + 1] = MV_NONE;
            Undo undo;
            make_null_move(b, &undo);
            int score = -search(b, -beta, 1-beta, ply+1, child, false, false, false, MV_NONE);
            unmake_null_move(b, &undo);
            if (turn.stopped) return 0;
            if (score >= beta) return score >= SCORE_MATE_IN_MAX ? beta : score;
            /* Failed NMP hands us the exact opponent refutation threat FOR FREE! */
            if (g_cr_mode >= 1) nmp_ref = g_ref[ply + 1];
        }
    }

    if (depth >= 4 && !hash && !excluded) --depth;
    int extension = 0;
    if (entry) stored = tt_score_to_search(entry->score, ply);
    if (depth >= 6 && hash && ply && ply < 2 * turn.iteration &&
        (TT_FLAG(entry) == TT_LOWER || TT_FLAG(entry) == TT_EXACT) &&
        entry->depth >= depth - 3 && abs(stored) < SCORE_MATE_IN_MAX && is_pseudo_legal(b, hash)) {
        int target = stored - 2 * depth;
        g_hint[ply] = MV_NONE;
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
        .nmp_ref = nmp_ref,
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
    if (flag == TT_LOWER && n.winner) g_ref[ply] = n.winner;
    if (raw != SCORE_NONE && !MV_IS_TACTICAL(n.winner) && abs(n.best) < SCORE_MATE_IN_MAX) {
        int ref = g_ram_mode ? eval : raw;
        if (flag == TT_EXACT || (flag == TT_LOWER ? n.best > ref : n.best < ref))
            learn_error(b, ply, n.depth, n.best - ref);
    }
    if (flag == TT_UPPER && n.depth >= 2 && previous && !MV_IS_TACTICAL(previous))
        credit_parent(b->side ^ 1, previous, n.depth);
    tt_store(b->hash, b->hash_hi, n.winner, n.best, n.depth, flag, ply);
    return n.best;
}

static Result body_choose(Board *b, uint32_t nodes) {
    turn = (Turn){.limit = nodes};
    memset(stack, 0, sizeof stack);
    memset(g_hint, 0, sizeof g_hint);
    memset(g_ref, 0, sizeof g_ref);
    path[-1].eval = path[-2].eval = NO_EVAL;
    tt_new_age();
    age_history();

    HMove moves[256];
    int legal = movegen_legal(b, moves);
    bool check = in_check(b, b->side);
    if (!legal) return (Result){.score = check ? -SCORE_MATE : 0};
    if (legal == 1) return (Result){moves[0], eval_position(b), 1, 1};

    Result result = {.move = moves[0]};
    for (int d = 1; d < MAX_PLY; ++d) {
        turn.iteration = d;
        turn.raised = MV_NONE;
        int delta = T_ASP, alpha = -SCORE_INF, beta = SCORE_INF;
        if (d >= 4 && abs(result.score) < SCORE_MATE_IN_MAX) {
            alpha = result.score - delta;
            beta = result.score + delta;
        }
        int score;
        for (;;) {
            g_hint[0] = MV_NONE;
            score = search(b, alpha, beta, 0, d, check, false, true, MV_NONE);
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

static void load_line(Board *b, char *line) {
    line[strcspn(line, "\r\n")] = 0;
    char *history = strchr(line, '\t');
    if (history) *history++ = 0;
    if (!board_set_fen(b, line)) abort();
    if (history) for (char *s = strtok(history, " "); s; s = strtok(NULL, " ")) {
        Undo undo; HMove m = move_from_str(b, s);
        if (!m || !make_move(b, m, &undo)) abort();
    }
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "Usage: common_reply <nodes> <mode[+RC][+S]>\n"); return 1; }
    nnue_init();
    unsigned cap = (unsigned)strtoul(argv[1], NULL, 10);
    bool small = strstr(argv[2], "+S") != NULL;
    if (small) g_eval_mask = 65535u;
    if (!cap || cap % 64 || !tt_init(small ? (1u << 19) : (1u << 20))) return 2;
    if (strstr(argv[2], "+RC")) g_ram_mode = 4;

    if (strncmp(argv[2], "OBJ_P", 5) == 0) g_cr_mode = 5;
    else if (strncmp(argv[2], "OBJ", 3) == 0) g_cr_mode = 4;
    else if (strncmp(argv[2], "VIC", 3) == 0) g_cr_mode = 3;
    else if (strncmp(argv[2], "SIBQ", 4) == 0) g_cr_mode = 2;
    else if (strncmp(argv[2], "SIB", 3) == 0) g_cr_mode = 1;
    else g_cr_mode = 0;

    Board b; board_set_startpos(&b); forget();
    char input[8192], text[8];
    printf("ready\n"); fflush(stdout);
    while (fgets(input, sizeof input, stdin)) {
        if (!strncmp(input, "quit", 4)) break;
        if (!strncmp(input, "new", 3)) { forget(); printf("ready\n"); }
        else {
            load_line(&b, input);
            g_net_all = 0;
            g_q_probe_try = g_q_probe_cut = 0;
            g_s_hint_try = g_s_hint_cut = 0;
            g_mask_builds = g_pass_probes = 0;
            Result r = body_choose(&b, cap);
            move_to_str(r.move, text);
            printf("[\"%s\",%d,%d,%u,%u,%u,%u,%u,%u,%u]\n",
                   text, r.score, r.depth, (unsigned)r.nodes, g_net_all,
                   g_q_probe_try, g_q_probe_cut, g_s_hint_try, g_s_hint_cut, g_mask_builds);
        }
        fflush(stdout);
    }
    return 0;
}
"""


def build():
    make_incs()
    (OUT / "common_reply.c").write_text(DRIVER_C, encoding="utf8")
    subprocess.run([
        os.getenv("CC", "gcc"), "-std=gnu11", "-O3", "-march=native", "-fwrapv", "-ffast-math",
        "-I", str(OUT), "-I", str(SIMPLE), "-I", str(ENGINE),
        "-DHERACLES_V33", "-DC3=3", "-DQ_MARGIN=31",
        "-c", str(OUT / "common_reply.c"), "-o", str(OUT / "cr_main.o"),
    ], check=True)
    objs = [str(OUT / f"pb_{n}.o") for n in ("board", "movegen", "nnue")]
    subprocess.run([
        os.getenv("CC", "gcc"), "-static", "-Wl,--stack,33554432",
        str(OUT / "cr_main.o"), *objs, "-o", str(EXE),
    ], check=True)
    print(f"Built {EXE}", flush=True)


def spawn(cap, mode):
    p = subprocess.Popen([str(EXE), str(cap), mode],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1, creationflags=0x4000)
    assert p.stdout.readline().strip() == "ready"
    return p


def ask(p, line):
    p.stdin.write(line + "\n"); p.stdin.flush()
    out = p.stdout.readline()
    if not out: raise RuntimeError(f"Engine died on {line}")
    return out.strip()


def bench_modes(cap, n_pos):
    with gzip.open(REF / "starts.jsonl.gz", "rt") as f:
        starts = [json.loads(s) for s in f][:n_pos]
    for mode in ("H", "SIB", "SIBQ", "VIC", "OBJ", "OBJ_P", "H+RC+S", "OBJ+RC+S"):
        p = spawn(cap, mode)
        t0 = time.monotonic()
        stats = []
        for s in starts:
            assert ask(p, "new") == "ready"
            ans = json.loads(ask(p, s["fen"]))
            stats.append(ans[2:])
        dt = time.monotonic() - t0
        p.kill()
        arr = np.array(stats, dtype=float).mean(0)
        # [depth, nodes, ev, q_try, q_cut, s_try, s_cut, masks]
        q_hr = 100.0 * arr[4] / max(arr[3], 1e-9)
        s_hr = 100.0 * arr[6] / max(arr[5], 1e-9)
        print(f"{mode:10s} | d={arr[0]:5.2f} | ev={arr[2]:7.0f} | qTry={arr[3]:5.0f} qCut={arr[4]:5.0f} ({q_hr:4.1f}%) | "
              f"sTry={arr[5]:5.0f} sCut={arr[6]:5.0f} ({s_hr:4.1f}%) | masks={arr[7]:5.0f} | {dt:5.2f}s", flush=True)


def play_game(fen, players, chall_white):
    board = chess.Board(fen); line, turns = [], []; first = board.turn
    for p in players: assert ask(p, "new") == "ready"
    while True:
        end = board.outcome(claim_draw=True)
        if end:
            mine = end.winner is not None and (end.winner == first) == chall_white
            return [1 if end.winner is None else 2 * int(mine), end.termination.name, turns]
        if len(line) >= 400: return [1, "cap", turns]
        who = 0 if (board.turn == first) == chall_white else 1
        ans = json.loads(ask(players[who], fen + ("\t" + " ".join(line) if line else "")))
        board.push_uci(ans[0]); line.append(ans[0]); turns.append(ans[:6])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("name", nargs="?")
    p.add_argument("mode", nargs="?")
    p.add_argument("--opp", default="H")
    p.add_argument("--cap", type=int, default=65536)
    p.add_argument("--other", type=int, default=None)
    p.add_argument("--first", type=int, default=0)
    p.add_argument("--n", type=int, default=256)
    p.add_argument("-j", type=int, default=6)
    p.add_argument("--build", action="store_true")
    p.add_argument("--bench", type=int, default=0)
    a = p.parse_args()
    if a.build or not EXE.exists():
        build()
        if a.build and not a.name and not a.bench: return
    if a.bench:
        bench_modes(a.cap, a.bench)
        return

    other_cap = a.other or a.cap
    with gzip.open(REF / "starts.jsonl.gz", "rt") as f:
        starts = [json.loads(s) for s in f]
    cluster_map = {r["id"]: r["cluster"] for r in starts}
    items = starts[a.first:a.first + a.n]

    def work(k):
        pa = spawn(a.cap, a.mode)
        pb = spawn(other_cap, a.opp)
        res = []
        try:
            for s in items[k::a.j]:
                res.append({"id": s["id"], "games": [play_game(s["fen"], (pa, pb), True), play_game(s["fen"], (pa, pb), False)]})
        finally:
            for proc in (pa, pb): proc.kill()
        return res

    t0 = time.monotonic()
    with ThreadPoolExecutor(a.j) as pool:
        rows = sorted((r for part in pool.map(work, range(a.j)) for r in part), key=lambda r: r["id"])
    dt = time.monotonic() - t0

    out_path = BIG / "matches" / f"{a.name}.jsonl.gz"
    hdr = dict(name=a.name, mode=a.mode, opp=a.opp, cap=a.cap, other=other_cap,
               book="referee/starts", seconds=round(dt, 1))
    with gzip.open(out_path, "wt") as f:
        f.write(json.dumps(hdr) + "\n")
        for r in rows: f.write(json.dumps(r, separators=(",", ":")) + "\n")

    pairs = [sum(g[0] for g in r["games"]) / 4.0 for r in rows]
    games = [g for r in rows for g in r["games"]]
    w = Counter(g[0] for g in games)
    m, lo, hi = cluster_ci(pairs, [cluster_map[r["id"]] for r in rows])
    mine = np.array([t[2:5] for r in rows for k, g in enumerate(r["games"]) for t in g[2][k::2]], float).mean(0)
    base = np.array([t[2:5] for r in rows for k, g in enumerate(r["games"]) for t in g[2][1 - k::2]], float).mean(0)
    saved_pct = 100.0 * (1.0 - (mine[2] / max(mine[1], 1)) / (base[2] / max(base[1], 1)))
    print(f"{a.name:28s} {a.mode:>10s}@{a.cap} v {a.opp}@{other_cap} | +{w[2]:3d} ={w[1]:3d} -{w[0]:3d} | "
          f"{100*m:5.2f}% [{100*lo:5.2f},{100*hi:5.2f}] | {elo(m):+6.1f} [{elo(lo):+6.1f},{elo(hi):+6.1f}] | "
          f"d {mine[0]:.2f}/{base[0]:.2f} | ev {mine[2]:.0f}/{base[2]:.0f} (save {saved_pct:+.1f}%) | {dt:.0f}s", flush=True)


if __name__ == "__main__":
    main()
