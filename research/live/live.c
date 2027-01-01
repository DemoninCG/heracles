/* A host observer. Instrument Simple's decision rules without altering the
 * two controls. The trace arena and Stockfish are offline instruments. */
#include <assert.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include "policy.h"
#include "nnue.h"

extern void open_teacher(const char *);
extern int teacher_raw(const char *);
static int all_teacher;
static unsigned all_calls;
static bool buying;
static bool mixing;
static bool collecting;
static int noise;
static uint64_t salt_noise;
static int noisy(const Board *, int);
static int buy(const Board *, int);
static void score_written(const Board *, int);
static int score_read(const Board *, int, bool);
static int q_policy;
static int q_answer(const Board *, int, int, int);
static bool sampling_q;
static void sample_question(const Board *, int, int, int);
static bool sampling_threshold;
static HMove tactical_in[MAX_PLY+1];
static int bit_model;
static int answer_request(const Board *,int,int,int,int);
static void sample_threshold(const Board *, int, int, int, int, bool);
static void sample_write(const Board *, int);
static void sample_read(const Board *, int, bool);

static int teacher(const Board *b) {
    char fen[192];
    board_to_fen(b, fen, sizeof fen);
    size_t n = strlen(fen) - 3;
    assert(!strcmp(fen+n, "0 1"));
    snprintf(fen+n, sizeof fen - n, "%u %u", (unsigned)b->halfmove, b->ply / 2u + 1);
    return clamp(teacher_raw(fen) * 2 / 7, -20000, 20000);
}

static Score base_eval(const Board *b) {
    if (all_teacher && !in_check(b, b->side)) {
        ++all_calls;
        return (Score)teacher(b);
    }
    int h = nnue_eval_board(b);
    if (noise) return noisy(b,h);
    if (mixing) score_written(b, h);
    if (collecting) sample_write(b, h);
    return buying ? (Score)buy(b, h) : (Score)h;
}

#include "tt.c"
#define nnue_eval_board base_eval
#include "eval.c"
#undef nnue_eval_board
#include "../simple/history.c"

void clear_evaluation(void) { memset(g_eval_tt, 0, sizeof g_eval_tt); }
int cached_eval(const Board *b) {
    const EvalEntry *entry = &g_eval_tt[b->hash & EVAL_TT_MASK];
    return entry->key16 == (b->hash_hi | 1u) ? entry->score : NO_EVAL;
}

static int tracking;
static void mark_tt(void);
static void mark_main(void);
static int observe_stand(const Board *, int, int, int, int, bool);
#include "active.h"
#include "live_search.inc"

enum { MAX_BUY = 128, TABLE = 512 };
enum { RANGE, LOWER, ENTRY, DISTANCE, DUO, RANDOM, RULES };
static const char *const names[] = {"range","lower","entry","distance","duo","random"};

/* All numerical fields except the original ply are in root perspective. */
typedef struct {
    int top, bottom, lo, hi, top_possible, bottom_possible;
} Span;

typedef struct {
    uint64_t key;
    unsigned parent, end;
    int a, b, v, h;
    int ply, depth, miss;
    HMove proposal;
    bool auxiliary, q, eligible, cached, tt_cut, main_eval;
    Span path;
} Call;

typedef struct {
    unsigned node, tie;
    uint64_t key;
    int priority[RULES];
} Site;

typedef struct {
    unsigned first, end;
    HMove incumbent, challenger;
    int depth, score, previous;
    unsigned n, distinct, cached, exact, aux, conditional, wide, no_work;
    Site *sites;
} Attempt;

typedef struct {
    uint64_t key;
    unsigned hits;
    int observed, value;
} Target;

typedef struct {
    Target target[MAX_BUY];
    unsigned map[TABLE], count, start, hits, calls, changed, aliases;
    bool placebo;
} Overlay;

static Call *calls;
static unsigned room, active;
static Attempt last;
static Overlay patch;
static int rule;
static unsigned freeze_at, single_node, single_hits;
static int delta_cp;
static int inspecting;
static void record_entry(const Board *, unsigned);

static void mark_tt(void) { if (tracking) calls[active].tt_cut = true; }
static void mark_main(void) { if (tracking) calls[active].main_eval = true; }

static uint64_t key_of(const Board *b) {
    return b->hash | ((uint64_t)b->hash_hi << 32) | ((uint64_t)b->halfmove << 48);
}

static unsigned shuffle_key(uint64_t x) {
    /* SplitMix64 finalizer. Ties use the same deterministic key for every rule. */
    x += UINT64_C(0x9e3779b97f4a7c15);
    x = (x ^ (x >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
    x = (x ^ (x >> 27)) * UINT64_C(0x94d049bb133111eb);
    return (unsigned)(x ^ (x >> 31));
}

static int noisy(const Board *b,int h) {
    return h+((shuffle_key(key_of(b)^salt_noise)&1)?noise:-noise);
}

static int smallest(int a, int b) { return a < b ? a : b; }
static int largest(int a, int b) { return a > b ? a : b; }
static int orient(int x, int ply) { return (ply & 1) ? -x : x; }

static unsigned enter(const Board *board, int a, int b, int ply, int depth, bool q, HMove excluded) {
    unsigned i = turn.nodes + 1;
    assert(i < room);
    Call *c = &calls[i], *parent = &calls[active];
    bool pass = ply && !q && ply > parent->ply && !path[ply-1].move;
    *c = (Call){.parent = active, .key = key_of(board), .a = ply & 1 ? -b : a, .b = ply & 1 ? -a : b,
                .ply = ply, .depth = depth, .q = q,
                .proposal = ply ? path[0].move : MV_NONE,
                .auxiliary = parent->auxiliary || excluded || pass};
    active = i;
    if (inspecting) record_entry(board,i);
    return i;
}

static void leave(unsigned i, int value) {
    Call *c = &calls[i];
    assert(active == i);
    c->v = orient(value, c->ply);
    c->end = turn.nodes;
    if (!c->parent && !turn.stopped && c->a < value && value < c->b &&
        (!freeze_at || turn.nodes < freeze_at)) {
        last = (Attempt){.first = i, .end = turn.nodes, .incumbent = turn.best,
                         .depth = turn.iteration, .score = value, .previous = last.score};
    }
    active = c->parent;
}

static int search(Board *b, int alpha, int beta, int ply, int depth,
                  bool check, bool cut, bool allow_pass, HMove excluded) {
    unsigned i = tracking ? enter(b, alpha, beta, ply, depth, false, excluded) : 0;
    int value = body_search(b, alpha, beta, ply, depth, check, cut, allow_pass, excluded);
    if (i) leave(i, value);
    return value;
}

static int quiescence(Board *b, int alpha, int beta, int ply, bool check, bool frontier) {
    unsigned i = tracking ? enter(b, alpha, beta, ply, 0, true, MV_NONE) : 0;
    int value = body_quiescence(b, alpha, beta, ply, check, frontier);
    if (i) leave(i, value);
    return value;
}

static bool normal(const Board *b) {
    int pawns = b->pwcount[WHITE] + b->pwcount[BLACK];
    return (pawns || b->phase > 6) && (pawns != 1 || b->npcount[0] + b->npcount[1] > 2);
}

static unsigned cell(uint64_t key) {
    unsigned slot = shuffle_key(key) & (TABLE-1);
    while (patch.map[slot] && patch.target[patch.map[slot]-1].key != key)
        slot = (slot+1) & (TABLE-1);
    return slot;
}

static int observe_stand(const Board *b, int raw, int alpha, int beta, int ply, bool hit) {
    if (sampling_threshold) sample_threshold(b,raw,alpha,beta,ply,hit);
    if (bit_model) return answer_request(b,raw,alpha,beta,ply);
    if (sampling_q) sample_question(b,raw,alpha,beta);
    if (collecting) sample_read(b, raw, true);
    if (q_policy) return q_answer(b,raw,alpha,beta);
    if (mixing) return score_read(b, raw, true);
    if (tracking && normal(b)) {
        Call *c = &calls[active];
        assert(c->ply == ply && c->q && c->a == (ply & 1 ? -beta : alpha));
        c->eligible = true;
        c->key = key_of(b);
        c->h = orient(raw, ply);
        c->cached = hit;
    }
    if (single_node && turn.nodes == single_node) {
        const Call *c = &calls[single_node];
        assert(c->eligible && c->key == key_of(b) && c->ply == ply && c->h == orient(raw, ply));
        assert(c->a == (ply & 1 ? -beta : alpha) && c->b == (ply & 1 ? -alpha : beta));
        ++single_hits;
        return delta_cp ? raw + delta_cp : teacher(b);
    }
    if (!patch.count || turn.nodes < patch.start || !normal(b)) return raw;
    unsigned k = patch.map[cell(key_of(b))];
    if (!k) return raw;
    Target *item = &patch.target[k-1];
    if (!item->hits++) {
        item->value = patch.placebo ? raw : teacher(b);
        ++patch.calls;
    }
    ++patch.hits;
    patch.aliases += raw != item->observed;
    patch.changed += !patch.placebo && item->value != raw;
    return patch.placebo ? raw : item->value;
}

Result choose_move(Board *b, uint32_t nodes, int depth, void (*report)(Result)) {
    assert(!b->acc);
    b->acc = &g_nnue_acc[0];
    nnue_refresh_slot(b, b->acc);
    Result result = body_choose(b, nodes, depth, report);
    assert(b->acc == &g_nnue_acc[0]);
    b->acc = NULL;
    return result;
}

/* An ordinary UCI mode allows the unmodified 11,972-case parity check. */
#define main simple_uci
#include "../simple/uci.c"
#undef main

static void extend(Span *r, int x, bool lower, bool upper) {
    r->top = largest(r->top, x);
    r->bottom = smallest(r->bottom, x);
    if (lower) r->lo = largest(r->lo, x);
    if (upper) r->hi = smallest(r->hi, x);
    r->top_possible = largest(r->top_possible, upper ? x : SCORE_INF);
    r->bottom_possible = smallest(r->bottom_possible, lower ? x : -SCORE_INF);
}

static int compare_sites(const void *aa, const void *bb) {
    const Site *a = aa, *b = bb;
    int cmp = a->priority[rule] - b->priority[rule];
    if (cmp) return cmp;
    if (a->tie != b->tie) return a->tie < b->tie ? -1 : 1;
    return (int)a->node - (int)b->node;
}

static void rank_stops(void) {
    if (!last.first) return;
    HMove options[MAX_MOVES];
    int best[MAX_MOVES], count = 0;
    unsigned work[MAX_MOVES] = {0};
    for (unsigned j = last.first+1; j <= last.end; ++j) {
        const Call *c = &calls[j];
        if (c->parent != last.first || c->auxiliary || !c->proposal) continue;
        int k = 0;
        while (k < count && options[k] != c->proposal) ++k;
        if (k == count) {
            assert(count < MAX_MOVES);
            options[count++] = c->proposal;
        }
        best[k] = c->v;
        work[k] += c->end - j + 1;
    }
    int alt = -1;
    for (int k = 0; k < count; ++k) {
        if (options[k] == last.incumbent) continue;
        if (alt < 0 || best[k] > best[alt] || (best[k] == best[alt] && work[k] > work[alt])) alt = k;
    }
    if (alt >= 0) last.challenger = options[alt];
    last.sites = malloc((last.end - last.first + 1) * sizeof(Site));
    if (!last.sites) abort();
    calls[0].path = (Span){-SCORE_INF, SCORE_INF, -SCORE_INF, SCORE_INF, -SCORE_INF, SCORE_INF};
    for (unsigned j = last.first; j <= last.end; ++j) {
        Call *c = &calls[j], *parent = &calls[c->parent];
        c->path = parent->path;
        c->miss = c->parent ? parent->miss + (c->ply > 1 && parent->v != c->v) : 0;
        extend(&c->path, c->v, c->v > c->a, c->v < c->b);
        if (!c->eligible) continue;
        if (c->auxiliary) { ++last.aux; continue; }
        Span span = c->path;
        extend(&span, c->h, true, true);
        int m = c->miss + (c->v != c->h);
        int near = abs(c->h - last.score);
        bool line = c->proposal == last.incumbent || c->proposal == last.challenger;
        Site *s = &last.sites[last.n++];
        *s = (Site){.key = c->key, .node = j, .tie = shuffle_key(c->key)};
        s->priority[RANGE] = span.top - span.bottom;
        s->priority[LOWER] = largest(0, span.lo - span.hi);
        s->priority[ENTRY] = largest(0, largest(c->a - c->h, c->h - c->b));
        s->priority[DISTANCE] = near;
        s->priority[DUO] = (line ? 0 : 10000000) + 64000*m + near;
        last.cached += c->cached;
        last.exact += span.top_possible-span.bottom_possible == s->priority[LOWER];
        last.conditional += s->priority[RANGE] == s->priority[LOWER];
        last.wide += c->b > c->a+1;
        last.no_work += !s->priority[LOWER];
    }
    rule = RANDOM;
    qsort(last.sites, last.n, sizeof(Site), compare_sites);
    for (unsigned i = 0; i < last.n; ++i)
        last.distinct += !i || last.sites[i-1].key != last.sites[i].key;
}

static void install(int kind, unsigned k, unsigned start, bool placebo) {
    assert(k <= MAX_BUY);
    patch = (Overlay){.start = start, .placebo = placebo};
    rule = kind;
    if (!last.n) return;
    qsort(last.sites, last.n, sizeof(Site), compare_sites);
    for (unsigned j = 0; j < last.n && patch.count < k; ++j) {
        const Site *s = &last.sites[j];
        unsigned slot = cell(s->key);
        if (patch.map[slot]) continue;
        const Call *c = &calls[s->node];
        patch.target[patch.count] = (Target){.key = s->key, .observed = orient(c->h, c->ply)};
        patch.map[slot] = ++patch.count;
    }
}

static void print_mv(HMove m) {
    char buf[8];
    if (!m) { printf("null"); return; }
    move_to_str(m, buf);
    printf("\"%s\"", buf);
}

static void output(Result x) {
    printf("[");
    print_mv(x.move);
    printf(",%d,%d,%u,%u,%u,%u,%u,%u]", x.score, x.depth, (unsigned)x.nodes, patch.count,
           all_teacher ? all_calls : patch.calls, patch.hits, patch.changed, patch.aliases);
}

static Result cold(Board *board, unsigned cap) {
    new_game();
    all_calls = 0;
    Result r = choose_move(board, cap, 0, NULL);
    assert(!active);
    return r;
}

static bool same(Result x, Result y) {
    return x.move == y.move && x.nodes == y.nodes && x.score == y.score && x.depth == y.depth;
}

static void blind(Board *b,unsigned cap) {
    printf("{\"H\":");output(cold(b,cap));
    const int amount[]={1,8,24},jitter[]={64,1024,2048,4096};
    for (int k=0;k<3;k++) for (int s=0;s<4;s++) {
        salt_noise=UINT64_C(2026122709)*(1+2*s);
        for (int j=0;j<2;j++) {
            noise=(j?-1:1)*amount[k];
            printf(",\"n%d_%d\":",amount[k],2*s+j);
            output(cold(b,cap));
        }
    }
    noise=0;
    for (int k=0;k<4;k++) for (int j=0;j<2;j++) {
        int extra=(j?-1:1)*jitter[k];
        printf(",\"b%d_%d\":",jitter[k],j);
        output(cold(b,cap+extra));
    }
    printf("}\n");
    fflush(stdout);
}

static void experiment(Board *board, unsigned cap) {
    last = (Attempt){0};
    patch = (Overlay){0};
    tracking = 1;
    Result h = cold(board, cap);
    tracking = 0;
    rank_stops();
    printf("{\"H\":"); output(h);
    Result twice = cold(board, 2*cap);
    printf(",\"twice\":"); output(twice);
    for (int k = 0; k <= 1; ++k) {
        install(RANGE, 64, k ? cap : 0, true);
        Result zero = cold(board, k ? cap*2 : cap);
        assert(same(zero, k ? twice : h));
        printf(",\"zero%d\":", k); output(zero);
    }
    patch = (Overlay){0};
    all_teacher = 1;
    printf(",\"S\":"); output(cold(board, cap));
    all_teacher = 0;
    printf(",\"done\":[%u,%u,%d,%d,", last.first, last.end, last.depth, last.score);
    print_mv(last.incumbent);
    printf(",");
    print_mv(last.challenger);
    printf("],\"stops\":[%u,%u,%u,%u,%u,%u,%u,%u]",
           last.n, last.distinct, last.aux, last.cached, last.wide, last.exact, last.conditional, last.no_work);
    for (int r = 0; r < RULES; ++r)
        for (unsigned k = 8; k <= 64; k *= 8)
            for (int f = 0; f <= 1; ++f) {
                install(r, k, f ? cap : 0, false);
                printf(",\"%s%u%c\":", names[r], k, f ? 'f' : 'r');
                output(cold(board, f ? 2*cap : cap));
            }
    printf("}\n");
    fflush(stdout);
    free(last.sites);
}

static void load(Board *b, char *line) {
    line[strcspn(line, "\r\n")] = 0;
    char *history = strchr(line, '\t');
    if (history) *history++ = 0;
    if (!board_set_fen(b, line)) abort();
    if (history) for (char *s = strtok(history, " "); s; s = strtok(NULL, " ")) {
        Undo undo;
        HMove m = move_from_str(b, s);
        if (!m || !make_move(b, m, &undo)) abort();
    }
}

#include "audit.inc"
#include "active.inc"
#include "reply.inc"
#include "roles.inc"
#include "cross.inc"
#include "binary.inc"
#include "state.inc"
#include "fragile.inc"
#include "detail.inc"
#include "questions.inc"
#include "../readout/collect.inc"
#include "../verdicts/pairs.inc"
#include "../threshold/requests.inc"
#include "../threshold/answers.inc"
#include "../verdicts/settle.inc"
#include "../settled/sample.inc"
#include "server.inc"

int main(int argc, char **argv) {
    if (argc < 2 || !strcmp(argv[1], "--trace")) return simple_uci(argc, argv);
    if (argc == 2 && !strcmp(argv[1], "--memory")) return detail();
    if (argc == 3 && !strcmp(argv[2], "questions")) return questions(argv[1]);
    if (argc == 3 && !strcmp(argv[2], "witness")) return witness(argv[1]);
    if (argc == 3 && !strcmp(argv[2], "pairs")) return verdict_pairs(argv[1]);
    if (argc == 4 && !strcmp(argv[2], "threshold")) return thresholds(argv[1],argv[3]);
    if (argc == 4 && !strcmp(argv[2], "settle")) return settle(argv[1],argv[3]);
    if (argc == 4 && !strcmp(argv[2], "fixed")) {
        include_noise=true;
        return settle(argv[1],argv[3]);
    }
    if (argc == 4 && !strcmp(argv[2], "lessons")) return lessons(argv[1],argv[3]);
    if (argc == 5 && !strcmp(argv[3],"bits")) return bit_batch(argv[1],argv[2],argv[4]);
    if (argc == 5 && !strcmp(argv[3], "play")) return server(argv[1], argv[2], argv[4]);
    if (argc == 5 && !strcmp(argv[3], "collect")) return collect_data(argv[1], argv[2], argv[4]);
    if (argc < 3 || argc > 4) return 2;
    bool audit = argc == 4 && !strcmp(argv[3], "audit");
    bool online = argc == 4 && !strcmp(argv[3], "active");
    bool second = argc == 4 && !strcmp(argv[3], "reply");
    bool roles = argc == 4 && !strcmp(argv[3], "roles");
    bool crossover = argc == 4 && !strcmp(argv[3], "cross");
    bool binary = argc == 4 && !strcmp(argv[3], "binary");
    bool jitter = argc == 4 && !strcmp(argv[3],"blind");
    bool fragile = argc == 4 && !strcmp(argv[3],"fragile");
    bool swap = argc == 4 && !strcmp(argv[3], "state");
    if (argc==4 && !audit && !online && !second && !roles && !swap && !crossover && !binary && !jitter && !fragile) return 2;
    open_teacher(argv[1]);
    unsigned cap = (unsigned)strtoul(argv[2], NULL, 10);
    if (!cap || cap % 64 || cap > 1048576 || !tt_init(1u << 20)) return 2;
    room = (audit ? 2 : 1)*cap + 1;
    calls = calloc(room, sizeof(Call));
    if (!calls) return 2;
    Board board;
    char input[8192];
    while (fgets(input, sizeof input, stdin)) {
        char *answers = NULL;
        if (second || swap) {
            input[strcspn(input, "\r\n")] = 0;
            answers = strrchr(input, '\t');
            if (!answers) return 2;
            *answers++ = 0;
        }
        load(&board, input);
        if (swap) swap_record(&board, cap, answers);
        else if (jitter) blind(&board,cap);
        else if (fragile) fragility(&board,cap);
        else if (crossover) cross_turn(&board, cap);
        else if (binary) binary_turn(&board,cap);
        else if (roles) roles_turn(&board, cap);
        else if (second) two_turns(&board, cap, answers);
        else if (online) active_turn(&board, cap);
        else if (audit) audit_turn(&board, cap);
        else experiment(&board, cap);
    }
    free(calls);
    tt_free();
    return ferror(stdin) || ferror(stdout);
}
