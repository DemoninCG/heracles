#ifndef HERACLES_VERSION_H
#define HERACLES_VERSION_H

/* Release identity.
 *
 * Default: X01, the exact speed ports to shipped Heracles 3.2, which plays
 * 3.2's moves (heracles/exact32/README.md).
 *
 * -DHERACLES_V33: Heracles 3.3 = X01 + the two zero-cost parts of the package
 * confirmed by the M1 method experiments (heracles/review/measurement/method
 * in the main repository):
 *   - the K90T8 readout head (nnue_data_v33.h: buckets 3-7 scaled by 0.9,
 *     side-to-move bias lowered by 8 cp);  F1 at 98k: +22.6 +- 2.9 Elo
 *   - one ply less for siblings after alpha rises (RC_ALPHARED1, compiled
 *     directly: no switch code, X01's 68000 speed);  +6.4 / +10.3 +- 2.9
 * The rest of that package (correction history, continuation history and
 * singular extensions: confirmation C, +58.8 Elo at equal nodes) costs 24%
 * more 68000 time per node as ported, so it is deferred to 3.4
 * (method/v33/plan.md). Measurement builds may compile it with
 * -DHERACLES_FEATURES=mask. */
#ifdef HERACLES_V33
#define HERACLES_VERSION "3.6"
#ifndef RC_ALPHARED1
#define RC_ALPHARED1 1
#endif
#if defined(HERACLES_FEATURES) && (HERACLES_FEATURES) == 0
#undef HERACLES_FEATURES   /* no switch code at all */
#endif
#else
#define HERACLES_VERSION "3.2"
#endif

#endif /* HERACLES_VERSION_H */
