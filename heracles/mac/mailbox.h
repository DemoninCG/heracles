#ifndef HERACLES_MAILBOX_H
#define HERACLES_MAILBOX_H

#include <stdint.h>

/* 256-byte big-endian RAM mailbox for Max Plus headless testing.
 * On a real Mac Plus, cmd stays 0 and this adds negligible overhead. */

enum {
    MB_CMD_IDLE      = 0,
    MB_CMD_SET_FEN   = 1,
    MB_CMD_PLAY_MOVE = 2,
    MB_CMD_SEARCH    = 3,
    MB_CMD_NEW_GAME  = 4,
    MB_CMD_PERFT     = 5,
    MB_CMD_EVAL      = 6
};

enum {
    MB_ST_READY = 0,
    MB_ST_BUSY  = 1,
    MB_ST_DONE  = 2,
    MB_ST_ERR   = 3
};

typedef struct {
    char     magic[8];        /* +0x00: "HRC1MAIL" */
    uint32_t version;         /* +0x08: 1, or 2 with trial telemetry */
    uint32_t cmd;             /* +0x0C: command written by host, cleared to 0 when done */
    uint32_t status;          /* +0x10: MB_ST_* */
    uint32_t arg_depth;       /* +0x14: max depth (0 = time-based) */
    uint32_t arg_soft_ticks;  /* +0x18: 60Hz ticks soft limit */
    uint32_t arg_hard_ticks;  /* +0x1C: 60Hz ticks hard limit */
    uint32_t arg_max_nodes;   /* +0x20: node limit */
    uint32_t out_best_move;   /* +0x24: 16-bit Move */
    int32_t  out_score;       /* +0x28: centipawns */
    uint32_t out_depth;       /* +0x2C: completed depth */
    uint32_t out_nodes;       /* +0x30: searched nodes (or perft low32) */
    uint32_t out_ticks;       /* +0x34: elapsed 60Hz ticks */
    uint32_t out_tt_bytes;    /* +0x38: allocated TT bytes */
    char     move_str[8];     /* +0x3C: UCI move string in/out */
    char     fen[128];        /* +0x44: FEN string in/out */
#ifdef HERACLES_TIMING
    uint32_t trial[15];       /* +0xC4: bit 0 requests GUI callbacks; +0xC8.. outputs */
#else
    uint8_t  pad[60];
#endif
} HeraclesMailbox;

#endif /* HERACLES_MAILBOX_H */
