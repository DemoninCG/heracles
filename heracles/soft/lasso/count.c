/* Development host observer. Count the routes taken by the assembly, not
 * C's conservative "possible direct check" full scan. */
static unsigned l1[3][32];

static int l1_attack(Board *b, int target, int by, unsigned *r)
{
    ++r[0];
    for (int offset = 17; offset >= 15; offset -= 2) {
        int p = target + (by ? offset : -offset);
        if (!(p & 0x88) && b->sq[p] == MAKE_PC(by, PT_PAWN)) {
            ++r[1];
            return 1;
        }
    }
    for (int i = 0; i < b->npcount[by]; ++i) {
        int p = b->nplist[by][i], mask = DELTA_ATK[128 + p-target];
        ++r[2];
        if (!mask) continue;
        ++r[3];
        if (!(mask & PC_ATK_BIT[b->sq[p]])) continue;
        ++r[4];
        if (!(mask & PC_ATK_BIT[b->sq[p]] & (ATK_B | ATK_R | ATK_Q))) return 1;
        int step = DELTA_STEP[128 + target-p];
        while (1) {
            ++r[5];
            p += step;
            if (p == target) return 1;
            if (b->sq[p]) break;
        }
    }
    return 0;
}

static int l1_make(Board *b, HMove m, Undo *u, int in_chk, int path)
{
    unsigned *r = l1[path];
    int from = MV_FROM88(m), to = MV_TO88(m), fl = MV_FLAGS(m);
    int us = b->side, king = PC_TYPE(b->sq[from]) == PT_KING;
    int ep = fl == MF_EP, castle = fl == MF_CASTLE_K || fl == MF_CASTLE_Q;
    ++r[0];
    r[1] += in_chk != 0;
    r[2] += king;
    r[3] += ep;
    r[4] += castle;
    r[5] += MV_IS_PROMO(m);
    r[6] += MV_IS_CAP(m);
    if (path && !in_chk && !MV_IS_PROMO(m)) {
        int vic = ep ? PT_PAWN : PC_TYPE(b->sq[to]);
        ++r[7 + (vic < PC_TYPE(b->sq[from]))];
    }
    int mk = make_move_search(b, m, u, in_chk);
    r[9] += mk == 0;
    r[10] += mk == 2;
    /* Reconstruct the child of rejected moves too, before unmake, in
     * board.c where l1_attack sees the same lists as the assembly. */
    if (!mk) return 0;
    int target = b->nplist[us ^ 1][0];
    int direct = DELTA_ATK[128 + target-to] & PC_ATK_BIT[b->sq[to]];
    if (direct & (ATK_B | ATK_R | ATK_Q)) {
        int step = DELTA_STEP[128 + target-to];
        for (int p = to+step; p != target; p += step)
            if (b->sq[p]) { direct = 0; break; }
    }
    if (direct) {
        ++r[11];
        if (mk != 2) abort();
    } else if ((DELTA_ATK[128 + target-from] & 24) || ep || castle) {
        if (1+l1_attack(b, target, us, r+18) != mk) abort();
        r[24] += !ep && !castle;
    } else if (mk != 1) abort();
    return mk;
}
