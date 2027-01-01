/* Stress test: four plies, same restricted move rules on BOTH sides.
 * Separately, use a one-ply *Heracles* witness on the pass position or
 * just the highest exchange-safe victim. Neither uses the teacher. */
#define REPLIES_ONLY
#include "observe.c"

typedef struct {
    int index, witness, sp, stop, h_id, h_loss, see_id, nodes;
    int v[48], shared[48], h_available[48], see_available[48], both_pass[48];
} Trial;

static int capture(Board *b, HMove m, Undo *u) {
    if (!MV_IS_CAP(m) || MV_IS_PROMO(m) || !see_ge(b, m, 0) || !make_move(b, m, u)) return 0;
    if (!in_check(b, b->side)) return 1;
    unmake_move(b, u);
    return 0;
}

static int further(Board *b, int depth, int *nodes) {
    ++*nodes;
    int v = sf(b);
    if (depth > 0) {
        HMove ms[256];
        int n = movegen_tactical(b, ms);
        for (int i = 0; i < n; i++) {
            Undo u;
            if (!capture(b, ms[i], &u)) continue;
            int a = -further(b, depth-1, nodes);
            if (a > v) v = a;
            unmake_move(b, &u);
        }
    }
    return v;
}

static void evaluate_replies(Trial *t, Board *b, int j) {
    int pass = j < 0;
    int *v = pass ? &t->stop : &t->v[j];
    *v = -sf(b);
    int h = 0, best_victim = 0;
    if (pass) { t->sp = *v; h = -nnue_eval_board(b); }
    else t->shared[j] = *v;
    HMove ms[256];
    int n = movegen_tactical(b, ms);
    for (int i = 0; i < n; i++) {
        HMove m = ms[i];
        int id = 1 + MV_FROM64(m)*64 + MV_TO64(m);
        int victim = PC_TYPE(b->sq[MV_TO88(m)]);
        int wins = pass && see_ge(b, m, 80);
        Undo u;
        if (!capture(b, m, &u)) continue;
        int s = further(b, 3, &t->nodes);
        if (s < *v) {
            *v = s;
            if (pass) t->witness = id;
        }
        if (pass) {
            int loss = h - nnue_eval_board(b);
            if (loss > t->h_loss) { t->h_loss = loss; t->h_id = id; }
            if (wins && victim > best_victim) { t->see_id = id; best_victim = victim; }
        } else {
            if (id == t->witness && s < t->shared[j]) t->shared[j] = s;
            if (id == t->h_id) t->h_available[j] = 1;
            if (id == t->see_id) t->see_available[j] = 1;
        }
        unmake_move(b, &u);
    }
}

int main(int argc, char **argv) {
    assert(argc == 6);
    nnue_init();
    open_teacher(argv[1]);
    FILE *out = fopen(argv[2], "wb");
    assert(out);
    int index = 0;
    for (int k = 3; k < argc; k++) {
        FILE *in = fopen(argv[k], "rb");
        assert(in);
        Row r;
        while (fread(&r, sizeof r, 1, in)) {
            int i = index++;
            if (i % 8) continue;
            Trial t = {.index = i};
            Board b;
            position(&r, &b);
            Undo u;
            make_null_move(&b, &u);
            evaluate_replies(&t, &b, -1);
            unmake_null_move(&b, &u);
            HMove ms[256];
            int n = movegen_quiet(&b, ms);
            for (int j = 0; j < r.n; j++) {
                if (r.kind[j] != 1) continue;
                int l = 0;
                while (l < n && (MV_FROM64(ms[l]) != r.fr[j] || MV_TO64(ms[l]) != r.to[j])) ++l;
                assert(l < n && make_move(&b, ms[l], &u) && !in_check(&b,b.side));
                /* Complete the 2x2 rectangle in a common orientation: our
                 * quiet followed by a pass instead of the shared capture. */
                Undo pass;
                make_null_move(&b, &pass);
                t.both_pass[j] = sf(&b);
                unmake_null_move(&b, &pass);
                evaluate_replies(&t, &b, j);
                unmake_move(&b, &u);
            }
            assert(fwrite(&t, sizeof t, 1, out));
        }
        assert(feof(in));
        fclose(in);
    }
    return fclose(out);
}
