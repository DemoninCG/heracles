/* Host experiment alongside the locked H112. The board supplies one real-move
 * delta stack. These banks have their own payload and validity, independent
 * of the control whose scores drive search. A null move keeps the same slot. */
#include <assert.h>

enum { FAST = 0, SLOW = 1, CONTROL = 2, FAST_PAIRS = 32 };
enum { NEED_FAST = 1, NEED_SLOW = 2, MIRROR = 4 };
typedef struct {
    uint32_t Acc_Fast[2][FAST_PAIRS];
    uint32_t Acc_Slow[2][NNUE_H2 - FAST_PAIRS];
    uint8_t dirty[2]; /* In a player these replace dirty_w and dirty_b. */
} SplitSlot;

static SplitSlot slots[MAX_PLY + 4];
static int in_q, checking;
static struct {
    unsigned steps, reverse, refresh, vectors, reads;
} traffic[3][2]; /* bank, main/Q */
static unsigned caught_up, extra[2], skipped, checksum;

static void mark_split(const NnueAcc *a)
{
    SplitSlot *slot = &slots[a - g_nnue_acc];
    slot->dirty[WHITE] = NEED_FAST | NEED_SLOW | (a->dirty_w == 2 ? MIRROR : 0);
    slot->dirty[BLACK] = NEED_FAST | NEED_SLOW | (a->dirty_b == 2 ? MIRROR : 0);
}

/* Count logical vector operands, not instructions. A delta uses the previous
 * and next vectors, two feature rows, plus a victim or the two rook rows. */
static void step_count(int bank, const NnueAcc *move, int reverse)
{
    traffic[bank][in_q].steps++;
    traffic[bank][in_q].reverse += reverse;
    traffic[bank][in_q].vectors += 4 + !!move->cap_pc + 2 * !!move->rk_pc;
}

static void refresh_count(int bank, const Board *b)
{
    if (checking) return; /* Independent scratch reconstruction for extra misses. */
    traffic[bank][in_q].refresh++;
    traffic[bank][in_q].vectors += 2 + b->npcount[0] + b->npcount[1]
                                    + b->pwcount[0] + b->pwcount[1];
}

static uint32_t *payload(int i, int side, int bank)
{
    assert(!in_q || bank == FAST);
    return bank == FAST ? slots[i].Acc_Fast[side] : slots[i].Acc_Slow[side];
}

static void filled(int i, int side, int bank)
{
    uint8_t *d = &slots[i].dirty[side];
    assert(*d & (1 << bank));
    /* Main synchronizes slow first. An already-clean fast half here must
     * have been requested by Q on this same live path, including backfill. */
    if (bank == SLOW && !(*d & NEED_FAST)) caught_up++;
    *d &= ~(1 << bank);
}

static void synchronize(const Board *b, int i, int side, int bank)
{
    const int bit = 1 << bank;
    if (!(slots[i].dirty[side] & bit)) return;
    const int begin = bank == FAST ? 0 : FAST_PAIRS;
    const int count = bank == FAST ? FAST_PAIRS : NNUE_H2 - FAST_PAIRS;
    const int flip = (side ? 0x70 : 0) ^ ((b->nplist[side][0] & 4) ? 7 : 0);
    const int color = side ? 8 : 0;
    int p = i;
    while (p && (slots[p].dirty[side] & (bit | MIRROR)) == bit) --p;

    /* The board is available at i only. On a king crossing refresh that
     * perspective there and invert deltas back to (not across) the crossing. */
    int reverse = !!(slots[p].dirty[side] & bit);
    if (reverse) {
        uint32_t *dst = payload(i, side, bank);
        refresh_count(bank, b);
        for (int j = 0; j < count; ++j) dst[j] = g_nnue_b0[begin + j];
        for (int c = 0; c < 2; ++c) {
            for (int k = 0; k < b->npcount[c] + b->pwcount[c]; ++k) {
                int sq = k < b->npcount[c] ? b->nplist[c][k] : b->pwlist[c][k - b->npcount[c]];
                const int32_t *row = W0_PTR(b->sq[sq] ^ color, sq ^ flip) + begin;
                for (int j = 0; j < count; ++j) dst[j] += (uint32_t)row[j];
            }
        }
        filled(i, side, bank);
    }
    for (int n = 0; n < i - p; ++n) {
        int k = reverse ? i - n : p + 1 + n;
        const NnueAcc *m = &g_nnue_acc[k];
        int from = reverse ? k : k - 1, to = reverse ? k - 1 : k;
        assert(!(slots[from].dirty[side] & bit));
        const uint32_t *src = payload(from, side, bank);
        uint32_t *dst = payload(to, side, bank);
        const int32_t *old = W0_PTR(m->mv_pc ^ color, m->mv_from ^ flip) + begin;
        const int32_t *new = W0_PTR(m->mv_to_pc ^ color, m->mv_to ^ flip) + begin;
        const int32_t *cap = m->cap_pc ? W0_PTR(m->cap_pc ^ color, m->cap_sq ^ flip) + begin : NULL;
        step_count(bank, m, reverse);
        for (int j = 0; j < count; ++j) {
            uint32_t delta = (uint32_t)new[j] - (uint32_t)old[j];
            if (cap) delta -= (uint32_t)cap[j];
            if (m->rk_pc) {
                delta -= (uint32_t)W0_PTR(m->rk_pc ^ color, m->rk_from ^ flip)[begin + j];
                delta += (uint32_t)W0_PTR(m->rk_pc ^ color, m->rk_to ^ flip)[begin + j];
            }
            dst[j] = reverse ? src[j] - delta : src[j] + delta;
        }
        filled(to, side, bank);
    }
}

static void split_root(const Board *b)
{
    assert(!in_q);
    for (int side = 0; side < 2; ++side) {
        slots[0].dirty[side] = NEED_FAST | NEED_SLOW;
        synchronize(b, 0, side, SLOW);
        synchronize(b, 0, side, FAST);
    }
}

static int read_bank(const Board *b, int i, int bank, int phase, const NnueAcc *ref)
{
    int start = bank == FAST ? 0 : FAST_PAIRS;
    int count = bank == FAST ? FAST_PAIRS : NNUE_H2 - FAST_PAIRS;
    int sum = 0;
    traffic[bank][in_q].reads++;
    for (int side = 0; side < 2; ++side) {
        synchronize(b, i, side, bank);
        const uint32_t *v = payload(i, side, bank);
        assert(!memcmp(v, (side ? ref->b : ref->w) + start, count * sizeof(*v)));
        for (int j = 0; j < count; ++j) {
            int row = (side ^ b->side) * NNUE_H2 + start + j;
            int lo = (int16_t)v[j], hi = (int16_t)((v[j] + 0x8000u) >> 16);
            if (lo > 0) sum += g_nnue_lut[phase][row][lo > 508 ? 127 : lo / 4][0];
            if (hi > 0) sum += g_nnue_lut[phase][row][hi > 508 ? 127 : hi / 4][1];
        }
    }
    return sum;
}

/* Existing key16 forces bit zero to 1. Keep it for main, use 0 for Q
 * and never admit an empty tag. Replay the same 65,536 direct-map indices. */
static uint16_t split_keys[65536];

static void request(const Board *b, int control_hit, int q2, int raw)
{
    uint16_t *cell = &split_keys[b->hash & 65535u];
    uint16_t tag = (b->hash_hi & ~1u) | !in_q;
    if (!control_hit) traffic[CONTROL][in_q].reads++;
    if (tag && *cell == tag) return;
    if (q2) {
        assert(in_q && control_hit);
        skipped++;
        return;
    }
    if (tag) *cell = tag;
    const NnueAcc *ref = b->acc ? b->acc : g_nnue_acc;
    NnueAcc check;
    if (control_hit) {
        /* A differently tagged hit can require a new evaluation. Rebuild
         * a private reference without cleaning the control's live stack. */
        extra[in_q]++;
        checking = 1;
        nnue_refresh_slot(b, &check);
        checking = 0;
        ref = &check;
    }
    if (!b->acc) split_root(b);
    int i = b->acc ? (int)(b->acc - g_nnue_acc) : 0;
    int phase = NNUE_PHASE_BKT[b->phase > 24 ? 24 : b->phase < 0 ? 0 : b->phase];
    int sum = NNUE_B1[phase];
    if (!in_q) sum += read_bank(b, i, SLOW, phase, ref);
    sum += read_bank(b, i, FAST, phase, ref);
    if (!in_q && !control_hit)
        assert((sum >> 4) + (b->side ? -b->mat : b->mat) == raw);
    checksum = checksum * 31u + (uint32_t)sum;
}

static void traffic_report(void)
{
    for (int bank = 0; bank < 3; bank++)
        for (int q = 0; q < 2; q++)
            fprintf(stderr, "%u %u %u %u %u\n", traffic[bank][q].steps,
                    traffic[bank][q].reverse, traffic[bank][q].refresh,
                    traffic[bank][q].vectors, traffic[bank][q].reads);
    fprintf(stderr, "%u %u %u %u %u\n", caught_up, extra[0], extra[1], skipped, checksum);
}
