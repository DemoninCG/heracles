#ifndef HERACLES_BOARD_H
#define HERACLES_BOARD_H

#include "types.h"

/* Merged 16-byte Piece-Square entry: 1 lookup updates hash, hash_hi, and SWAR psqt! */
typedef struct {
    uint32_t zob;
    SScore   psqt;
    uint16_t zob_hi;
    uint16_t pad;
} PcSqEntry;

typedef struct {
    HMove    move;
    uint8_t  captured;      /* captured piece (or PC_EMPTY) */
    uint8_t  cap_sq;        /* 0x88 square of captured piece (differs from to for EP) */
    uint8_t  cap_idx;       /* saved piece-list index of captured piece */
    uint8_t  promo_pidx;    /* saved pawnlist index when promoting */
    uint8_t  castle;
    uint8_t  ep_sq;
    uint8_t  halfmove;
    uint32_t hash;
    uint16_t hash_hi;
    uint32_t pawn_hash;
    SScore   psqt;
    int8_t   phase;
} Undo;

typedef struct {
    uint8_t  sq[128];       /* 0x88 board: PC_EMPTY or piece code */
    uint8_t  nplist[2][16]; /* non-pawn piece list per color; nplist[c][0] is ALWAYS the King */
    uint8_t  npcount[2];    /* number of live non-pawns per color (1..16) */
    uint8_t  pwlist[2][8];  /* pawn list per color (0..8) */
    uint8_t  pwcount[2];    /* number of live pawns per color (0..8) */
    uint8_t  bcount[2];     /* bishop count per color (for O(1) bishop pair!) */
    uint8_t  pidx[128];     /* reverse map: 0x88 sq -> index in nplist or pwlist */

    uint8_t  side;          /* WHITE or BLACK */
    uint8_t  castle;        /* castling rights bitmask */
    uint8_t  ep_sq;         /* 0x88 en passant target square or SQ_NONE */
    uint8_t  halfmove;      /* halfmove clock for 50-move draw */

    uint32_t hash;          /* lower 32 bits of 48-bit Zobrist hash */
    uint16_t hash_hi;       /* upper 16 bits of 48-bit Zobrist hash */
    uint32_t pawn_hash;     /* 32-bit pawn Zobrist hash */
    SScore   psqt;          /* incremental SWAR (mg, eg) material+PSQT score (White - Black) */
    int8_t   phase;         /* incremental game phase (0..24) */

    uint16_t ply;           /* total plies from game start (for repetition) */
    uint32_t hist_hash[MAX_GAME_HIST];
    uint16_t hist_hash_hi[MAX_GAME_HIST];
} Board;

/* Merged Zobrist + SWAR PSQT table [piece 0..15][sq64 0..63] */
extern PcSqEntry PCSQ_TBL[16][64];

extern uint32_t ZOB_SIDE;
extern uint16_t ZOB_SIDE_HI;
extern uint32_t ZOB_CASTLE[16];
extern uint16_t ZOB_CASTLE_HI[16];
extern uint32_t ZOB_EP[8];
extern uint16_t ZOB_EP_HI[8];

void board_init_tables(void);
void board_clear(Board *b);
int  board_set_fen(Board *b, const char *fen);
void board_set_startpos(Board *b);
void board_to_fen(const Board *b, char *buf, size_t buflen);

int  is_square_attacked(const Board *b, uint8_t sq, uint8_t by_side);
int  in_check(const Board *b, uint8_t side);

/* Fast pseudo-legal validator for TT moves before calling movegen_all() */
int  is_pseudo_legal(const Board *b, HMove m);

/* Static Exchange Evaluation: returns 1 if exchange value >= threshold */
int  see_ge(const Board *b, HMove m, int16_t threshold);

/* Make/unmake: returns 1 if legal, 0 if illegal (already undone).
 * Pass in_chk = in_check(b, b->side) to skip king-attack scan on ~82% of moves! */
int  make_move_fast(Board *b, HMove m, Undo *u, int in_chk);
int  make_move(Board *b, HMove m, Undo *u);
void unmake_move(Board *b, const Undo *u);

void make_null_move(Board *b, Undo *u);
void unmake_null_move(Board *b, const Undo *u);

int  is_repetition_or_fifty(const Board *b);
static inline int has_non_pawn_material(const Board *b, uint8_t side) {
    return b->npcount[side] > 1;
}

/* Move string helpers (e.g., "e2e4", "e7e8q") */
void  move_to_str(HMove m, char *buf);
HMove move_from_str(const Board *b, const char *str);

#endif /* HERACLES_BOARD_H */
