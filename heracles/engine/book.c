#include "book.h"
#include "book_data.h"

static uint32_t g_book_rng  = 0x9E3779B9u;
static int      g_book_mode = BOOK_MODE_BEST;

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

/* Split-array 7-byte/entry book layout:
 *   BOOK_HASH[i] : lower 32 bits of Zobrist key (sorted ascending)
 *   BOOK_MOVE[i] : native 0x88 HMove (16 bits)
 *   BOOK_META[i] : high 4 bits = (hash_hi & 0x0F), low 4 bits = weight (1..15)
 * Duplicate keys are sorted descending by weight (index lo = #1 bestmove).
 */
HMove book_probe_mode(Board *b, int mode)
{
    uint32_t lo = 0;
    uint32_t hi = BOOK_COUNT;
    uint32_t h32 = b->hash;
    uint8_t  h4  = (uint8_t)((b->hash_hi & 0x0Fu) << 4);

    if (mode == BOOK_MODE_OFF || BOOK_COUNT == 0u) return MV_NONE;

    /* Lower-bound binary search on 32-bit hash */
    while (lo < hi) {
        uint32_t mid = lo + ((hi - lo) >> 1);
        if (BOOK_HASH[mid] < h32) {
            lo = mid + 1u;
        } else {
            hi = mid;
        }
    }

    if (lo >= BOOK_COUNT || BOOK_HASH[lo] != h32) {
        return MV_NONE;
    }

    /* Tournament mode: first legal entry with matching 36-bit hash (highest weight!) */
    if (mode == BOOK_MODE_BEST) {
        while (lo < BOOK_COUNT && BOOK_HASH[lo] == h32) {
            if ((BOOK_META[lo] & 0xF0u) == h4) {
                HMove m = BOOK_MOVE[lo];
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
        while (lo < BOOK_COUNT && BOOK_HASH[lo] == h32 && n < 8) {
            if ((BOOK_META[lo] & 0xF0u) == h4) {
                HMove m = BOOK_MOVE[lo];
                if (book_move_legal(b, m)) {
                    uint16_t w = (uint16_t)(BOOK_META[lo] & 0x0Fu);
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
