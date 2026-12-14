#include "movegen.h"

static const int8_t KNIGHT_OFF[8] = { -33, -31, -18, -14, 14, 18, 31, 33 };
static const int8_t BISHOP_OFF[4] = { -17, -15,  15,  17 };
static const int8_t ROOK_OFF[4]   = { -16,  -1,   1,  16 };
static const int8_t QUEEN_OFF[8]  = { -17, -16, -15,  -1,  1, 15, 16, 17 };

static inline HMove *emit_promos(HMove *out, uint8_t f64, uint8_t t64, int is_cap)
{
    if (is_cap) {
        *out++ = MAKE_MOVE(f64, t64, MF_PCAP_Q);
        *out++ = MAKE_MOVE(f64, t64, MF_PCAP_R);
        *out++ = MAKE_MOVE(f64, t64, MF_PCAP_B);
        *out++ = MAKE_MOVE(f64, t64, MF_PCAP_N);
    } else {
        *out++ = MAKE_MOVE(f64, t64, MF_PROMO_Q);
        *out++ = MAKE_MOVE(f64, t64, MF_PROMO_R);
        *out++ = MAKE_MOVE(f64, t64, MF_PROMO_B);
        *out++ = MAKE_MOVE(f64, t64, MF_PROMO_N);
    }
    return out;
}

int movegen_all(const Board *b, HMove *moves)
{
    HMove *out = moves;
    uint8_t us = b->side;
    uint8_t them = (uint8_t)(us ^ 1u);
    const uint8_t *sq = b->sq;
    int16_t i;

    /* 1. Pawns (dedicated tight loop, no branch on piece type) */
    {
        const uint8_t *pw = b->pwlist[us];
        int16_t pcnt = (int16_t)b->pwcount[us];
        int8_t fwd = (us == WHITE) ? 16 : -16;
        uint8_t start_rank = (us == WHITE) ? 1u : 6u;
        uint8_t promo_rank = (us == WHITE) ? 6u : 1u;
        uint8_t ep = b->ep_sq;

        for (i = 0; i < pcnt; i++) {
            uint8_t from = pw[i];
            uint8_t f64 = SQ64_TBL[from];
            uint8_t r = SQ_RANK(from);
            uint8_t to = (uint8_t)(from + fwd);
            uint8_t c1, c2;

            if (sq[to] == PC_EMPTY) {
                uint8_t t64 = SQ64_TBL[to];
                if (r == promo_rank) {
                    out = emit_promos(out, f64, t64, 0);
                } else {
                    *out++ = MAKE_MOVE(f64, t64, MF_QUIET);
                    if (r == start_rank) {
                        uint8_t to2 = (uint8_t)(to + fwd);
                        if (sq[to2] == PC_EMPTY) {
                            *out++ = MAKE_MOVE(f64, SQ64_TBL[to2], MF_DBL_PAWN);
                        }
                    }
                }
            }

            c1 = (uint8_t)(to - 1);
            if (!SQ_OFFBOARD(c1)) {
                uint8_t cap = sq[c1];
                if (cap != PC_EMPTY && PC_COLOR(cap) == them) {
                    uint8_t t64 = SQ64_TBL[c1];
                    if (r == promo_rank) out = emit_promos(out, f64, t64, 1);
                    else *out++ = MAKE_MOVE(f64, t64, MF_CAPTURE);
                } else if (c1 == ep) {
                    *out++ = MAKE_MOVE(f64, SQ64_TBL[c1], MF_EP);
                }
            }
            c2 = (uint8_t)(to + 1);
            if (!SQ_OFFBOARD(c2)) {
                uint8_t cap = sq[c2];
                if (cap != PC_EMPTY && PC_COLOR(cap) == them) {
                    uint8_t t64 = SQ64_TBL[c2];
                    if (r == promo_rank) out = emit_promos(out, f64, t64, 1);
                    else *out++ = MAKE_MOVE(f64, t64, MF_CAPTURE);
                } else if (c2 == ep) {
                    *out++ = MAKE_MOVE(f64, SQ64_TBL[c2], MF_EP);
                }
            }
        }
    }

    /* 2. King (always nplist[us][0]) + Castling */
    {
        uint8_t from = b->nplist[us][0];
        uint8_t f64 = SQ64_TBL[from];
        int16_t d;
        for (d = 0; d < 8; d++) {
            uint8_t to = (uint8_t)(from + QUEEN_OFF[d]);
            if (SQ_OFFBOARD(to)) continue;
            {
                uint8_t cap = sq[to];
                if (cap == PC_EMPTY) {
                    *out++ = MAKE_MOVE(f64, SQ64_TBL[to], MF_QUIET);
                } else if (PC_COLOR(cap) == them) {
                    *out++ = MAKE_MOVE(f64, SQ64_TBL[to], MF_CAPTURE);
                }
            }
        }

        if (b->castle) {
            if (us == WHITE) {
                if ((b->castle & (CASTLE_WK | CASTLE_WQ)) && from == SQ_E1) {
                    if ((b->castle & CASTLE_WK) &&
                        sq[SQ_F1] == PC_EMPTY && sq[SQ_G1] == PC_EMPTY &&
                        !is_square_attacked(b, SQ_E1, BLACK) &&
                        !is_square_attacked(b, SQ_F1, BLACK) &&
                        !is_square_attacked(b, SQ_G1, BLACK)) {
                        *out++ = MAKE_MOVE(SQ64_TBL[SQ_E1], SQ64_TBL[SQ_G1], MF_CASTLE_K);
                    }
                    if ((b->castle & CASTLE_WQ) &&
                        sq[SQ_D1] == PC_EMPTY && sq[SQ_C1] == PC_EMPTY && sq[SQ_B1] == PC_EMPTY &&
                        !is_square_attacked(b, SQ_E1, BLACK) &&
                        !is_square_attacked(b, SQ_D1, BLACK) &&
                        !is_square_attacked(b, SQ_C1, BLACK)) {
                        *out++ = MAKE_MOVE(SQ64_TBL[SQ_E1], SQ64_TBL[SQ_C1], MF_CASTLE_Q);
                    }
                }
            } else {
                if ((b->castle & (CASTLE_BK | CASTLE_BQ)) && from == SQ_E8) {
                    if ((b->castle & CASTLE_BK) &&
                        sq[SQ_F8] == PC_EMPTY && sq[SQ_G8] == PC_EMPTY &&
                        !is_square_attacked(b, SQ_E8, WHITE) &&
                        !is_square_attacked(b, SQ_F8, WHITE) &&
                        !is_square_attacked(b, SQ_G8, WHITE)) {
                        *out++ = MAKE_MOVE(SQ64_TBL[SQ_E8], SQ64_TBL[SQ_G8], MF_CASTLE_K);
                    }
                    if ((b->castle & CASTLE_BQ) &&
                        sq[SQ_D8] == PC_EMPTY && sq[SQ_C8] == PC_EMPTY && sq[SQ_B8] == PC_EMPTY &&
                        !is_square_attacked(b, SQ_E8, WHITE) &&
                        !is_square_attacked(b, SQ_D8, WHITE) &&
                        !is_square_attacked(b, SQ_C8, WHITE)) {
                        *out++ = MAKE_MOVE(SQ64_TBL[SQ_E8], SQ64_TBL[SQ_C8], MF_CASTLE_Q);
                    }
                }
            }
        }
    }

    /* 3. Other non-pawns (N, B, R, Q at nplist[us][1..npcount-1]) */
    {
        const uint8_t *np = b->nplist[us];
        int16_t ncnt = (int16_t)b->npcount[us];
        for (i = 1; i < ncnt; i++) {
            uint8_t from = np[i];
            uint8_t f64 = SQ64_TBL[from];
            uint8_t pt = PC_TYPE(sq[from]);

            if (pt == PT_KNIGHT) {
                int16_t d;
                for (d = 0; d < 8; d++) {
                    uint8_t to = (uint8_t)(from + KNIGHT_OFF[d]);
                    if (SQ_OFFBOARD(to)) continue;
                    {
                        uint8_t cap = sq[to];
                        if (cap == PC_EMPTY) {
                            *out++ = MAKE_MOVE(f64, SQ64_TBL[to], MF_QUIET);
                        } else if (PC_COLOR(cap) == them) {
                            *out++ = MAKE_MOVE(f64, SQ64_TBL[to], MF_CAPTURE);
                        }
                    }
                }
            } else {
                const int8_t *dirs;
                int16_t ndirs, d;
                if (pt == PT_BISHOP)    { dirs = BISHOP_OFF; ndirs = 4; }
                else if (pt == PT_ROOK) { dirs = ROOK_OFF;   ndirs = 4; }
                else                    { dirs = QUEEN_OFF;  ndirs = 8; }

                for (d = 0; d < ndirs; d++) {
                    int8_t step = dirs[d];
                    uint8_t to = (uint8_t)(from + step);
                    while (!SQ_OFFBOARD(to)) {
                        uint8_t cap = sq[to];
                        if (cap == PC_EMPTY) {
                            *out++ = MAKE_MOVE(f64, SQ64_TBL[to], MF_QUIET);
                        } else {
                            if (PC_COLOR(cap) == them) {
                                *out++ = MAKE_MOVE(f64, SQ64_TBL[to], MF_CAPTURE);
                            }
                            break;
                        }
                        to = (uint8_t)(to + step);
                    }
                }
            }
        }
    }

    return (int)(out - moves);
}

/* Pre-shifted capture destination table: (SQ64_TBL[sq88] << 6) | (MF_CAPTURE << 12) */
static const uint16_t TO64_CAP[128] = {
    0x4000,0x4040,0x4080,0x40C0,0x4100,0x4140,0x4180,0x41C0, 0,0,0,0,0,0,0,0,
    0x4200,0x4240,0x4280,0x42C0,0x4300,0x4340,0x4380,0x43C0, 0,0,0,0,0,0,0,0,
    0x4400,0x4440,0x4480,0x44C0,0x4500,0x4540,0x4580,0x45C0, 0,0,0,0,0,0,0,0,
    0x4600,0x4640,0x4680,0x46C0,0x4700,0x4740,0x4780,0x47C0, 0,0,0,0,0,0,0,0,
    0x4800,0x4840,0x4880,0x48C0,0x4900,0x4940,0x4980,0x49C0, 0,0,0,0,0,0,0,0,
    0x4A00,0x4A40,0x4A80,0x4AC0,0x4B00,0x4B40,0x4B80,0x4BC0, 0,0,0,0,0,0,0,0,
    0x4C00,0x4C40,0x4C80,0x4CC0,0x4D00,0x4D40,0x4D80,0x4DC0, 0,0,0,0,0,0,0,0,
    0x4E00,0x4E40,0x4E80,0x4EC0,0x4F00,0x4F40,0x4F80,0x4FC0, 0,0,0,0,0,0,0,0
};

/* 68000-optimized tactical move generator: int16_t indexing + TO64_CAP LUT (zero shifts/zext!) */
int movegen_tactical(const Board *b, HMove *moves)
{
    HMove *out = moves;
    uint8_t us = b->side;
    uint8_t them_bit = (uint8_t)((us ^ 1u) << 3);
    const uint8_t *sq = b->sq;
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
            uint16_t f64 = SQ64_TBL[from];
            uint8_t r = (uint8_t)(from >> 4);
            int16_t to = (int16_t)(from + fwd);
            int16_t c1, c2;

            if (r == promo_rank && sq[to] == PC_EMPTY) {
                *out++ = MAKE_MOVE(f64, SQ64_TBL[to], MF_PROMO_Q);
            }

            c1 = (int16_t)(to - 1);
            if (!(c1 & 0x88)) {
                uint8_t cap = sq[c1];
                if (cap != PC_EMPTY) {
                    if ((cap & 8u) == them_bit) {
                        *out++ = (r == promo_rank) ? MAKE_MOVE(f64, SQ64_TBL[c1], MF_PCAP_Q)
                                                   : (HMove)(f64 | TO64_CAP[c1]);
                    }
                } else if (c1 == ep) {
                    *out++ = MAKE_MOVE(f64, SQ64_TBL[c1], MF_EP);
                }
            }
            c2 = (int16_t)(to + 1);
            if (!(c2 & 0x88)) {
                uint8_t cap = sq[c2];
                if (cap != PC_EMPTY) {
                    if ((cap & 8u) == them_bit) {
                        *out++ = (r == promo_rank) ? MAKE_MOVE(f64, SQ64_TBL[c2], MF_PCAP_Q)
                                                   : (HMove)(f64 | TO64_CAP[c2]);
                    }
                } else if (c2 == ep) {
                    *out++ = MAKE_MOVE(f64, SQ64_TBL[c2], MF_EP);
                }
            }
        }
    }

    /* 2. King captures */
    {
        int16_t from = (int16_t)b->nplist[us][0];
        uint16_t f64 = SQ64_TBL[from];
        int16_t d;
        for (d = 0; d < 8; d++) {
            int16_t to = (int16_t)(from + QUEEN_OFF[d]);
            if (!(to & 0x88)) {
                uint8_t cap = sq[to];
                if (cap != PC_EMPTY && (cap & 8u) == them_bit) {
                    *out++ = (HMove)(f64 | TO64_CAP[to]);
                }
            }
        }
    }

    /* 3. Other non-pawn captures (N, B, R, Q) */
    {
        const uint8_t *np = b->nplist[us];
        int16_t ncnt = (int16_t)b->npcount[us];
        for (i = 1; i < ncnt; i++) {
            int16_t from = (int16_t)np[i];
            uint16_t f64 = SQ64_TBL[from];
            uint8_t pt = PC_TYPE(sq[from]);

            if (pt == PT_KNIGHT) {
                int16_t d;
                for (d = 0; d < 8; d++) {
                    int16_t to = (int16_t)(from + KNIGHT_OFF[d]);
                    if (!(to & 0x88)) {
                        uint8_t cap = sq[to];
                        if (cap != PC_EMPTY && (cap & 8u) == them_bit) {
                            *out++ = (HMove)(f64 | TO64_CAP[to]);
                        }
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
                    while (!(to & 0x88)) {
                        uint8_t cap = sq[to];
                        if (cap != PC_EMPTY) {
                            if ((cap & 8u) == them_bit) {
                                *out++ = (HMove)(f64 | TO64_CAP[to]);
                            }
                            break;
                        }
                        to = (int16_t)(to + step);
                    }
                }
            }
        }
    }

    return (int)(out - moves);
}

/* Target-first delta-filtered tactical generator for QSearch when min_vic_pt >= PT_KNIGHT.
 * Scans only the 0..5 valuable enemy non-pawns via DELTA_ATK instead of walking all 24 slider rays! */
int movegen_tactical_q(const Board *b, HMove *moves, uint8_t min_vic_pt)
{
    HMove *out = moves;
    uint8_t us, them;
    const uint8_t *sq;
    int16_t i, j;

    if (min_vic_pt <= PT_PAWN) {
        return movegen_tactical(b, moves);
    }

    us   = b->side;
    them = (uint8_t)(us ^ 1u);
    sq   = b->sq;

    /* 1. Queen promotions (always high value!) */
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
                uint16_t f64 = SQ64_TBL[from];
                int16_t to = (int16_t)(from + fwd);
                int16_t c1 = (int16_t)(to - 1);
                int16_t c2 = (int16_t)(to + 1);
                if (sq[to] == PC_EMPTY) *out++ = MAKE_MOVE(f64, SQ64_TBL[to], MF_PROMO_Q);
                if (!(c1 & 0x88) && sq[c1] != PC_EMPTY && (sq[c1] & 8u) == them_bit)
                    *out++ = MAKE_MOVE(f64, SQ64_TBL[c1], MF_PCAP_Q);
                if (!(c2 & 0x88) && sq[c2] != PC_EMPTY && (sq[c2] & 8u) == them_bit)
                    *out++ = MAKE_MOVE(f64, SQ64_TBL[c2], MF_PCAP_Q);
            }
        }
    }

    /* 2. Target-first captures of valuable enemy non-pawns (nplist[them][1..npcount-1]) */
    {
        const uint8_t *enp = b->nplist[them];
        int16_t ecnt = (int16_t)b->npcount[them];
        const uint8_t *our_np = b->nplist[us];
        int16_t ocnt = (int16_t)b->npcount[us];
        uint8_t own_pawn = MAKE_PC(us, PT_PAWN);
        uint8_t promo_rank = (us == WHITE) ? 6u : 1u;

        for (j = 1; j < ecnt; j++) {
            int16_t tsq = (int16_t)enp[j];
            uint8_t vpt = PC_TYPE(sq[tsq]);
            uint16_t cap_to;
            const uint8_t *atk_row;

            if (vpt < min_vic_pt) continue;
            cap_to = TO64_CAP[tsq];

            /* Pawn captures onto tsq (2 byte checks! Skip promo rank since already emitted above) */
            {
                int16_t p1 = (us == WHITE) ? (int16_t)(tsq - 17) : (int16_t)(tsq + 15);
                int16_t p2 = (us == WHITE) ? (int16_t)(tsq - 15) : (int16_t)(tsq + 17);
                if (!(p1 & 0x88) && sq[p1] == own_pawn && (uint8_t)(p1 >> 4) != promo_rank) {
                    *out++ = (HMove)(SQ64_TBL[p1] | cap_to);
                }
                if (!(p2 & 0x88) && sq[p2] == own_pawn && (uint8_t)(p2 >> 4) != promo_rank) {
                    *out++ = (HMove)(SQ64_TBL[p2] | cap_to);
                }
            }

            /* Non-pawn captures onto tsq via DELTA_ATK LUT */
            atk_row = DELTA_ATK + 128 - tsq;
            for (i = 0; i < ocnt; i++) {
                int16_t fsq = (int16_t)our_np[i];
                uint8_t mask = atk_row[fsq];
                if (mask) {
                    uint8_t pc = sq[fsq];
                    if (mask & PC_ATK_BIT[pc]) {
                        uint8_t pt = PC_TYPE(pc);
                        if (IS_SLIDER(pt)) {
                            int16_t step = (int16_t)DELTA_STEP[128 + tsq - fsq];
                            int16_t cur = (int16_t)(fsq + step);
                            while (cur != tsq) {
                                if (sq[cur] != PC_EMPTY) goto q_blk;
                                cur = (int16_t)(cur + step);
                            }
                        }
                        *out++ = (HMove)(SQ64_TBL[fsq] | cap_to);
                    }
                }
            q_blk: ;
            }
        }
    }

    return (int)(out - moves);
}

int movegen_quiet(const Board *b, HMove *moves)
{
    HMove *out = moves;
    uint8_t us = b->side;
    uint8_t them = (uint8_t)(us ^ 1u);
    const uint8_t *sq = b->sq;
    int16_t i;

    /* 1. Pawn quiet pushes (+ underpromotions so legal set is complete!) */
    {
        const uint8_t *pw = b->pwlist[us];
        int16_t pcnt = (int16_t)b->pwcount[us];
        int8_t fwd = (us == WHITE) ? 16 : -16;
        uint8_t start_rank = (us == WHITE) ? 1u : 6u;
        uint8_t promo_rank = (us == WHITE) ? 6u : 1u;

        for (i = 0; i < pcnt; i++) {
            uint8_t from = pw[i];
            uint8_t f64 = SQ64_TBL[from];
            uint8_t r = SQ_RANK(from);
            uint8_t to = (uint8_t)(from + fwd);

            if (sq[to] == PC_EMPTY) {
                uint8_t t64 = SQ64_TBL[to];
                if (r == promo_rank) {
                    /* Queen push promo was emitted by movegen_tactical; emit R/B/N here */
                    *out++ = MAKE_MOVE(f64, t64, MF_PROMO_R);
                    *out++ = MAKE_MOVE(f64, t64, MF_PROMO_B);
                    *out++ = MAKE_MOVE(f64, t64, MF_PROMO_N);
                } else {
                    *out++ = MAKE_MOVE(f64, t64, MF_QUIET);
                    if (r == start_rank) {
                        uint8_t to2 = (uint8_t)(to + fwd);
                        if (sq[to2] == PC_EMPTY) {
                            *out++ = MAKE_MOVE(f64, SQ64_TBL[to2], MF_DBL_PAWN);
                        }
                    }
                }
            }
            /* Underpromotion captures (rare) */
            if (r == promo_rank) {
                uint8_t c1 = (uint8_t)(to - 1);
                uint8_t c2 = (uint8_t)(to + 1);
                if (!SQ_OFFBOARD(c1) && sq[c1] != PC_EMPTY && PC_COLOR(sq[c1]) == them) {
                    uint8_t t64 = SQ64_TBL[c1];
                    *out++ = MAKE_MOVE(f64, t64, MF_PCAP_R);
                    *out++ = MAKE_MOVE(f64, t64, MF_PCAP_B);
                    *out++ = MAKE_MOVE(f64, t64, MF_PCAP_N);
                }
                if (!SQ_OFFBOARD(c2) && sq[c2] != PC_EMPTY && PC_COLOR(sq[c2]) == them) {
                    uint8_t t64 = SQ64_TBL[c2];
                    *out++ = MAKE_MOVE(f64, t64, MF_PCAP_R);
                    *out++ = MAKE_MOVE(f64, t64, MF_PCAP_B);
                    *out++ = MAKE_MOVE(f64, t64, MF_PCAP_N);
                }
            }
        }
    }

    /* 2. King quiet moves + Castling */
    {
        uint8_t from = b->nplist[us][0];
        uint8_t f64 = SQ64_TBL[from];
        int16_t d;
        for (d = 0; d < 8; d++) {
            uint8_t to = (uint8_t)(from + QUEEN_OFF[d]);
            if (!SQ_OFFBOARD(to) && sq[to] == PC_EMPTY) {
                *out++ = MAKE_MOVE(f64, SQ64_TBL[to], MF_QUIET);
            }
        }
        if (b->castle) {
            if (us == WHITE) {
                if ((b->castle & (CASTLE_WK | CASTLE_WQ)) && from == SQ_E1) {
                    if ((b->castle & CASTLE_WK) &&
                        sq[SQ_F1] == PC_EMPTY && sq[SQ_G1] == PC_EMPTY &&
                        !is_square_attacked(b, SQ_E1, BLACK) &&
                        !is_square_attacked(b, SQ_F1, BLACK) &&
                        !is_square_attacked(b, SQ_G1, BLACK)) {
                        *out++ = MAKE_MOVE(SQ64_TBL[SQ_E1], SQ64_TBL[SQ_G1], MF_CASTLE_K);
                    }
                    if ((b->castle & CASTLE_WQ) &&
                        sq[SQ_D1] == PC_EMPTY && sq[SQ_C1] == PC_EMPTY && sq[SQ_B1] == PC_EMPTY &&
                        !is_square_attacked(b, SQ_E1, BLACK) &&
                        !is_square_attacked(b, SQ_D1, BLACK) &&
                        !is_square_attacked(b, SQ_C1, BLACK)) {
                        *out++ = MAKE_MOVE(SQ64_TBL[SQ_E1], SQ64_TBL[SQ_C1], MF_CASTLE_Q);
                    }
                }
            } else {
                if ((b->castle & (CASTLE_BK | CASTLE_BQ)) && from == SQ_E8) {
                    if ((b->castle & CASTLE_BK) &&
                        sq[SQ_F8] == PC_EMPTY && sq[SQ_G8] == PC_EMPTY &&
                        !is_square_attacked(b, SQ_E8, WHITE) &&
                        !is_square_attacked(b, SQ_F8, WHITE) &&
                        !is_square_attacked(b, SQ_G8, WHITE)) {
                        *out++ = MAKE_MOVE(SQ64_TBL[SQ_E8], SQ64_TBL[SQ_G8], MF_CASTLE_K);
                    }
                    if ((b->castle & CASTLE_BQ) &&
                        sq[SQ_D8] == PC_EMPTY && sq[SQ_C8] == PC_EMPTY && sq[SQ_B8] == PC_EMPTY &&
                        !is_square_attacked(b, SQ_E8, WHITE) &&
                        !is_square_attacked(b, SQ_D8, WHITE) &&
                        !is_square_attacked(b, SQ_C8, WHITE)) {
                        *out++ = MAKE_MOVE(SQ64_TBL[SQ_E8], SQ64_TBL[SQ_C8], MF_CASTLE_Q);
                    }
                }
            }
        }
    }

    /* 3. Non-pawn quiet moves (N, B, R, Q) */
    {
        const uint8_t *np = b->nplist[us];
        int16_t ncnt = (int16_t)b->npcount[us];
        for (i = 1; i < ncnt; i++) {
            uint8_t from = np[i];
            uint8_t f64 = SQ64_TBL[from];
            uint8_t pt = PC_TYPE(sq[from]);

            if (pt == PT_KNIGHT) {
                int16_t d;
                for (d = 0; d < 8; d++) {
                    uint8_t to = (uint8_t)(from + KNIGHT_OFF[d]);
                    if (!SQ_OFFBOARD(to) && sq[to] == PC_EMPTY) {
                        *out++ = MAKE_MOVE(f64, SQ64_TBL[to], MF_QUIET);
                    }
                }
            } else {
                const int8_t *dirs;
                int16_t ndirs, d;
                if (pt == PT_BISHOP)    { dirs = BISHOP_OFF; ndirs = 4; }
                else if (pt == PT_ROOK) { dirs = ROOK_OFF;   ndirs = 4; }
                else                    { dirs = QUEEN_OFF;  ndirs = 8; }

                for (d = 0; d < ndirs; d++) {
                    int8_t step = dirs[d];
                    uint8_t to = (uint8_t)(from + step);
                    while (!SQ_OFFBOARD(to)) {
                        if (sq[to] != PC_EMPTY) break;
                        *out++ = MAKE_MOVE(f64, SQ64_TBL[to], MF_QUIET);
                        to = (uint8_t)(to + step);
                    }
                }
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
