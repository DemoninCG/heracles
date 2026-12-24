/* Standalone 3.3 correction port. C3=1 matches 0x24, 2 skips material
 * estimates in Q, 3 applies correction in main search alone. */
#if defined(HERACLES_SWITCHBOARD) || defined(HERACLES_FEATURES) || C3 < 1 || C3 > 3
#error "C3 requires the standalone C search"
#endif

/* The pawn key is even and leaves bit 0 to the side to move. The 68000 core
 * reads the table around its middle with a signed index, hence the flipped
 * top bit. Bit 13 of a continuation index is the colour of the last move. */
AB_LINK struct {
    int16_t pawn[32768];
    int16_t cont[16384];
} correction;
#define CORR_PAWN(b) correction.pawn[((b)->acc->pawn_key | (b)->side) ^ 16384]
#define CORR_CONT(i) correction.cont[i]

#ifdef __m68k__
/* The sum of two cells -> evaluation units, as in corr_read. */
int16_t corr_scale[4097];
static void corr_scale_init(void)
{
    for (int16_t c = -2048; c <= 2048; c++)
        corr_scale[c + 2048] = ((int32_t)c * T_CORRG) >> 8;
}
#endif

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
    PLY(ply).dest = (a->mv_to_pc << 6) | SQ64_TBL[a->mv_to];
}

static inline int16_t corr_index(int ply)
{
    uint16_t last = PLY(ply-1).dest, prev = PLY(ply-2).dest;
    return last && prev ? (int16_t)((last << 4) ^ prev) : -1;
}

static Score corr_read(const Board *b, int ply, Score raw)
{
#ifdef C3_CHECK
    if (b->acc->pawn_key != corr_rescan(b)) abort();
#endif
    int16_t ci = corr_index(ply);
    int16_t c = CORR_PAWN(b);
    if (ci >= 0) c += CORR_CONT(ci);
    if (raw >= SCORE_MATE_IN_MAX || raw <= -SCORE_MATE_IN_MAX) return raw;
    Score v = raw + (Score)(((int32_t)c * T_CORRG) >> 8);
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
        if (mat >= beta+T_QLZ || mat <= alpha-T_QLZ) return mat;
    }
    return corr_read(b, ply, eval_position(b));
#else
    return corr_read(b, ply, eval_position_lazy(b, alpha, beta));
#endif
}
#endif

static inline int16_t c_decay(int16_t h, int16_t factor)
{
#ifdef __m68k__
    /* Scratch Dn only. MULS consumes the low word and defines all 32
     * bits. The C result observes only the low word; CCR is dead. */
    __asm__ ("muls.w %1,%0\n\tswap %0" : "+d"(h) : "d"(factor) : "cc");
    return h;
#else
    return (int16_t)(((int32_t)h * factor) >> 16);
#endif
}

static inline void gravity(int16_t *cell, int16_t bonus, int16_t magnitude)
{
    /* h + b - floor(h*|b|/1024) is monotone in h and maps both endpoints
     * into [-1024,1024] for |b| <= 256. No extra saturation is needed. */
    int16_t value = *cell + bonus - c_decay(*cell, magnitude);
#ifdef SOFT_CHECK
    if (value != *cell + bonus - (((int32_t)*cell * abs(bonus)) >> 10)) abort();
#endif
    *cell = value;
}

/* 16x16 -> 32 signed product. GCC lowered the C form to a __mulsi3 call
 * inside ab_entry; MULS.W gives the identical value. */
static inline int32_t corr_mul16(int16_t a, int16_t b)
{
#ifdef __m68k__
    int32_t r = a;
    __asm__("muls.w %1,%0" : "+d"(r) : "d"(b));
    return r;
#else
    return (int32_t)a * (int32_t)b;
#endif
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
        int32_t scaled = corr_mul16((int16_t)diff, depth) / 8;
        bonus = scaled > 256 ? 256 : scaled < -256 ? -256 : (int16_t)scaled;
    }
    if (!bonus) return;
    int16_t magnitude = (bonus < 0 ? -bonus : bonus) << 6;
    int16_t ci = corr_index(ply);
    gravity(&CORR_PAWN(b), bonus, magnitude);
    if (ci >= 0) gravity(&CORR_CONT(ci), bonus, magnitude);
}
