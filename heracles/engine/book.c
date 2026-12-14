#include "book.h"
#include "book_data.h"

uint32_t book_entry_count(void)
{
    return BOOK_COUNT;
}

HMove book_probe(Board *b)
{
    uint32_t lo = 0;
    uint32_t hi = BOOK_COUNT;
    uint32_t h32 = b->hash;
    uint16_t h16 = b->hash_hi;

    while (lo < hi) {
        uint32_t mid = lo + ((hi - lo) >> 1);
        const BookEntry *e = &BOOK_ENTRIES[mid];
        if (e->hash < h32 || (e->hash == h32 && e->hash_hi < h16)) {
            lo = mid + 1u;
        } else if (e->hash > h32 || e->hash_hi > h16) {
            hi = mid;
        } else {
            /* Exact 48-bit Zobrist match! Verify strict legality before returning */
            HMove m = e->move;
            if (is_pseudo_legal(b, m)) {
                Undo u;
                if (make_move(b, m, &u)) {
                    unmake_move(b, &u);
                    return m;
                }
            }
            return MV_NONE;
        }
    }
    return MV_NONE;
}
