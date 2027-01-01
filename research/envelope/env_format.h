#ifndef ENVELOPE_FORMAT_H
#define ENVELOPE_FORMAT_H

#include <stdint.h>

/* 80-byte canonical position record shared by all conventional & novel models. */
typedef struct {
    uint8_t  sq[32];    /* 0..63 square (A1=0..H8=63) */
    uint8_t  pc[32];    /* 0..5 = WP..WK, 6..11 = BP..BK */
    uint8_t  nf;        /* number of pieces (5..32) */
    uint8_t  stm;       /* 0 = White, 1 = Black */
    uint8_t  wk;        /* White king square (0..63) */
    uint8_t  bk;        /* Black king square (0..63) */
    uint8_t  phase;     /* Heracles phase (0..24) */
    uint8_t  bkt;       /* Heracles phase bucket (0..7) */
    uint8_t  src;       /* 0 = TWIC quiet, 1 = Q-settled off-policy leaf */
    uint8_t  split;     /* 0 = train, 1 = val (split by 6-ply opening cluster) */
    int16_t  mat;       /* Heracles MAT_SKIP_PC material, White POV */
    int16_t  sf_eval;   /* SF19 static eval (optimism=0, rule50=0) / 3.5, White POV */
    int16_t  h_eval;    /* Heracles 3.6 H112 static eval, White POV */
    int16_t  sf_psqt;   /* SF19 PSQT component / 3.5, White POV */
    int16_t  sf_pos;    /* SF19 positional component / 3.5, White POV */
    int16_t  pad;
} EnvPos;

#ifdef __cplusplus
static_assert(sizeof(EnvPos) == 84, "EnvPos must be 84 bytes");
#else
_Static_assert(sizeof(EnvPos) == 84, "EnvPos must be 84 bytes");
#endif

#endif
