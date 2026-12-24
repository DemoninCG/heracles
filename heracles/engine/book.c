#ifdef __m68k__
#pragma GCC push_options
#pragma GCC optimize ("Os")
#endif
#include "book.h"
#include "book_data.h"

static uint32_t g_book_rng   = 0x9E3779B9u;
static int      g_book_mode  = BOOK_MODE_BEST;
static int      g_book_ready = 0;

static uint32_t g_book_hash[BOOK_COUNT];
static HMove    g_book_move[BOOK_COUNT];
static uint8_t  g_book_meta[BOOK_COUNT];

#ifdef BOOK_FOREST
/* Release draws each feature's tag immediately after its low key.
 * Xorshift is XOR-linear, so reconstruct the stored tags at unpack time. */
static uint16_t legacy_book_tag(uint32_t h)
{
    h ^= h << 13;
    h ^= h >> 17;
    h ^= h << 5;
    return (uint16_t)h;
}

/* Breadth-first storage is independent of play order. Only group starts
 * participate in the index. Links reuse the space of the old move scratch. */
static uint16_t book_heads[256], book_next[BOOK_COUNT];

static unsigned book_bit(unsigned *bit)
{
    unsigned i = (*bit)++;
    return (BOOK_BITS[i >> 3] >> (i & 7)) & 1;
}

static void book_ensure_init(void)
{
    unsigned bit = 0, tail = 0, parent = 0, root = 0, link = 0, extra = 0;
    unsigned i, m = 0;
    if (g_book_ready) return;
    /* Create the list of unique low keys in place. Each component starts
     * with a literal. The unary degree stream describes the BFS queue. */
    while (parent < BOOK_GROUPS) {
        if (tail == parent) g_book_hash[tail++] = BOOK_ROOTS[root++];
        while (book_bit(&bit)) {
            unsigned k = BOOK_LINKS[link++];
            uint32_t delta = k == 255 ? BOOK_EXTRA[extra++] : BOOK_DELTAS[k];
            g_book_hash[tail++] = g_book_hash[parent] ^ delta;
        }
        parent++;
    }
    for (i = 0; i < BOOK_COUNT; i++) {
        unsigned k = BOOK_MOVES[i];
        g_book_move[i] = k == 255 ? BOOK_RARE[m++] : BOOK_COMMON[k];
    }
    /* Expand backwards so alternatives never overwrite an unread key. */
    i = BOOK_COUNT;
    while (tail) {
        uint32_t h = g_book_hash[--tail];
        uint8_t tag = (uint8_t)(legacy_book_tag(h) << 4);
        unsigned alternatives = book_bit(&bit) ? 1 + book_bit(&bit) : 0;
        unsigned bucket = (uint8_t)h;
        while (alternatives--) {
            static const uint8_t weights[4] = {9, 5, 3, 4};
            unsigned w = book_bit(&bit);
            w |= book_bit(&bit) << 1;
            g_book_hash[--i] = h;
            g_book_meta[i] = tag | weights[w];
        }
        g_book_hash[--i] = h;
        g_book_meta[i] = tag | 15;
        book_next[i] = book_heads[bucket];
        book_heads[bucket] = (uint16_t)(i + 1);
    }
    g_book_ready = 1;
}
#else
static void book_lzss_unpack(const uint8_t *comp, uint32_t comp_len,
                             uint8_t *out, uint32_t raw_len)
{
    uint32_t out_i = 0, in_i = 0;
    while (out_i < raw_len && in_i < comp_len) {
        uint8_t flags = comp[in_i++];
        int bit;
        for (bit = 0; bit < 8; bit++) {
            if (out_i >= raw_len || in_i >= comp_len) break;
            if (flags & (uint8_t)(1u << bit)) {
                uint8_t b0 = comp[in_i++];
                uint8_t b1 = comp[in_i++];
                uint32_t dist = ((uint32_t)(b1 & 0xF0u) << 4) | (uint32_t)b0;
                uint32_t len  = (uint32_t)(b1 & 0x0Fu) + 3u;
                uint32_t src  = out_i - dist;
                uint32_t k;
                for (k = 0; k < len && out_i < raw_len; k++) {
                    out[out_i++] = out[src + k];
                }
            } else {
                out[out_i++] = comp[in_i++];
            }
        }
    }
}

static void book_ensure_init(void)
{
    uint32_t i;
    uint32_t prev = 0;
    uint32_t byte_i = 0;
    uint32_t bitbuf = 0;
    int      nbits = 0;

    if (g_book_ready) return;
    g_book_ready = 1;

    /* 1. Unpack delta-Golomb-Rice sorted 32-bit BOOK_HASH */
    for (i = 0; i < BOOK_COUNT; i++) {
        uint32_t flag;
        if (nbits == 0) {
            bitbuf = (byte_i < BOOK_HASH_COMP_LEN) ? (uint32_t)BOOK_HASH_COMP[byte_i++] : 0u;
            nbits = 8;
        }
        nbits--;
        flag = (bitbuf >> nbits) & 1u;
        if (flag == 0u) {
            g_book_hash[i] = prev;
        } else {
            uint32_t q = 0, r = 0;
            int k;
            for (;;) {
                if (nbits == 0) {
                    bitbuf = (byte_i < BOOK_HASH_COMP_LEN) ? (uint32_t)BOOK_HASH_COMP[byte_i++] : 0u;
                    nbits = 8;
                }
                nbits--;
                if (((bitbuf >> nbits) & 1u) == 0u) break;
                q++;
            }
            for (k = 0; k < BOOK_RICE_K; k++) {
                if (nbits == 0) {
                    bitbuf = (byte_i < BOOK_HASH_COMP_LEN) ? (uint32_t)BOOK_HASH_COMP[byte_i++] : 0u;
                    nbits = 8;
                }
                nbits--;
                r = (r << 1) | ((bitbuf >> nbits) & 1u);
            }
            prev += (q << BOOK_RICE_K) + r;
            g_book_hash[i] = prev;
        }
    }

    /* 2. Unpack LZSS BOOK_MOVE (big-endian hi/lo pairs -> native HMove) */
    {
        static uint8_t mv_tmp[BOOK_COUNT * 2u];
        book_lzss_unpack(BOOK_MOVE_COMP, BOOK_MOVE_COMP_LEN, mv_tmp, BOOK_COUNT * 2u);
        for (i = 0; i < BOOK_COUNT; i++) {
            g_book_move[i] = (HMove)(((uint16_t)mv_tmp[i * 2u] << 8) | (uint16_t)mv_tmp[i * 2u + 1u]);
        }
    }

    /* 3. Unpack BOOK_META */
#if BOOK_META_LZSS
    book_lzss_unpack(BOOK_META_COMP, BOOK_META_COMP_LEN, g_book_meta, BOOK_COUNT);
#else
    for (i = 0; i < BOOK_COUNT; i++) g_book_meta[i] = BOOK_META_RAW[i];
#endif
}
#endif

void book_seed(uint32_t seed)
{
    g_book_rng = seed ? seed : 0x9E3779B9u;
}

void book_set_mode(int mode)
{
    if (mode < BOOK_MODE_OFF || mode > BOOK_MODE_VARIED) mode = BOOK_MODE_BEST;
    g_book_mode = mode;
}

int book_get_mode(void)
{
    return g_book_mode;
}

static uint32_t book_rand32(void)
{
    uint32_t x = g_book_rng;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    g_book_rng = x;
    return x;
}

uint32_t book_entry_count(void)
{
    return BOOK_COUNT;
}

static int book_move_legal(Board *b, HMove m)
{
    if (!is_pseudo_legal(b, m)) return 0;
    {
        Undo u;
        if (make_move(b, m, &u)) {
            unmake_move(b, &u);
            return 1;
        }
    }
    return 0;
}

/* Split-array 7-byte/entry book layout (unpacked into RAM from compressed disk arrays) */
HMove book_probe_mode(Board *b, int mode)
{
    uint32_t lo = 0;
    uint32_t h32 = b->hash;
    uint8_t  h4;

    if (mode == BOOK_MODE_OFF || BOOK_COUNT == 0u) return MV_NONE;
    book_ensure_init();

#ifdef BOOK_FOREST
    lo = book_heads[(uint8_t)h32];
    while (lo && g_book_hash[lo - 1] != h32) lo = book_next[lo - 1];
    if (!lo) return MV_NONE;
    lo--;
#else
    uint32_t hi = BOOK_COUNT;
    /* Lower-bound binary search on 32-bit hash */
    while (lo < hi) {
        uint32_t mid = lo + ((hi - lo) >> 1);
        if (g_book_hash[mid] < h32) {
            lo = mid + 1u;
        } else {
            hi = mid;
        }
    }

    if (lo >= BOOK_COUNT || g_book_hash[lo] != h32) {
        return MV_NONE;
    }
#endif
    h4 = (uint8_t)((b->hash_hi & 0x0Fu) << 4);

    /* Tournament mode: first legal entry with matching 36-bit hash (highest weight!) */
    if (mode == BOOK_MODE_BEST) {
        while (lo < BOOK_COUNT && g_book_hash[lo] == h32) {
            if ((g_book_meta[lo] & 0xF0u) == h4) {
                HMove m = g_book_move[lo];
                if (book_move_legal(b, m)) return m;
            }
            lo++;
        }
        return MV_NONE;
    }

    /* Varied mode: weighted random pick among all legal entries matching 36-bit hash */
    {
        HMove cands[8];
        uint16_t wts[8];
        int n = 0;
        uint32_t tot_w = 0;
        while (lo < BOOK_COUNT && g_book_hash[lo] == h32 && n < 8) {
            if ((g_book_meta[lo] & 0xF0u) == h4) {
                HMove m = g_book_move[lo];
                if (book_move_legal(b, m)) {
                    uint16_t w = (uint16_t)(g_book_meta[lo] & 0x0Fu);
                    if (w == 0u) w = 1u;
                    cands[n] = m;
                    wts[n]   = w;
                    tot_w   += w;
                    n++;
                }
            }
            lo++;
        }
        if (n == 0) return MV_NONE;
        if (n == 1) return cands[0];
        {
            uint32_t r = book_rand32() % tot_w;
            int i;
            for (i = 0; i < n; i++) {
                if (r < wts[i]) return cands[i];
                r -= wts[i];
            }
            return cands[0];
        }
    }
}

HMove book_probe(Board *b)
{
    return book_probe_mode(b, g_book_mode);
}

#ifdef __m68k__
#pragma GCC pop_options
#endif
