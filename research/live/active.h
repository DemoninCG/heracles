/* Extra state for an in-flight choice at the instant a static score is
 * produced. Earlier siblings supply empirical signals, including bounds. */
typedef struct { int low, high; } Competition;
typedef struct { int a, b, ply; bool q, valid; } Request;
typedef struct {
    int rule, limit, block, used, calls, purchases, main, open, changed, weak, fallbacks;
    bool placebo;
    unsigned seed;
    Request request;
    HMove incumbent, rival;
    int previous, n;
    HMove move[MAX_MOVES];
    int score[MAX_MOVES];
    Competition prior[MAX_PLY+2];
} Buyer;
static Buyer buyer;
enum { TIMING, WINDOW, PREFIX, BOTH, ROOT_TWO, OPEN, MAIN_ONLY, Q_ONLY, EVERY };
static const char *const policies[] = {"timing","window","prefix","both","two","open","main","q","all"};
static inline void inherit(int ply, int prior) {
    if (!buying) return;
    Competition p = buyer.prior[ply];
    if (prior != -SCORE_INF) {
        if (ply & 1) {
            if (-prior < p.high) p.high = -prior;
        } else if (prior > p.low) p.low = prior;
    }
    buyer.prior[ply+1] = p;
}

static inline int read_eval(const Board *b, int a, int beta, int ply, bool q) {
    if (!buying && !mixing && !collecting) return eval_position(b);
    buyer.request = (Request){a, beta, ply, q, true};
    int result = eval_position(b);
    buyer.request.valid = false;
    if (!q && collecting) sample_read(b, result, false);
    return mixing && !q ? score_read(b, result, false) : result;
}

static void new_attempt(void) { buyer.n = 0; }
static void root_response(HMove move, int score) {
    assert(buyer.n < MAX_MOVES);
    buyer.move[buyer.n] = move;
    buyer.score[buyer.n++] = score;
}
static void finished_attempt(HMove move, int score) {
    buyer.previous = score;
    buyer.incumbent = move;
    buyer.rival = MV_NONE;
    int best = -SCORE_INF;
    for (int j = 0; j < buyer.n; ++j) {
        if (buyer.move[j] != move && buyer.score[j] > best) {
            buyer.rival = buyer.move[j];
            best = buyer.score[j];
        }
    }
}
