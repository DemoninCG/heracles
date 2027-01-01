/* Shared bit-exact O(1) quiet-move tactical feature extractor for P1_Policy68k.
 * Used identically by policy_loader.cpp (CUDA training) and play_policy68k.exe (live games).
 *
 * All coordinates are STM-relative and king-side-mirrored (files 0..3 for own king).
 * For each quiet move (pt, from_sq, to_sq), computes 13 fast 68000 tactical flags (uint16):
 *   bit  0: from attacked by enemy
 *   bit  1: from attacked by strictly cheaper enemy OR hanging (en && !fr) [ESCAPE!]
 *   bit  2: to attacked by enemy
 *   bit  3: to attacked by strictly cheaper enemy                          [BLUNDER GUARD!]
 *   bit  4: to defended by own piece (excluding moving piece? fast: any own defender)
 *   bit  5: to attacked by enemy & NOT defended by us                      [HANGING DEST!]
 *   bit  6: to in enemy king 3x3 ring                                      [KING ATTACK!]
 *   bit  7: to in own king 3x3 ring                                        [KING DEFENSE!]
 *   bit  8: from in enemy king 3x3 ring
 *   bit  9: to on open or semi-open file (no own pawn on to's file)
 *   bit 10: pawn push to rank 5 or 6 (STM-relative)
 *   bit 11: moving piece at `to` attacks an enemy piece (higher value or undefended!) [NEW THREAT!]
 *   bit 12: moving piece at `to` gives direct check to enemy king          [QUIET CHECK!]
 */
#ifndef POLICY_FEATURES_H
#define POLICY_FEATURES_H

#include <cstdint>
#include <cstdlib>
#include <cstring>
#include "env_arch.h"

static inline void policy_attack_maps_cnt(
    const uint8_t sq[], const uint8_t pc[], int nf,
    uint8_t att[2][64], uint8_t cnt[2][64]
) {
    memset(att, 0, 128);
    memset(cnt, 0, 128);
    uint8_t occ[64] = {0};
    for (int i = 0; i < nf; ++i) occ[sq[i]] = 1;
    static const int ndr[8] = {-2,-2,-1,-1, 1, 1, 2, 2};
    static const int ndf[8] = {-1, 1,-2, 2,-2, 2,-1, 1};
    static const int kdr[8] = {-1,-1,-1, 0, 0, 1, 1, 1};
    static const int kdf[8] = {-1, 0, 1,-1, 1,-1, 0, 1};
    static const int bdr[4] = {-1,-1, 1, 1}, bdf[4] = {-1, 1,-1, 1};
    static const int rdr[4] = {-1, 1, 0, 0}, rdf[4] = { 0, 0,-1, 1};
    for (int i = 0; i < nf; ++i) {
        int c = pc[i] / 6, pt = pc[i] % 6, s = sq[i], r = s >> 3, f = s & 7;
        uint8_t bit = (uint8_t)(1u << pt);
        if (pt == 0) {
            int nr = r + (c == 0 ? 1 : -1);
            if ((unsigned)nr < 8u) {
                if (f > 0) { int ns = (nr << 3) | (f - 1); att[c][ns] |= bit; ++cnt[c][ns]; }
                if (f < 7) { int ns = (nr << 3) | (f + 1); att[c][ns] |= bit; ++cnt[c][ns]; }
            }
        } else if (pt == 1) {
            for (int d = 0; d < 8; ++d) {
                int nr = r + ndr[d], nf2 = f + ndf[d];
                if ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                    int ns = (nr << 3) | nf2; att[c][ns] |= bit; ++cnt[c][ns];
                }
            }
        } else if (pt == 5) {
            for (int d = 0; d < 8; ++d) {
                int nr = r + kdr[d], nf2 = f + kdf[d];
                if ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                    int ns = (nr << 3) | nf2; att[c][ns] |= bit; ++cnt[c][ns];
                }
            }
        } else {
            if (pt == 2 || pt == 4) {
                for (int d = 0; d < 4; ++d) {
                    int nr = r + bdr[d], nf2 = f + bdf[d];
                    while ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                        int ns = (nr << 3) | nf2; att[c][ns] |= bit; ++cnt[c][ns];
                        if (occ[ns]) break;
                        nr += bdr[d]; nf2 += bdf[d];
                    }
                }
            }
            if (pt == 3 || pt == 4) {
                for (int d = 0; d < 4; ++d) {
                    int nr = r + rdr[d], nf2 = f + rdf[d];
                    while ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                        int ns = (nr << 3) | nf2; att[c][ns] |= bit; ++cnt[c][ns];
                        if (occ[ns]) break;
                        nr += rdr[d]; nf2 += rdf[d];
                    }
                }
            }
        }
    }
}

static inline uint16_t policy_move_flags(
    int stm, int pt, int from_sq, int to_sq, int wk, int bk,
    const uint8_t occ[64],      /* 0 = empty, else pc+1 (pc = c*6+pt) */
    const uint8_t att[2][64],
    const uint8_t cnt[2][64],
    uint8_t own_pfiles,
    int flip
) {
    int en = stm ^ 1;
    uint8_t cheap_mask = (uint8_t)((1u << pt) - 1u);
    uint8_t en_fr = att[en][from_sq];
    uint8_t fr_fr = att[stm][from_sq];
    uint8_t en_to = att[en][to_sq];
    /* Exclude the moving piece itself (non-pawns always attack their own destination!) */
    bool other_def_to = (cnt[stm][to_sq] > (pt > 0 ? 1 : 0));

    uint16_t fl = 0;
    if (en_fr) fl |= (1u << 0);
    if ((en_fr & cheap_mask) || (en_fr && !fr_fr)) fl |= (1u << 1);
    if (en_to) fl |= (1u << 2);
    if (en_to & cheap_mask) fl |= (1u << 3);
    if (other_def_to) fl |= (1u << 4);
    if (en_to && !other_def_to) fl |= (1u << 5);

    int ksq = (stm == 0) ? wk : bk;
    int eksq = (stm == 0) ? bk : wk;
    int tr = to_sq >> 3, tf = to_sq & 7;
    int fr_r = from_sq >> 3, fr_f = from_sq & 7;
    int kr = ksq >> 3, kf = ksq & 7;
    int ekr = eksq >> 3, ekf = eksq & 7;

    if (std::abs(tr - ekr) <= 1 && std::abs(tf - ekf) <= 1) fl |= (1u << 6);
    if (std::abs(tr - kr) <= 1 && std::abs(tf - kf) <= 1) fl |= (1u << 7);
    if (std::abs(fr_r - ekr) <= 1 && std::abs(fr_f - ekf) <= 1) fl |= (1u << 8);
    if (!(own_pfiles & (1u << tf))) fl |= (1u << 9);

    int mto = to_sq ^ flip;
    if (pt == 0 && (mto >> 3) >= 4) fl |= (1u << 10);

    /* Fast new-threat & direct-check detector from `to_sq` (treats from_sq as now empty!) */
    bool threat = false, chk = false;
    auto check_target = [&](int ns) {
        if (ns == eksq) { chk = true; return true; }
        uint8_t o = (ns == from_sq) ? 0 : occ[ns];
        if (!o) return false;
        int tc = (o - 1) / 6, tpt = (o - 1) % 6;
        if (tc == en && (tpt > pt || !att[en][ns])) threat = true;
        return true;
    };
    if (pt == 0) {
        int nr = tr + (stm == 0 ? 1 : -1);
        if ((unsigned)nr < 8u) {
            if (tf > 0) check_target((nr << 3) | (tf - 1));
            if (tf < 7) check_target((nr << 3) | (tf + 1));
        }
    } else if (pt == 1) {
        static const int ndr[8] = {-2,-2,-1,-1, 1, 1, 2, 2};
        static const int ndf[8] = {-1, 1,-2, 2,-2, 2,-1, 1};
        for (int d = 0; d < 8; ++d) {
            int nr = tr + ndr[d], nf2 = tf + ndf[d];
            if ((unsigned)nr < 8u && (unsigned)nf2 < 8u) check_target((nr << 3) | nf2);
        }
    } else if (pt == 2 || pt == 3 || pt == 4) {
        static const int bdr[4] = {-1,-1, 1, 1}, bdf[4] = {-1, 1,-1, 1};
        static const int rdr[4] = {-1, 1, 0, 0}, rdf[4] = { 0, 0,-1, 1};
        if (pt == 2 || pt == 4) {
            for (int d = 0; d < 4; ++d) {
                int nr = tr + bdr[d], nf2 = tf + bdf[d];
                while ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                    if (check_target((nr << 3) | nf2)) break;
                    nr += bdr[d]; nf2 += bdf[d];
                }
            }
        }
        if (pt == 3 || pt == 4) {
            for (int d = 0; d < 4; ++d) {
                int nr = tr + rdr[d], nf2 = tf + rdf[d];
                while ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                    if (check_target((nr << 3) | nf2)) break;
                    nr += rdr[d]; nf2 += rdf[d];
                }
            }
        }
    }
    if (threat) fl |= (1u << 11);
    if (chk) fl |= (1u << 12);
    return fl;
}

#endif
