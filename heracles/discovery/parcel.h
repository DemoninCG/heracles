/* D39. Compiled into the unity translation unit for one fixed recipe.
 * At an edge only the final child result is still live. The local
 * accumulator stays with the parent across recursive searches. */
#if TT_PROOF != 2 || defined(TT_WITNESS) || defined(TT_PROJECT) || \
    defined(HERACLES_REPLAY) || defined(WDL_TRIAL) || VERIFY_LMR
#error Wrong recipe for proof return experiment
#endif
#ifdef __m68k__
extern uint16_t parcel_join(const Board *child, unsigned prior, unsigned child_word);
#endif

#if PARCEL == 1 || PARCEL == 2
typedef Score Parcel;
#if PARCEL == 1
#define RETURN_SLOT(p) tt_proof[p]
#else
static uint16_t return_slot;
#define RETURN_SLOT(p) return_slot
#endif
static inline Parcel parcel_send(Score s, uint16_t proof, int p)
{
    (void)p;
    RETURN_SLOT(p) = proof;
    return s;
}
static inline uint16_t parcel_word(Parcel r, int p)
{
    (void)r; (void)p;
    return RETURN_SLOT(p);
}
static inline Score parcel_score(Parcel r) { return r; }
#elif PARCEL == 3 || PARCEL == 4
typedef uint32_t Parcel;
#if PARCEL == 3
#define SCORE_SHIFT 0
#define PROOF_SHIFT 16
#else
#define SCORE_SHIFT 16
#define PROOF_SHIFT 0
#endif
static inline Parcel parcel_send(Score s, uint16_t proof, int p)
{
    (void)p;
    return ((uint32_t)proof<<PROOF_SHIFT) | ((uint32_t)(uint16_t)s<<SCORE_SHIFT);
}
static inline uint16_t parcel_word(Parcel r, int p)
{
    (void)p;
    return (uint16_t)(r>>PROOF_SHIFT);
}
static inline Score parcel_score(Parcel r) { return (Score)(uint16_t)(r>>SCORE_SHIFT); }
#else
#error Unknown proof channel
#endif

static inline Parcel parcel_draw(Board *b, int ply, int checked)
{
    Score s = draw_or_mate(b,ply,checked);
    return parcel_send(s,tt_proof[ply],ply);
}
