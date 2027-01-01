/* C++20 bridge exposing HybridKB8GNN (.hgnn) evaluation to C11 play_big.c (play_hybrid.exe).
 * Exact bit-for-bit match to train_hybrid_gnn.py (Dual-perspective KB8->H_pos + R-round 8-relation
 * PieceGNN + 8-bucket L2->L3 fusion with 3-bit quantization). */
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>

#include "env_arch.h"

static constexpr uint32_t HGNN_MAGIC = 0x48474E31u;

static inline float hq3(float x) {
    if (x <= 0.0f) return 0.0f;
    if (x >= 1.0f) return 1.0f;
    return rintf(x * 7.0f) * (1.0f / 7.0f);
}

struct HybridNetC {
    int32_t H_pos = 0, D = 0, rounds = 0, l2 = 0, l3 = 0, qat = 0;
    std::vector<float> pos_plain, pos_kb8, b0_pos;
    std::vector<float> w1, u1, h1;
    float b1[8] = {0};
    std::vector<float> g_plain, g_kb8, g_flags, gb0;
    std::vector<float> w_rel, w_self, b_mp;
    std::vector<float> w_pc, u_pc;
    std::vector<float> w2, b2, w3, b3, w3_out;
    float cal_g[8] = {1,1,1,1,1,1,1,1};
    float cal_t[8] = {0,0,0,0,0,0,0,0};

    bool load(const char *path) {
        FILE *f = fopen(path, "rb");
        if (!f) return false;
        int32_t hdr[8];
        if (fread(hdr, 4, 8, f) != 8 || (uint32_t)hdr[0] != HGNN_MAGIC) { fclose(f); return false; }
        H_pos = hdr[1]; D = hdr[2]; rounds = hdr[3]; l2 = hdr[4]; l3 = hdr[5]; qat = hdr[6];
        auto rd = [&](std::vector<float> &v, size_t n) { v.resize(n); return fread(v.data(), 4, n, f) == n; };
        int l2_in = 2 * H_pos + 4 * D;
        bool ok = true;
        ok &= rd(pos_plain, 768 * H_pos) && rd(pos_kb8, 6144 * H_pos) && rd(b0_pos, H_pos);
        ok &= rd(w1, 8 * 2 * H_pos) && rd(u1, 8 * 2 * H_pos) && rd(h1, 8 * 2 * H_pos) && (fread(b1, 4, 8, f) == 8);
        ok &= rd(g_plain, 768 * D) && rd(g_kb8, 6144 * D) && rd(g_flags, 256 * D) && rd(gb0, D);
        ok &= rd(w_rel, (size_t)rounds * 8 * D * D) && rd(w_self, (size_t)rounds * D * D) && rd(b_mp, (size_t)rounds * D);
        ok &= rd(w_pc, 8 * D) && rd(u_pc, 8 * D);
        ok &= rd(w2, (size_t)8 * l2_in * l2) && rd(b2, 8 * l2);
        ok &= rd(w3, (size_t)8 * 2 * l2 * l3) && rd(b3, 8 * l3) && rd(w3_out, 8 * 2 * l3);
        ok &= (fread(cal_g, 4, 8, f) == 8) && (fread(cal_t, 4, 8, f) == 8);
        fclose(f);
        return ok;
    }

    int eval(const uint8_t sq[], const uint8_t pc[], int nf, int stm, int wk, int bk, int bkt, int mat_white) const {
        /* 1. Extract 8-relation attack graph & dual-perspective tokens (exact match to hybrid_loader.cpp!) */
        uint32_t adj[8][32];
        memset(adj, 0, sizeof(adj));
        uint8_t occ[64] = {0}, att[2][64], pfiles[2] = {0, 0}, pmax_r[2][8], pmin_r[2][8];
        memset(att, 0, sizeof(att));
        for (int f = 0; f < 8; ++f) { pmax_r[0][f] = 0; pmax_r[1][f] = 0; pmin_r[0][f] = 7; pmin_r[1][f] = 7; }
        int kidx[2] = {-1, -1};
        for (int i = 0; i < nf; ++i) {
            occ[sq[i]] = (uint8_t)(i + 1);
            int c = pc[i] / 6, pt = pc[i] % 6;
            if (pt == 5) kidx[c] = i;
            if (pt == 0) {
                int f = sq[i] & 7, r = sq[i] >> 3;
                pfiles[c] |= (uint8_t)(1u << f);
                if (r > pmax_r[c][f]) pmax_r[c][f] = (uint8_t)r;
                if (r < pmin_r[c][f]) pmin_r[c][f] = (uint8_t)r;
            }
        }
        static const int dr[8] = {-1,-1,-1, 0, 0, 1, 1, 1}, df[8] = {-1, 0, 1,-1, 1,-1, 0, 1};
        static const int ndr[8] = {-2,-2,-1,-1, 1, 1, 2, 2}, ndf[8] = {-1, 1,-2, 2,-2, 2,-1, 1};
        uint8_t kring[64] = {0};
        int kb2[2] = {wk, bk};
        for (int kc = 0; kc < 2; ++kc) {
            int kr = kb2[kc] >> 3, kf = kb2[kc] & 7;
            for (int d = 0; d < 8; ++d) {
                int nr = kr + dr[d], nf2 = kf + df[d];
                if ((unsigned)nr < 8u && (unsigned)nf2 < 8u) kring[(nr << 3) | nf2] |= (uint8_t)(1u << kc);
            }
        }
        auto add_direct = [&](int u, int uc, int ns) {
            att[uc][ns] |= (uint8_t)(1u << (pc[u] % 6));
            uint8_t kr = kring[ns];
            if (kr) {
                if ((kr & 1) && kidx[0] >= 0 && u != kidx[0]) adj[7][kidx[0]] |= (1u << u);
                if ((kr & 2) && kidx[1] >= 0 && u != kidx[1]) adj[7][kidx[1]] |= (1u << u);
            }
            uint8_t oi = occ[ns];
            if (oi) {
                int v = oi - 1;
                if ((pc[v] / 6) != uc) { adj[0][v] |= (1u << u); adj[1][u] |= (1u << v); }
                else                   { adj[2][v] |= (1u << u); adj[3][u] |= (1u << v); }
            }
        };
        uint8_t mob[32] = {0};
        for (int u = 0; u < nf; ++u) {
            int s = sq[u], c = pc[u] / 6, pt = pc[u] % 6, r = s >> 3, f = s & 7;
            if (pt == 0) {
                int nr = r + (c == 0 ? 1 : -1);
                if ((unsigned)nr < 8u) {
                    if (f > 0) add_direct(u, c, (nr << 3) | (f - 1));
                    if (f < 7) add_direct(u, c, (nr << 3) | (f + 1));
                }
            } else if (pt == 1) {
                int m = 0;
                for (int d = 0; d < 8; ++d) {
                    int nr = r + ndr[d], nf2 = f + ndf[d];
                    if ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                        int ns = (nr << 3) | nf2; add_direct(u, c, ns);
                        if (!occ[ns] || (pc[occ[ns] - 1] / 6) != c) ++m;
                    }
                }
                mob[u] = (uint8_t)m;
            } else if (pt == 5) {
                for (int d = 0; d < 8; ++d) {
                    int nr = r + dr[d], nf2 = f + df[d];
                    if ((unsigned)nr < 8u && (unsigned)nf2 < 8u) add_direct(u, c, (nr << 3) | nf2);
                }
            } else {
                int m = 0;
                for (int d = 0; d < 8; ++d) {
                    bool diag = (dr[d] != 0 && df[d] != 0);
                    if ((pt == 2 && !diag) || (pt == 3 && diag)) continue;
                    int nr = r + dr[d], nf2 = f + df[d], first_v = -1;
                    while ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                        int ns = (nr << 3) | nf2; uint8_t oi = occ[ns];
                        if (first_v < 0) {
                            add_direct(u, c, ns);
                            if (oi) { first_v = oi - 1; if ((pc[first_v] / 6) != c) ++m; } else ++m;
                        } else if (oi) {
                            int v2 = oi - 1;
                            if ((pc[v2] / 6) == c) adj[4][v2] |= (1u << u);
                            else { adj[5][v2] |= (1u << u); adj[6][first_v] |= (1u << u); adj[6][first_v] |= (1u << v2); }
                            break;
                        }
                        nr += dr[d]; nf2 += df[d];
                    }
                }
                mob[u] = (uint8_t)(m > 15 ? 15 : m);
            }
        }

        int ksq_u = stm == 0 ? wk : bk, flip_u = (stm == 1 ? 56 : 0) ^ ((ksq_u & 7) >= 4 ? 7 : 0), kb8_u = env_kb8(ksq_u ^ flip_u);
        int opp = stm ^ 1, ksq_t = opp == 0 ? wk : bk, flip_t = (opp == 1 ? 56 : 0) ^ ((ksq_t & 7) >= 4 ? 7 : 0), kb8_t = env_kb8(ksq_t ^ flip_t);

        /* 2. Stream 1 (KB8 -> H_pos) + Stream 2 Round 0 */
        float au[256], at[256];
        memcpy(au, b0_pos.data(), (size_t)H_pos * 4);
        memcpy(at, b0_pos.data(), (size_t)H_pos * 4);
        float h[32][32];
        uint8_t fl[32];

        for (int i = 0; i < nf; ++i) {
            int s = sq[i], c = pc[i] / 6, pt = pc[i] % 6;
            int rel_u = c ^ stm, f0_u = (rel_u * 6 + pt) * 64 + (s ^ flip_u), tok_u = kb8_u * 768 + f0_u;
            int rel_t = c ^ opp, f0_t = (rel_t * 6 + pt) * 64 + (s ^ flip_t), tok_t = kb8_t * 768 + f0_t;

            const float *ppu = pos_plain.data() + (size_t)f0_u * H_pos;
            const float *pku = pos_kb8.data() + (size_t)tok_u * H_pos;
            const float *ppt = pos_plain.data() + (size_t)f0_t * H_pos;
            const float *pkt = pos_kb8.data() + (size_t)tok_t * H_pos;
            for (int j = 0; j < H_pos; ++j) { au[j] += ppu[j] + pku[j]; at[j] += ppt[j] + pkt[j]; }

            uint8_t fbits = 0;
            if (rel_u == 0) fbits |= 1;
            if (att[c ^ 1][s] & 1) fbits |= 2;
            if (att[c][s] == 0) fbits |= 4;
            if (pt == 0) {
                int f = s & 7, r = s >> 3;
                uint8_t af = (uint8_t)(((f > 0) ? (1u << (f - 1)) : 0) | ((f < 7) ? (1u << (f + 1)) : 0));
                if ((pfiles[c] & af) == 0) fbits |= 16;
                bool passed = true;
                for (int ff = (f > 0 ? f - 1 : 0); ff <= (f < 7 ? f + 1 : 7); ++ff) {
                    if (!(pfiles[c ^ 1] & (1u << ff))) continue;
                    if ((c == 0 && pmax_r[1][ff] > r) || (c == 1 && pmin_r[0][ff] < r)) { passed = false; break; }
                }
                if (passed) fbits |= 8;
            }
            uint8_t mb = mob[i] >> 1; if (mb > 7) mb = 7;
            fbits |= (uint8_t)(mb << 5);
            fl[i] = fbits;

            const float *gp = g_plain.data() + (size_t)f0_u * D;
            const float *gk = g_kb8.data() + (size_t)tok_u * D;
            const float *gf = g_flags.data() + (size_t)fbits * D;
            for (int d = 0; d < D; ++d) {
                float v = gp[d] + gk[d] + gf[d] + gb0[d];
                h[i][d] = v < 0.0f ? 0.0f : (v > 1.0f ? 1.0f : v);
            }
        }
        for (int j = 0; j < H_pos; ++j) {
            au[j] = au[j] < 0.0f ? 0.0f : (au[j] > 1.0f ? 1.0f : au[j]);
            at[j] = at[j] < 0.0f ? 0.0f : (at[j] > 1.0f ? 1.0f : at[j]);
        }

        /* 3. Stream 2: R rounds of sparse pre-projected message passing (exact 68k execution order!) */
        for (int r = 0; r < rounds; ++r) {
            float hq[32][32];
            for (int i = 0; i < nf; ++i)
                for (int d = 0; d < D; ++d)
                    hq[i][d] = qat ? hq3(h[i][d]) : h[i][d];

            float nxt[32][32];
            const float *ws = w_self.data() + (size_t)r * D * D;
            const float *bm = b_mp.data() + (size_t)r * D;
            for (int i = 0; i < nf; ++i) {
                for (int k = 0; k < D; ++k) nxt[i][k] = h[i][k] + bm[k];
                for (int d = 0; d < D; ++d) {
                    float x = hq[i][d]; if (x == 0.0f) continue;
                    const float *row = ws + (size_t)d * D;
                    for (int k = 0; k < D; ++k) nxt[i][k] += x * row[k];
                }
            }
            /* Only project (u, rel) that actually have outgoing edges! */
            for (int rel = 0; rel < 8; ++rel) {
                uint32_t any_src = 0;
                for (int v = 0; v < nf; ++v) any_src |= adj[rel][v];
                if (!any_src) continue;
                float msg[32][32];
                const float *wr = w_rel.data() + ((size_t)r * 8 + rel) * D * D;
                for (uint32_t m = any_src; m; m &= m - 1) {
                    int u = __builtin_ctz(m);
                    memset(msg[u], 0, (size_t)D * 4);
                    for (int d = 0; d < D; ++d) {
                        float x = hq[u][d]; if (x == 0.0f) continue;
                        const float *row = wr + (size_t)d * D;
                        for (int k = 0; k < D; ++k) msg[u][k] += x * row[k];
                    }
                }
                for (int v = 0; v < nf; ++v) {
                    for (uint32_t m = adj[rel][v]; m; m &= m - 1) {
                        int u = __builtin_ctz(m);
                        for (int k = 0; k < D; ++k) nxt[v][k] += msg[u][k];
                    }
                }
            }
            for (int i = 0; i < nf; ++i)
                for (int k = 0; k < D; ++k)
                    h[i][k] = nxt[i][k] < 0.0f ? 0.0f : (nxt[i][k] > 1.0f ? 1.0f : nxt[i][k]);
        }

        /* 4. Linear skip + Per-piece dynamic value + Joint 8-bucket L2->L3 */
        size_t boff = (size_t)bkt * 2 * H_pos;
        const float *wu = w1.data() + boff, *wt = wu + H_pos;
        const float *uu = u1.data() + boff, *ut = uu + H_pos;
        const float *hu = h1.data() + boff, *ht = hu + H_pos;
        float o = b1[bkt];
        for (int j = 0; j < H_pos; ++j) {
            float x = au[j], y = at[j];
            float hx = x > 0.5f ? x - 0.5f : 0.0f, hy = y > 0.5f ? y - 0.5f : 0.0f;
            o += wu[j]*x*x + wt[j]*y*y + uu[j]*x + ut[j]*y + hu[j]*hx*hx + ht[j]*hy*hy;
        }
        const float *wp = w_pc.data() + (size_t)bkt * D, *up = u_pc.data() + (size_t)bkt * D;
        float sum_o[32] = {0}, max_o[32] = {0}, sum_e[32] = {0}, max_e[32] = {0};
        for (int i = 0; i < nf; ++i) {
            bool own = (fl[i] & 1) != 0;
            for (int d = 0; d < D; ++d) {
                float v = h[i][d];
                o += wp[d] * v * v + up[d] * v;
                if (own) { sum_o[d] += v; if (v > max_o[d]) max_o[d] = v; }
                else     { sum_e[d] += v; if (v > max_e[d]) max_e[d] = v; }
            }
        }
        float xj[640];
        int p = 0;
        for (int j = 0; j < H_pos; ++j) xj[p++] = qat ? hq3(au[j]) : au[j];
        for (int j = 0; j < H_pos; ++j) xj[p++] = qat ? hq3(at[j]) : at[j];
        for (int d = 0; d < D; ++d) xj[p++] = sum_o[d] * 0.125f;
        for (int d = 0; d < D; ++d) xj[p++] = max_o[d];
        for (int d = 0; d < D; ++d) xj[p++] = sum_e[d] * 0.125f;
        for (int d = 0; d < D; ++d) xj[p++] = max_e[d];

        int l2_in = p;
        float h2[64];
        memcpy(h2, b2.data() + (size_t)bkt * l2, (size_t)l2 * 4);
        const float *w2p = w2.data() + (size_t)bkt * l2_in * l2;
        for (int i = 0; i < l2_in; ++i) {
            float xi = xj[i]; if (xi == 0.0f) continue;
            const float *row = w2p + (size_t)i * l2;
            for (int k = 0; k < l2; ++k) h2[k] += xi * row[k];
        }
        float z2[128];
        for (int k = 0; k < l2; ++k) {
            float v = h2[k] < 0.0f ? 0.0f : (h2[k] > 1.0f ? 1.0f : h2[k]);
            z2[k] = v; z2[l2 + k] = v * v;
        }
        float h3[64];
        memcpy(h3, b3.data() + (size_t)bkt * l3, (size_t)l3 * 4);
        const float *w3p = w3.data() + (size_t)bkt * 2 * l2 * l3;
        for (int i = 0; i < 2 * l2; ++i) {
            float zi = z2[i]; if (zi == 0.0f) continue;
            const float *row = w3p + (size_t)i * l3;
            for (int k = 0; k < l3; ++k) h3[k] += zi * row[k];
        }
        const float *wo = w3_out.data() + (size_t)bkt * 2 * l3;
        for (int k = 0; k < l3; ++k) {
            float v = h3[k] < 0.0f ? 0.0f : (h3[k] > 1.0f ? 1.0f : h3[k]);
            o += wo[k] * v + wo[l3 + k] * v * v;
        }
        float mat_stm = (float)(stm ? -mat_white : mat_white);
        float val = mat_stm + (o * 400.0f) * cal_g[bkt] + cal_t[bkt];
        int iv = (int)lrintf(val);
        return iv < -20000 ? -20000 : (iv > 20000 ? 20000 : iv);
    }
};

static HybridNetC g_hnet;

extern "C" {
int big_load(const char *path) { return g_hnet.load(path) ? 1 : 0; }
int pk_load(const char *) { return 0; }
int big_eval_raw(const uint8_t sq[], const uint8_t pc[], int nf, int side, int wk, int bk, int bkt, int mat_white) {
    return g_hnet.eval(sq, pc, nf, side, wk, bk, bkt, mat_white);
}
int pk_eval_raw(const uint8_t *, const uint8_t *, int, int, int, int, int) { return 0; }
}
