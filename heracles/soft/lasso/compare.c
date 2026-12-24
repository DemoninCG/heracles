/* Interpreter disk only. Compare two linked assembly engines on identical
 * mutable state; even stale list tails and history writes are observable. */
#ifdef __m68k__
extern int original_make_move_search(Board *, HMove, Undo *, int);
extern int original_make_move_fast(Board *, HMove, Undo *, int);
extern void original_unmake_move(Board *, const Undo *);
extern int original_is_square_attacked(const Board *, int, int);

static NnueAcc cmp_stack[2][4];
static Board cmp_copy;
static uint32_t cmp_count, cmp_seen;

static int same_state(Board *b, Board *c, int slot)
{
    if (slot < 0) {
        if (b->acc || c->acc) return 0;
    } else if (b->acc != &cmp_stack[0][slot] || c->acc != &cmp_stack[1][slot]) return 0;
    NnueAcc *saved = c->acc;
    c->acc = b->acc;
    int same = !memcmp(b, c, sizeof *b);
    c->acc = saved;
    return same && !memcmp(cmp_stack[0], cmp_stack[1], sizeof cmp_stack[0]);
}

static int cmp_moves(Board *b, Board *c, int depth, int ply, int mode)
{
    HMove moves[MV_STRIDE];
    int n = movegen_all(b, moves);
    int chk = in_check(b, b->side);
    int slot = mode == 0 ? ply : -1;
    for (int i=0; i<n; ++i) {
        HMove m = moves[i];
        Undo u, v;
        memset(&u, 0xa5, sizeof u);
        memset(&v, 0xa5, sizeof v);
        int a, r;
        if (mode == 1) {
            a = make_move_fast(b, m, &u, 1);
            r = original_make_move_fast(c, m, &v, 1);
        } else {
            int force = mode == 2 ? 1 : chk;
            a = make_move_search(b, m, &u, force);
            r = original_make_move_search(c, m, &v, force);
        }
        if (a != r || r < 0 || r > 2 || memcmp(&u, &v, sizeof u)) return 0;
        if (!same_state(b, c, slot >= 0 && a ? slot+1 : slot)) return 0;
        ++cmp_count;
        cmp_seen |= 1UL << r;
        if (MV_IS_PROMO(m)) cmp_seen |= 8;
        if (MV_FLAGS(m) == MF_EP) cmp_seen |= 16;
        if (MV_FLAGS(m) == MF_CASTLE_Q || MV_FLAGS(m) == MF_CASTLE_K) cmp_seen |= 32;
        if (chk) cmp_seen |= 64;
        if (ply) cmp_seen |= 128;
        if (!a) continue;
        if (depth > 1 && !cmp_moves(b, c, depth-1, ply+1, mode)) return 0;
        unmake_move(b, &u);
        original_unmake_move(c, &v);
        if (!same_state(b, c, slot) || memcmp(&u, &v, sizeof u)) return 0;
    }
    return 1;
}

uint64_t check_lasso(Board *b, int depth)
{
    if (depth < 1 || depth > 2) return 0;
    cmp_count = cmp_seen = 0;
    for (int i=0; i<128; ++i) if (!(i & 0x88))
        for (int s=0; s<=1; ++s)
            if (is_square_attacked(b, i, s) != original_is_square_attacked(b, i, s)) return 0;
    for (int mode=0; mode<3; ++mode) {
        memset(cmp_stack, 0x5a, sizeof cmp_stack);
        b->acc = NULL;
        cmp_copy = *b;
        if (!mode) {
            b->acc = cmp_stack[0];
            nnue_refresh_slot(b, b->acc);
            cmp_copy.acc = cmp_stack[1];
            *cmp_copy.acc = *b->acc;
        }
        if (!cmp_moves(b, &cmp_copy, mode ? 1 : depth, 0, mode)) return 0;
    }
    return (cmp_seen << 24) | cmp_count;
}
#endif
