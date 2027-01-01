/* Fast Quiet-Move Policy Binpack Streamer for P1_Policy68k.
 * Streams Stockfish deep-search quiet best-moves directly from test80 & sf-searchtree-000,
 * emitting exact Heracles 3.6 H112 indices + all pseudo-legal quiet moves + 13-bit tactical flags
 * + exact Stockfish target index!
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
#include "policy_features.h"

static constexpr int MAX_QM = 48;
static constexpr uint8_t PHASE_W[6] = { 0, 1, 1, 2, 4, 0 };
static constexpr uint8_t PHASE_BKT[25] = {
    0, 1, 1, 1, 2, 2, 2, 3,
    3, 3, 4, 4, 4, 5, 5, 5,
    6, 6, 6, 6, 7, 7, 7, 7, 7
};

struct RawPolSample {
    uint8_t sq[32], pc[32];
    uint8_t nf, stm, wk, bk, bkt;
    uint8_t best_from, best_to;
};

static inline uint64_t xorshift64(uint64_t &s) {
    uint64_t x = s;
    x ^= x >> 12; x ^= x << 25; x ^= x >> 27;
    s = x;
    return x * 0x2545F4914F6CDD1DULL;
}

static int gen_quiet_moves_and_features(
    const RawPolSample &s,
    int32_t us_idx[32], int32_t th_idx[32],
    uint8_t *kb8_out, uint8_t *bkt_out,
    uint8_t mv_pt[MAX_QM], uint8_t mv_from[MAX_QM], uint8_t mv_to[MAX_QM],
    uint16_t mv_flags[MAX_QM], uint8_t mv_mask[MAX_QM],
    int32_t *tgt_idx_out
) {
    for (int i = 0; i < 32; ++i) { us_idx[i] = 768; th_idx[i] = 768; }
    memset(mv_pt, 0, MAX_QM);
    memset(mv_from, 0, MAX_QM);
    memset(mv_to, 0, MAX_QM);
    memset(mv_flags, 0, MAX_QM * sizeof(uint16_t));
    memset(mv_mask, 0, MAX_QM);

    int stm = s.stm, wk = s.wk, bk = s.bk, nf = s.nf;
    int ksq = (stm == 0) ? wk : bk;
    int eksq = (stm == 0) ? bk : wk;
    int flip_u = (stm == 1 ? 56 : 0) ^ ((ksq & 7) >= 4 ? 7 : 0);
    int flip_t = (stm == 0 ? 56 : 0) ^ ((eksq & 7) >= 4 ? 7 : 0);
    *kb8_out = (uint8_t)env_kb8(ksq ^ flip_u);
    *bkt_out = s.bkt;

    uint8_t occ[64] = {0};
    uint8_t own_pfiles = 0;
    for (int i = 0; i < nf; ++i) {
        int c = s.pc[i] / 6, pt = s.pc[i] % 6;
        occ[s.sq[i]] = (uint8_t)(s.pc[i] + 1);
        if (c == stm && pt == 0) own_pfiles |= (uint8_t)(1u << (s.sq[i] & 7));
        int ru = c ^ stm, rt = ru ^ 1;
        us_idx[i] = (ru * 6 + pt) * 64 + (s.sq[i] ^ flip_u);
        th_idx[i] = (rt * 6 + pt) * 64 + (s.sq[i] ^ flip_t);
    }

    uint8_t att[2][64], cnt[2][64];
    policy_attack_maps_cnt(s.sq, s.pc, nf, att, cnt);

    int nm = 0;
    int tgt = -1;
    auto push_q = [&](int pt, int fr, int to) {
        if (nm >= MAX_QM) return;
        if (fr == s.best_from && to == s.best_to) tgt = nm;
        mv_pt[nm] = (uint8_t)pt;
        mv_from[nm] = (uint8_t)(fr ^ flip_u);
        mv_to[nm] = (uint8_t)(to ^ flip_u);
        mv_flags[nm] = policy_move_flags(stm, pt, fr, to, wk, bk, occ, att, cnt, own_pfiles, flip_u);
        mv_mask[nm] = 1;
        ++nm;
    };

    static const int ndr[8] = {-2,-2,-1,-1, 1, 1, 2, 2};
    static const int ndf[8] = {-1, 1,-2, 2,-2, 2,-1, 1};
    static const int kdr[8] = {-1,-1,-1, 0, 0, 1, 1, 1};
    static const int kdf[8] = {-1, 0, 1,-1, 1,-1, 0, 1};
    static const int bdr[4] = {-1,-1, 1, 1}, bdf[4] = {-1, 1,-1, 1};
    static const int rdr[4] = {-1, 1, 0, 0}, rdf[4] = { 0, 0,-1, 1};

    for (int i = 0; i < nf && nm < MAX_QM; ++i) {
        int c = s.pc[i] / 6, pt = s.pc[i] % 6;
        if (c != stm) continue;
        int fr = s.sq[i], r = fr >> 3, f = fr & 7;
        if (pt == 0) {
            int dir = (stm == 0) ? 1 : -1;
            int nr = r + dir;
            if (nr >= 1 && nr <= 6) { /* Non-promotion quiet pushes */
                int s1 = (nr << 3) | f;
                if (!occ[s1]) {
                    push_q(0, fr, s1);
                    if ((stm == 0 && r == 1) || (stm == 1 && r == 6)) {
                        int s2 = ((r + 2 * dir) << 3) | f;
                        if (!occ[s2]) push_q(0, fr, s2);
                    }
                }
            }
        } else if (pt == 1) {
            for (int d = 0; d < 8; ++d) {
                int nr = r + ndr[d], nf2 = f + ndf[d];
                if ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                    int ns = (nr << 3) | nf2;
                    if (!occ[ns]) push_q(1, fr, ns);
                }
            }
        } else if (pt == 5) {
            for (int d = 0; d < 8; ++d) {
                int nr = r + kdr[d], nf2 = f + kdf[d];
                if ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                    int ns = (nr << 3) | nf2;
                    if (!occ[ns] && !att[stm ^ 1][ns]) push_q(5, fr, ns);
                }
            }
        } else {
            if (pt == 2 || pt == 4) {
                for (int d = 0; d < 4; ++d) {
                    int nr = r + bdr[d], nf2 = f + bdf[d];
                    while ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                        int ns = (nr << 3) | nf2;
                        if (occ[ns]) break;
                        push_q(pt, fr, ns);
                        nr += bdr[d]; nf2 += bdf[d];
                    }
                }
            }
            if (pt == 3 || pt == 4) {
                for (int d = 0; d < 4; ++d) {
                    int nr = r + rdr[d], nf2 = f + rdf[d];
                    while ((unsigned)nr < 8u && (unsigned)nf2 < 8u) {
                        int ns = (nr << 3) | nf2;
                        if (occ[ns]) break;
                        push_q(pt, fr, ns);
                        nr += rdr[d]; nf2 += rdf[d];
                    }
                }
            }
        }
    }
    /* Ensure target is present if it was truncated at MAX_QM */
    if (tgt < 0 || nm < 2) return 0;
    *tgt_idx_out = tgt;
    return nm;
}

struct StreamSpec {
    std::string path;
    std::unique_ptr<binpack::CompressedTrainingDataEntryReader> reader;
};

struct PolicyMixer {
    std::vector<StreamSpec> streams;
    std::vector<float> weights;
    std::vector<RawPolSample> buf;
    size_t buf_cap;
    uint64_t rng;

    PolicyMixer(size_t cap, uint64_t seed) : buf_cap(cap), rng(seed | 1ULL) { buf.reserve(cap); }

    void add_stream(const char *path, float w, int skip_entries = 0) {
        StreamSpec sp{path, std::make_unique<binpack::CompressedTrainingDataEntryReader>(path)};
        for (int k = 0; k < skip_entries && sp.reader->hasNext(); ++k) (void)sp.reader->next();
        streams.push_back(std::move(sp));
        weights.push_back((weights.empty() ? 0.0f : weights.back()) + w);
    }

    bool read_one(StreamSpec &sp, RawPolSample &out) {
        for (int tries = 0; tries < 4096; ++tries) {
            if (!sp.reader->hasNext()) {
                sp.reader = std::make_unique<binpack::CompressedTrainingDataEntryReader>(sp.path);
                if (!sp.reader->hasNext()) return false;
            }
            binpack::TrainingDataEntry e = sp.reader->next();
            if (e.move.type != chess::MoveType::Normal || e.isCapturingMove() || e.isInCheck()) continue;
            if (e.score == 32002 || std::abs((int)e.score) > 2000) continue;
            if (e.ply < 8) continue;

            const auto &pos = e.pos;
            int nf = 0, wk = -1, bk = -1, phase = 0;
            for (chess::Square sq : pos.piecesBB()) {
                if (nf >= 32) break;
                chess::Piece p = pos.pieceAt(sq);
                int c = chess::ordinal(p.color()), pt = chess::ordinal(p.type()), s = chess::ordinal(sq);
                out.sq[nf] = (uint8_t)s; out.pc[nf] = (uint8_t)(c * 6 + pt);
                if (c == 0 && pt == 5) wk = s;
                if (c == 1 && pt == 5) bk = s;
                phase += PHASE_W[pt];
                ++nf;
            }
            if (wk < 0 || bk < 0 || nf < 6) continue;
            out.nf = (uint8_t)nf;
            out.stm = (uint8_t)chess::ordinal(pos.sideToMove());
            out.wk = (uint8_t)wk; out.bk = (uint8_t)bk;
            out.bkt = PHASE_BKT[phase > 24 ? 24 : phase];
            out.best_from = (uint8_t)chess::ordinal(e.move.from);
            out.best_to = (uint8_t)chess::ordinal(e.move.to);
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
        while (buf.size() < buf_cap) { RawPolSample s; if (!read_one(pick(), s)) break; buf.push_back(s); }
    }

    int next_batch(int B, int32_t *us_idx, int32_t *th_idx, uint8_t *kb8, uint8_t *bkt,
                   uint8_t *mv_pt, uint8_t *mv_fr, uint8_t *mv_to, uint16_t *mv_fl, uint8_t *mv_mk,
                   int32_t *tgt) {
        if (buf.empty()) prefill();
        if (buf.empty()) return 0;
        int got = 0;
        while (got < B) {
            size_t slot = (size_t)(xorshift64(rng) % buf.size());
            RawPolSample s = buf[slot];
            RawPolSample fresh;
            if (read_one(pick(), fresh)) buf[slot] = fresh;
            int nm = gen_quiet_moves_and_features(
                s,
                us_idx + (size_t)got * 32, th_idx + (size_t)got * 32,
                kb8 + got, bkt + got,
                mv_pt + (size_t)got * MAX_QM, mv_fr + (size_t)got * MAX_QM, mv_to + (size_t)got * MAX_QM,
                mv_fl + (size_t)got * MAX_QM, mv_mk + (size_t)got * MAX_QM,
                tgt + got
            );
            if (nm >= 2) ++got;
        }
        return got;
    }
};

#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C"
#endif

API void *pmix_create(size_t cap, uint64_t seed) { return new PolicyMixer(cap, seed); }
API void pmix_add_stream(void *h, const char *p, float w, int skip) { static_cast<PolicyMixer *>(h)->add_stream(p, w, skip); }
API void pmix_prefill(void *h) { static_cast<PolicyMixer *>(h)->prefill(); }
API int pmix_next_batch(void *h, int B, int32_t *us, int32_t *th, uint8_t *kb8, uint8_t *bkt,
                        uint8_t *pt, uint8_t *fr, uint8_t *to, uint16_t *fl, uint8_t *mk, int32_t *tgt) {
    return static_cast<PolicyMixer *>(h)->next_batch(B, us, th, kb8, bkt, pt, fr, to, fl, mk, tgt);
}
API void pmix_destroy(void *h) { delete static_cast<PolicyMixer *>(h); }
