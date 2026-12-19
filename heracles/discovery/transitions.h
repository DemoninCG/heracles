/* Lab only. Serialize observable state in one order on both architectures.
 * Include after the engine headers in the Mac driver or after the C oracle.
 * No hashes of snapshots and no compiler-dependent pointer or struct padding. */
#include <string.h>

static uint8_t states[128][1024];
static NnueAcc frames[3]; /* parent, child, nested EP trial */

static uint8_t *state16(uint8_t *p, uint16_t x)
{
    *p++ = (uint8_t)(x >> 8);
    *p++ = (uint8_t)x;
    return p;
}

static uint8_t *key48(uint8_t *p, uint32_t low, uint16_t high)
{
    return state16(state16(state16(p, low >> 16), low), high);
}

static void snapshot(uint8_t *p, const Board *b)
{
    /* The first 440 bytes are byte arrays, list counts, and four bytes
     * of side/rights/EP/clock. Empty squares have no live list index. */
    typedef char prefix_check[offsetof(Board, hash) == 440 ? 1 : -1];
    (void)sizeof(prefix_check);
    memcpy(p, b, 440);
    for (int c = 0; c < 2; ++c) {
        memset(p+256+16*c+b->npcount[c], 0, 16-b->npcount[c]);
        memset(p+290+8*c+b->pwcount[c], 0, 8-b->pwcount[c]);
    }
    for (int i = 0; i < 128; ++i)
        if (b->sq[i] == PC_EMPTY) p[308+i] = 0;
    p = key48(p+440, b->hash, b->hash_hi);
    *p++ = b->phase;
    p = state16(p, b->mat);
    p = state16(p, b->ply);
    p = state16(p, b->rep_start);
    p = key48(p, b->hist_hash[0], b->hist_hash_hi[0]);
    if (b->ply < MAX_GAME_HIST)
        p = key48(p, b->hist_hash[b->ply], b->hist_hash_hi[b->ply]);
    else p += 6;
    const NnueAcc *a = b->acc;
    if (a) {
        *p++ = (uint8_t)(1 + (a-frames));
        *p++ = a->dirty_w; *p++ = a->dirty_b;
        *p++ = a->mv_pc; *p++ = a->mv_from; *p++ = a->mv_to_pc; *p++ = a->mv_to;
        *p++ = a->cap_pc; *p++ = a->cap_pc ? a->cap_sq : 0;
        *p++ = a->rk_pc; *p++ = a->rk_pc ? a->rk_from : 0;
        *p++ = a->rk_pc ? a->rk_to : 0;
    }
}

static int transitions(Board *b, int mode)
{
    HMove moves[MAX_MOVES];
    int count = movegen_all(b, moves);
    int checked = in_check(b, b->side);
    uint8_t parent[480] = {0};
    if (count <= 0 || count > 128) return 0;
    memset(frames, 0, sizeof frames);
    b->acc = (mode & 2) ? frames : NULL;
    if (mode & 4) {
        /* Synthetic limits only: child slot 511 or no child publication. */
        b->ply = (mode & 8) ? 511 : 510;
        b->hist_hash[b->ply] = b->hist_hash[0];
        b->hist_hash_hi[b->ply] = b->hist_hash_hi[0];
        b->halfmove = 255;
    }
    snapshot(parent, b);
    for (int i = 0; i < count; ++i) {
        uint8_t *p = states[i];
        Undo u;
        memset(p, 0, 1024);
        int r = (mode & 1) ? make_move_search(b, moves[i], &u, checked)
                           : make_move_fast(b, moves[i], &u, checked);
        p[0] = r;
        p[1] = checked;
        if (r) {
            p[2] = in_check(b, b->side);
            if (r != 1+((mode & 1) && p[2]) || in_check(b, b->side^1)) return 0;
        }
        state16(p+4, u.move);
        p[6] = u.captured; p[7] = u.cap_sq; p[8] = u.cap_idx; p[9] = u.promo_pidx;
        p[10] = u.saved_side; p[11] = u.castle; p[12] = u.ep_sq; p[13] = u.halfmove;
        key48(p+14, u.hash, u.hash_hi);
        p[20] = u.phase;
        state16(p+22, u.mat);
        snapshot(p+24, b);
        if (r) unmake_move(b, &u);
        snapshot(p+504, b);
        if (memcmp(parent, p+504, 480)) return 0;
    }
    b->acc = NULL;
    return count;
}

#ifndef __m68k__
int main(void)
{
    Board b;
    char line[256];
    while (fgets(line, sizeof line, stdin)) {
        int mode;
        char *fen = strchr(line, ' ');
        if (!fen || sscanf(line, "%d", &mode) != 1 || !board_set_fen(&b, fen+1)) return 1;
        int n = transitions(&b, mode);
        if (!n || putchar(n) != n || fwrite(states, 1024, n, stdout) != (size_t)n) return 2;
    }
    return 0;
}
#endif
