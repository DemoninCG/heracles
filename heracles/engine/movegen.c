#include "movegen.h"

static const int8_t KNIGHT_OFF[8] = { -33, -31, -18, -14, 14, 18, 31, 33 };
static const int8_t BISHOP_OFF[4] = { -17, -15,  15,  17 };
static const int8_t ROOK_OFF[4]   = { -16,  -1,   1,  16 };
static const int8_t QUEEN_OFF[8]  = { -17, -16, -15,  -1,  1, 15, 16, 17 };

/* Pre-shifted 0x88 destination tables: ZERO shifts and ZERO SQ64_TBL lookups! */
static const uint16_t TO88_Q[128] = {
    0x0000,0x0100,0x0200,0x0300,0x0400,0x0500,0x0600,0x0700, 0,0,0,0,0,0,0,0,
    0x1000,0x1100,0x1200,0x1300,0x1400,0x1500,0x1600,0x1700, 0,0,0,0,0,0,0,0,
    0x2000,0x2100,0x2200,0x2300,0x2400,0x2500,0x2600,0x2700, 0,0,0,0,0,0,0,0,
    0x3000,0x3100,0x3200,0x3300,0x3400,0x3500,0x3600,0x3700, 0,0,0,0,0,0,0,0,
    0x4000,0x4100,0x4200,0x4300,0x4400,0x4500,0x4600,0x4700, 0,0,0,0,0,0,0,0,
    0x5000,0x5100,0x5200,0x5300,0x5400,0x5500,0x5600,0x5700, 0,0,0,0,0,0,0,0,
    0x6000,0x6100,0x6200,0x6300,0x6400,0x6500,0x6600,0x6700, 0,0,0,0,0,0,0,0,
    0x7000,0x7100,0x7200,0x7300,0x7400,0x7500,0x7600,0x7700, 0,0,0,0,0,0,0,0
};

static const uint16_t TO88_CAP[128] = {
    0x8000,0x8100,0x8200,0x8300,0x8400,0x8500,0x8600,0x8700, 0,0,0,0,0,0,0,0,
    0x9000,0x9100,0x9200,0x9300,0x9400,0x9500,0x9600,0x9700, 0,0,0,0,0,0,0,0,
    0xA000,0xA100,0xA200,0xA300,0xA400,0xA500,0xA600,0xA700, 0,0,0,0,0,0,0,0,
    0xB000,0xB100,0xB200,0xB300,0xB400,0xB500,0xB600,0xB700, 0,0,0,0,0,0,0,0,
    0xC000,0xC100,0xC200,0xC300,0xC400,0xC500,0xC600,0xC700, 0,0,0,0,0,0,0,0,
    0xD000,0xD100,0xD200,0xD300,0xD400,0xD500,0xD600,0xD700, 0,0,0,0,0,0,0,0,
    0xE000,0xE100,0xE200,0xE300,0xE400,0xE500,0xE600,0xE700, 0,0,0,0,0,0,0,0,
    0xF000,0xF100,0xF200,0xF300,0xF400,0xF500,0xF600,0xF700, 0,0,0,0,0,0,0,0
};

static inline HMove *emit_promos(HMove *out, uint16_t f88, uint16_t t88, int is_cap)
{
    uint16_t base = (uint16_t)(TO88_Q[t88] | f88);
    if (is_cap) {
        *out++ = (HMove)(base | MF_PCAP_Q);
        *out++ = (HMove)(base | MF_PCAP_R);
        *out++ = (HMove)(base | MF_PCAP_B);
        *out++ = (HMove)(base | MF_PCAP_N);
    } else {
        *out++ = (HMove)(base | MF_PROMO_Q);
        *out++ = (HMove)(base | MF_PROMO_R);
        *out++ = (HMove)(base | MF_PROMO_B);
        *out++ = (HMove)(base | MF_PROMO_N);
    }
    return out;
}

#ifdef __m68k__
__attribute__((optimize("Os")))
#endif
int movegen_all(const Board *b, HMove *moves)
{
    HMove *out = moves;
    uint8_t us = b->side;
    uint8_t them_bit = (uint8_t)((us ^ 1u) << 3);
    const int8_t *sq = (const int8_t *)b->sq;
    int16_t i;

    /* 1. Pawns (0x80 offboard sentinel -> cap > 0 means live piece, cap == 0 means empty on-board!) */
    {
        const uint8_t *pw = b->pwlist[us];
        int16_t pcnt = (int16_t)b->pwcount[us];
        int16_t fwd = (us == WHITE) ? 16 : -16;
        uint8_t start_rank = (us == WHITE) ? 1u : 6u;
        uint8_t promo_rank = (us == WHITE) ? 6u : 1u;
        int16_t ep = (int16_t)b->ep_sq;

        for (i = 0; i < pcnt; i++) {
            int16_t from = (int16_t)pw[i];
            uint8_t r = (uint8_t)(from >> 4);
            int16_t to = (int16_t)(from + fwd);
            int16_t c1, c2;
            int8_t cap;

            if (sq[to] == 0) {
                if (r == promo_rank) {
                    out = emit_promos(out, (uint16_t)from, (uint16_t)to, 0);
                } else {
                    *out++ = (HMove)((uint16_t)from | TO88_Q[to]);
                    if (r == start_rank) {
                        int16_t to2 = (int16_t)(to + fwd);
                        if (sq[to2] == 0) {
                            *out++ = (HMove)((uint16_t)from | TO88_Q[to2] | MF_DBL_PAWN);
                        }
                    }
                }
            }

            c1 = (int16_t)(to - 1);
            cap = sq[c1];
            if (cap > 0) {
                if ((uint8_t)(cap & 8) == them_bit) {
                    if (r == promo_rank) out = emit_promos(out, (uint16_t)from, (uint16_t)c1, 1);
                    else *out++ = (HMove)((uint16_t)from | TO88_CAP[c1]);
                }
            } else if (cap == 0 && c1 == ep) {
                *out++ = (HMove)((uint16_t)from | TO88_Q[c1] | MF_EP);
            }

            c2 = (int16_t)(to + 1);
            cap = sq[c2];
            if (cap > 0) {
                if ((uint8_t)(cap & 8) == them_bit) {
                    if (r == promo_rank) out = emit_promos(out, (uint16_t)from, (uint16_t)c2, 1);
                    else *out++ = (HMove)((uint16_t)from | TO88_CAP[c2]);
                }
            } else if (cap == 0 && c2 == ep) {
                *out++ = (HMove)((uint16_t)from | TO88_Q[c2] | MF_EP);
            }
        }
    }

    /* 2. King + Castling */
    {
        int16_t from = (int16_t)b->nplist[us][0];
        int16_t d;
        for (d = 0; d < 8; d++) {
            int16_t to = (int16_t)(from + QUEEN_OFF[d]);
            int8_t cap = sq[to];
            if (cap == 0) {
                *out++ = (HMove)((uint16_t)from | TO88_Q[to]);
            } else if (cap > 0 && (uint8_t)(cap & 8) == them_bit) {
                *out++ = (HMove)((uint16_t)from | TO88_CAP[to]);
            }
        }

        if (b->castle) {
            if (us == WHITE) {
                if ((b->castle & (CASTLE_WK | CASTLE_WQ)) && from == SQ_E1) {
                    if ((b->castle & CASTLE_WK) &&
                        sq[SQ_F1] == 0 && sq[SQ_G1] == 0 &&
                        !is_square_attacked(b, SQ_E1, BLACK) &&
                        !is_square_attacked(b, SQ_F1, BLACK) &&
                        !is_square_attacked(b, SQ_G1, BLACK)) {
                        *out++ = MAKE_MOVE(SQ_E1, SQ_G1, MF_CASTLE_K);
                    }
                    if ((b->castle & CASTLE_WQ) &&
                        sq[SQ_D1] == 0 && sq[SQ_C1] == 0 && sq[SQ_B1] == 0 &&
                        !is_square_attacked(b, SQ_E1, BLACK) &&
                        !is_square_attacked(b, SQ_D1, BLACK) &&
                        !is_square_attacked(b, SQ_C1, BLACK)) {
                        *out++ = MAKE_MOVE(SQ_E1, SQ_C1, MF_CASTLE_Q);
                    }
                }
            } else {
                if ((b->castle & (CASTLE_BK | CASTLE_BQ)) && from == SQ_E8) {
                    if ((b->castle & CASTLE_BK) &&
                        sq[SQ_F8] == 0 && sq[SQ_G8] == 0 &&
                        !is_square_attacked(b, SQ_E8, WHITE) &&
                        !is_square_attacked(b, SQ_F8, WHITE) &&
                        !is_square_attacked(b, SQ_G8, WHITE)) {
                        *out++ = MAKE_MOVE(SQ_E8, SQ_G8, MF_CASTLE_K);
                    }
                    if ((b->castle & CASTLE_BQ) &&
                        sq[SQ_D8] == 0 && sq[SQ_C8] == 0 && sq[SQ_B8] == 0 &&
                        !is_square_attacked(b, SQ_E8, WHITE) &&
                        !is_square_attacked(b, SQ_D8, WHITE) &&
                        !is_square_attacked(b, SQ_C8, WHITE)) {
                        *out++ = MAKE_MOVE(SQ_E8, SQ_C8, MF_CASTLE_Q);
                    }
                }
            }
        }
    }

    /* 3. Other non-pawns (N, B, R, Q) — ZERO 0x88 offboard tests! */
    {
        const uint8_t *np = b->nplist[us];
        int16_t ncnt = (int16_t)b->npcount[us];
        for (i = 1; i < ncnt; i++) {
            int16_t from = (int16_t)np[i];
            uint8_t pt = PC_TYPE((uint8_t)sq[from]);

            if (pt == PT_KNIGHT) {
                int16_t d;
                for (d = 0; d < 8; d++) {
                    int16_t to = (int16_t)(from + KNIGHT_OFF[d]);
                    int8_t cap = sq[to];
                    if (cap == 0) {
                        *out++ = (HMove)((uint16_t)from | TO88_Q[to]);
                    } else if (cap > 0 && (uint8_t)(cap & 8) == them_bit) {
                        *out++ = (HMove)((uint16_t)from | TO88_CAP[to]);
                    }
                }
            } else {
                const int8_t *dirs;
                int16_t ndirs, d;
                if (pt == PT_BISHOP)    { dirs = BISHOP_OFF; ndirs = 4; }
                else if (pt == PT_ROOK) { dirs = ROOK_OFF;   ndirs = 4; }
                else                    { dirs = QUEEN_OFF;  ndirs = 8; }

                for (d = 0; d < ndirs; d++) {
                    int16_t step = (int16_t)dirs[d];
                    int16_t to = (int16_t)(from + step);
                    int8_t cap;
                    while ((cap = sq[to]) == 0) {
                        *out++ = (HMove)((uint16_t)from | TO88_Q[to]);
                        to = (int16_t)(to + step);
                    }
                    if (cap > 0 && (uint8_t)(cap & 8) == them_bit) {
                        *out++ = (HMove)((uint16_t)from | TO88_CAP[to]);
                    }
                }
            }
        }
    }

    return (int)(out - moves);
}

#ifndef __m68k__
/* 68000-optimized tactical move generator: 0x80 offboard sentinel + 0x88-native HMove! */
int movegen_tactical(const Board *b, HMove *moves)
{
    HMove *out = moves;
    uint8_t us = b->side;
    uint8_t them_bit = (uint8_t)((us ^ 1u) << 3);
    const int8_t *sq = (const int8_t *)b->sq;
    int16_t i;

    /* 1. Pawns */
    {
        const uint8_t *pw = b->pwlist[us];
        int16_t pcnt = (int16_t)b->pwcount[us];
        int16_t fwd = (us == WHITE) ? 16 : -16;
        uint8_t promo_rank = (us == WHITE) ? 6u : 1u;
        int16_t ep = (int16_t)b->ep_sq;

        for (i = 0; i < pcnt; i++) {
            int16_t from = (int16_t)pw[i];
            uint8_t r = (uint8_t)(from >> 4);
            int16_t to = (int16_t)(from + fwd);
            int16_t c1, c2;
            int8_t cap;

            if (r == promo_rank && sq[to] == 0) {
                *out++ = (HMove)((uint16_t)from | TO88_Q[to] | MF_PROMO_Q);
            }

            c1 = (int16_t)(to - 1);
            cap = sq[c1];
            if (cap > 0) {
                if ((uint8_t)(cap & 8) == them_bit) {
                    *out++ = (r == promo_rank) ? (HMove)((uint16_t)from | TO88_Q[c1] | MF_PCAP_Q)
                                               : (HMove)((uint16_t)from | TO88_CAP[c1]);
                }
            } else if (cap == 0 && c1 == ep) {
                *out++ = (HMove)((uint16_t)from | TO88_Q[c1] | MF_EP);
            }

            c2 = (int16_t)(to + 1);
            cap = sq[c2];
            if (cap > 0) {
                if ((uint8_t)(cap & 8) == them_bit) {
                    *out++ = (r == promo_rank) ? (HMove)((uint16_t)from | TO88_Q[c2] | MF_PCAP_Q)
                                               : (HMove)((uint16_t)from | TO88_CAP[c2]);
                }
            } else if (cap == 0 && c2 == ep) {
                *out++ = (HMove)((uint16_t)from | TO88_Q[c2] | MF_EP);
            }
        }
    }

    /* 2. King captures */
    {
        int16_t from = (int16_t)b->nplist[us][0];
        int16_t d;
        for (d = 0; d < 8; d++) {
            int16_t to = (int16_t)(from + QUEEN_OFF[d]);
            int8_t cap = sq[to];
            if (cap > 0 && (uint8_t)(cap & 8) == them_bit) {
                *out++ = (HMove)((uint16_t)from | TO88_CAP[to]);
            }
        }
    }

    /* 3. Non-pawn captures (N, B, R, Q) — tight sentinel ray loop! */
    {
        const uint8_t *np = b->nplist[us];
        int16_t ncnt = (int16_t)b->npcount[us];
        for (i = 1; i < ncnt; i++) {
            int16_t from = (int16_t)np[i];
            uint8_t pt = PC_TYPE((uint8_t)sq[from]);

            if (pt == PT_KNIGHT) {
                int16_t d;
                for (d = 0; d < 8; d++) {
                    int16_t to = (int16_t)(from + KNIGHT_OFF[d]);
                    int8_t cap = sq[to];
                    if (cap > 0 && (uint8_t)(cap & 8) == them_bit) {
                        *out++ = (HMove)((uint16_t)from | TO88_CAP[to]);
                    }
                }
            } else {
                const int8_t *dirs;
                int16_t ndirs, d;
                if (pt == PT_BISHOP)    { dirs = BISHOP_OFF; ndirs = 4; }
                else if (pt == PT_ROOK) { dirs = ROOK_OFF;   ndirs = 4; }
                else                    { dirs = QUEEN_OFF;  ndirs = 8; }

                for (d = 0; d < ndirs; d++) {
                    int16_t step = (int16_t)dirs[d];
                    int16_t to = (int16_t)(from + step);
                    int8_t cap;
                    while ((cap = sq[to]) == 0) {
                        to = (int16_t)(to + step);
                    }
                    if (cap > 0 && (uint8_t)(cap & 8) == them_bit) {
                        *out++ = (HMove)((uint16_t)from | TO88_CAP[to]);
                    }
                }
            }
        }
    }

    return (int)(out - moves);
}
#endif

#ifndef __m68k__
/* Target-first delta-filtered tactical generator for QSearch when min_vic_pt >= PT_KNIGHT. */
int movegen_tactical_q(const Board *b, HMove *moves, int min_vic_pt)
{
    HMove *out = moves;
    uint8_t us, them;
    const int8_t *sq;
    int16_t i, j;

    if (min_vic_pt <= PT_PAWN) {
        return movegen_tactical(b, moves);
    }

    us   = b->side;
    them = (uint8_t)(us ^ 1u);
    sq   = (const int8_t *)b->sq;

    /* 1. Queen promotions */
    {
        const uint8_t *pw = b->pwlist[us];
        int16_t pcnt = (int16_t)b->pwcount[us];
        uint8_t promo_rank = (us == WHITE) ? 6u : 1u;
        int16_t fwd = (us == WHITE) ? 16 : -16;
        uint8_t them_bit = (uint8_t)(them << 3);

        for (i = 0; i < pcnt; i++) {
            int16_t from = (int16_t)pw[i];
            if ((uint8_t)(from >> 4) != promo_rank) continue;
            {
                int16_t to = (int16_t)(from + fwd);
                int16_t c1 = (int16_t)(to - 1);
                int16_t c2 = (int16_t)(to + 1);
                int8_t cap1 = sq[c1], cap2 = sq[c2];
                if (sq[to] == 0)
                    *out++ = (HMove)((uint16_t)from | TO88_Q[to] | MF_PROMO_Q);
                if (cap1 > 0 && (uint8_t)(cap1 & 8) == them_bit)
                    *out++ = (HMove)((uint16_t)from | TO88_Q[c1] | MF_PCAP_Q);
                if (cap2 > 0 && (uint8_t)(cap2 & 8) == them_bit)
                    *out++ = (HMove)((uint16_t)from | TO88_Q[c2] | MF_PCAP_Q);
            }
        }
    }

    /* 2. Target-first captures of valuable enemy non-pawns */
    {
        const uint8_t *enp = b->nplist[them];
        int16_t ecnt = (int16_t)b->npcount[them];
        const uint8_t *our_np = b->nplist[us];
        int16_t ocnt = (int16_t)b->npcount[us];
        int8_t own_pawn = (int8_t)MAKE_PC(us, PT_PAWN);
        uint8_t promo_rank = (us == WHITE) ? 6u : 1u;

        for (j = 1; j < ecnt; j++) {
            int16_t tsq = (int16_t)enp[j];
            uint8_t vpt = PC_TYPE((uint8_t)sq[tsq]);
            uint16_t cap_to;
            const uint8_t *atk_row;

            if (vpt < min_vic_pt) continue;
            cap_to = TO88_CAP[tsq];

            {
                int16_t p1 = (us == WHITE) ? (int16_t)(tsq - 17) : (int16_t)(tsq + 15);
                int16_t p2 = (us == WHITE) ? (int16_t)(tsq - 15) : (int16_t)(tsq + 17);
                if (sq[p1] == own_pawn && (uint8_t)(p1 >> 4) != promo_rank) {
                    *out++ = (HMove)((uint16_t)p1 | cap_to);
                }
                if (sq[p2] == own_pawn && (uint8_t)(p2 >> 4) != promo_rank) {
                    *out++ = (HMove)((uint16_t)p2 | cap_to);
                }
            }

            atk_row = DELTA_ATK + 128 - tsq;
            for (i = 0; i < ocnt; i++) {
                int16_t fsq = (int16_t)our_np[i];
                uint8_t mask = atk_row[fsq];
                if (mask) {
                    uint8_t pc = (uint8_t)sq[fsq];
                    if (mask & PC_ATK_BIT[pc]) {
                        uint8_t pt = PC_TYPE(pc);
                        if (IS_SLIDER(pt)) {
                            int16_t step = (int16_t)DELTA_STEP[128 + tsq - fsq];
                            int16_t cur = (int16_t)(fsq + step);
                            while (cur != tsq) {
                                if (sq[cur] != 0) goto q_blk;
                                cur = (int16_t)(cur + step);
                            }
                        }
                        *out++ = (HMove)((uint16_t)fsq | cap_to);
                    }
                }
            q_blk: ;
            }
        }
    }

    return (int)(out - moves);
}

#endif

/* The castling moves of the side to move, for movegen_quiet and the core. */
#ifdef __m68k__
__attribute__((optimize("Os")))
#endif
int gen_castles(const Board *b, HMove *moves)
{
    HMove *out = moves;
    const int8_t *sq = (const int8_t *)b->sq;
    uint8_t us = b->side;
    int16_t from = (int16_t)b->nplist[us][0];
    if (b->castle) {
        if (us == WHITE) {
            if ((b->castle & (CASTLE_WK | CASTLE_WQ)) && from == SQ_E1) {
                if ((b->castle & CASTLE_WK) &&
                    sq[SQ_F1] == 0 && sq[SQ_G1] == 0 &&
                    !is_square_attacked(b, SQ_E1, BLACK) &&
                    !is_square_attacked(b, SQ_F1, BLACK) &&
                    !is_square_attacked(b, SQ_G1, BLACK)) {
                    *out++ = MAKE_MOVE(SQ_E1, SQ_G1, MF_CASTLE_K);
                }
                if ((b->castle & CASTLE_WQ) &&
                    sq[SQ_D1] == 0 && sq[SQ_C1] == 0 && sq[SQ_B1] == 0 &&
                    !is_square_attacked(b, SQ_E1, BLACK) &&
                    !is_square_attacked(b, SQ_D1, BLACK) &&
                    !is_square_attacked(b, SQ_C1, BLACK)) {
                    *out++ = MAKE_MOVE(SQ_E1, SQ_C1, MF_CASTLE_Q);
                }
            }
        } else {
            if ((b->castle & (CASTLE_BK | CASTLE_BQ)) && from == SQ_E8) {
                if ((b->castle & CASTLE_BK) &&
                    sq[SQ_F8] == 0 && sq[SQ_G8] == 0 &&
                    !is_square_attacked(b, SQ_E8, WHITE) &&
                    !is_square_attacked(b, SQ_F8, WHITE) &&
                    !is_square_attacked(b, SQ_G8, WHITE)) {
                    *out++ = MAKE_MOVE(SQ_E8, SQ_G8, MF_CASTLE_K);
                }
                if ((b->castle & CASTLE_BQ) &&
                    sq[SQ_D8] == 0 && sq[SQ_C8] == 0 && sq[SQ_B8] == 0 &&
                    !is_square_attacked(b, SQ_E8, WHITE) &&
                    !is_square_attacked(b, SQ_D8, WHITE) &&
                    !is_square_attacked(b, SQ_C8, WHITE)) {
                    *out++ = MAKE_MOVE(SQ_E8, SQ_C8, MF_CASTLE_Q);
                }
            }
        }
    }
    return (int)(out - moves);
}

int movegen_quiet(const Board *b, HMove *moves)
{
    HMove *out = moves;
    uint8_t us = b->side;
    uint8_t them_bit = (uint8_t)((us ^ 1u) << 3);
    const int8_t *sq = (const int8_t *)b->sq;
    int16_t i;

    /* 1. Pawn quiet pushes + underpromotions */
    {
        const uint8_t *pw = b->pwlist[us];
        int16_t pcnt = (int16_t)b->pwcount[us];
        int16_t fwd = (us == WHITE) ? 16 : -16;
        uint8_t start_rank = (us == WHITE) ? 1u : 6u;
        uint8_t promo_rank = (us == WHITE) ? 6u : 1u;

        for (i = 0; i < pcnt; i++) {
            int16_t from = (int16_t)pw[i];
            uint8_t r = (uint8_t)(from >> 4);
            int16_t to = (int16_t)(from + fwd);

            if (sq[to] == 0) {
                uint16_t base = (uint16_t)((uint16_t)from | TO88_Q[to]);
                if (r == promo_rank) {
                    *out++ = (HMove)(base | MF_PROMO_R);
                    *out++ = (HMove)(base | MF_PROMO_B);
                    *out++ = (HMove)(base | MF_PROMO_N);
                } else {
                    *out++ = (HMove)base;
                    if (r == start_rank) {
                        int16_t to2 = (int16_t)(to + fwd);
                        if (sq[to2] == 0) {
                            *out++ = (HMove)((uint16_t)from | TO88_Q[to2] | MF_DBL_PAWN);
                        }
                    }
                }
            }
            if (r == promo_rank) {
                int16_t c1 = (int16_t)(to - 1);
                int16_t c2 = (int16_t)(to + 1);
                int8_t cap1 = sq[c1], cap2 = sq[c2];
                if (cap1 > 0 && (uint8_t)(cap1 & 8) == them_bit) {
                    uint16_t base = (uint16_t)((uint16_t)from | TO88_Q[c1]);
                    *out++ = (HMove)(base | MF_PCAP_R);
                    *out++ = (HMove)(base | MF_PCAP_B);
                    *out++ = (HMove)(base | MF_PCAP_N);
                }
                if (cap2 > 0 && (uint8_t)(cap2 & 8) == them_bit) {
                    uint16_t base = (uint16_t)((uint16_t)from | TO88_Q[c2]);
                    *out++ = (HMove)(base | MF_PCAP_R);
                    *out++ = (HMove)(base | MF_PCAP_B);
                    *out++ = (HMove)(base | MF_PCAP_N);
                }
            }
        }
    }

    /* 2. King quiet moves + Castling */
    {
        int16_t from = (int16_t)b->nplist[us][0];
        int16_t d;
#ifdef __m68k__
        {
            int16_t p20_y;
            const int8_t *p20_base;
            __asm__ volatile (
                "p20_0_%=_begin:\n\t"
                "lea (%[sq],%[x].w),%[base]\n\t"
                "tst.b -17(%[base])\n\t"
                "bne.s .Lskip%=0\n\t"
                "moveq #-17,%[y]\n\t"
                "add.w %[x],%[y]\n\t"
                "move.b %[y],(%[dst])+\n\t"
                "move.b %[x],(%[dst])+\n\t"
                ".Lskip%=0:\n\t"
                "tst.b -16(%[base])\n\t"
                "bne.s .Lskip%=1\n\t"
                "moveq #-16,%[y]\n\t"
                "add.w %[x],%[y]\n\t"
                "move.b %[y],(%[dst])+\n\t"
                "move.b %[x],(%[dst])+\n\t"
                ".Lskip%=1:\n\t"
                "tst.b -15(%[base])\n\t"
                "bne.s .Lskip%=2\n\t"
                "moveq #-15,%[y]\n\t"
                "add.w %[x],%[y]\n\t"
                "move.b %[y],(%[dst])+\n\t"
                "move.b %[x],(%[dst])+\n\t"
                ".Lskip%=2:\n\t"
                "tst.b -1(%[base])\n\t"
                "bne.s .Lskip%=3\n\t"
                "moveq #-1,%[y]\n\t"
                "add.w %[x],%[y]\n\t"
                "move.b %[y],(%[dst])+\n\t"
                "move.b %[x],(%[dst])+\n\t"
                ".Lskip%=3:\n\t"
                "tst.b 1(%[base])\n\t"
                "bne.s .Lskip%=4\n\t"
                "moveq #1,%[y]\n\t"
                "add.w %[x],%[y]\n\t"
                "move.b %[y],(%[dst])+\n\t"
                "move.b %[x],(%[dst])+\n\t"
                ".Lskip%=4:\n\t"
                "tst.b 15(%[base])\n\t"
                "bne.s .Lskip%=5\n\t"
                "moveq #15,%[y]\n\t"
                "add.w %[x],%[y]\n\t"
                "move.b %[y],(%[dst])+\n\t"
                "move.b %[x],(%[dst])+\n\t"
                ".Lskip%=5:\n\t"
                "tst.b 16(%[base])\n\t"
                "bne.s .Lskip%=6\n\t"
                "moveq #16,%[y]\n\t"
                "add.w %[x],%[y]\n\t"
                "move.b %[y],(%[dst])+\n\t"
                "move.b %[x],(%[dst])+\n\t"
                ".Lskip%=6:\n\t"
                "tst.b 17(%[base])\n\t"
                "bne.s .Lskip%=7\n\t"
                "moveq #17,%[y]\n\t"
                "add.w %[x],%[y]\n\t"
                "move.b %[y],(%[dst])+\n\t"
                "move.b %[x],(%[dst])+\n\t"
                ".Lskip%=7:\n\t"
                "p20_0_%=_end:\n\t"
                : [dst] "+&a"(out), [y] "=&d"(p20_y), [base] "=&a"(p20_base)
                : [x] "d"(from), [sq] "a"(sq)
                : "cc", "memory");
        }
#else
        for (d = 0; d < 8; d++) {
            int16_t to = (int16_t)(from + QUEEN_OFF[d]);
            if (sq[to] == 0) {
                *out++ = (HMove)((uint16_t)from | TO88_Q[to]);
            }
        }
#endif
        if (b->castle) out += gen_castles(b, out);
    }

    /* 3. Non-pawn quiet moves (N, B, R, Q) — ZERO 0x88 offboard tests! */
    {
        const uint8_t *np = b->nplist[us];
        int16_t ncnt = (int16_t)b->npcount[us];
        for (i = 1; i < ncnt; i++) {
            int16_t from = (int16_t)np[i];
            uint8_t pt = PC_TYPE((uint8_t)sq[from]);

            if (pt == PT_KNIGHT) {
                int16_t d;
#ifdef __m68k__
                {
                    int16_t p20_y;
                    const int8_t *p20_base;
                    __asm__ volatile (
                        "p20_1_%=_begin:\n\t"
                        "lea (%[sq],%[x].w),%[base]\n\t"
                        "tst.b -33(%[base])\n\t"
                        "bne.s .Lskip%=0\n\t"
                        "moveq #-33,%[y]\n\t"
                        "add.w %[x],%[y]\n\t"
                        "move.b %[y],(%[dst])+\n\t"
                        "move.b %[x],(%[dst])+\n\t"
                        ".Lskip%=0:\n\t"
                        "tst.b -31(%[base])\n\t"
                        "bne.s .Lskip%=1\n\t"
                        "moveq #-31,%[y]\n\t"
                        "add.w %[x],%[y]\n\t"
                        "move.b %[y],(%[dst])+\n\t"
                        "move.b %[x],(%[dst])+\n\t"
                        ".Lskip%=1:\n\t"
                        "tst.b -18(%[base])\n\t"
                        "bne.s .Lskip%=2\n\t"
                        "moveq #-18,%[y]\n\t"
                        "add.w %[x],%[y]\n\t"
                        "move.b %[y],(%[dst])+\n\t"
                        "move.b %[x],(%[dst])+\n\t"
                        ".Lskip%=2:\n\t"
                        "tst.b -14(%[base])\n\t"
                        "bne.s .Lskip%=3\n\t"
                        "moveq #-14,%[y]\n\t"
                        "add.w %[x],%[y]\n\t"
                        "move.b %[y],(%[dst])+\n\t"
                        "move.b %[x],(%[dst])+\n\t"
                        ".Lskip%=3:\n\t"
                        "tst.b 14(%[base])\n\t"
                        "bne.s .Lskip%=4\n\t"
                        "moveq #14,%[y]\n\t"
                        "add.w %[x],%[y]\n\t"
                        "move.b %[y],(%[dst])+\n\t"
                        "move.b %[x],(%[dst])+\n\t"
                        ".Lskip%=4:\n\t"
                        "tst.b 18(%[base])\n\t"
                        "bne.s .Lskip%=5\n\t"
                        "moveq #18,%[y]\n\t"
                        "add.w %[x],%[y]\n\t"
                        "move.b %[y],(%[dst])+\n\t"
                        "move.b %[x],(%[dst])+\n\t"
                        ".Lskip%=5:\n\t"
                        "tst.b 31(%[base])\n\t"
                        "bne.s .Lskip%=6\n\t"
                        "moveq #31,%[y]\n\t"
                        "add.w %[x],%[y]\n\t"
                        "move.b %[y],(%[dst])+\n\t"
                        "move.b %[x],(%[dst])+\n\t"
                        ".Lskip%=6:\n\t"
                        "tst.b 33(%[base])\n\t"
                        "bne.s .Lskip%=7\n\t"
                        "moveq #33,%[y]\n\t"
                        "add.w %[x],%[y]\n\t"
                        "move.b %[y],(%[dst])+\n\t"
                        "move.b %[x],(%[dst])+\n\t"
                        ".Lskip%=7:\n\t"
                        "p20_1_%=_end:\n\t"
                        : [dst] "+&a"(out), [y] "=&d"(p20_y), [base] "=&a"(p20_base)
                        : [x] "d"(from), [sq] "a"(sq)
                        : "cc", "memory");
                }
#else
                for (d = 0; d < 8; d++) {
                    int16_t to = (int16_t)(from + KNIGHT_OFF[d]);
                    if (sq[to] == 0) {
                        *out++ = (HMove)((uint16_t)from | TO88_Q[to]);
                    }
                }
#endif
            } else {
                const int8_t *dirs;
                int16_t ndirs, d;
                if (pt == PT_BISHOP)    { dirs = BISHOP_OFF; ndirs = 4; }
                else if (pt == PT_ROOK) { dirs = ROOK_OFF;   ndirs = 4; }
                else                    { dirs = QUEEN_OFF;  ndirs = 8; }

#ifdef __m68k__
                {
                    int16_t p20_y;
                    int16_t p20_step;
                    const int8_t *p20_dirs = dirs;
                    int16_t p20_n = ndirs-1;
                    __asm__ volatile (
                        "p20_2_%=_begin:\n\t"
                        ".Ldir%=:\n\t"
                        "move.b (%[dirs])+,%[step]\n\t"
                        "ext.w %[step]\n\t"
                        "move.w %[x],%[y]\n\t"
                        ".Ltest%=:\n\t"
                        "add.w %[step],%[y]\n\t"
                        "tst.b (%[sq],%[y].w)\n\t"
                        "bne.s .Lnext%=\n\t"
                        ".Lhit%=:\n\t"
                        "move.b %[y],(%[dst])+\n\t"
                        "move.b %[x],(%[dst])+\n\t"
                        "add.w %[step],%[y]\n\t"
                        "tst.b (%[sq],%[y].w)\n\t"
                        "beq.s .Lhit%=\n\t"
                        ".Lnext%=:\n\t"
                        "dbra %[n],.Ldir%=\n\t"
                        "p20_2_%=_end:\n\t"
                        : [dst] "+&a"(out), [y] "=&d"(p20_y), [step] "=&d"(p20_step), [dirs] "+&a"(p20_dirs), [n] "+&d"(p20_n)
                        : [x] "d"(from), [sq] "a"(sq)
                        : "cc", "memory");
                }
#else
                for (d = 0; d < ndirs; d++) {
                    int16_t step = (int16_t)dirs[d];
                    int16_t to = (int16_t)(from + step);
                    while (sq[to] == 0) {
                        *out++ = (HMove)((uint16_t)from | TO88_Q[to]);
                        to = (int16_t)(to + step);
                    }
                }
#endif
            }
        }
    }

    return (int)(out - moves);
}

int movegen_legal(Board *b, HMove *moves)
{
    HMove pseudo[MAX_MOVES];
    int n = movegen_all(b, pseudo);
    int out = 0, i;
    int chk = in_check(b, b->side);
    Undo u;

    for (i = 0; i < n; i++) {
        if (make_move_fast(b, pseudo[i], &u, chk)) {
            moves[out++] = pseudo[i];
            unmake_move(b, &u);
        }
    }
    return out;
}

#ifdef __m68k__
__attribute__((optimize("Os")))
#endif
uint64_t perft(Board *b, int depth)
{
    HMove moves[MAX_MOVES];
    int n, i, chk;
    uint64_t nodes = 0;
    Undo u;

    if (depth == 0) return 1;
    chk = in_check(b, b->side);
    n = movegen_all(b, moves);
    if (depth == 1) {
        for (i = 0; i < n; i++) {
            if (make_move_fast(b, moves[i], &u, chk)) {
                nodes++;
                unmake_move(b, &u);
            }
        }
        return nodes;
    }

    for (i = 0; i < n; i++) {
        if (make_move_fast(b, moves[i], &u, chk)) {
            nodes += perft(b, depth - 1);
            unmake_move(b, &u);
        }
    }
    return nodes;
}
