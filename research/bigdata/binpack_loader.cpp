/* Fast C++20 streaming .binpack loader & feature extractor for CUDA PyTorch training.
 * Shares big_features.h identically with big_eval.cpp so GPU training & C++ live play match 100%. */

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
#include "big_features.h"

static_assert(chess::ordinal(chess::Color::White) == 0 && chess::ordinal(chess::Color::Black) == 1);
static_assert(chess::ordinal(chess::PieceType::Pawn) == 0 && chess::ordinal(chess::PieceType::King) == 5);
static_assert(chess::ordinal(chess::Square(chess::fileA, chess::rank1)) == 0);
static_assert(chess::ordinal(chess::Square(chess::fileH, chess::rank8)) == 63);

static constexpr int16_t HER_MAT[6] = { 94, 338, 353, 518, 981, 0 };
static constexpr uint8_t PHASE_W[6] = { 0, 1, 1, 2, 4, 0 };
static constexpr uint8_t PHASE_BKT[25] = {
    0, 1, 1, 1, 2, 2, 2, 3,
    3, 3, 4, 4, 4, 5, 5, 5,
    6, 6, 6, 6, 7, 7, 7, 7, 7
};

struct RawSample {
    uint8_t sq[32];
    uint8_t pc[32];
    uint8_t nf;
    uint8_t stm;
    uint8_t wk;
    uint8_t bk;
    uint8_t bkt;
    uint8_t src;
    int16_t mat_stm;
    float   score_stm;
    float   wdl_stm;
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
    float score_scale;
    bool filter_captures;
    bool has_wdl;
    std::size_t skip_chunks = 0;
    std::unique_ptr<binpack::CompressedTrainingDataEntryReader> reader;
    uint64_t read_total = 0;
    uint64_t kept_total = 0;
    uint64_t loops = 0;
};

struct BinpackMixer {
    std::vector<StreamSpec> streams;
    std::vector<float> weights;
    std::vector<RawSample> buf;
    size_t buf_cap;
    uint64_t rng;
    int feat_mode;
    int max_f;

    BinpackMixer(size_t shuffle_cap, uint64_t seed, int fmode)
        : buf_cap(shuffle_cap), rng(seed | 1ULL), feat_mode(fmode) {
        buf.reserve(buf_cap);
        max_f = big_max_f_for(fmode);
    }

    void add_stream(const char *path, uint8_t src_id, float weight, float score_scale,
                    bool filter_captures, bool has_wdl, std::size_t skip_chunks = 0) {
        StreamSpec sp;
        sp.path = path;
        sp.src_id = src_id;
        sp.score_scale = score_scale;
        sp.filter_captures = filter_captures;
        sp.has_wdl = has_wdl;
        sp.skip_chunks = skip_chunks;
        sp.reader = std::make_unique<binpack::CompressedTrainingDataEntryReader>(
            sp.path, std::ios_base::app, skip_chunks);
        streams.push_back(std::move(sp));
        float prev = weights.empty() ? 0.0f : weights.back();
        weights.push_back(prev + weight);
    }

    bool read_one(StreamSpec &sp, RawSample &out) {
        for (int tries = 0; tries < 4096; ++tries) {
            if (!sp.reader->hasNext()) {
                sp.reader = std::make_unique<binpack::CompressedTrainingDataEntryReader>(sp.path);
                ++sp.loops;
                if (!sp.reader->hasNext()) return false;
            }
            binpack::TrainingDataEntry e = sp.reader->next();
            ++sp.read_total;

            if (e.score == 32002 || std::abs((int)e.score) > 2500) continue;
            if (sp.has_wdl) {
                if (e.ply < 10) continue;
                if (sp.filter_captures && e.isCapturingMove()) continue;
                if (e.isInCheck()) continue;
            } else {
                if (e.isInCheck()) continue;
            }

            const auto &pos = e.pos;
            int nf = 0, wk = -1, bk = -1, phase = 0, mat_w = 0;
            for (chess::Square sq : pos.piecesBB()) {
                if (nf >= 32) break;
                chess::Piece p = pos.pieceAt(sq);
                int c = chess::ordinal(p.color());
                int pt = chess::ordinal(p.type());
                int s = chess::ordinal(sq);
                out.sq[nf] = (uint8_t)s;
                out.pc[nf] = (uint8_t)(c * 6 + pt);
                if (c == 0 && pt == 5) wk = s;
                if (c == 1 && pt == 5) bk = s;
                phase += PHASE_W[pt];
                mat_w += (c == 0) ? HER_MAT[pt] : -HER_MAT[pt];
                ++nf;
            }
            if (wk < 0 || bk < 0 || nf < 5) continue;

            uint8_t stm = (uint8_t)chess::ordinal(pos.sideToMove());
            out.nf = (uint8_t)nf;
            out.stm = stm;
            out.wk = (uint8_t)wk;
            out.bk = (uint8_t)bk;
            out.bkt = PHASE_BKT[phase > 24 ? 24 : phase];
            out.src = sp.src_id;
            out.mat_stm = (int16_t)(stm ? -mat_w : mat_w);
            out.score_stm = (float)e.score * sp.score_scale;
            out.wdl_stm = sp.has_wdl ? ((e.result > 0) ? 1.0f : (e.result < 0 ? 0.0f : 0.5f)) : -1.0f;
            ++sp.kept_total;
            return true;
        }
        return false;
    }

    StreamSpec &pick_stream() {
        if (streams.size() == 1) return streams[0];
        float u = (float)((xorshift64(rng) >> 40) * (1.0 / 16777216.0)) * weights.back();
        for (size_t i = 0; i < weights.size(); ++i) {
            if (u <= weights[i]) return streams[i];
        }
        return streams.back();
    }

    void prefill() {
        while (buf.size() < buf_cap) {
            RawSample s;
            if (!read_one(pick_stream(), s)) break;
            buf.push_back(s);
        }
    }

    int feat_dim() const { return big_feat_dim_for(feat_mode); }

    int next_batch(
        int B, int32_t *us_idx, int32_t *th_idx, int32_t *bkt_out,
        float *mat_out, float *sc_out, float *wdl_out, uint8_t *src_out
    ) {
        if (buf.empty()) prefill();
        if (buf.empty()) return 0;
        int32_t pad_id = feat_dim();
        bool need_att = (feat_mode & (4 | 8 | 32)) != 0;

        for (int bi = 0; bi < B; ++bi) {
            size_t slot = (size_t)(xorshift64(rng) % buf.size());
            RawSample s = buf[slot];
            RawSample fresh;
            if (read_one(pick_stream(), fresh)) buf[slot] = fresh;

            uint8_t att[2][64];
            if (need_att) env_attack_maps(s.sq, s.pc, s.nf, att);

            int32_t *uptr = us_idx + (size_t)bi * max_f;
            int32_t *tptr = th_idx + (size_t)bi * max_f;
            int nu = big_extract_view(feat_mode, s.stm, s.sq, s.pc, s.nf, s.wk, s.bk, att, uptr, max_f);
            int nt = big_extract_view(feat_mode, s.stm ^ 1, s.sq, s.pc, s.nf, s.wk, s.bk, att, tptr, max_f);
            for (int k = nu; k < max_f; ++k) uptr[k] = pad_id;
            for (int k = nt; k < max_f; ++k) tptr[k] = pad_id;

            bkt_out[bi] = (int32_t)s.bkt;
            mat_out[bi] = (float)s.mat_stm;
            sc_out[bi]  = s.score_stm;
            wdl_out[bi] = s.wdl_stm;
            src_out[bi] = s.src;
        }
        return B;
    }
};

#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C"
#endif

API void *mixer_create(size_t shuffle_cap, uint64_t seed, int feat_mode) {
    return new BinpackMixer(shuffle_cap, seed, feat_mode);
}
API void mixer_add_stream(void *h, const char *path, int src_id, float weight,
                          float score_scale, int filter_captures, int has_wdl) {
    static_cast<BinpackMixer *>(h)->add_stream(
        path, (uint8_t)src_id, weight, score_scale, filter_captures != 0, has_wdl != 0, 0);
}
API void mixer_add_stream_skip(void *h, const char *path, int src_id, float weight,
                               float score_scale, int filter_captures, int has_wdl,
                               uint64_t skip_chunks) {
    static_cast<BinpackMixer *>(h)->add_stream(
        path, (uint8_t)src_id, weight, score_scale, filter_captures != 0, has_wdl != 0,
        (std::size_t)skip_chunks);
}
API int mixer_feat_dim(void *h) { return static_cast<BinpackMixer *>(h)->feat_dim(); }
API int mixer_max_f(void *h) { return static_cast<BinpackMixer *>(h)->max_f; }
API int feat_dim_mode(int feat_mode) { return big_feat_dim_for(feat_mode); }
API int max_f_mode(int feat_mode) { return big_max_f_for(feat_mode); }
API void mixer_prefill(void *h) { static_cast<BinpackMixer *>(h)->prefill(); }
API int mixer_next_batch(void *h, int B, int32_t *us, int32_t *th, int32_t *bkt,
                         float *mat, float *sc, float *wdl, uint8_t *src) {
    return static_cast<BinpackMixer *>(h)->next_batch(B, us, th, bkt, mat, sc, wdl, src);
}
API void mixer_stats(void *h, int idx, uint64_t *read_tot, uint64_t *kept_tot, uint64_t *loops) {
    auto &sp = static_cast<BinpackMixer *>(h)->streams[(size_t)idx];
    *read_tot = sp.read_total; *kept_tot = sp.kept_total; *loops = sp.loops;
}
API void mixer_destroy(void *h) { delete static_cast<BinpackMixer *>(h); }

API void extract_boards(
    int feat_mode, int N,
    const uint8_t *sq_all, const uint8_t *pc_all, const uint8_t *nf_all,
    const uint8_t *stm_all, const uint8_t *wk_all, const uint8_t *bk_all,
    int32_t *us_out, int32_t *th_out
) {
    int max_f = big_max_f_for(feat_mode);
    int32_t pad_id = big_feat_dim_for(feat_mode);
    bool need_att = (feat_mode & (4 | 8 | 32)) != 0;
    for (int i = 0; i < N; ++i) {
        const uint8_t *sq = sq_all + (size_t)i * 32;
        const uint8_t *pc = pc_all + (size_t)i * 32;
        int nf = nf_all[i], stm = stm_all[i], wk = wk_all[i], bk = bk_all[i];
        uint8_t att[2][64];
        if (need_att) env_attack_maps(sq, pc, nf, att);
        int32_t *uptr = us_out + (size_t)i * max_f;
        int32_t *tptr = th_out + (size_t)i * max_f;
        int nu = big_extract_view(feat_mode, stm, sq, pc, nf, wk, bk, att, uptr, max_f);
        int nt = big_extract_view(feat_mode, stm ^ 1, sq, pc, nf, wk, bk, att, tptr, max_f);
        for (int k = nu; k < max_f; ++k) uptr[k] = pad_id;
        for (int k = nt; k < max_f; ++k) tptr[k] = pad_id;
    }
}

API int dump_sample_fens(const char *binpack_path, const char *out_txt, int N,
                         int filter_captures, int has_wdl, int stride) {
    binpack::CompressedTrainingDataEntryReader r(binpack_path);
    FILE *f = fopen(out_txt, "w");
    if (!f) return -1;
    int kept = 0, seen = 0;
    while (kept < N && r.hasNext()) {
        auto e = r.next();
        if (e.score == 32002 || std::abs((int)e.score) > 2500) continue;
        if (has_wdl) {
            if (e.ply < 10) continue;
            if (filter_captures && e.isCapturingMove()) continue;
            if (e.isInCheck()) continue;
        } else {
            if (e.isInCheck()) continue;
        }
        if ((seen++ % (stride > 0 ? stride : 1)) != 0) continue;
        fprintf(f, "%d\t%d\t%u\t%s\n", (int)e.score, (int)e.result, (unsigned)e.ply, e.pos.fen().c_str());
        ++kept;
    }
    fclose(f);
    return kept;
}
