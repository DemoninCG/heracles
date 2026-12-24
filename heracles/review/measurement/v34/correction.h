/* Standalone 3.3 correction port. C3=1 matches 0x24, 2 skips material
 * estimates in Q, 3 applies correction in main search alone. */
#if defined(HERACLES_SWITCHBOARD) || defined(HERACLES_FEATURES) || defined(AB_ASM) || C3 < 1 || C3 > 3
#error "C3 requires the standalone C search"
#endif

static struct {
    uint16_t dest[MAX_PLY+2];       /* two initial zero sentinels; null moves also write zero */
    int16_t pawn[2][16384];
    int16_t cont[2][16384];
} correction;

static uint16_t corr_rescan(const Board *b)
{
    uint16_t k = 0;
    for (int c = 0; c < 2; c++)
        for (int i = 0; i < b->pwcount[c]; i++)
            k ^= PCSQ_TBL[MAKE_PC(c,PT_PAWN)][b->pwlist[c][i]+8].pad;
    return k;
}

static inline void corr_push(const Board *b, int ply)
{
    /* The move delta already contains the promoted piece, when applicable. */
    const NnueAcc *a = b->acc;
    correction.dest[ply+2] = (a->mv_to_pc << 6) | SQ64_TBL[a->mv_to];
}

static inline int16_t corr_index(int ply)
{
    uint16_t last = correction.dest[ply+1], prev = correction.dest[ply];
    return last && prev ? (int16_t)((last << 4) ^ prev) : -1;
}

static Score corr_read(const Board *b, int ply, Score raw)
{
    uint16_t key = b->acc->pawn_key;
#ifdef C3_CHECK
    if (key != corr_rescan(b)) abort();
#endif
    int16_t ci = corr_index(ply);
    int16_t c = correction.pawn[b->side][key];
    if (ci >= 0) c += correction.cont[b->side][ci];
    if (raw >= SCORE_MATE_IN_MAX || raw <= -SCORE_MATE_IN_MAX) return raw;
    Score v = raw + (c >> 4);
    if (v >= SCORE_MATE_IN_MAX) return SCORE_MATE_IN_MAX-1;
    if (v <= -SCORE_MATE_IN_MAX) return 1-SCORE_MATE_IN_MAX;
    return v;
}

#if C3 != 3
static inline Score corr_stand(const Board *b, int ply, Score alpha, Score beta)
{
#if C3 == 2
    if (b->phase > 4) {
        Score mat = b->side == WHITE ? b->mat : -b->mat;
        if (mat >= beta+450 || mat <= alpha-450) return mat;
    }
    return corr_read(b, ply, eval_position(b));
#else
    return corr_read(b, ply, eval_position_lazy(b, alpha, beta));
#endif
}
#endif

static inline void gravity(int16_t *cell, int16_t bonus, int16_t magnitude)
{
    /* h + b - floor(h*|b|/1024) is monotone in h and maps both endpoints
     * into [-1024,1024] for |b| <= 256. No extra saturation is needed. */
    *cell += bonus - (((int32_t)*cell * magnitude) >> 10);
}

static void corr_learn(const Board *b, int ply, int16_t depth, Score best, Score raw)
{
    int diff = (int)best - raw;
    /* At depth >= 1, differences outside this range already saturate.
     * Narrow only after testing; the product now fits MULS.W -> long. */
    int16_t bonus;
    if (diff >= 2048) bonus = 256;
    else if (diff <= -2048) bonus = -256;
    else {
        int32_t scaled = (int32_t)(int16_t)diff * depth / 8;
        bonus = scaled > 256 ? 256 : scaled < -256 ? -256 : (int16_t)scaled;
    }
    if (!bonus) return;
    int16_t magnitude = bonus < 0 ? -bonus : bonus;
    int16_t ci = corr_index(ply);
    gravity(&correction.pawn[b->side][b->acc->pawn_key], bonus, magnitude);
    if (ci >= 0) gravity(&correction.cont[b->side][ci], bonus, magnitude);
}
