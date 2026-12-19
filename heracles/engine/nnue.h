#ifndef HERACLES_NNUE_H
#define HERACLES_NNUE_H

#include "types.h"
#include "board.h"

/* 68K-NNUE hidden size (shared by C and m68k_hot.S) */
#include "nnue_config.h"

typedef struct NnueAcc {
    int32_t w[NNUE_H2];     /* White packed perspective (4*acc for QA128) */
    int32_t b[NNUE_H2];     /* Black packed perspective (4*acc for QA128) */
    uint8_t w_xor;          /* 0x00 or 0x07 (horizontal king mirror) */
    uint8_t b_xor;          /* 0x70 or 0x77 (vertical flip + king mirror) */
    uint8_t dirty_w;        /* 0=clean, 1=step from prev, 2=white king crossed d/e */
    uint8_t dirty_b;        /* 0=clean, 1=step from prev, 2=black king crossed d/e */
    uint8_t mv_pc;          /* moved piece at origin */
    uint8_t mv_from;        /* origin 0x88 square */
    uint8_t mv_to_pc;       /* piece placed at destination (differs on promo) */
    uint8_t mv_to;          /* destination 0x88 square */
    uint8_t cap_pc;         /* captured piece (or 0) */
    uint8_t cap_sq;         /* captured 0x88 square */
    uint8_t rk_pc;          /* castling rook piece (or 0) */
    uint8_t rk_from;        /* castling rook origin 0x88 */
    uint8_t rk_to;          /* castling rook dest 0x88 */
#ifdef TT_TRAIL
    uint8_t  previous_rights;
    uint16_t trail;         /* memoized name for this reversible suffix */
#else
    uint8_t pad[3];
#endif
} NnueAcc;

extern NnueAcc g_nnue_acc[MAX_PLY + 4];

void  nnue_init(void);
void  nnue_refresh_slot(const Board *b, NnueAcc *acc);
Score nnue_eval_board(const Board *b);

#endif /* HERACLES_NNUE_H */
