/* Host diagnostic. Build a finite game once, then change the judge and the
 * permitted move sets without changing any leaf or reusing a search bound. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "policy.h"

extern void open_teacher(const char *weights);
extern int teacher_raw(const char *fen);
static int use_teacher;
static void charge(HMove reply, HMove move, uint32_t work);

static int stockfish(const Board *b) {
    char fen[192];
    board_to_fen(b, fen, sizeof fen);
    /* board_to_fen uses "0 1" even when the 50-move clock matters. */
    size_t n = strlen(fen) - 3;
    assert(!strcmp(fen + n, "0 1"));
    snprintf(fen + n, sizeof fen - n, "%u %u", (unsigned)b->halfmove, b->ply / 2u + 1);
    return teacher_raw(fen);
}

static Score teacher_score(const Board *b) {
    return (Score)clamp(stockfish(b) * 2 / 7, -20000, 20000);
}

/* Two generated copies of Simple with the hooks specified in build.py. */
#include "eval.inc"
#include "search.inc"

enum { FIXED, STATIC_PAIR, MIN_NODE, MAX_NODE };
enum { H, S, UNION, FULL };
enum { PILOT = 16384, IMPOSSIBLE = 1000000000 };

/* Preorder traversal: all descendants of i occupy [i+1, p[i].end).
 * A node has one value for each combination of horizon and evaluator.
 * Values throughout are from the side making the original proposal. */
typedef struct {
    int end, kind, score[2][2];
    HMove move;
    unsigned work[2], mask;
} Point;
static Point *p;
static int used, capacity, pilot_root;
static int dump, select_scores, fallback;

#define EACH(i, j) for (int j = (i) + 1; j < p[i].end; j = p[j].end)

static int point(int kind, HMove move) {
    if (used == capacity) {
        capacity = capacity ? 2 * capacity : 4096;
        p = realloc(p, sizeof(*p) * capacity);
        if (!p) abort();
    }
    p[used] = (Point){.kind = kind, .move = move, .end = used + 1};
    return used++;
}

static void values(int i, int h, int s) {
    for (int d = 0; d < 2; ++d) {
        p[i].score[d][H] = h;
        p[i].score[d][S] = s;
    }
}

static int terminal(int i, int value) {
    p[i].kind = FIXED;
    values(i, value, value);
    return i;
}

static void stand(Board *b, int sign) {
    int i = point(STATIC_PAIR, MV_NONE);
    Score value;
    if (b->npcount[0] == 1 && b->npcount[1] == 1 && b->pwcount[0] + b->pwcount[1] == 1)
        terminal(i, sign * probe_kpk(b));
    else if (!b->pwcount[0] && !b->pwcount[1] && b->phase <= 6 && eval_pawnless_endgame(b, &value))
        terminal(i, sign * value);
    else {
        assert(!use_teacher);
        values(i, sign * nnue_eval_board(b), sign * teacher_score(b));
    }
}

static int better(int i, int a, int b) {
    return p[i].kind == MAX_NODE ? a > b : a < b;
}

static int expand(Board *b, HMove previous, int ply) {
    assert(ply < MAX_PLY && b->ply < MAX_GAME_HIST);
    int sign = ply % 2 ? -1 : 1;
    int i = point(sign < 0 ? MIN_NODE : MAX_NODE, previous);
    if (is_repetition_or_fifty(b) || insufficient(b)) return terminal(i, 0);
    int check = in_check(b, b->side);
    HMove moves[256];
    int n = movegen_legal(b, moves);
    if (!n) return terminal(i, check ? sign * (ply - SCORE_MATE) : 0);

    /* Proposal, defense, answer are plies 1..3. At the two horizons,
     * continue check evasions to the first position outside check. */
    int can_stop = ply >= 3 && !check;
    if (can_stop) stand(b, sign);
    for (int k = 0; k < n; ++k) {
        HMove move = moves[k];
        if (can_stop && (ply >= 5 || !MV_IS_TACTICAL(move))) continue;
        Undo undo;
        if (!make_move(b, move, &undo)) abort();
        expand(b, move, ply + 1);
        unmake_move(b, &undo);
    }
    p[i].end = used;
    assert(i + 1 < used);
    for (int d = 0; d < 2; ++d)
        for (int e = 0; e < 2; ++e) {
            int best = -sign * SCORE_INF;
            EACH(i, j) {
                int v = p[j].score[d][e];
                if (better(i, v, best)) best = v;
                if (can_stop && !d) break; /* the first child is stand pat */
            }
            p[i].score[d][e] = best;
        }
    return i;
}

static int find_child(int i, HMove move) {
    EACH(i, j) if (p[j].move == move) return j;
    fprintf(stderr, "Pilot tried a move missing from the legal game (%u)\n", move);
    abort();
}

/* Observes work below a real move, never the score returned by a scout. */
static void charge(HMove reply, HMove move, uint32_t work) {
    int i = reply ? find_child(pilot_root, reply) : pilot_root;
    int j = find_child(i, move);
    p[j].work[use_teacher] += work;
}

static void select_three(int i) {
    EACH(i, j) {
        p[j].mask = 1u << FULL;
        for (int e = H; e <= S; ++e) {
            int before = 0;
            EACH(i, k) {
                if (p[k].work[e] > p[j].work[e] ||
                    (p[k].work[e] == p[j].work[e] && p[k].move < p[j].move))
                    ++before;
            }
            if (before < 3) p[j].mask |= (1u << e) | (1u << UNION);
        }
    }
}

static int restricted(int i, int ply, int replies, int answers, int d, int e) {
    if (ply == 3 || p[i].kind == FIXED) return p[i].score[d][e];
    unsigned bit = 1u << (ply == 1 ? replies : answers);
    int best = ply == 1 ? SCORE_INF : -SCORE_INF;
    EACH(i, j) if (p[j].mask & bit) {
        int v = restricted(j, ply + 1, replies, answers, d, e);
        if (better(i, v, best)) best = v;
    }
    assert(abs(best) < SCORE_INF);
    return best;
}

/* Under any legal defense, how much is lost if we are bound to a short
 * list of answers? Give back the full list where the pilot was incomplete. */
static void coverage_control(int root) {
    printf(",\"audit\":[");
    for (int k = H; k <= UNION; ++k) {
        if (k) printf(",");
        int total = 0, none = 0, partial = 0;
        int v[2][2] = {{SCORE_INF, SCORE_INF}, {SCORE_INF, SCORE_INF}};
        EACH(root, reply) {
            int paid = 0, filler = 0;
            EACH(reply, a) if (p[a].mask & (1u << k)) {
                if ((k != S && p[a].work[H]) || (k != H && p[a].work[S])) ++paid;
                else ++filler;
            }
            ++total;
            none += filler && !paid;
            partial += filler && paid;
            for (int e = H; e <= S; ++e) {
                int full = p[reply].score[1][e];
                int short_list = restricted(reply, 2, FULL, k, 1, e);
                for (int j = 0; j <= 1; ++j) {
                    int value = filler && (j || !paid) ? full : short_list;
                    if (value < v[j][e]) v[j][e] = value;
                }
            }
        }
        if (!total) {
            for (int j = 0; j <= 1; ++j)
                for (int e = H; e <= S; ++e) v[j][e] = p[root].score[1][e];
        }
        printf("[%d,%d,%d,%d,%d,%d,%d]", total, none, partial, v[0][H], v[0][S], v[1][H], v[1][S]);
    }
    printf("]");
}

/* Minimum costs to force the comparison to a threshold. An unresolved
 * occurrence uses H in repair mode or either value in robust mode. */
typedef struct { int repair, robust; double probability; } Need;

static int add(int a, int b) { return a + b < IMPOSSIBLE ? a + b : IMPOSSIBLE; }
static int smaller(int a, int b) { return a < b ? a : b; }

static Need require(int i, int t, int ge, double rate) {
    if (p[i].kind <= STATIC_PAIR) {
        int h = (p[i].score[1][H] >= t) == ge;
        int s = (p[i].score[1][S] >= t) == ge;
        return (Need){h ? 0 : s ? 1 : IMPOSSIBLE,
                      !s ? IMPOSSIBLE : h ? 0 : 1, h + rate * (s - h)};
    }
    int any = (p[i].kind == MAX_NODE) == ge;
    int start = any ? IMPOSSIBLE : 0;
    Need r = {start, start, any ? 0. : 1.};
    EACH(i, j) {
        Need c = require(j, t, ge, rate);
        if (any) {
            r.repair = smaller(r.repair, c.repair);
            r.robust = smaller(r.robust, c.robust);
            r.probability += (1. - r.probability) * c.probability;
        } else {
            r.repair = add(r.repair, c.repair);
            r.robust = add(r.robust, c.robust);
            r.probability *= c.probability;
        }
    }
    return r;
}

static int slots(int i) {
    int n = 0;
    for (int j = i; j < p[i].end; ++j) n += p[j].kind == STATIC_PAIR;
    return n;
}

static void certificate(int a, int b) {
    int dh = p[a].score[1][H] - p[b].score[1][H];
    int ds = p[a].score[1][S] - p[b].score[1][S];
    if (!dh || !ds || (dh > 0) == (ds > 0)) { printf("null"); return; }
    int high = ds > 0 ? a : b, low = ds > 0 ? b : a;
    int t = p[low].score[1][S] + (abs(ds) + 1) / 2;
    Need x = require(high, t, 1, 0), y = require(low, t, 0, 0);
    int n = slots(a) + slots(b), k = add(x.repair, y.repair), r = add(x.robust, y.robust);
    assert(k > 0 && k <= r && r <= n);
    assert(x.probability * y.probability == 0.);
    printf("{\"cut\":%d,\"repair\":%d,\"robust\":%d,\"slots\":%d,\"random\":[", t, k, r, n);
    for (int j = 0; j < 2; ++j) {
        double rate = (j ? r : k) / (double)n;
        double prob = require(high, t, 1, rate).probability * require(low, t, 0, rate).probability;
        printf("%s%.12g", j ? "," : "", prob);
    }
    printf("]}");
}

static void print_move(HMove m) {
    char s[8];
    move_to_str(m, s);
    printf("\"%s\"", s);
}

static void pv(int i, int e) {
    printf("[");
    for (int n = 0; p[i].kind > STATIC_PAIR; ++n) {
        int next = -1;
        EACH(i, j) if (p[i].score[1][e] == p[j].score[1][e]) { next = j; break; }
        assert(next >= 0);
        if (!p[next].move) break;
        if (n) printf(",");
        print_move(p[next].move);
        i = next;
    }
    printf("]");
}

#include "selection.inc"

static void emit(int root, Board *b) {
    pilot_root = root;
    printf("{\"pilot\":[");
    for (int e = H; e <= S; ++e) {
        if (e) printf(",");
        if (p[root].kind == FIXED) { printf("null"); continue; }
        use_teacher = e;
        new_game();
        Result r = choose_move(b, PILOT, 0, NULL);
        printf("[");
        print_move(r.move);
        printf(",%d,%d,%u]", r.score, r.depth, (unsigned)r.nodes);
    }
    use_teacher = 0;
    select_three(root);
    EACH(root, j) select_three(j);

    /* Counts of actual work versus fallback slots at each ply. */
    printf("],\"coverage\":[");
    for (int e = H; e <= S; ++e) {
        int nr = 0, na = 0, fr = 0, fa = 0;
        EACH(root, j) if (p[j].mask & (1u << e)) {
            ++nr;
            fr += !p[j].work[e];
            EACH(j, k) if (p[k].mask & (1u << e)) {
                ++na;
                fa += !p[k].work[e];
            }
        }
        printf("%s[%d,%d,%d,%d]", e ? "," : "", nr, fr, na, fa);
    }
    printf("],\"slots\":%d,\"pv\":[", slots(root));
    pv(root, H);
    printf(",");
    pv(root, S);
    printf("],\"scores\":[");
    for (int r = 0; r < 4; ++r)
        for (int a = 0; a < 4; ++a) {
            printf("%s[", r || a ? "," : "");
            for (int d = 0; d <= 1; ++d)
                for (int e = H; e <= S; ++e) {
                    int v = restricted(root, 1, r, a, d, e);
                    if (r == FULL && a == FULL) assert(v == p[root].score[d][e]);
                    printf("%s%d", d || e ? "," : "", v);
                }
            printf("]");
        }
    printf("]");
    if (select_scores) selection(root, b->hash ? b->hash : 20261227u);
    if (fallback) coverage_control(root);
    if (dump) {
        printf(",\"tree\":[");
        for (int j = root; j < p[root].end; ++j) {
            printf("%s[%d,%d,%d,%d,%u,%u,%u,", j > root ? "," : "", p[j].end - root,
                   p[j].kind, p[j].score[1][H], p[j].score[1][S], p[j].work[0], p[j].work[1], p[j].mask);
            if (p[j].move) print_move(p[j].move); else printf("null");
            printf("]");
        }
        printf("]");
    }
    printf("}");
}

static HMove play(Board *b, const char *s, Undo *u) {
    HMove m = move_from_str(b, s);
    if (!m || !make_move(b, m, u)) {
        fprintf(stderr, "Invalid move: %s\n", s);
        exit(2);
    }
    return m;
}

int main(int argc, char **argv) {
    if (argc < 2) return 2;
    dump = argc > 2 && !strcmp(argv[2], "--dump");
    select_scores = argc > 2 && !strcmp(argv[2], "--select");
    fallback = argc > 2 && !strcmp(argv[2], "--coverage");
    open_teacher(argv[1]);
    if (!tt_init(1u << 20)) return 2;
    char line[8192];
    Board board;
    while (fgets(line, sizeof line, stdin)) {
        line[strcspn(line, "\r\n")] = 0;
        char *fen = strtok(line, "\t");
        char *past = strtok(NULL, "\t");
        char *options = strtok(NULL, "\t");
        if (!fen || !board_set_fen(&board, fen)) return 2;
        if (!past) {
            printf("%d %d\n", eval_position(&board), stockfish(&board));
            fflush(stdout);
            continue;
        }
        if (!options) return 2;
        if (strcmp(past, "-"))
            for (char *s = strtok(past, " "); s; s = strtok(NULL, " ")) {
                Undo undo;
                play(&board, s, &undo);
            }
        used = 0;
        int ids[3], n = 0;
        printf("{\"moves\":{");
        for (char *s = strtok(options, " "); s; s = strtok(NULL, " ")) {
            assert(n < 3);
            Undo undo;
            HMove m = play(&board, s, &undo);
            int i = expand(&board, m, 1);
            ids[n] = i;
            printf("%s\"%s\":", n ? "," : "", s);
            emit(i, &board);
            unmake_move(&board, &undo);
            ++n;
        }
        printf("},\"cert\":[");
        for (int k = 1; k < n; ++k) {
            if (k > 1) printf(",");
            certificate(ids[0], ids[k]);
        }
        printf("]}\n");
        fflush(stdout);
    }
    tt_free();
    free(p);
    return ferror(stdin) || ferror(stdout);
}
