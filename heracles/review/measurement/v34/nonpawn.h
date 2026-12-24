/* C4: both non-pawn keys include kings. The table is zero on pawns and
 * empty squares. One key survives an opposing non-capture exactly. */
static struct {
    int16_t value[2][2][8192];
    uint16_t part[16][128], key[MAX_PLY+1][2];
    Score before[MAX_PLY];
} np;

static uint16_t np_scan(const Board *b, int color)
{
    uint16_t k = 0;
    for (int j = 0; j < b->npcount[color]; ++j) {
        int s = b->nplist[color][j];
        k ^= PCSQ_TBL[b->sq[s]][s].zob;
    }
    return k & 8191;
}

static void np_init(const Board *b)
{
    static int ready;
    if (!ready) {
        for (int pc = 0; pc < 16; ++pc)
            if (PC_TYPE(pc) > PT_PAWN)
                for (int s = 0; s < 64; ++s)
                    np.part[pc][SQ88_TBL[s]] = PCSQ_TBL[pc][SQ88_TBL[s]].zob & 8191;
        ready = 1;
    }
    np.key[0][0] = np_scan(b, WHITE);
    np.key[0][1] = np_scan(b, BLACK);
}

static void np_push(const Board *b, int ply)
{
    const NnueAcc *a = b->acc;
    int them = b->side, us = them^1;
    np.key[ply+1][us] = np.key[ply][us] ^ np.part[a->mv_pc][a->mv_from] ^ np.part[a->mv_to_pc][a->mv_to];
    if (a->rk_pc)
        np.key[ply+1][us] ^= np.part[a->rk_pc][a->rk_from] ^ np.part[a->rk_pc][a->rk_to];
    np.key[ply+1][them] = np.key[ply][them] ^ np.part[a->cap_pc][a->cap_sq];
}

static int16_t np_read(const Board *b, int ply, Score before)
{
    np.before[ply] = before;
#ifdef C3_CHECK
    if (np.key[ply][0] != np_scan(b, WHITE) || np.key[ply][1] != np_scan(b, BLACK)) abort();
#endif
    int16_t total = np.value[b->side][0][np.key[ply][0]] + np.value[b->side][1][np.key[ply][1]];
    return (3 * total) >> 2;
}

static void np_learn(const Board *b, int ply, int depth, int best)
{
    int bonus = (best-np.before[ply])*depth/8;
    if (bonus > 256) bonus = 256;
    if (bonus < -256) bonus = -256;
    if (bonus) {
        int mag = bonus < 0 ? -bonus : bonus;
        gravity(&np.value[b->side][0][np.key[ply][0]], bonus, mag);
        gravity(&np.value[b->side][1][np.key[ply][1]], bonus, mag);
    }
}
