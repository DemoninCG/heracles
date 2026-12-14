/* Retrograde analysis generator for exact 24 KB KPK Win/Draw Bitbase.
 *
 * State encoding (normalized so White has the pawn on files a..d, ranks 2..7):
 *   stm    : 0 (White/stronger side to move), 1 (Black/defender to move) -> 2
 *   wk     : 0..63 (White king sq64)                                     -> 64
 *   bk     : 0..63 (Black king sq64)                                     -> 64
 *   wp_idx : (rank - 1) * 4 + file   (rank in 1..6, file in 0..3)        -> 24
 * Total states = 2 * 64 * 64 * 24 = 196,608 bits = 24,576 bytes (24 KB).
 *
 * Outputs heracles/engine/kpk_data.h with a compact C byte array.
 */

#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define N_STATES (2 * 64 * 64 * 24)

enum { ST_UNKNOWN = 0, ST_DRAW = 1, ST_WIN = 2, ST_INVALID = 3 };

static uint8_t state[N_STATES];

static inline int idx_of(int stm, int wk, int bk, int wp_idx)
{
    return (((stm * 64 + wk) * 64 + bk) * 24) + wp_idx;
}

static inline int sq_r(int s) { return s >> 3; }
static inline int sq_f(int s) { return s & 7; }
static inline int mk_sq(int f, int r) { return (r << 3) | f; }
static inline int kdist(int a, int b)
{
    int df = abs(sq_f(a) - sq_f(b));
    int dr = abs(sq_r(a) - sq_r(b));
    return df > dr ? df : dr;
}

static int wp_sq_from_idx(int wp_idx)
{
    int r = (wp_idx >> 2) + 1; /* 1..6 */
    int f = wp_idx & 3;        /* 0..3 */
    return mk_sq(f, r);
}

static int is_pawn_attacking(int wp, int sq)
{
    int wr = sq_r(wp), wf = sq_f(wp);
    int r = sq_r(sq), f = sq_f(sq);
    return (r == wr + 1) && (f == wf - 1 || f == wf + 1);
}

int main(int argc, char **argv)
{
    const char *out_path = (argc > 1) ? argv[1] : "../engine/kpk_data.h";
    int stm, wk, bk, wp_idx;
    int iter, changed;
    int wins = 0, draws = 0;

    memset(state, ST_UNKNOWN, sizeof(state));

    /* 1. Initialize invalid and terminal positions */
    for (stm = 0; stm < 2; stm++) {
        for (wk = 0; wk < 64; wk++) {
            for (bk = 0; bk < 64; bk++) {
                for (wp_idx = 0; wp_idx < 24; wp_idx++) {
                    int wp = wp_sq_from_idx(wp_idx);
                    int id = idx_of(stm, wk, bk, wp_idx);

                    if (wk == bk || wk == wp || bk == wp || kdist(wk, bk) <= 1) {
                        state[id] = ST_INVALID;
                        continue;
                    }
                    /* If White to move, Black king cannot already be in check by pawn */
                    if (stm == 0 && is_pawn_attacking(wp, bk)) {
                        state[id] = ST_INVALID;
                        continue;
                    }
                    /* Immediate promotion win for White: pawn on 7th, promo square empty,
                     * and either BK doesn't attack promo square OR WK defends promo square */
                    if (stm == 0 && sq_r(wp) == 6) {
                        int promo = wp + 8;
                        if (promo != wk && promo != bk) {
                            if (kdist(bk, promo) > 1 || kdist(wk, promo) == 1) {
                                state[id] = ST_WIN;
                                continue;
                            }
                        }
                    }
                    /* Immediate pawn capture draw for Black: BK adjacent to pawn and WK doesn't defend it */
                    if (stm == 1 && kdist(bk, wp) == 1 && kdist(wk, wp) > 1) {
                        state[id] = ST_DRAW;
                        continue;
                    }
                }
            }
        }
    }

    /* 2. Retrograde fixed-point iteration */
    for (iter = 0; iter < 100; iter++) {
        changed = 0;
        for (stm = 0; stm < 2; stm++) {
            for (wk = 0; wk < 64; wk++) {
                for (bk = 0; bk < 64; bk++) {
                    for (wp_idx = 0; wp_idx < 24; wp_idx++) {
                        int id = idx_of(stm, wk, bk, wp_idx);
                        int wp, wr, wf;
                        if (state[id] != ST_UNKNOWN) continue;

                        wp = wp_sq_from_idx(wp_idx);
                        wr = sq_r(wp);
                        wf = sq_f(wp);

                        if (stm == 0) {
                            /* White to move: WIN if ANY move leads to WIN; DRAW if ALL moves lead to DRAW */
                            int all_draw = 1;
                            int any_win = 0;
                            int dr, df;

                            /* White king moves */
                            for (dr = -1; dr <= 1 && !any_win; dr++) {
                                for (df = -1; df <= 1 && !any_win; df++) {
                                    int nr = sq_r(wk) + dr, nf = sq_f(wk) + df;
                                    int nwk, st;
                                    if ((dr == 0 && df == 0) || nr < 0 || nr > 7 || nf < 0 || nf > 7) continue;
                                    nwk = mk_sq(nf, nr);
                                    if (nwk == wp || kdist(nwk, bk) <= 1) continue;
                                    st = state[idx_of(1, nwk, bk, wp_idx)];
                                    if (st == ST_WIN) any_win = 1;
                                    else if (st != ST_DRAW) all_draw = 0;
                                }
                            }

                            /* Single pawn push */
                            if (!any_win && wr < 6) {
                                int nwp = wp + 8;
                                if (nwp != wk && nwp != bk) {
                                    int nwp_idx = ((wr + 1) - 1) * 4 + wf;
                                    int st = state[idx_of(1, wk, bk, nwp_idx)];
                                    if (st == ST_WIN) any_win = 1;
                                    else if (st != ST_DRAW) all_draw = 0;

                                    /* Double pawn push from rank 2 (wr == 1) */
                                    if (!any_win && wr == 1) {
                                        int nwp2 = wp + 16;
                                        if (nwp2 != wk && nwp2 != bk) {
                                            int nwp2_idx = ((wr + 2) - 1) * 4 + wf;
                                            int st2 = state[idx_of(1, wk, bk, nwp2_idx)];
                                            if (st2 == ST_WIN) any_win = 1;
                                            else if (st2 != ST_DRAW) all_draw = 0;
                                        }
                                    }
                                }
                            }

                            /* Promotion on 7th already checked for immediate win; if promo square
                             * is empty and BK captures queen -> draw; handled as draw if no other win */
                            if (!any_win && wr == 6) {
                                int promo = wp + 8;
                                if (promo != wk && promo != bk) {
                                    /* If not immediate win, BK captures promoted piece -> draw */
                                    /* all_draw stays as-is (a draw move doesn't clear all_draw) */
                                }
                            }

                            if (any_win) { state[id] = ST_WIN; changed++; }
                            else if (all_draw) { state[id] = ST_DRAW; changed++; }
                        } else {
                            /* Black to move: DRAW if ANY legal move leads to DRAW (or stalemate!);
                             * WIN if ALL legal moves lead to WIN (and at least 1 legal move) */
                            int any_draw = 0;
                            int all_win = 1;
                            int legal = 0;
                            int dr, df;

                            for (dr = -1; dr <= 1 && !any_draw; dr++) {
                                for (df = -1; df <= 1 && !any_draw; df++) {
                                    int nr = sq_r(bk) + dr, nf = sq_f(bk) + df;
                                    int nbk, st;
                                    if ((dr == 0 && df == 0) || nr < 0 || nr > 7 || nf < 0 || nf > 7) continue;
                                    nbk = mk_sq(nf, nr);
                                    if (kdist(nbk, wk) <= 1 || is_pawn_attacking(wp, nbk)) continue;
                                    legal++;
                                    if (nbk == wp) {
                                        any_draw = 1; /* Captures undefended pawn */
                                        break;
                                    }
                                    st = state[idx_of(0, wk, nbk, wp_idx)];
                                    if (st == ST_DRAW) any_draw = 1;
                                    else if (st != ST_WIN) all_win = 0;
                                }
                            }

                            if (legal == 0) {
                                /* Stalemate! (Cannot be checkmate with only K+P vs K) */
                                state[id] = ST_DRAW;
                                changed++;
                            } else if (any_draw) {
                                state[id] = ST_DRAW;
                                changed++;
                            } else if (all_win) {
                                state[id] = ST_WIN;
                                changed++;
                            }
                        }
                    }
                }
            }
        }
        if (!changed) break;
    }

    /* Any remaining UNKNOWN states are cyclic draws (repetition) */
    for (int i = 0; i < N_STATES; i++) {
        if (state[i] == ST_UNKNOWN) state[i] = ST_DRAW;
        if (state[i] == ST_WIN) wins++;
        else if (state[i] == ST_DRAW) draws++;
    }

    printf("KPK retrograde finished in %d iters: %d wins, %d draws\n", iter, wins, draws);

    /* Sanity checks on famous KPK theoretical positions:
     * 1. WK e5, WP e4, BK e7, WTM -> WIN (key squares!)
     * 2. WK e5, WP e4, BK e7, BTM -> WIN (Wait: e4 pawn, WK e5 is on key square -> both win!)
     * 3. WK e1, WP e2, BK e3, WTM -> DRAW (Black has opposition!)
     * 4. WK a6, WP a5, BK c7, WTM -> DRAW (rook pawn draw!)
     * 5. WK e6, WP e5, BK e8, WTM -> DRAW (Black takes opposition after Ke7/Kd6); BTM -> WIN!
     * Note: mirror e-file -> d-file (file 3) */
    {
        /* Mirror file f -> 7 - f for files 4..7 */
        int d5d4_wtm = state[idx_of(0, mk_sq(3, 4), mk_sq(3, 6), (3 - 1) * 4 + 3)]; /* d5, d4, d7 WTM -> DRAW */
        int d5d4_btm = state[idx_of(1, mk_sq(3, 4), mk_sq(3, 6), (3 - 1) * 4 + 3)]; /* d5, d4, d7 BTM -> WIN */
        int w2 = state[idx_of(0, mk_sq(3, 5), mk_sq(3, 7), (4 - 1) * 4 + 3)]; /* d6, d5, d8 WTM -> WIN */
        int d1 = state[idx_of(0, mk_sq(0, 5), mk_sq(2, 6), (4 - 1) * 4 + 0)]; /* a6, a5, c7 WTM -> DRAW (rook pawn) */
        int d2 = state[idx_of(0, mk_sq(3, 0), mk_sq(3, 2), (1 - 1) * 4 + 3)]; /* d1, d2, d3 WTM -> DRAW */
        int opp_wtm = state[idx_of(0, mk_sq(3, 3), mk_sq(3, 5), (2 - 1) * 4 + 3)]; /* d4, d3, d6 WTM -> DRAW */
        int opp_btm = state[idx_of(1, mk_sq(3, 3), mk_sq(3, 5), (2 - 1) * 4 + 3)]; /* d4, d3, d6 BTM -> WIN */
        printf("Sanity: d5/d4/d7(W)=%d(exp1) d5/d4/d7(B)=%d(exp2) d6/d5/d8(W)=%d(exp2) a6/a5/c7(W)=%d(exp1) d1/d2/d3(W)=%d(exp1) d4/d3/d6(W)=%d(exp1) d4/d3/d6(B)=%d(exp2)\n",
               d5d4_wtm, d5d4_btm, w2, d1, d2, opp_wtm, opp_btm);
        if (d5d4_wtm != ST_DRAW || d5d4_btm != ST_WIN || w2 != ST_WIN || d1 != ST_DRAW || d2 != ST_DRAW ||
            opp_wtm != ST_DRAW || opp_btm != ST_WIN) {
            fprintf(stderr, "KPK SANITY CHECK FAILED!\n");
            return 1;
        }
    }

    /* Pack 196,608 states into 24,576 bytes (1 bit per state: 1 = WIN, 0 = DRAW) */
    {
        FILE *f = fopen(out_path, "w");
        int nb = N_STATES / 8;
        int i;
        if (!f) { perror("fopen"); return 1; }
        fprintf(f, "/* Auto-generated exact 24 KB KPK Win/Draw Bitbase (%d wins, %d draws) */\n", wins, draws);
        fprintf(f, "#ifndef HERACLES_KPK_DATA_H\n#define HERACLES_KPK_DATA_H\n\n");
        fprintf(f, "#include <stdint.h>\n\n");
        fprintf(f, "static const uint8_t KPK_BITBASE[%d] = {\n", nb);
        for (i = 0; i < nb; i++) {
            uint8_t byte = 0;
            int b;
            for (b = 0; b < 8; b++) {
                if (state[i * 8 + b] == ST_WIN) byte |= (uint8_t)(1u << b);
            }
            if ((i & 15) == 0) fprintf(f, "    ");
            fprintf(f, "0x%02X%s", byte, (i + 1 < nb) ? "," : "");
            if ((i & 15) == 15) fprintf(f, "\n");
        }
        fprintf(f, "};\n\n#endif /* HERACLES_KPK_DATA_H */\n");
        fclose(f);
        printf("Wrote %d bytes to %s\n", nb, out_path);
    }

    return 0;
}
