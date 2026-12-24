#ifndef HERACLES_CORE_H
#define HERACLES_CORE_H

/* One record per ply, shared by the C search and the 68000 zero-window core
 * (mac/core68k.S). The core owns everything after `ply`. Two sentinel records
 * precede ply 0: no evaluation, no move, no destination. */
#define EV_NONE 32767           /* no static evaluation; no score exceeds it */

typedef struct {
    HMove    killer;            /*  0 */
    int8_t   cut;               /*  2: -1 where a cutoff is expected: later moves are reduced one ply more */
    uint8_t  pad0;
    Score    ev;                /*  4: static evaluation or EV_NONE */
    HMove    move;              /*  6: move being searched, MV_NONE for a null move */
    int16_t  pad1;
    uint16_t dest;              /* 10: moved piece * 64 + destination, 0 after a null move */
    int16_t  ply;               /* 12 */
#ifdef __m68k__
    int8_t   deep;              /* 14: -1 from ply 63 on */
    int8_t   pad;
    HMove   *list;              /* 16: this ply's move buffer */
    uint8_t  core[116];         /* 20: the core's locals (offsets in core68k.S) */
    uint16_t *hist_hi;          /* 136: this ply's place in the repetition history */
    uint32_t *hist_lo;          /* 140 */
    uint16_t gply;              /* 144: plies from the start of the game */
    uint8_t  undo[30];          /* 146: the core's captured piece, move limits */
#endif
} PlyRec;

#define PLY_RECS (MAX_PLY + 4)
#define PLY(p)   ply_rec[(p) + 2]

#ifdef __m68k__
/* Search copy of the board and the core's globals, reached from one base
 * register. The board is first: core68k.S uses its offsets. */
typedef struct {
    Board     b;
    uint8_t   pulse;            /* 3528: nodes left before the next poll */
    uint8_t   ok;               /* 3529: tables present, history in range */
    int16_t   xply;             /* 3530: check and singular extensions stop here */
    void     *sp;               /* 3532: stack at core entry */
    PlyRec   *rec;              /* 3536: record at core entry */
    void     *a5;               /* 3540: the application's A5 */
    void     *spare;            /* 3544 */
    void     *tt;               /* 3548 */
    uint32_t  mask;             /* 3552: bucket mask */
} CoreArea;
_Static_assert(sizeof(Board) == 3528 && sizeof(PlyRec) == 176 &&
               offsetof(CoreArea, pulse) == 3528 && offsetof(CoreArea, mask) == 3552 &&
               offsetof(PlyRec, list) == 16 && offsetof(PlyRec, hist_hi) == 136, "core68k.S layout");
extern CoreArea core_area;
#endif

#endif /* HERACLES_CORE_H */
