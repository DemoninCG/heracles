/* Called just after each new neural evaluation, before endgame scaling.
 * Uniform reservoir with its own PRNG. No changes to the search or RNG. */
enum { KEEP = 64 };
static unsigned seen, rng;
static char fen[KEEP][160];
static int score[KEEP];

void reset_visits(unsigned seed)
{
    rng = seed;
    seen = 0;
}

static void visit(const Board *b, int sc)
{
    if (b->phase <= 6) return;
    ++seen;
    rng ^= rng << 13;
    rng ^= rng >> 17;
    rng ^= rng << 5;
    unsigned i = seen <= KEEP ? seen - 1 : (unsigned)(((uint64_t)rng * seen) >> 32);
    if (i < KEEP) {
        score[i] = sc;
        board_to_fen(b, fen[i], sizeof fen[i]);
    }
}

const char *get_visit(unsigned i, int *sc)
{
    if (i >= KEEP || i >= seen) return NULL;
    *sc = score[i];
    return fen[i];
}
