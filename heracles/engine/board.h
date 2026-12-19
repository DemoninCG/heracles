#ifndef HERACLES_BOARD_H
#define HERACLES_BOARD_H

#include "types.h"

struct NnueAcc;

/* Compact 8-byte Zobrist entry (exact power-of-2 stride = 8 bytes for shift-only indexing!) */
typedef struct {
    uint32_t zob;
    uint16_t zob_hi;
    uint16_t pad;
} PcSqEntry;

typedef struct {
    HMove    move;          /*  0.. 1 */
    uint8_t  captured;      /*  2: captured piece (or PC_EMPTY) */
    uint8_t  cap_sq;        /*  3: 0x88 square of captured piece (differs from to for EP) */
    uint8_t  cap_idx;       /*  4: saved piece-list index of captured piece */
    uint8_t  promo_pidx;    /*  5: saved pawnlist index when promoting */
    /* Contiguous 14-byte mirror of Board[side..mat] for single MOVEM.L save/restore on 68000! */
    uint8_t  saved_side;    /*  6 */
    uint8_t  castle;        /*  7 */
    uint8_t  ep_sq;         /*  8 */
    uint8_t  halfmove;      /*  9 */
    uint32_t hash;          /* 10 (m68k) */
    uint16_t hash_hi;       /* 14 (m68k) */
    int8_t   phase;         /* 16 (m68k) */
    uint8_t  pad_phase;     /* 17 (m68k) */
    int16_t  mat;           /* 18 (m68k) */
} Undo;

typedef struct {
    uint8_t  sq_pad_lo[64]; /* 0x80 offboard sentinel guard (-64..-1) */
    uint8_t  sq[128];       /* 0x88 board: PC_EMPTY (0), piece (1..14), offboard (0x80) */
    uint8_t  sq_pad_hi[64]; /* 0x80 offboard sentinel guard (+128..+191) */
    uint8_t  nplist[2][16]; /* non-pawn piece list per color; nplist[c][0] is ALWAYS the King */
    uint8_t  npcount[2];    /* number of live non-pawns per color (1..16) */
    uint8_t  pwlist[2][8];  /* pawn list per color (0..8) */
    uint8_t  pwcount[2];    /* number of live pawns per color (0..8) */
    uint8_t  pidx[128];     /* reverse map: 0x88 sq -> index in nplist or pwlist */

    uint8_t  side;          /* WHITE or BLACK */
    uint8_t  castle;        /* castling rights bitmask */
    uint8_t  ep_sq;         /* 0x88 en passant target square or SQ_NONE */
    uint8_t  halfmove;      /* halfmove clock for 50-move draw */

    uint32_t hash;          /* lower 32 bits of 48-bit Zobrist hash */
    uint16_t hash_hi;       /* upper 16 bits of 48-bit Zobrist hash */
    int8_t   phase;         /* incremental game phase (0..24) */
    uint8_t  pad_phase;     /* explicit alignment pad matching Undo */
    int16_t  mat;           /* incremental linear material balance (White - Black) */
    struct NnueAcc *acc;    /* active lazy NNUE accumulator pointer, or NULL if disabled */

    uint16_t ply;           /* last retained history index */
    uint32_t hist_hash[MAX_GAME_HIST];
    uint16_t hist_hash_hi[MAX_GAME_HIST];
    uint16_t rep_start;     /* exclude the most recent synthetic null and its ancestors */
} Board;

/* Merged Zobrist + SWAR PSQT table [piece 0..15][sq88 0..127] (32KB BSS, zero SQ64_TBL!) */
extern PcSqEntry PCSQ_TBL[16][128];

extern uint32_t ZOB_SIDE;
extern uint16_t ZOB_SIDE_HI;
extern uint32_t ZOB_CASTLE[16];
extern uint16_t ZOB_CASTLE_HI[16];
extern uint32_t ZOB_EP[8];
extern uint16_t ZOB_EP_HI[8];
extern uint16_t SQ64_HI_OFF[128];
extern uint8_t  SQ64_LO_OFF[128];

void board_init_tables(void);
uint16_t legacy_book_tag(uint32_t hash);
void board_clear(Board *b);
int  board_set_fen(Board *b, const char *fen);
void board_set_startpos(Board *b);
void board_to_fen(const Board *b, char *buf, size_t buflen);

int  is_square_attacked(const Board *b, int sq, int by_side);
int  in_check(const Board *b, uint8_t side);
uint8_t find_lva(const uint8_t *occ, const Board *b, int sq, int side, uint8_t *out_pt);

/* Fast pseudo-legal validator for TT moves before calling movegen_all() */
int  is_pseudo_legal(const Board *b, HMove m);

/* Static Exchange Evaluation: returns 1 if exchange value >= threshold */
int  see_ge(const Board *b, HMove m, int16_t threshold);

/* Make/unmake: returns 1 if legal, 0 if illegal (already undone).
 * Pass in_chk = in_check(b, b->side) to skip king-attack scan on ~82% of moves!
 * make_move_search() additionally fuses move_gives_check(): 0=illegal, 1=legal, 2=legal+check. */
int  make_move_fast(Board *b, HMove m, Undo *u, int in_chk);
int  make_move_search(Board *b, HMove m, Undo *u, int in_chk);
int  make_move(Board *b, HMove m, Undo *u);
int  play_game_move(Board *b, HMove m);
void unmake_move(Board *b, const Undo *u);

void make_null_move(Board *b, Undo *u);
void unmake_null_move(Board *b, const Undo *u);

int  is_repetition_or_fifty(const Board *b);
int  game_draw_claimable(const Board *b);
int  game_draw_automatic(const Board *b);
static inline int has_non_pawn_material(const Board *b, uint8_t side) {
    return b->npcount[side] > 1;
}

/* Move string helpers (e.g., "e2e4", "e7e8q") */
void  move_to_str(HMove m, char *buf);
HMove move_from_str(const Board *b, const char *str);

#endif /* HERACLES_BOARD_H */
