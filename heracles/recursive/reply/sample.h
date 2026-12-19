/* Host-only local experiment. Keep a fixed-size bottom-k by completed call.
 * A replay stops as it returns from that call, never in the edited subtree. */
enum { KEEP=8, CENSUS=1, ZERO=2, EXCHANGE=3, FULL=4 };
typedef struct {
    unsigned id, rank, at, hash;
    int hi, iteration, ply, depth, beta, stat, eval, phase, improving, legal, nq;
    int tt, prev, a, alt, ha, hb, ca, cb, pca, pcb, prior, left;
} Event;
typedef struct { int move, score, work, tries, pos_a, pos_b; } Return;
typedef struct { Event e; Return r; } Sample;
static Sample taken[KEEP];
static Event target;
static Return answer;
static int mode, caught, kept;
static unsigned serial, completed;

static unsigned mix32(uint32_t x)
{
    x ^= x >> 16; x *= 0x7feb352dU; x ^= x >> 15; x *= 0x846ca68bU;
    return x ^ (x >> 16);
}

static int earlier(Event x, Event y)
{
    return x.rank < y.rank || (x.rank == y.rank && x.id < y.id);
}

static void finish(Event e, Return r)
{
    assert(r.work >= 0 && r.tries >= 0 && r.pos_a <= r.tries && r.pos_b <= r.tries);
    if (mode == CENSUS) {
        int i = kept;
        completed++;
        if (i == KEEP && !earlier(e, taken[i-1].e)) return;
        if (i < KEEP) kept++;
        while (i && earlier(e, taken[i-1].e)) {
            if (i < KEEP) taken[i] = taken[i-1];
            i--;
        }
        taken[i] = (Sample){e,r};
    } else if (target.id == e.id) {
        assert(!caught);
        caught = 1;
        answer = r;
    }
}
