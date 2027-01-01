/* Compressor for the boot floppy. boot.S holds the matching decoder.
 *
 *     pack image output end:mask [end:mask ...]
 *
 * LZ77 with adaptive binary arithmetic coding. Each "end:mask" pair is a
 * stretch of the image that starts with fresh statistics. The mask selects
 * the bits of the previous bytes that help to predict a literal: 255 suits
 * 68000 code, 0 suits tables.
 *
 * Token: match?  no:  literal, eight bits, high to low
 *                yes: repeat last offset?  yes: length
 *                                          no:  length - 1, offset
 * Numbers use Elias gamma codes with adaptive bits.
 *
 * Every decision mixes two adaptive probabilities. The "shared" slot depends
 * only on what is being decoded. The "near" slot also depends on the context.
 * It starts out equal to the shared slot, adapts faster the first eight times
 * and then counts three times as much.
 */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Slots in a bank. A near flag also depends on four bits of the image. Each
 * number has 64 slots so that the decoder can stop on alignment. */
enum { REPEAT = 46, FLAG = 48, LEN_MATCH = 64, OFFSET = 128, LEN_REPEAT = 384, BANK = 512 };
/* Two shared sets for literals, the shared bank, near banks for each token
 * history and parity, and the near sets for literals. */
enum { LITERAL = 0, SHARED = 512, NEAR = SHARED + BANK, NEAR_LITERAL = NEAR + 16 * BANK,
       SLOTS = NEAR_LITERAL + 3 * 256 * 256 };
enum { MAX_LENGTH = 2048, LONG_RUN = 1024, ARRIVALS = 16, BLOCK = 2048 };
#define NO_OFFSET (1 << 30)

static uint8_t *in;
static int size;

/* ---- Adaptive model, exactly as in boot.S. $8000 is certainty of a 1. ---- */
typedef struct { uint16_t p, fast; } Slot;
static Slot model[SLOTS];

static void reset_model(void)
{
    for (int i = 0; i < SLOTS; i++) model[i] = (Slot){0x4000, 8};
}

static void adapt(Slot *s, int bit, int shift)
{
    if (bit) s->p += (0x8000 - s->p) >> shift;
    else s->p -= s->p >> shift;
}

static void update(int shared, int near, int bit)
{
    static const uint8_t rates[9] = {4, 3, 3, 3, 3, 2, 2, 1, 1};
    adapt(&model[shared], bit, 4);
    adapt(&model[near], bit, rates[model[near].fast]);
    if (model[near].fast) model[near].fast--;
}

/* Probability of a 1 times $10000 */
static uint32_t mix(int shared, int near)
{
    uint32_t s = model[shared].p, n = model[near].fast == 8 ? s : model[near].p;
    return model[near].fast ? s + n : ((s + n) >> 1) + n;
}

static uint32_t split(uint32_t range, int shared, int near)
{
    if (model[near].fast == 8) model[near].p = model[shared].p;
    return range * mix(shared, near) >> 16;
}

/* ---- Contexts. History has the newest token in bit 2, 1 for a match. ---- */
static int remember(int history, int match) { return history >> 1 | match << 2; }
static int bank(int history, int at) { return NEAR + BANK * (history * 2 + (at & 1)); }
static int byte_at(int at) { return at < 0 ? 0 : in[at]; }

/* High half of the last high byte */
static int near_flag(int bank, int at) { return bank + FLAG + (byte_at((at - 1) & ~1) >> 4); }

static int shared_literal(int at, int history) { return history >> 2 ? LITERAL : LITERAL + 256 * (at & 1); }

/* A literal right after a match uses the byte that would have continued the
 * match, which must differ. The low byte of a word uses the high byte. A high
 * byte uses the high halves of both bytes of the word before. */
static int near_literal(int at, int history, int offset, int mask)
{
    int set = history >> 2 ? 512 | in[at - offset]
            : at & 1 ? 256 | (in[at - 1] & mask)
            : ((byte_at(at - 2) & 0xF0) | byte_at(at - 1) >> 4) & mask;
    return NEAR_LITERAL + 256 * set;
}

static int offset_slots(int length) { return OFFSET + 64 * (length > 5 ? 3 : length - 2); }

/* The shared slot that goes with a near slot */
static int partner(int near)
{
    if (near >= NEAR_LITERAL) {
        int set = (near - NEAR_LITERAL) >> 8;
        return LITERAL + 256 * (set >> 8 == 1) + (near & 255);
    }
    int slot = (near - NEAR) % BANK;
    return SHARED + (slot >= FLAG && slot < LEN_MATCH ? FLAG : slot);
}

/* ---- Arithmetic encoder. Output is kept as single bits for easy carries. ---- */
static uint8_t *bits;
static int nbits;
static uint32_t low, range;
static float (*seen)[2];

static void shift_out(void)
{
    if (low & 0x10000) {
        int i = nbits;
        while (bits[--i]) bits[i] = 0;
        bits[i] = 1;
        low &= 0xFFFF;
    }
    bits[nbits++] = low >> 15 & 1;
    low = low << 1 & 0xFFFF;
}

static void put(int near, int bit)
{
    int shared = partner(near);
    uint32_t t = split(range, shared, near);
    if (bit) range = t;
    else low += t, range -= t;
    while (range < 0x8000) range <<= 1, shift_out();
    update(shared, near, bit);
    seen[shared][bit]++;
    seen[near][bit]++;
}

static void put_number(int slots, uint32_t v)
{
    int k = 31 - __builtin_clz(v);
    for (int i = 0; i <= k; i++) put(slots + 2 * i, i < k);
    for (int i = k - 1; i >= 0; i--) put(slots + 2 * i + 1, v >> i & 1);
}

/* ---- Prices in bits. They come from the previous pass: partly from its
 * totals, partly from its model at the start and the end of this block. ---- */
static float (*price)[2], (*snapshots)[SLOTS];
static int snapshot_count, first_pass;

static void take_snapshots(int at)
{
    for (; snapshot_count <= at / BLOCK; snapshot_count++)
        for (int i = NEAR; i < SLOTS; i++) snapshots[snapshot_count][i] = mix(partner(i), i) / 65536.f;
}

static void set_prices(int block)
{
    const float *a = snapshots[block], *b = snapshots[block + 1 < snapshot_count ? block + 1 : block];
    for (int i = NEAR; i < SLOTS; i++) {
        float p = .5f;
        if (!first_pass) {
            const float *s = seen[partner(i)], *n = seen[i];
            float total = (s[1] + .6f) / (s[0] + s[1] + 1.2f), here = (n[1] + .6f) / (n[0] + n[1] + 1.2f);
            p = .35f * (a[i] + b[i]) + .15f * (total + here);
        }
        price[i][0] = -log2f(1 - p), price[i][1] = -log2f(p);
    }
}

static float number_price(int slots, uint32_t v)
{
    int k = 31 - __builtin_clz(v);
    float c = price[slots + 2 * k][0];
    for (int i = 0; i < k; i++) c += price[slots + 2 * i][1] + price[slots + 2 * i + 1][v >> i & 1];
    return c;
}

static float literal_price(int at, int history, int offset, int mask)
{
    int set = near_literal(at, history, offset, mask);
    float c = 0;
    for (int i = 7, node = 1; i >= 0; i--) {
        int bit = in[at] >> i & 1;
        c += price[set + node][bit];
        node = 2 * node + bit;
    }
    return c;
}

/* ---- Parser: the cheapest few ways to arrive at every position ---- */
typedef struct { float cost; int offset, from, slot, length; uint8_t match, history; } Arrival;
typedef struct { int at, length, offset; uint8_t match; } Token;
static Arrival (*arrivals)[ARRIVALS];
static Token *tokens;
static int *head, *chain;

static void arrive(int at, Arrival a)
{
    Arrival *v = arrivals[at];
    if (a.cost >= v[ARRIVALS - 1].cost) return;
    for (int i = 0; i < ARRIVALS && v[i].cost < 1e29f; i++) {
        if (v[i].offset == a.offset && v[i].history == a.history) {
            if (v[i].cost <= a.cost) return;
            memmove(v + i, v + i + 1, (ARRIVALS - 1 - i) * sizeof *v);
            v[ARRIVALS - 1].cost = 1e30f;
            break;
        }
    }
    int i = ARRIVALS - 1;
    for (; i && v[i - 1].cost > a.cost; i--) v[i] = v[i - 1];
    v[i] = a;
}

static int extend(int a, int b, int n, int end)
{
    while (b + n < end && in[a + n] == in[b + n]) n++;
    return n;
}

/* Try all short lengths, and every so often in long runs. */
static int worth_trying(int length, int longest) { return length <= 64 || length >= longest - 8 || !(length & 15); }

/* Continue an arrival at i with a match. */
static void arrive_by_match(int i, int k, int length, int offset, float start)
{
    Arrival x = arrivals[i][k];
    int b = bank(x.history, i), repeat = offset == x.offset;
    x.cost = start + price[b + REPEAT][repeat]
           + number_price(b + (repeat ? LEN_REPEAT : LEN_MATCH), length - !repeat)
           + (repeat ? 0 : number_price(b + offset_slots(length), offset));
    x.match = 1, x.length = length, x.offset = offset, x.history = remember(x.history, 1);
    x.from = i, x.slot = k;
    arrive(i + length, x);
}

static int parse(int start, int end, int mask, int history, int offset)
{
    static int nearest[MAX_LENGTH + 1];
    for (int i = start; i <= end; i++)
        for (int k = 0; k < ARRIVALS; k++) arrivals[i][k].cost = 1e30f;
    arrivals[start][0] = (Arrival){.offset = offset, .history = history};
    memset(head, -1, 65536 * sizeof *head);
    for (int i = 0, block = -1; i < end; i++) {
        if (i >= start && i / BLOCK != block) set_prices(block = i / BLOCK);
        /* Take a long run of one byte in a single step. The space for the
         * raw tables would otherwise need quadratic time. */
        int run = i > start ? extend(i - 1, i, 0, end) : 0;
        if (run >= LONG_RUN) {
            for (int k = 0; k < ARRIVALS && arrivals[i][k].cost < 1e29f; k++) {
                Arrival *a = &arrivals[i][k];
                arrive_by_match(i, k, run, 1, a->cost + price[near_flag(bank(a->history, i), i)][1]);
            }
            i += run - 1;
            continue;
        }
        int key = i + 1 < size ? in[i] << 8 | in[i + 1] : -1;
        if (i >= start && arrivals[i][0].cost < 1e29f) {
            int longest = 1;
            for (int j = key < 0 ? -1 : head[key]; j >= 0 && longest < MAX_LENGTH; j = chain[j]) {
                if (i + longest >= end) break;
                if (longest > 1 && in[j + longest] != in[i + longest]) continue;
                int n = extend(j, i, 2, end);
                if (n > MAX_LENGTH) n = MAX_LENGTH;
                while (longest < n) nearest[++longest] = i - j;
            }
            for (int k = 0; k < ARRIVALS && arrivals[i][k].cost < 1e29f; k++) {
                Arrival a = arrivals[i][k], x = a;
                int flag = near_flag(bank(a.history, i), i);
                x.cost += price[flag][0] + literal_price(i, a.history, a.offset, mask);
                x.match = 0, x.length = 1, x.history = remember(a.history, 0), x.from = i, x.slot = k;
                arrive(i + 1, x);
                int n = i >= a.offset ? extend(i - a.offset, i, 0, end) : 0;
                for (int q = 1; q <= n; q++)
                    if (worth_trying(q, n)) arrive_by_match(i, k, q, a.offset, a.cost + price[flag][1]);
                for (int q = 2; q <= longest; q++)
                    if (worth_trying(q, longest) && nearest[q] != a.offset)
                        arrive_by_match(i, k, q, nearest[q], a.cost + price[flag][1]);
            }
        }
        if (key >= 0) chain[i] = head[key], head[key] = i;
    }
    int count = 0;
    for (int i = end, k = 0; i > start; ) {
        Arrival a = arrivals[i][k];
        tokens[count++] = (Token){a.from, a.length, a.offset, a.match};
        i = a.from, k = a.slot;
    }
    for (int i = 0; i < count / 2; i++) {
        Token t = tokens[i];
        tokens[i] = tokens[count - 1 - i];
        tokens[count - 1 - i] = t;
    }
    return count;
}

static void encode(const Token *t, int count, int mask, int *history, int *offset)
{
    reset_model();
    memset(seen, 0, SLOTS * sizeof *seen);
    snapshot_count = t->at / BLOCK;
    for (; count--; t++) {
        take_snapshots(t->at);
        int b = bank(*history, t->at);
        put(near_flag(b, t->at), t->match);
        if (!t->match) {
            int set = near_literal(t->at, *history, *offset, mask);
            for (int i = 7, node = 1; i >= 0; i--) {
                int bit = in[t->at] >> i & 1;
                put(set + node, bit);
                node = 2 * node + bit;
            }
        } else {
            int repeat = t->offset == *offset;
            put(b + REPEAT, repeat);
            put_number(b + (repeat ? LEN_REPEAT : LEN_MATCH), t->length - !repeat);
            if (!repeat) put_number(b + offset_slots(t->length), *offset = t->offset);
        }
        *history = remember(*history, t->match);
    }
    take_snapshots(snapshot_count * BLOCK);
}

/* ---- Reference decoder. It names shared and near slots separately, like boot.S. ---- */
static const uint8_t *src;
static uint32_t value;
static int used;

static int next_bit(void) { int b = src[used >> 3] >> (7 - (used & 7)) & 1; used++; return b; }

static int get(int shared, int near)
{
    uint32_t t = split(range, shared, near);
    int bit = value < t;
    if (bit) range = t;
    else value -= t, range -= t;
    while (range < 0x8000) range <<= 1, value = value << 1 | next_bit();
    update(shared, near, bit);
    return bit;
}

static uint32_t get_number(int slots, int bank)
{
    int k = 0;
    uint32_t v = 1;
    while (get(SHARED + slots + 2 * k, bank + slots + 2 * k)) k++;
    while (k--) v = v << 1 | get(SHARED + slots + 2 * k + 1, bank + slots + 2 * k + 1);
    return v;
}

static int decode(uint8_t *out, int segments, char **argv)
{
    uint8_t *image = in;
    int at = 0, history = 0, offset = NO_OFFSET;
    in = out;               /* contexts must only see decoded bytes */
    used = 0, value = 0, range = 0x8000;
    for (int i = 0; i < 15; i++) value = value << 1 | next_bit();
    for (int s = 0; s < segments; s++) {
        int end, mask;
        sscanf(argv[s], "%d:%d", &end, &mask);
        reset_model();
        while (at < end) {
            int b = bank(history, at), match = get(SHARED + FLAG, near_flag(b, at));
            if (!match) {
                int set = shared_literal(at, history), near = near_literal(at, history, offset, mask), node = 1;
                while (node < 256) node = 2 * node + get(set + node, near + node);
                out[at++] = node;
            } else {
                int length;
                if (get(SHARED + REPEAT, b + REPEAT)) length = get_number(LEN_REPEAT, b);
                else {
                    length = get_number(LEN_MATCH, b) + 1;
                    offset = get_number(offset_slots(length), b);
                }
                for (; length--; at++) out[at] = out[at - offset];
            }
            history = remember(history, match);
        }
    }
    in = image;
    return at;
}

int main(int argc, char **argv)
{
    if (argc < 4) return fprintf(stderr, "usage: pack image output end:mask ...\n"), 1;
    FILE *f = fopen(argv[1], "rb");
    if (!f) return perror(argv[1]), 1;
    fseek(f, 0, SEEK_END);
    size = ftell(f);
    rewind(f);
    in = calloc(size + 1, 1);
    if (fread(in, 1, size, f) != (size_t)size) return perror(argv[1]), 1;
    fclose(f);

    arrivals = malloc((size + 1) * sizeof *arrivals);
    tokens = malloc((size + 1) * sizeof *tokens);
    head = malloc(65536 * sizeof *head);
    chain = malloc((size + 1) * sizeof *chain);
    seen = malloc(SLOTS * sizeof *seen);
    price = malloc(SLOTS * sizeof *price);
    snapshots = malloc((size / BLOCK + 3) * sizeof *snapshots);
    bits = malloc(size * 10 + 64);
    Token *best = malloc((size + 1) * sizeof *best);

    /* Fewer passes save time while changing something else. */
    int passes = getenv("PACK_PASSES") ? atoi(getenv("PACK_PASSES")) : 60;
    int start = 0, history = 0, offset = NO_OFFSET;
    low = 0, range = 0x8000, nbits = 1, bits[0] = 0;    /* room for a carry */
    for (int s = 3; s < argc; s++) {
        int end, mask, best_bits = 0, best_count = 0;
        if (sscanf(argv[s], "%d:%d", &end, &mask) != 2 || end <= start || end > size)
            return fprintf(stderr, "bad segment %s\n", argv[s]), 1;
        uint8_t *saved = malloc(nbits);
        memcpy(saved, bits, nbits);
        int nbits0 = nbits, h, o;
        uint32_t low0 = low, range0 = range;
#define RESTORE() (memcpy(bits, saved, nbits0), nbits = nbits0, low = low0, range = range0, h = history, o = offset)
        for (int pass = 0, stale = 0; pass < passes && stale < 8; pass++, stale++) {
            first_pass = pass == 0;
            int count = parse(start, end, mask, history, offset);
            RESTORE();
            encode(tokens, count, mask, &h, &o);
            if (!best_bits || nbits < best_bits) {
                best_bits = nbits, best_count = count, stale = 0;
                memcpy(best, tokens, count * sizeof *best);
            }
        }
        RESTORE();
        encode(best, best_count, mask, &h, &o);
        history = h, offset = o;
        free(saved);
        fprintf(stderr, "%d..%d: %d tokens, %.0f bytes\n", start, end, best_count, (nbits - nbits0) / 8.);
        start = end;
    }
    if (start != size) return fprintf(stderr, "segments must cover the image\n"), 1;

    /* The decoder holds 15 bits in advance. The first bit is always zero,
     * because the initial range is half of the 16-bit window. */
    for (int i = 0; i < 16; i++) shift_out();
    if (bits[0] || bits[1]) return fprintf(stderr, "unexpected first bits\n"), 1;
    uint8_t *out = calloc(nbits / 8 + 4, 1), *check = calloc(size + 1, 1);
    for (int i = 2; i < nbits; i++) out[(i - 2) >> 3] |= bits[i] << (7 - ((i - 2) & 7));

    src = out;
    int n = decode(check, argc - 3, argv + 3);
    if (n != size || memcmp(check, in, size)) return fprintf(stderr, "verification failed\n"), 1;
    /* The next data starts where the decoder has stopped reading. */
    int length = (used + 7) / 8;
    if (!(f = fopen(argv[2], "wb")) || fwrite(out, 1, length, f) != (size_t)length || fclose(f))
        return perror(argv[2]), 1;
    printf("%d\n", length);
    return 0;
}
