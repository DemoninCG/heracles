#ifndef HERACLES_TYPES_H
#define HERACLES_TYPES_H

#include <stdint.h>
#include <stddef.h>

/* ---- Colors ---- */
enum { WHITE = 0, BLACK = 1 };

/* ---- Piece types (1..6) ---- */
enum {
    PT_NONE   = 0,
    PT_PAWN   = 1,
    PT_KNIGHT = 2,
    PT_BISHOP = 3,
    PT_ROOK   = 4,
    PT_QUEEN  = 5,
    PT_KING   = 6
};

/* ---- Encoded pieces (bit 3 = color: 0 White, 8 Black; bits 0..2 = piece type; 0x80 = offboard sentinel) ---- */
enum {
    PC_EMPTY    = 0,
    WP = 1, WN = 2, WB = 3, WR = 4, WQ = 5, WK = 6,
    BP = 9, BN = 10, BB = 11, BR = 12, BQ = 13, BK = 14,
    PC_OFFBOARD = 0x80
};

#define PC_COLOR(p)      ((uint8_t)((p) >> 3))
#define PC_TYPE(p)       ((uint8_t)((p) & 7u))
#define MAKE_PC(c, pt)   ((uint8_t)(((c) << 3) | (pt)))
#define IS_SLIDER(pt)    ((pt) >= PT_BISHOP && (pt) <= PT_QUEEN)

/* ---- 0x88 Square helpers (rank 0 = rank 1, rank 7 = rank 8) ---- */
#define SQ_NONE          0x80u
#define SQ_OFFBOARD(sq)  ((sq) & 0x88u)
#define SQ_RANK(sq)      ((uint8_t)((sq) >> 4))
#define SQ_FILE(sq)      ((uint8_t)((sq) & 7u))
#define MAKE_SQ(f, r)    ((uint8_t)(((r) << 4) | (f)))
#define SQ_TO_64(sq)     ((uint8_t)((((sq) & 0x70u) >> 1) | ((sq) & 7u)))
#define SQ_FROM_64(s64)  ((uint8_t)((((s64) & 0x38u) << 1) | ((s64) & 7u)))
#define REL_RANK(c, sq)  ((c) == WHITE ? SQ_RANK(sq) : (uint8_t)(7u - SQ_RANK(sq)))

/* Common 0x88 squares */
enum {
    SQ_A1 = 0x00, SQ_B1 = 0x01, SQ_C1 = 0x02, SQ_D1 = 0x03,
    SQ_E1 = 0x04, SQ_F1 = 0x05, SQ_G1 = 0x06, SQ_H1 = 0x07,
    SQ_A8 = 0x70, SQ_B8 = 0x71, SQ_C8 = 0x72, SQ_D8 = 0x73,
    SQ_E8 = 0x74, SQ_F8 = 0x75, SQ_G8 = 0x76, SQ_H8 = 0x77
};

/* ---- Castling rights ---- */
enum {
    CASTLE_WK = 1,
    CASTLE_WQ = 2,
    CASTLE_BK = 4,
    CASTLE_BQ = 8
};

/* ---- Compact 16-bit 0x88-native move encoding ----
 * A 0x88 square has bits 3 and 7 always 0 (mask 0x77).
 * We pack from88 in bits 0..2,4..6 and to88 in bits 8..10,12..14,
 * using the 4 always-zero bits (3, 7, 11, 15) for flags:
 *   bit 15 (0x8000): CAPTURE  -> (int16_t)(m) < 0 (4-cycle TST.W/BMI on 68000!)
 *   bit  7 (0x0080): PROMO    -> (int8_t)(m) < 0  (4-cycle TST.B/BMI on 68000!)
 *   bits 11 & 3 (0x0808): 2-bit subtype (castle K/Q, dbl pawn, EP, promo N/B/R/Q)
 */
typedef uint16_t HMove;

enum {
    MV_NONE       = 0x0000u,
    MF_QUIET      = 0x0000u,
    MF_DBL_PAWN   = 0x0008u,
    MF_CASTLE_K   = 0x0800u,
    MF_CASTLE_Q   = 0x0808u,
    MF_CAPTURE    = 0x8000u,
    MF_EP         = 0x8008u,
    MF_PROMO_N    = 0x0080u,
    MF_PROMO_B    = 0x0088u,
    MF_PROMO_R    = 0x0880u,
    MF_PROMO_Q    = 0x0888u,
    MF_PCAP_N     = 0x8080u,
    MF_PCAP_B     = 0x8088u,
    MF_PCAP_R     = 0x8880u,
    MF_PCAP_Q     = 0x8888u
};

#define MAKE_MOVE(f88, t88, fl) ((HMove)(((uint16_t)(t88) << 8) | (uint16_t)(f88) | (uint16_t)(fl)))
#define MV_FROM88(m)            ((uint8_t)((m) & 0x77u))
#define MV_TO88(m)              ((uint8_t)(((m) >> 8) & 0x77u))
#define MV_FLAGS(m)             ((uint16_t)((m) & 0x8888u))
#define MV_IS_CAP(m)            (((int16_t)(m)) < 0)
#define MV_IS_PROMO(m)          (((m) & 0x0080u) != 0)
#define MV_IS_TACTICAL(m)       (((m) & 0x8080u) != 0)
#define MV_PROMO_PT(m)          ((uint8_t)(PT_KNIGHT + ((((m) >> 10) & 2u) | (((m) >> 3) & 1u))))

#define MV_FROM64(m)            (SQ64_TBL[MV_FROM88(m)])
#define MV_TO64(m)              (SQ64_TBL[MV_TO88(m)])

/* ---- Scores & SWAR packed (mg, eg) score ---- */
typedef int16_t Score;
typedef int32_t SScore;

#define SCORE_INF       30000
#define SCORE_MATE      29000
#define SCORE_MATE_IN_MAX (SCORE_MATE - 128)
#define SCORE_NONE      (-31000)

/* SWAR: pack two signed 16-bit scores (mg low, eg high) into one 32-bit int.
 * Uses '+' so negative mg pre-borrows -1 from eg; eg_val() adds 0x8000 before >> 16. */
#define S(mg, eg)       ((SScore)((uint32_t)(int32_t)(eg) << 16) + (SScore)(int32_t)(mg))

static inline int16_t mg_val(SScore s) { return (int16_t)s; }
static inline int16_t eg_val(SScore s) { return (int16_t)((uint32_t)(s + 0x8000) >> 16); }

/* ---- Limits ---- */
#define MAX_PLY         64
#define MAX_MOVES       218
#define MAX_GAME_HIST   512

/* ---- Global lookup tables (defined in board.c) ---- */
extern const uint8_t SQ88_TBL[64];
extern const uint8_t SQ64_TBL[128];

/* Phase weights (N=1, B=1, R=2, Q=4 -> max 24) */
extern const uint8_t PHASE_WT[8];

/* Attack delta tables indexed by (dst - src + 128) */
enum {
    ATK_WP = 1,
    ATK_BP = 2,
    ATK_N  = 4,
    ATK_B  = 8,
    ATK_R  = 16,
    ATK_Q  = 32,
    ATK_K  = 64
};

extern uint8_t DELTA_ATK[256];
extern int8_t  DELTA_STEP[256];
extern const uint8_t PC_ATK_BIT[16];

#endif /* HERACLES_TYPES_H */
