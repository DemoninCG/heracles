/* Frozen at 8 development families, 30 Dec 2026. Plain C. Use only in
 * the RC32 branch, in place of its six correction updates. No read changes.
 * Columns: pawn, minor, own non-pawns, opposing non-pawns, pair2, pair4. */
#ifndef HERACLES_TRANSFER_RULE_H
#define HERACLES_TRANSFER_RULE_H
#include <stdint.h>
#include <stdlib.h>

static const uint8_t transfer_factor[16][6]={
    {12,10,13,16,11,10},
    { 2, 6, 8,13,10, 9},
    { 9, 8,13,15,11, 9},
    {11, 9,16,14,11,10},
    { 0, 5, 4,10, 8, 7},
    { 6, 9,10,15,11,10},
    { 8, 7,12,15,10, 9},
    { 7, 9,14,14,11, 9},
    {14, 9,15,16,10, 9},
    { 7, 7,11, 8, 9, 7},
    { 8, 8,11,14,10, 9},
    {12, 9,16,13, 9, 9},
    { 4, 6, 7,10, 7, 7},
    {10, 5,10, 8, 5, 7},
    { 7, 8,11,13, 9, 8},
    {10,10,15,11,10,11}
};

/* error = returned best - corrected score saved on entry.
 * change = that same corrected score - its raw evaluation.
 * tactical describes the move INTO this node, not the winning reply. */
static inline const uint8_t *transfer_row(int depth,int error,int change,int tactical) {
    int agree=(error>0 && change>0) || (error<0 && change<0);
    return transfer_factor[8*(depth>=3)+4*(abs(error)>=64)+2*!!tactical+agree];
}

/* b is the slot's original signed bonus, after its own scaling and truncation.
 * Scale only the added evidence. m=8 is the original; m=0 still ages the cell. */
static inline void transfer_update(int16_t *cell,int b,int m) {
    int32_t old=*cell;
    int32_t v=old+(int32_t)b*m/8-((old*abs(b))>>10);
    *cell=(int16_t)(v>1024 ? 1024 : v< -1024 ? -1024 : v);
}
#endif
