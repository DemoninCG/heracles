/* Fast C++20 Chess Attack-Graph Extractor for 68000-Native PieceGNN (2-3 round message passing
 * along visibility/ attack, defense, X-ray/pin, and king-ring edges).
 *
 * Outputs compact bitmask adjacency `adj[8][32]` (uint32_t, 1024 bytes/board) for <=32 pieces:
 *   0: u attacks enemy v              (direct tactical threat -> v)
 *   1: v is attacked by enemy u       (reverse: tells attacker u what targets it threatens)
 *   2: u defends friendly v           (direct protection -> v)
 *   3: v is defended by friendly u    (reverse: tells defender u its defense load -> overloaded!)
 *   4: u X-rays friendly v (1 blocker)(battery / support behind a piece -> v)
 *   5: u X-rays enemy v (1 blocker)   (pin / skewer / discovered-attack ray -> v, PLUS marks blocker!)
 *   6: u is the BLOCKER pinned/screened between enemy slider and friendly v (explicit pin-link!)
 *   7: u attacks an 8-neighbor square of enemy/friendly king v (king-ring attack/defense coordination!)
 *
 * Also computes per-piece local features (rel_pc, msq, kb8, stm_own, mobility, attacked_by_pawn,
 * undefended, is_passed, is_isolated) so Round 0 starts with rich O(1) visibility state!
 */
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

/* Extract 8-relation 32-node attack/defense/X-ray/pin/king-ring bitmask graph + per-piece tokens
 * oriented to side-to-move (stm) with horizontal mirror based on STM king file (identical to H3.6!). */
static void build_piece_graph(
    const uint8_t sq[], const uint8_t pc[], int nf, int stm, int wk, int bk,
    int32_t node_tok[32],    /* [0..6143] kb8*768 + rel_pc*64 + msq (or 6144 pad) */
    int32_t node_plain[32],  /* [0..767] rel_pc*64 + msq (or 768 pad) */
    uint8_t node_flags[32],  /* bit0:own, bit1:en_pawn_att, bit2:undef, bit3:passed, bit4:iso, bits5..7:mob_bin(0..7) */
    uint8_t node_mask[32],   /* 1 if valid piece else 0 */
    uint32_t adj[8][32]      /* adj[r][v] has bit u set if edge u -> v of type r exists */
) {
    memset(adj, 0, sizeof(uint32_t) * 8 * 32);
    memset(node_mask, 0, 32);
    memset(node_flags, 0, 32);
    for (int i = 0; i < 32; ++i) { node_tok[i] = 6144; node_plain[i] = 768; }

    uint8_t occ[64];
    memset(occ, 0, 64); /* 0=empty, else i+1 */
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

    /* Precompute king-ring masks: king_ring[sq] bit 0 = near WK, bit 1 = near BK */
    uint8_t kring[64];
    memset(kring, 0, 64);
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
        /* King-ring edge: u attacks square in king's ring */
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
                adj[0][v] |= (1u << u); /* u attacks enemy v */
                adj[1][u] |= (1u << v); /* u threatens enemy v */
            } else {
                adj[2][v] |= (1u << u); /* u defends friendly v */
                adj[3][u] |= (1u << v); /* u has defense duty to v */
            }
        }
    };

    uint8_t mob[32];
    memset(mob, 0, 32);

    /* Trace all piece attacks, defenses, X-rays, and pin-blocker links in one visibility pass! */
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
                        if (oi) {
                            first_v = oi - 1;
                            if ((pc[first_v] / 6) != c) ++m;
                        } else {
                            ++m;
                        }
                    } else if (oi) {
                        /* Second piece along slider ray -> X-ray / battery / pin / skewer! */
                        int v2 = oi - 1;
                        int v2c = pc[v2] / 6;
                        if (v2c == c) {
                            adj[4][v2] |= (1u << u); /* friendly X-ray / battery */
                        } else {
                            adj[5][v2] |= (1u << u);       /* enemy slider u X-rays v2! */
                            adj[6][first_v] |= (1u << u);  /* blocker first_v is pinned/screened by u! */
                            adj[6][first_v] |= (1u << v2); /* blocker first_v screens valuable target v2! */
                        }
                        break;
                    }
                    nr += dr[d]; nf2 += df[d];
                }
            }
            mob[u] = (uint8_t)(m > 15 ? 15 : m);
        }
    }

    int ksq = (stm == 0) ? wk : bk;
    int flip = (stm == 1 ? 56 : 0) ^ ((ksq & 7) >= 4 ? 7 : 0);
    int kb8 = env_kb8(ksq ^ flip);

    for (int i = 0; i < nf; ++i) {
        int s = sq[i], c = pc[i] / 6, pt = pc[i] % 6;
        int rel_c = c ^ stm;
        int msq = s ^ flip;
        int f0 = (rel_c * 6 + pt) * 64 + msq;
        node_mask[i] = 1;
        node_plain[i] = f0;
        node_tok[i] = kb8 * 768 + f0;

        uint8_t fl = 0;
        if (rel_c == 0) fl |= 1;
        if (att[c ^ 1][s] & 1) fl |= 2;          /* attacked by enemy pawn */
        if (att[c][s] == 0) fl |= 4;             /* undefended */
        if (pt == 0) {
            int f = s & 7, r = s >> 3;
            uint8_t adj_f = (uint8_t)(((f > 0) ? (1u << (f - 1)) : 0) | ((f < 7) ? (1u << (f + 1)) : 0));
            if ((pfiles[c] & adj_f) == 0) fl |= 16; /* isolated pawn */
            bool passed = true;
            int f0_ = f > 0 ? f - 1 : 0, f1_ = f < 7 ? f + 1 : 7;
            for (int ff = f0_; ff <= f1_; ++ff) {
                if (!(pfiles[c ^ 1] & (1u << ff))) continue;
                if (c == 0 && pmax_r[1][ff] > r) { passed = false; break; }
                if (c == 1 && pmin_r[0][ff] < r) { passed = false; break; }
            }
            if (passed) fl |= 8; /* passed pawn */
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

struct GraphMixer {
    std::vector<StreamSpec> streams;
    std::vector<float> weights;
    std::vector<RawSample> buf;
    size_t buf_cap;
    uint64_t rng;

    GraphMixer(size_t cap, uint64_t seed) : buf_cap(cap), rng(seed | 1ULL) { buf.reserve(cap); }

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

    int next_batch(int B, int32_t *tok, int32_t *plain, uint8_t *flags, uint8_t *mask,
                   uint32_t *adj, int32_t *bkt, float *mat, float *sc, float *wdl, uint8_t *src) {
        if (buf.empty()) prefill();
        if (buf.empty()) return 0;
        for (int bi = 0; bi < B; ++bi) {
            size_t slot = (size_t)(xorshift64(rng) % buf.size());
            RawSample s = buf[slot];
            RawSample fresh;
            if (read_one(pick(), fresh)) buf[slot] = fresh;
            build_piece_graph(s.sq, s.pc, s.nf, s.stm, s.wk, s.bk,
                              tok + (size_t)bi * 32, plain + (size_t)bi * 32,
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

API void *gmix_create(size_t cap, uint64_t seed) { return new GraphMixer(cap, seed); }
API void gmix_add_stream(void *h, const char *p, int sid, float w, int fcap, int wdl) {
    static_cast<GraphMixer *>(h)->add_stream(p, (uint8_t)sid, w, fcap != 0, wdl != 0);
}
API void gmix_prefill(void *h) { static_cast<GraphMixer *>(h)->prefill(); }
API int gmix_next_batch(void *h, int B, int32_t *tok, int32_t *plain, uint8_t *flags, uint8_t *mask,
                        uint32_t *adj, int32_t *bkt, float *mat, float *sc, float *wdl, uint8_t *src) {
    return static_cast<GraphMixer *>(h)->next_batch(B, tok, plain, flags, mask, adj, bkt, mat, sc, wdl, src);
}
API void gmix_destroy(void *h) { delete static_cast<GraphMixer *>(h); }

API void extract_graphs(
    int N, const uint8_t *sq_all, const uint8_t *pc_all, const uint8_t *nf_all,
    const uint8_t *stm_all, const uint8_t *wk_all, const uint8_t *bk_all,
    int32_t *tok, int32_t *plain, uint8_t *flags, uint8_t *mask, uint32_t *adj
) {
    for (int i = 0; i < N; ++i) {
        build_piece_graph(sq_all + (size_t)i * 32, pc_all + (size_t)i * 32, nf_all[i],
                          stm_all[i], wk_all[i], bk_all[i],
                          tok + (size_t)i * 32, plain + (size_t)i * 32,
                          flags + (size_t)i * 32, mask + (size_t)i * 32,
                          (uint32_t (*)[32])(adj + (size_t)i * 256));
    }
}
