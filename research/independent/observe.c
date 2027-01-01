/* Host-only observer. Use the *archived* legal lists, exchange outcomes and
 * exact base weights. Placement rows omit castling, ep and rule-50 state;
 * consistently evaluate both orientations and all replies with clock zero.
 * The small reply game is deliberately narrower than real quiescence. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "board.h"
#include "movegen.h"
#include "nnue.h"
#include "perm.h"

typedef uint8_t U;
typedef struct {
    U nf, stm, wk, bk, bkt, n, depth, held, sq[32], pc[32];
    U pt[48], fr[48], to[48], kind[48];
    uint16_t fl[48];
    int16_t value[48], hist[48], own[48], parent, parent_own;
} Row;
_Static_assert(sizeof(Row) == 652, "referee/inherit.py FULL");

typedef struct {
    int h, hp, s, sp, f, fp, calls, errors;
    float j10, jt;
    int d[48];
} Obs;
typedef struct {
    int index, best, worst, tests, stand[48], after[48], shared[48], reply[48];
} Sample;

extern void open_teacher(const char *);
extern int teacher_raw(const char *);
extern int jf_load_f7(const char *), jf_load_fam(const char *);
extern int jf_eval_f7_base(const U *, const U *, int, int, int, int, int, int);
extern int famv2_load_table(const char *), famv2_load_judge(const char *);
typedef int (*See)(const void *, int);
#define LIST_ARGS const U *, const U *, int, int, int, int, int, const U *, const U *, const U *, const U *, int
#define OUTPUT_ARGS See, const void *, int *, int8_t *, U *
extern double famv2_eval_family(const float *, const float *, LIST_ARGS, int, int, OUTPUT_ARGS);
extern double jf_price_family_h36(const float *, const float *, float, LIST_ARGS, OUTPUT_ARGS);
void eval_init_tables(void) {}

static void position(const Row *r, Board *b) {
    char sq[64] = {0}, fen[128], *p = fen;
    for (int j = 0; j < r->nf; j++) sq[r->sq[j]] = "PNBRQKpnbrqk"[r->pc[j]];
    for (int i = 7; i >= 0; i--) {
        int n = 0;
        for (int j = 0; j < 8; j++) {
            char c = sq[8*i + j];
            if (!c) { ++n; continue; }
            if (n) *p++ = '0' + n;
            n = 0;
            *p++ = c;
        }
        if (n) *p++ = '0' + n;
        if (i) *p++ = '/';
    }
    strcpy(p, r->stm ? " b - - 0 1" : " w - - 0 1");
    assert(board_set_fen(b, fen));
}

static int sf(const Board *b) {
    char fen[192];
    board_to_fen(b, fen, sizeof fen);
    return teacher_raw(fen)*2/7;
}

static int lazy_calls;
static int see(const void *p, int i) {
    ++lazy_calls;
    /* kind 1 = safe, 2 = unsafe (including unsafe check), 3 = safe check */
    return ((const Row *)p)->kind[i] != 2;
}

static void evaluate(const Row *r, Board *b, Obs *o) {
    NnueAcc a;
    nnue_refresh_slot(b, &a);
    float x[224];
    for (int half = 0; half < 2; ++half) {
        const int32_t *v = (half ^ b->side) ? a.b : a.w;
        for (int j = 0; j < 112; j++) {
            int i = H36_PERM[j];
            uint32_t z = v[i/2];
            int t = (int16_t)((i & 1) ? (z + 32768u) >> 16 : z);
            t >>= 2;
            x[half*112+j] = (t < 0 ? 0 : t > 127 ? 127 : t) / 128.f;
        }
    }
    o->h = nnue_eval_board(b);
    o->s = sf(b);
    o->f = jf_eval_f7_base(r->sq, r->pc, r->nf, r->stm, r->wk, r->bk, r->bkt, b->mat);
    o->fp = -jf_eval_f7_base(r->sq, r->pc, r->nf, 1-r->stm, r->wk, r->bk, r->bkt, b->mat);
    Undo u;
    make_null_move(b, &u);
    o->hp = -nnue_eval_board(b);
    o->sp = -sf(b);
    unmake_null_move(b, &u);
    int d[48];
    int8_t order[48];
    U plain[48], special[48] = {0};
    lazy_calls = 0;
#define LIST r->sq,r->pc,r->nf,r->stm,r->wk,r->bk,r->bkt,r->pt,r->fr,r->to,special,r->n
    o->j10 = famv2_eval_family(x,x+112, LIST, 2,1, see,r,o->d,order,plain);
    o->calls = lazy_calls;
    for (int j = 0; j < r->n; j++)
        o->errors += (plain[j] != (r->kind[j] == 1));
    o->jt = jf_price_family_h36(x,x+112,o->h, LIST, see,r,d,order,plain);
}

/* Parent point of view. Opponent may stand or play any legal, non-promoting,
 * non-checking capture passing the same zero exchange test. Also return the
 * score of the pass position's best capture when available after the quiet. */
static int replies(Board *b, int stand, int *best, int witness, int *shared, int *tests) {
    HMove ms[256];
    int n = movegen_tactical(b, ms), v = stand;
    for (int i = 0; i < n; i++) {
        HMove m = ms[i];
        if (MV_IS_PROMO(m) || !MV_IS_CAP(m) || !see_ge(b, m, 0)) continue;
        Undo u;
        if (!make_move(b, m, &u)) continue;
        if (!in_check(b, b->side)) {
            int s = sf(b), id = 1 + MV_FROM64(m)*64 + MV_TO64(m);
            ++*tests;
            if (s < v) { v = s; *best = id; }
            if (id == witness) *shared = s;
        }
        unmake_move(b, &u);
    }
    return v;
}

static void sample(const Row *r, Board *b, const Obs *o, Sample *z) {
    Undo u;
    make_null_move(b, &u);
    z->worst = replies(b, o->sp, &z->best, 0, NULL, &z->tests);
    unmake_null_move(b, &u);
    HMove ms[256];
    int n = movegen_quiet(b, ms);
    for (int j = 0; j < r->n; j++) {
        if (r->kind[j] != 1) continue;
        int k = 0;
        while (k < n && (MV_FROM64(ms[k]) != r->fr[j] || MV_TO64(ms[k]) != r->to[j])) ++k;
        assert(k < n && make_move(b, ms[k], &u) && !in_check(b,b->side));
        z->stand[j] = -sf(b);
        z->shared[j] = 30000;
        z->after[j] = replies(b,z->stand[j],&z->reply[j],z->best,&z->shared[j],&z->tests);
        unmake_move(b, &u);
    }
}

#ifndef REPLIES_ONLY
int main(int argc, char **argv) {
    assert(argc == 7);
    nnue_init();
    open_teacher(argv[1]);
    assert(jf_load_f7("research/bigdata/models/F7_fcal.plut"));
    assert(jf_load_fam("research/bigdata/models/Joint_K16_H36_T3.jfam"));
    assert(famv2_load_table("research/bigdata/models/delta16_sp.pol68k"));
    assert(famv2_load_judge("research/bigdata/models/J10_M4_32_16.fj3"));
    /* A king can itself be the screen in a discovered check. */
    Row king = {.nf=3, .wk=28, .bk=60, .bkt=1, .n=1,
                .sq={28,4,60}, .pc={5,3,11}, .pt={5}, .fr={28}, .to={27}, .kind={3}};
    Board board;
    Obs example = {0};
    position(&king, &board);
    evaluate(&king, &board, &example);
    Undo undo;
    HMove m = move_from_str(&board, "e4d4");
    assert(m && make_move(&board,m,&undo) && in_check(&board,board.side));
    printf("Kd4+ plain-bit mismatches: %d\n", example.errors);
    FILE *out = fopen(argv[2], "wb"), *small = fopen(argv[3], "wb");
    assert(out && small);
    int index = 0;
    for (int k = 4; k < argc; k++) {
        FILE *in = fopen(argv[k], "rb");
        assert(in);
        Row r;
        while (fread(&r, sizeof r, 1, in)) {
            assert(r.held == 1 && r.n <= 48 && r.nf <= 32);
            Board b;
            position(&r, &b);
            Obs o = {0};
            evaluate(&r, &b, &o);
            assert(fwrite(&o, sizeof o, 1, out));
            if (index % 8 == 0) {
                Sample z = {.index = index};
                sample(&r, &b, &o, &z);
                assert(fwrite(&z, sizeof z, 1, small));
            }
            ++index;
        }
        assert(feof(in));
        fclose(in);
    }
    return fclose(out) || fclose(small);
}
#endif
