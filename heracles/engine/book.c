#include "book.h"
#include "book_data.h"

uint32_t book_entry_count(void)
{
    return BOOK_COUNT;
}

static HMove decode_legacy_book_move(uint16_t raw)
{
    static const uint16_t LEGACY_FL[16] = {
        MF_QUIET, MF_DBL_PAWN, MF_CASTLE_K, MF_CASTLE_Q,
        MF_CAPTURE, MF_EP, 0, 0,
        MF_PROMO_N, MF_PROMO_B, MF_PROMO_R, MF_PROMO_Q,
        MF_PCAP_N, MF_PCAP_B, MF_PCAP_R, MF_PCAP_Q
    };
    uint8_t f88 = SQ88_TBL[raw & 0x3Fu];
    uint8_t t88 = SQ88_TBL[(raw >> 6) & 0x3Fu];
    uint16_t fl = LEGACY_FL[(raw >> 12) & 0xFu];
    return MAKE_MOVE(f88, t88, fl);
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
            HMove m = decode_legacy_book_move(e->move);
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
