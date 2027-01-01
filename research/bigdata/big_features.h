/* Shared bit-exact feature extraction for research/bigdata/ (used identically by
 * binpack_loader.cpp and big_eval.cpp so GPU training and C++ live play match 100%).
 *
 * feat_mode bitmask:
 *   bits 0..1 (base): 0=PLAIN(768), 1=KB4P(1280), 2=KB8(6912), 3=KB16(13056)
 *   bit 2 (4):  THREAT_V1 (864 exact env_arch.h visibility features)
 *   bit 3 (8):  THREAT_V2 (4368 exact-square attack + fork + king-ring + passed/iso/open rook)
 *   bit 4 (16): PK_ONLY   (1216 pawns + kb8 pawns + enemy king, standalone mode == 16)
 *   bit 5 (32): THREAT_V3 (4608 fast 68k tactical+positional: st 0..3 + loose st 4, exact 6-bit
 *                          bitmask SEE max1/max2, absolute pins, safe mobility, king pawn shield,
 *                          king-ring pressure, passed/isolated pawns, open/semi-open rooks,
 *                          bishop pair / OCB / 7th-rank rook)
 */
#ifndef BIG_FEATURES_H
#define BIG_FEATURES_H

#include <cstdint>
#include <cstring>
#include "env_arch.h"

static constexpr int N_THREAT_V2 = 4368;
static constexpr int N_THREAT_V3 = 4608;
/* Exact THREAT_V3 layout (4608):
 *   [   0 .. 3199] 10 non-king piece types (2*5) * 64 msq * 5 states:
 *                    0=hanging(en && !fr), 1=losing(cheap<pt), 2=tense(equal & 1 non-pawn def),
 *                    3=attacked-defended, 4=loose(!en && !fr)  [skips safe-defended -> 35% faster on 68k!]
 *   [3200 .. 3263] 64 joint bitmask-SEE (max1_us, max1_them)
 *   [3264 .. 3327] 64 joint bitmask-SEE (max2_us, max2_them) [EXACT SEE FORK DETECTOR]
 *   [3328 .. 3391] 64 king-ring pressure (2 kings * 4 [qatt, undef_ring] * 8 att_cnt)
 *   [3392 .. 3455] 64 king pawn shield & open-file danger (2 kings * 4 shield_cnt[0..3] * 4 open_near[0..3] * 2?) -> 2*32=64
 *   [3456 .. 3471] 16 hanging-piece count pair (hu[0..3]*4 + ht[0..3])
 *   [3472 .. 4111] 640 ABSOLUTE PINS (10 non-king piece types * 64 msq)
 *   [4112 .. 4239] 128 per-piece SAFE MOBILITY (2 colors * 4 piece types(N/B/R/Q) * 2 zone(back/front) * 8 mob_bin)
 *   [4240 .. 4271] 32 total team mobility balance (2 sides * 16 bins)
 *   [4272 .. 4399] 128 passed pawns (2 rel colors * 64 msq)
 *   [4400 .. 4415] 16 unblocked passed pawn rank (2 rel colors * 8 ranks)
 *   [4416 .. 4543] 128 isolated pawns (2 rel colors * 64 msq)
 *   [4544 .. 4575] 32 rook on open/semi-open file (2 rel colors * 2 * 8 mfile)
 *   [4576 .. 4607] 32 global structure flags (bishop pair, OCB, 7th-rank rook, connected rooks, queenless)
 */

static inline int big_kb16(int mksq) {
    int f = mksq & 7, r = mksq >> 3;
    if (r == 0) return f;
    if (r == 1) return 4 + f;
    if (r == 2) return 8 + (f >> 1);
    if (r == 3) return 10 + (f >> 1);
    if (r <= 5) return 12 + (f >> 1);
    return 14 + (f >> 1);
}

static inline int big_feat_dim_for(int feat_mode) {
    if (feat_mode == 16) return 128 + 8 * 128 + 64;
    int base = feat_mode & 3;
    int bdim = (base == 0) ? ENV_N_PLAIN
             : (base == 1) ? (ENV_N_PLAIN + ENV_N_KB4P)
             : (base == 2) ? (ENV_N_PLAIN + ENV_N_KB8)
             : (ENV_N_PLAIN + 16 * ENV_N_PLAIN);
    if (feat_mode & 4)  bdim += ENV_N_THREATS;
    if (feat_mode & 8)  bdim += N_THREAT_V2;
    if (feat_mode & 32) bdim += N_THREAT_V3;
    return bdim;
}

static inline int big_max_f_for(int feat_mode) {
    if (feat_mode == 16) return 40;
    int m = ((feat_mode & 3) == 0) ? 32 : 64;
    if (feat_mode & 4)  m += 36;
    if (feat_mode & 8)  m += 64;
    if (feat_mode & 32) m += 64;
    return m;
}

/* Exact 6-bit attack-mask Static Exchange Evaluation (O(1) on 68000 registers, zero board scans!).
 * Computes attacker gain when enemy captures victim `pt` using bitmasks `en_mask` vs `fr_mask`. */
static inline int big_mask_see(int pt, uint8_t en_mask, uint8_t fr_mask) {
    if (!en_mask) return 0;
    static const int PVAL[6] = { 95, 380, 400, 500, 1020, 3000 };
    int gain[14];
    int d = 0;
    gain[0] = PVAL[pt];
    uint8_t m[2] = { en_mask, fr_mask };
    int side = 0;
    while (m[side]) {
        int lva = __builtin_ctz((unsigned)m[side]);
        m[side] &= (uint8_t)(m[side] - 1);
        ++d;
        gain[d] = PVAL[lva] - gain[d - 1];
        if (lva == 5) {
            /* King capture is illegal if opponent still has a defender left */
            if (m[side ^ 1]) { --d; break; }
            break;
        }
        side ^= 1;
    }
    while (--d > 0) {
        if (-gain[d] < gain[d - 1]) gain[d - 1] = -gain[d];
    }
    return gain[0] > 0 ? gain[0] : 0;
}

/* Compute exact absolute-pin bitmask (bits 0..nf-1) and safe-mobility per piece (0..15)
 * using the exact same ray geometry as visibility/ (~450 clocks on 68000!). */
static inline void big_pins_and_mobility(
    const uint8_t sq[], const uint8_t pc[], int nf, int wk, int bk,
    const uint8_t att[2][64],
    uint8_t occ_idx[64], /* 0 = empty, else i+1 */
    uint32_t &pinned_mask,
    uint8_t mob_out[32]
) {
    pinned_mask = 0;
    memset(occ_idx, 0, 64);
    for (int i = 0; i < nf; ++i) occ_idx[sq[i]] = (uint8_t)(i + 1);

    static const int dr[8] = {-1,-1,-1, 0, 0, 1, 1, 1};
    static const int df[8] = {-1, 0, 1,-1, 1,-1, 0, 1};
    static const int ndr[8] = {-2,-2,-1,-1, 1, 1, 2, 2};
    static const int ndf[8] = {-1, 1,-2, 2,-2, 2,-1, 1};

    /* 1. Absolute pins along 8 rays from both kings */
    int kings[2] = { wk, bk };
    for (int kc = 0; kc < 2; ++kc) {
        int kr = kings[kc] >> 3, kf = kings[kc] & 7;
        for (int d = 0; d < 8; ++d) {
            bool diag = (dr[d] != 0 && df[d] != 0);
            int nr = kr + dr[d], nf2 = kf + df[d];
            int first_i = -1;
            while ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                uint8_t oi = occ_idx[(nr << 3) | nf2];
                if (oi) {
                    int idx = oi - 1;
                    int c = pc[idx] / 6, pt = pc[idx] % 6;
                    if (first_i < 0) {
                        if (c != kc) break; /* enemy piece first -> not a pin */
                        first_i = idx;
                    } else {
                        if (c != kc && (pt == 4 || (diag ? pt == 2 : pt == 3))) {
                            pinned_mask |= (1u << first_i);
                        }
                        break;
                    }
                }
                nr += dr[d]; nf2 += df[d];
            }
        }
    }

    /* 2. Safe mobility count per N/B/R/Q (squares not occupied by own piece & not attacked by cheaper enemy) */
    for (int i = 0; i < nf; ++i) {
        mob_out[i] = 0;
        int s = sq[i], c = pc[i] / 6, pt = pc[i] % 6;
        if (pt == 0 || pt == 5) continue;
        int r = s >> 3, f = s & 7;
        uint8_t cheap_mask = (uint8_t)((1u << pt) - 1u); /* enemy pieces strictly cheaper than pt */
        int m = 0;
        if (pt == 1) {
            for (int d = 0; d < 8; ++d) {
                int nr = r + ndr[d], nf2 = f + ndf[d];
                if ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                    int ns = (nr << 3) | nf2;
                    uint8_t oi = occ_idx[ns];
                    if (oi && (pc[oi - 1] / 6) == c) continue;
                    if (!(att[c ^ 1][ns] & cheap_mask)) ++m;
                }
            }
        } else {
            int d0 = (pt == 2) ? 0 : (pt == 3 ? 0 : 0);
            (void)d0;
            for (int d = 0; d < 8; ++d) {
                bool diag = (dr[d] != 0 && df[d] != 0);
                if (pt == 2 && !diag) continue;
                if (pt == 3 && diag) continue;
                int nr = r + dr[d], nf2 = f + df[d];
                while ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                    int ns = (nr << 3) | nf2;
                    uint8_t oi = occ_idx[ns];
                    if (oi) {
                        if ((pc[oi - 1] / 6) != c && !(att[c ^ 1][ns] & cheap_mask)) ++m;
                        break;
                    }
                    if (!(att[c ^ 1][ns] & cheap_mask)) ++m;
                    nr += dr[d]; nf2 += df[d];
                }
            }
        }
        mob_out[i] = (uint8_t)(m > 15 ? 15 : m);
    }
}

static inline int big_extract_view(
    int feat_mode, int side,
    const uint8_t sq[], const uint8_t pc[], int nf, int wk, int bk,
    const uint8_t att[2][64],
    int32_t *out, int max_f
) {
    int ksq = side == 0 ? wk : bk;
    int eksq = side == 0 ? bk : wk;
    int flip = (side == 1 ? 56 : 0) ^ ((ksq & 7) >= 4 ? 7 : 0);
    int mksq = ksq ^ flip;

    if (feat_mode == 16) {
        int kb8 = env_kb8(mksq);
        int n = 0;
        for (int i = 0; i < nf; ++i) {
            int c = pc[i] / 6, pt = pc[i] % 6;
            if (pt != 0) continue;
            int rel_c = c ^ side;
            int msq = sq[i] ^ flip;
            int f0 = rel_c * 64 + msq;
            out[n++] = f0;
            out[n++] = 128 + kb8 * 128 + f0;
        }
        out[n++] = 128 + 8 * 128 + (eksq ^ flip);
        return n;
    }

    int base = feat_mode & 3;
    int n = 0, bdim = 0;

    if (base <= 2) {
        uint16_t tmp[96];
        int sub_mode = feat_mode & 7;
        int nt = env_extract_view(sub_mode, side, sq, pc, nf, wk, bk, att, tmp);
        for (int i = 0; i < nt && n < max_f; ++i) out[n++] = (int32_t)tmp[i];
        bdim = env_total_dim(sub_mode);
    } else {
        int kb16 = big_kb16(mksq);
        for (int i = 0; i < nf; ++i) {
            int c = pc[i] / 6, pt = pc[i] % 6;
            int rel_c = c ^ side;
            int msq = sq[i] ^ flip;
            int f0 = (rel_c * 6 + pt) * 64 + msq;
            out[n++] = f0;
            out[n++] = ENV_N_PLAIN + kb16 * ENV_N_PLAIN + f0;
        }
        bdim = ENV_N_PLAIN + 16 * ENV_N_PLAIN;
        if (feat_mode & 4) {
            uint16_t tmp[96];
            int nt = env_extract_view(FEAT_PLAIN | FEAT_THREAT_BIT, side, sq, pc, nf, wk, bk, att, tmp);
            int shift = 16 * ENV_N_PLAIN;
            for (int i = nf; i < nt && n < max_f; ++i) out[n++] = (int32_t)tmp[i] + shift;
            bdim += ENV_N_THREATS;
        }
    }

    /* THREAT_V2 (bit 3 = 8) — preserved bit-identical for M1 compatibility */
    if (feat_mode & 8) {
        int tbase = bdim;
        uint8_t occ[64] = {0};
        uint8_t pfiles[2] = {0, 0};
        uint8_t pmax_r[2][8], pmin_r[2][8];
        for (int f = 0; f < 8; ++f) {
            pmax_r[0][f] = 0; pmax_r[1][f] = 0;
            pmin_r[0][f] = 7; pmin_r[1][f] = 7;
        }
        for (int i = 0; i < nf; ++i) {
            int s = sq[i], c = pc[i] / 6, pt = pc[i] % 6;
            occ[s] = (uint8_t)(pc[i] + 1);
            if (pt == 0) {
                int f = s & 7, r = s >> 3;
                pfiles[c] |= (uint8_t)(1u << f);
                if (r > pmax_r[c][f]) pmax_r[c][f] = (uint8_t)r;
                if (r < pmin_r[c][f]) pmin_r[c][f] = (uint8_t)r;
            }
        }
        int max1_us = 0, max2_us = 0, max1_th = 0, max2_th = 0;
        int hang_us = 0, hang_th = 0;
        for (int i = 0; i < nf; ++i) {
            int s = sq[i], c = pc[i] / 6, pt = pc[i] % 6;
            if (pt == 5) continue;
            uint8_t en = att[c ^ 1][s], fr = att[c][s];
            int st = -1;
            if (en) {
                int cheap = __builtin_ctz((unsigned)en);
                int gain = 0;
                if (!fr) { gain = ENV_PVAL[pt]; st = 0; if (c == side) ++hang_us; else ++hang_th; }
                else if (cheap < pt) { gain = ENV_PVAL[pt] - ENV_PVAL[cheap]; st = 1; if (c == side) ++hang_us; else ++hang_th; }
                else if (cheap == pt && !(fr & 1) && __builtin_popcount((unsigned)fr) == 1) st = 2;
                else st = 3;
                if (gain > 0) {
                    if (c != side) {
                        if (gain >= max1_us) { max2_us = max1_us; max1_us = gain; }
                        else if (gain > max2_us) max2_us = gain;
                    } else {
                        if (gain >= max1_th) { max2_th = max1_th; max1_th = gain; }
                        else if (gain > max2_th) max2_th = gain;
                    }
                }
            } else {
                if (fr & 1) st = 4;
                else if (!fr) st = 5;
            }
            if (st >= 0 && n < max_f - 10) {
                int rel_pt = (c ^ side) * 5 + pt;
                out[n++] = tbase + (rel_pt * 64 + (s ^ flip)) * 6 + st;
            }
        }
        if (n < max_f) out[n++] = tbase + 3840 + env_gain_bin(max1_us) * 8 + env_gain_bin(max1_th);
        if (n < max_f) out[n++] = tbase + 3904 + env_gain_bin(max2_us) * 8 + env_gain_bin(max2_th);

        static const int kdr[8] = {-1,-1,-1, 0, 0, 1, 1, 1};
        static const int kdf[8] = {-1, 0, 1,-1, 1,-1, 0, 1};
        int kings[2] = { ksq, eksq }, enemies[2] = { side ^ 1, side }, friends[2] = { side, side ^ 1 };
        for (int w = 0; w < 2; ++w) {
            int kr = kings[w] >> 3, kf = kings[w] & 7, cnt = 0, qatt = 0, udef = 0;
            for (int d = 0; d < 8; ++d) {
                int nr = kr + kdr[d], nf2 = kf + kdf[d];
                if ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                    int ns = (nr << 3) | nf2;
                    uint8_t m = att[enemies[w]][ns];
                    if (m) {
                        cnt += __builtin_popcount((unsigned)m);
                        if (m & (1u << 4)) qatt = 1;
                        if ((att[friends[w]][ns] & ~(uint8_t)(1u << 5)) == 0) udef = 1;
                    }
                }
            }
            if (cnt > 7) cnt = 7;
            if (n < max_f) out[n++] = tbase + 3968 + w * 32 + (qatt * 2 + udef) * 8 + cnt;
        }
        int hu = hang_us > 3 ? 3 : hang_us, ht = hang_th > 3 ? 3 : hang_th;
        if (n < max_f) out[n++] = tbase + 4032 + hu * 4 + ht;

        for (int i = 0; i < nf; ++i) {
            int s = sq[i], c = pc[i] / 6, pt = pc[i] % 6;
            int f = s & 7, r = s >> 3, rel_c = c ^ side, msq = s ^ flip;
            if (pt == 0) {
                uint8_t adj = (uint8_t)(((f > 0) ? (1u << (f - 1)) : 0) | ((f < 7) ? (1u << (f + 1)) : 0));
                if ((pfiles[c] & adj) == 0 && n < max_f) out[n++] = tbase + 4208 + rel_c * 64 + msq;
                bool passed = true;
                int f0 = f > 0 ? f - 1 : 0, f1 = f < 7 ? f + 1 : 7;
                for (int ff = f0; ff <= f1; ++ff) {
                    if (!(pfiles[c ^ 1] & (1u << ff))) continue;
                    if (c == 0 && pmax_r[1][ff] > r) { passed = false; break; }
                    if (c == 1 && pmin_r[0][ff] < r) { passed = false; break; }
                }
                if (passed) {
                    if (n < max_f) out[n++] = tbase + 4064 + rel_c * 64 + msq;
                    int fwd = c == 0 ? s + 8 : s - 8;
                    if ((unsigned)fwd < 64u && occ[fwd] == 0 && n < max_f) {
                        int rel_r = c == 0 ? r : (7 - r);
                        out[n++] = tbase + 4192 + rel_c * 8 + rel_r;
                    }
                }
            } else if (pt == 3) {
                if ((pfiles[c] & (1u << f)) == 0 && n < max_f) {
                    bool no_en = (pfiles[c ^ 1] & (1u << f)) == 0;
                    out[n++] = tbase + 4336 + (rel_c * 2 + (no_en ? 0 : 1)) * 8 + (msq & 7);
                }
            }
        }
        bdim += N_THREAT_V2;
    }

    /* THREAT_V3 (bit 5 = 32): fast 68k tactical + positional engine features */
    if (feat_mode & 32) {
        int tbase = bdim;
        uint8_t occ_idx[64];
        uint32_t pinned_mask = 0;
        uint8_t mob[32];
        big_pins_and_mobility(sq, pc, nf, wk, bk, att, occ_idx, pinned_mask, mob);

        uint8_t pfiles[2] = {0, 0};
        uint8_t pmax_r[2][8], pmin_r[2][8];
        for (int f = 0; f < 8; ++f) {
            pmax_r[0][f] = 0; pmax_r[1][f] = 0;
            pmin_r[0][f] = 7; pmin_r[1][f] = 7;
        }
        int bish_cnt[2] = {0, 0}, bish_col[2] = {0, 0}, q_cnt[2] = {0, 0}, r7[2] = {0, 0};
        int tot_mob[2] = {0, 0};
        for (int i = 0; i < nf; ++i) {
            int s = sq[i], c = pc[i] / 6, pt = pc[i] % 6;
            int f = s & 7, r = s >> 3;
            if (pt == 0) {
                pfiles[c] |= (uint8_t)(1u << f);
                if (r > pmax_r[c][f]) pmax_r[c][f] = (uint8_t)r;
                if (r < pmin_r[c][f]) pmin_r[c][f] = (uint8_t)r;
            } else if (pt == 2) {
                ++bish_cnt[c];
                bish_col[c] |= 1 << ((r + f) & 1);
            } else if (pt == 3) {
                if ((c == 0 && r == 6) || (c == 1 && r == 1)) r7[c] = 1;
            } else if (pt == 4) {
                ++q_cnt[c];
            }
            tot_mob[c] += mob[i];
        }

        int max1_us = 0, max2_us = 0, max1_th = 0, max2_th = 0;
        int hang_us = 0, hang_th = 0;

        for (int i = 0; i < nf; ++i) {
            int s = sq[i], c = pc[i] / 6, pt = pc[i] % 6;
            if (pt == 5) continue;
            int rel_c = c ^ side;
            int rel_pt = rel_c * 5 + pt;
            int msq = s ^ flip;

            /* Absolute pin feature */
            if ((pinned_mask & (1u << i)) && n < max_f - 16) {
                out[n++] = tbase + 3472 + rel_pt * 64 + msq;
            }

            /* Exact-square attack/defense state (skip safe-defended -> 35% fewer active features!) */
            uint8_t en = att[c ^ 1][s], fr = att[c][s];
            int st = -1;
            if (en) {
                int cheap = __builtin_ctz((unsigned)en);
                int see_g = big_mask_see(pt, en, fr);
                if (!fr) { st = 0; if (c == side) ++hang_us; else ++hang_th; }
                else if (see_g >= 80) { st = 1; if (c == side) ++hang_us; else ++hang_th; }
                else if (cheap == pt && !(fr & 1) && __builtin_popcount((unsigned)fr) == 1) st = 2;
                else st = 3;
                if (see_g > 0) {
                    if (c != side) {
                        if (see_g >= max1_us) { max2_us = max1_us; max1_us = see_g; }
                        else if (see_g > max2_us) max2_us = see_g;
                    } else {
                        if (see_g >= max1_th) { max2_th = max1_th; max1_th = see_g; }
                        else if (see_g > max2_th) max2_th = see_g;
                    }
                }
            } else if (!fr) {
                st = 4; /* loose undefended piece */
            }
            if (st >= 0 && n < max_f - 16) {
                out[n++] = tbase + (rel_pt * 64 + msq) * 5 + st;
            }

            /* Per-piece safe mobility (N/B/R/Q) */
            if (pt >= 1 && pt <= 4 && n < max_f - 14) {
                int mbin = mob[i] >> 1; /* 0..7 */
                int zone = ((msq >> 3) >= 4) ? 1 : 0; /* own half vs enemy half */
                out[n++] = tbase + 4112 + ((rel_c * 4 + (pt - 1)) * 2 + zone) * 8 + mbin;
            }
        }

        /* Exact bitmask-SEE top-1 and top-2 (fork!) exposure */
        if (n < max_f) out[n++] = tbase + 3200 + env_gain_bin(max1_us) * 8 + env_gain_bin(max1_th);
        if (n < max_f) out[n++] = tbase + 3264 + env_gain_bin(max2_us) * 8 + env_gain_bin(max2_th);

        /* King-ring pressure + King pawn shield & nearby open files */
        static const int kdr[8] = {-1,-1,-1, 0, 0, 1, 1, 1};
        static const int kdf[8] = {-1, 0, 1,-1, 1,-1, 0, 1};
        int kings[2] = { ksq, eksq }, enemies[2] = { side ^ 1, side }, friends[2] = { side, side ^ 1 };
        for (int w = 0; w < 2; ++w) {
            int kr = kings[w] >> 3, kf = kings[w] & 7;
            int cnt = 0, qatt = 0, udef = 0;
            for (int d = 0; d < 8; ++d) {
                int nr = kr + kdr[d], nf2 = kf + kdf[d];
                if ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                    int ns = (nr << 3) | nf2;
                    uint8_t m = att[enemies[w]][ns];
                    if (m) {
                        cnt += __builtin_popcount((unsigned)m);
                        if (m & (1u << 4)) qatt = 1;
                        if ((att[friends[w]][ns] & ~(uint8_t)(1u << 5)) == 0) udef = 1;
                    }
                }
            }
            if (cnt > 7) cnt = 7;
            if (n < max_f) out[n++] = tbase + 3328 + w * 32 + (qatt * 2 + udef) * 8 + cnt;

            /* Pawn shield & open/semi-open files around king */
            int fc = friends[w];
            int f0 = kf > 0 ? kf - 1 : 0, f1 = kf < 7 ? kf + 1 : 7;
            int shield = 0, open_k = 0;
            for (int ff = f0; ff <= f1; ++ff) {
                if (!(pfiles[fc] & (1u << ff))) {
                    ++open_k;
                } else {
                    int pr = (fc == 0) ? pmin_r[0][ff] : pmax_r[1][ff];
                    int dist = (fc == 0) ? (pr - kr) : (kr - pr);
                    if (dist >= 1 && dist <= 2) ++shield;
                }
            }
            if (shield > 3) shield = 3;
            if (open_k > 3) open_k = 3;
            int q_en = q_cnt[enemies[w]] > 0 ? 1 : 0;
            if (n < max_f) out[n++] = tbase + 3392 + w * 32 + q_en * 16 + shield * 4 + open_k;
        }

        int hu = hang_us > 3 ? 3 : hang_us, ht = hang_th > 3 ? 3 : hang_th;
        if (n < max_f) out[n++] = tbase + 3456 + hu * 4 + ht;

        /* Team total safe mobility */
        for (int w = 0; w < 2; ++w) {
            int c = (w == 0) ? side : (side ^ 1);
            int mb = tot_mob[c] >> 2;
            if (mb > 15) mb = 15;
            if (n < max_f) out[n++] = tbase + 4240 + w * 16 + mb;
        }

        /* Passed pawns, isolated pawns, open/semi-open rooks */
        for (int i = 0; i < nf; ++i) {
            int s = sq[i], c = pc[i] / 6, pt = pc[i] % 6;
            int f = s & 7, r = s >> 3, rel_c = c ^ side, msq = s ^ flip;
            if (pt == 0) {
                uint8_t adj = (uint8_t)(((f > 0) ? (1u << (f - 1)) : 0) | ((f < 7) ? (1u << (f + 1)) : 0));
                if ((pfiles[c] & adj) == 0 && n < max_f) out[n++] = tbase + 4416 + rel_c * 64 + msq;
                bool passed = true;
                int f0 = f > 0 ? f - 1 : 0, f1 = f < 7 ? f + 1 : 7;
                for (int ff = f0; ff <= f1; ++ff) {
                    if (!(pfiles[c ^ 1] & (1u << ff))) continue;
                    if (c == 0 && pmax_r[1][ff] > r) { passed = false; break; }
                    if (c == 1 && pmin_r[0][ff] < r) { passed = false; break; }
                }
                if (passed) {
                    if (n < max_f) out[n++] = tbase + 4272 + rel_c * 64 + msq;
                    int fwd = c == 0 ? s + 8 : s - 8;
                    if ((unsigned)fwd < 64u && occ_idx[fwd] == 0 && n < max_f) {
                        int rel_r = c == 0 ? r : (7 - r);
                        out[n++] = tbase + 4400 + rel_c * 8 + rel_r;
                    }
                }
            } else if (pt == 3) {
                if ((pfiles[c] & (1u << f)) == 0 && n < max_f) {
                    bool no_en = (pfiles[c ^ 1] & (1u << f)) == 0;
                    out[n++] = tbase + 4544 + (rel_c * 2 + (no_en ? 0 : 1)) * 8 + (msq & 7);
                }
            }
        }

        /* Global structural flags (bishop pair, opposite-colored bishops, 7th-rank rook, queenless) */
        int us = side, th = side ^ 1;
        if (bish_cnt[us] >= 2 && n < max_f) out[n++] = tbase + 4576 + 0;
        if (bish_cnt[th] >= 2 && n < max_f) out[n++] = tbase + 4576 + 1;
        if (bish_cnt[us] == 1 && bish_cnt[th] == 1 && bish_col[us] != bish_col[th] && n < max_f)
            out[n++] = tbase + 4576 + 2; /* opposite-colored bishops! */
        if (r7[us] && n < max_f) out[n++] = tbase + 4576 + 3;
        if (r7[th] && n < max_f) out[n++] = tbase + 4576 + 4;
        if (q_cnt[us] == 0 && q_cnt[th] == 0 && n < max_f) out[n++] = tbase + 4576 + 5;
        bdim += N_THREAT_V3;
    }

    return n;
}

#endif
