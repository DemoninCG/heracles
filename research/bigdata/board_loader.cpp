/* 64-Square Spatial + 14-Bit Attack-Map Board Extractor for Timebox 3 (S1_ChessAxialNet).
 * Every square s in [0..63] (BOTH occupied AND empty!) receives:
 *   - pc_grid[s]  : 0 = empty, 1..12 = STM-relative piece (king-mirrored board)
 *   - att_grid[s] : 14 bits: own P..K attacks (0..5), en P..K attacks (6..11), own/en king ring (12..13)
 *   - kb8         : STM king bucket 0..7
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

static void build_board_grid(
    const uint8_t sq[], const uint8_t pc[], int nf, int stm, int wk, int bk,
    uint8_t pc_grid[64],
    uint16_t att_grid[64],
    uint8_t *kb8_out
) {
    memset(pc_grid, 0, 64);
    memset(att_grid, 0, 64 * sizeof(uint16_t));

    uint8_t att[2][64];
    env_attack_maps(sq, pc, nf, att);

    int ksq = (stm == 0) ? wk : bk;
    int eksq = (stm == 0) ? bk : wk;
    int flip = (stm == 1 ? 56 : 0) ^ ((ksq & 7) >= 4 ? 7 : 0);
    *kb8_out = (uint8_t)env_kb8(ksq ^ flip);

    for (int i = 0; i < nf; ++i) {
        int c = pc[i] / 6, pt = pc[i] % 6;
        int rel_c = c ^ stm;
        int msq = sq[i] ^ flip;
        pc_grid[msq] = (uint8_t)(1 + rel_c * 6 + pt);
    }

    int kr_u = (ksq ^ flip) >> 3, kf_u = (ksq ^ flip) & 7;
    int kr_t = (eksq ^ flip) >> 3, kf_t = (eksq ^ flip) & 7;
    for (int s = 0; s < 64; ++s) {
        int ms = s ^ flip;
        uint16_t bits = (uint16_t)(att[stm][s] & 63u) | (uint16_t)((att[stm ^ 1][s] & 63u) << 6);
        int r = ms >> 3, f = ms & 7;
        if (std::abs(r - kr_u) <= 1 && std::abs(f - kf_u) <= 1) bits |= (1u << 12);
        if (std::abs(r - kr_t) <= 1 && std::abs(f - kf_t) <= 1) bits |= (1u << 13);
        att_grid[ms] = bits;
    }
}

struct RawBoardSample {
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

struct BoardMixer {
    std::vector<StreamSpec> streams;
    std::vector<float> weights;
    std::vector<RawBoardSample> buf;
    size_t buf_cap;
    uint64_t rng;

    BoardMixer(size_t cap, uint64_t seed) : buf_cap(cap), rng(seed | 1ULL) { buf.reserve(cap); }

    void add_stream(const char *path, uint8_t src_id, float w, bool fcap, bool wdl) {
        StreamSpec sp{path, src_id, fcap, wdl, std::make_unique<binpack::CompressedTrainingDataEntryReader>(path)};
        streams.push_back(std::move(sp));
        weights.push_back((weights.empty() ? 0.0f : weights.back()) + w);
    }

    bool read_one(StreamSpec &sp, RawBoardSample &out) {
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
        while (buf.size() < buf_cap) { RawBoardSample s; if (!read_one(pick(), s)) break; buf.push_back(s); }
    }

    int next_batch(int B, uint8_t *pc_g, uint16_t *att_g, uint8_t *kb8,
                   int32_t *bkt, float *mat, float *sc, float *wdl, uint8_t *src) {
        if (buf.empty()) prefill();
        if (buf.empty()) return 0;
        for (int bi = 0; bi < B; ++bi) {
            size_t slot = (size_t)(xorshift64(rng) % buf.size());
            RawBoardSample s = buf[slot];
            RawBoardSample fresh;
            if (read_one(pick(), fresh)) buf[slot] = fresh;
            build_board_grid(s.sq, s.pc, s.nf, s.stm, s.wk, s.bk,
                             pc_g + (size_t)bi * 64, att_g + (size_t)bi * 64, kb8 + bi);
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

API void *bmix_create(size_t cap, uint64_t seed) { return new BoardMixer(cap, seed); }
API void bmix_add_stream(void *h, const char *p, int sid, float w, int fcap, int wdl) {
    static_cast<BoardMixer *>(h)->add_stream(p, (uint8_t)sid, w, fcap != 0, wdl != 0);
}
API void bmix_prefill(void *h) { static_cast<BoardMixer *>(h)->prefill(); }
API int bmix_next_batch(void *h, int B, uint8_t *pc_g, uint16_t *att_g, uint8_t *kb8,
                        int32_t *bkt, float *mat, float *sc, float *wdl, uint8_t *src) {
    return static_cast<BoardMixer *>(h)->next_batch(B, pc_g, att_g, kb8, bkt, mat, sc, wdl, src);
}
API void bmix_destroy(void *h) { delete static_cast<BoardMixer *>(h); }

API void extract_board_grid(
    int N, const uint8_t *sq_all, const uint8_t *pc_all, const uint8_t *nf_all,
    const uint8_t *stm_all, const uint8_t *wk_all, const uint8_t *bk_all,
    uint8_t *pc_g, uint16_t *att_g, uint8_t *kb8
) {
    for (int i = 0; i < N; ++i) {
        build_board_grid(sq_all + (size_t)i * 32, pc_all + (size_t)i * 32, nf_all[i],
                         stm_all[i], wk_all[i], bk_all[i],
                         pc_g + (size_t)i * 64, att_g + (size_t)i * 64, kb8 + i);
    }
}
