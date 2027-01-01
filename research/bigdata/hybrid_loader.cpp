/* Dual-perspective KB8 + 8-Relation Chess Attack-Graph Extractor for HybridKB8GNN
 * (Incremental Dual-Perspective KB8->128 Positional Stream + 2-Round PieceGNN Tactical Graph). */
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <string>
#include <vector>

#include "sf_lib/binpack.h"
#include "env_arch.h"

static constexpr int16_t HER_MAT[6] = { 94, 338, 353, 518, 981, 0 };
static constexpr uint8_t PHASE_W[6] = { 0, 1, 1, 2, 4, 0 };
static constexpr uint8_t PHASE_BKT[25] = {
    0, 1, 1, 1, 2, 2, 2, 3,
    3, 3, 4, 4, 4, 5, 5, 5,
    6, 6, 6, 6, 7, 7, 7, 7, 7
};

static void build_hybrid_graph(
    const uint8_t sq[], const uint8_t pc[], int nf, int stm, int wk, int bk,
    int32_t us_tok[32],    /* [0..6143] STM kb8*768 + f0 (6144 pad) */
    int32_t us_plain[32],  /* [0..767]  STM f0 (768 pad) */
    int32_t th_tok[32],    /* [0..6143] OPP kb8*768 + f0 (6144 pad) */
    int32_t th_plain[32],  /* [0..767]  OPP f0 (768 pad) */
    uint8_t node_flags[32],
    uint8_t node_mask[32],
    uint32_t adj[8][32]
) {
    memset(adj, 0, sizeof(uint32_t) * 8 * 32);
    memset(node_mask, 0, 32);
    memset(node_flags, 0, 32);
    for (int i = 0; i < 32; ++i) {
        us_tok[i] = 6144; us_plain[i] = 768;
        th_tok[i] = 6144; th_plain[i] = 768;
    }

    uint8_t occ[64] = {0};
    uint8_t att[2][64];
    memset(att, 0, 128);
    uint8_t pfiles[2] = {0, 0}, pmax_r[2][8], pmin_r[2][8];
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

    static const int dr[8] = {-1,-1,-1, 0, 0, 1, 1, 1};
    static const int df[8] = {-1, 0, 1,-1, 1,-1, 0, 1};
    static const int ndr[8] = {-2,-2,-1,-1, 1, 1, 2, 2};
    static const int ndf[8] = {-1, 1,-2, 2,-2, 2,-1, 1};

    uint8_t kring[64] = {0};
    int ksq_both[2] = { wk, bk };
    for (int kc = 0; kc < 2; ++kc) {
        int kr = ksq_both[kc] >> 3, kf = ksq_both[kc] & 7;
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
            int vc = pc[v] / 6;
            if (vc != uc) {
                adj[0][v] |= (1u << u);
                adj[1][u] |= (1u << v);
            } else {
                adj[2][v] |= (1u << u);
                adj[3][u] |= (1u << v);
            }
        }
    };

    uint8_t mob[32] = {0};
    for (int u = 0; u < nf; ++u) {
        int s = sq[u], c = pc[u] / 6, pt = pc[u] % 6;
        int r = s >> 3, f = s & 7;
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
                    int ns = (nr << 3) | nf2;
                    add_direct(u, c, ns);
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
                if (pt == 2 && !diag) continue;
                if (pt == 3 && diag) continue;
                int nr = r + dr[d], nf2 = f + df[d];
                int first_v = -1;
                while ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                    int ns = (nr << 3) | nf2;
                    uint8_t oi = occ[ns];
                    if (first_v < 0) {
                        add_direct(u, c, ns);
                        if (oi) { first_v = oi - 1; if ((pc[first_v] / 6) != c) ++m; }
                        else ++m;
                    } else if (oi) {
                        int v2 = oi - 1;
                        if ((pc[v2] / 6) == c) {
                            adj[4][v2] |= (1u << u);
                        } else {
                            adj[5][v2] |= (1u << u);
                            adj[6][first_v] |= (1u << u);
                            adj[6][first_v] |= (1u << v2);
                        }
                        break;
                    }
                    nr += dr[d]; nf2 += df[d];
                }
            }
            mob[u] = (uint8_t)(m > 15 ? 15 : m);
        }
    }

    /* Dual king-relative perspectives: us = stm, th = stm ^ 1 */
    int ksq_u = (stm == 0) ? wk : bk;
    int flip_u = (stm == 1 ? 56 : 0) ^ ((ksq_u & 7) >= 4 ? 7 : 0);
    int kb8_u = env_kb8(ksq_u ^ flip_u);

    int opp = stm ^ 1;
    int ksq_t = (opp == 0) ? wk : bk;
    int flip_t = (opp == 1 ? 56 : 0) ^ ((ksq_t & 7) >= 4 ? 7 : 0);
    int kb8_t = env_kb8(ksq_t ^ flip_t);

    for (int i = 0; i < nf; ++i) {
        int s = sq[i], c = pc[i] / 6, pt = pc[i] % 6;
        node_mask[i] = 1;

        int rel_u = c ^ stm;
        int f0_u = (rel_u * 6 + pt) * 64 + (s ^ flip_u);
        us_plain[i] = f0_u;
        us_tok[i] = kb8_u * 768 + f0_u;

        int rel_t = c ^ opp;
        int f0_t = (rel_t * 6 + pt) * 64 + (s ^ flip_t);
        th_plain[i] = f0_t;
        th_tok[i] = kb8_t * 768 + f0_t;

        uint8_t fl = 0;
        if (rel_u == 0) fl |= 1;
        if (att[c ^ 1][s] & 1) fl |= 2;
        if (att[c][s] == 0) fl |= 4;
        if (pt == 0) {
            int f = s & 7, r = s >> 3;
            uint8_t adj_f = (uint8_t)(((f > 0) ? (1u << (f - 1)) : 0) | ((f < 7) ? (1u << (f + 1)) : 0));
            if ((pfiles[c] & adj_f) == 0) fl |= 16;
            bool passed = true;
            int f0_ = f > 0 ? f - 1 : 0, f1_ = f < 7 ? f + 1 : 7;
            for (int ff = f0_; ff <= f1_; ++ff) {
                if (!(pfiles[c ^ 1] & (1u << ff))) continue;
                if (c == 0 && pmax_r[1][ff] > r) { passed = false; break; }
                if (c == 1 && pmin_r[0][ff] < r) { passed = false; break; }
            }
            if (passed) fl |= 8;
        }
        uint8_t mb = (mob[i] >> 1);
        if (mb > 7) mb = 7;
        fl |= (uint8_t)(mb << 5);
        node_flags[i] = fl;
    }
}

struct RawSample {
    uint8_t sq[32], pc[32];
    uint8_t nf, stm, wk, bk, bkt, src;
    int16_t mat_stm;
    float score_stm, wdl_stm;
};

static inline uint64_t xorshift64(uint64_t &s) {
    uint64_t x = s;
    x ^= x >> 12; x ^= x << 25; x ^= x >> 27;
    s = x;
    return x * 0x2545F4914F6CDD1DULL;
}

struct StreamSpec {
    std::string path;
    uint8_t src_id;
    bool filter_captures, has_wdl;
    std::unique_ptr<binpack::CompressedTrainingDataEntryReader> reader;
};

struct HybridMixer {
    std::vector<StreamSpec> streams;
    std::vector<float> weights;
    std::vector<RawSample> buf;
    size_t buf_cap;
    uint64_t rng;

    HybridMixer(size_t cap, uint64_t seed) : buf_cap(cap), rng(seed | 1ULL) { buf.reserve(cap); }

    void add_stream(const char *path, uint8_t src_id, float w, bool fcap, bool wdl) {
        StreamSpec sp{path, src_id, fcap, wdl, std::make_unique<binpack::CompressedTrainingDataEntryReader>(path)};
        streams.push_back(std::move(sp));
        weights.push_back((weights.empty() ? 0.0f : weights.back()) + w);
    }

    bool read_one(StreamSpec &sp, RawSample &out) {
        for (int tries = 0; tries < 4096; ++tries) {
            if (!sp.reader->hasNext()) {
                sp.reader = std::make_unique<binpack::CompressedTrainingDataEntryReader>(sp.path);
                if (!sp.reader->hasNext()) return false;
            }
            binpack::TrainingDataEntry e = sp.reader->next();
            if (e.score == 32002 || std::abs((int)e.score) > 2500) continue;
            if (sp.has_wdl) {
                if (e.ply < 10 || (sp.filter_captures && e.isCapturingMove()) || e.isInCheck()) continue;
            } else if (e.isInCheck()) continue;

            const auto &pos = e.pos;
            int nf = 0, wk = -1, bk = -1, phase = 0, mat_w = 0;
            for (chess::Square sq : pos.piecesBB()) {
                if (nf >= 32) break;
                chess::Piece p = pos.pieceAt(sq);
                int c = chess::ordinal(p.color()), pt = chess::ordinal(p.type()), s = chess::ordinal(sq);
                out.sq[nf] = (uint8_t)s; out.pc[nf] = (uint8_t)(c * 6 + pt);
                if (c == 0 && pt == 5) wk = s;
                if (c == 1 && pt == 5) bk = s;
                phase += PHASE_W[pt];
                mat_w += (c == 0) ? HER_MAT[pt] : -HER_MAT[pt];
                ++nf;
            }
            if (wk < 0 || bk < 0 || nf < 5) continue;
            uint8_t stm = (uint8_t)chess::ordinal(pos.sideToMove());
            out.nf = (uint8_t)nf; out.stm = stm; out.wk = (uint8_t)wk; out.bk = (uint8_t)bk;
            out.bkt = PHASE_BKT[phase > 24 ? 24 : phase]; out.src = sp.src_id;
            out.mat_stm = (int16_t)(stm ? -mat_w : mat_w);
            out.score_stm = (float)e.score;
            out.wdl_stm = sp.has_wdl ? ((e.result > 0) ? 1.0f : (e.result < 0 ? 0.0f : 0.5f)) : -1.0f;
            return true;
        }
        return false;
    }

    StreamSpec &pick() {
        if (streams.size() == 1) return streams[0];
        float u = (float)((xorshift64(rng) >> 40) * (1.0 / 16777216.0)) * weights.back();
        for (size_t i = 0; i < weights.size(); ++i) if (u <= weights[i]) return streams[i];
        return streams.back();
    }

    void prefill() {
        while (buf.size() < buf_cap) { RawSample s; if (!read_one(pick(), s)) break; buf.push_back(s); }
    }

    int next_batch(int B, int32_t *utok, int32_t *upl, int32_t *ttok, int32_t *tpl,
                   uint8_t *flags, uint8_t *mask, uint32_t *adj,
                   int32_t *bkt, float *mat, float *sc, float *wdl, uint8_t *src) {
        if (buf.empty()) prefill();
        if (buf.empty()) return 0;
        for (int bi = 0; bi < B; ++bi) {
            size_t slot = (size_t)(xorshift64(rng) % buf.size());
            RawSample s = buf[slot];
            RawSample fresh;
            if (read_one(pick(), fresh)) buf[slot] = fresh;
            build_hybrid_graph(s.sq, s.pc, s.nf, s.stm, s.wk, s.bk,
                               utok + (size_t)bi * 32, upl + (size_t)bi * 32,
                               ttok + (size_t)bi * 32, tpl + (size_t)bi * 32,
                               flags + (size_t)bi * 32, mask + (size_t)bi * 32,
                               (uint32_t (*)[32])(adj + (size_t)bi * 256));
            bkt[bi] = s.bkt; mat[bi] = (float)s.mat_stm; sc[bi] = s.score_stm; wdl[bi] = s.wdl_stm; src[bi] = s.src;
        }
        return B;
    }
};

#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C"
#endif

API void *hmix_create(size_t cap, uint64_t seed) { return new HybridMixer(cap, seed); }
API void hmix_add_stream(void *h, const char *p, int sid, float w, int fcap, int wdl) {
    static_cast<HybridMixer *>(h)->add_stream(p, (uint8_t)sid, w, fcap != 0, wdl != 0);
}
API void hmix_prefill(void *h) { static_cast<HybridMixer *>(h)->prefill(); }
API int hmix_next_batch(void *h, int B, int32_t *ut, int32_t *up, int32_t *tt, int32_t *tp,
                        uint8_t *fl, uint8_t *mk, uint32_t *adj, int32_t *bkt,
                        float *mat, float *sc, float *wdl, uint8_t *src) {
    return static_cast<HybridMixer *>(h)->next_batch(B, ut, up, tt, tp, fl, mk, adj, bkt, mat, sc, wdl, src);
}
API void hmix_destroy(void *h) { delete static_cast<HybridMixer *>(h); }

API void extract_hybrid(
    int N, const uint8_t *sq_all, const uint8_t *pc_all, const uint8_t *nf_all,
    const uint8_t *stm_all, const uint8_t *wk_all, const uint8_t *bk_all,
    int32_t *ut, int32_t *up, int32_t *tt, int32_t *tp, uint8_t *fl, uint8_t *mk, uint32_t *adj
) {
    for (int i = 0; i < N; ++i) {
        build_hybrid_graph(sq_all + (size_t)i * 32, pc_all + (size_t)i * 32, nf_all[i],
                           stm_all[i], wk_all[i], bk_all[i],
                           ut + (size_t)i * 32, up + (size_t)i * 32,
                           tt + (size_t)i * 32, tp + (size_t)i * 32,
                           fl + (size_t)i * 32, mk + (size_t)i * 32,
                           (uint32_t (*)[32])(adj + (size_t)i * 256));
    }
}
