// Extract quiet GM + Q-settled off-policy positions from TWIC PGNs and label with
// exact Stockfish 19 static evaluation + Heracles 3.6 H112 static evaluation.
#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <memory>
#include <string>
#include <unordered_set>
#include <vector>

#include "attacks.h"
#include "bitboard.h"
#include "evaluate.h"
#include "movegen.h"
#include "nnue/network.h"
#include "nnue/nnue_accumulator.h"
#include "position.h"
#include "env_format.h"

extern "C" {
void her_init(void);
int her_eval_cold(const unsigned char* sf_board, int black_to_move, int* out_phase, int* out_mat);
}

using namespace Stockfish;

static uint64_t splitmix64(uint64_t x) {
    x += 0x9e3779b97f4a7c15ULL;
    x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL;
    x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL;
    return x ^ (x >> 31);
}

// Piece-placement + side-to-move hash (optionally mirrored horizontally) for opening-cluster exclusion
static uint64_t board_sig(const Position& pos, bool mirror) {
    uint64_t h = pos.side_to_move() == BLACK ? 0x517cc1b727220a95ULL : 0ULL;
    for (int s = 0; s < 64; ++s) {
        Piece pc = pos.piece_on(Square(s));
        if (pc == NO_PIECE) continue;
        int ms = mirror ? (s ^ 7) : s;
        h ^= splitmix64(((uint64_t)pc << 8) | (uint64_t)ms);
    }
    return h;
}

static Move parse_san(const Position& pos, const std::string& raw) {
    // Strip trailing annotations (+, #, !, ?)
    std::string s = raw;
    while (!s.empty() && (s.back() == '+' || s.back() == '#' || s.back() == '!' || s.back() == '?'))
        s.pop_back();
    if (s.empty()) return Move::none();

    MoveList<LEGAL> legal(pos);
    if (s == "O-O" || s == "0-0") {
        for (const auto& m : legal) {
            if (m.type_of() == CASTLING && file_of(m.to_sq()) > file_of(m.from_sq()))
                return m;
        }
        return Move::none();
    }
    if (s == "O-O-O" || s == "0-0-0") {
        for (const auto& m : legal) {
            if (m.type_of() == CASTLING && file_of(m.to_sq()) < file_of(m.from_sq()))
                return m;
        }
        return Move::none();
    }

    PieceType promo = NO_PIECE_TYPE;
    size_t eq = s.find('=');
    if (eq != std::string::npos && eq + 1 < s.size()) {
        char pc = s[eq + 1];
        if (pc == 'Q') promo = QUEEN;
        else if (pc == 'R') promo = ROOK;
        else if (pc == 'B') promo = BISHOP;
        else if (pc == 'N') promo = KNIGHT;
        s = s.substr(0, eq);
    }

    // Remove 'x'
    std::string c;
    c.reserve(s.size());
    for (char ch : s) if (ch != 'x') c.push_back(ch);
    if (c.size() < 2) return Move::none();

    int to_f = c[c.size() - 2] - 'a';
    int to_r = c[c.size() - 1] - '1';
    if (to_f < 0 || to_f > 7 || to_r < 0 || to_r > 7) return Move::none();
    Square to_sq = make_square(File(to_f), Rank(to_r));

    PieceType pt = PAWN;
    size_t idx = 0;
    if (c[0] == 'N') { pt = KNIGHT; idx = 1; }
    else if (c[0] == 'B') { pt = BISHOP; idx = 1; }
    else if (c[0] == 'R') { pt = ROOK; idx = 1; }
    else if (c[0] == 'Q') { pt = QUEEN; idx = 1; }
    else if (c[0] == 'K') { pt = KING; idx = 1; }

    int from_f = -1, from_r = -1;
    for (size_t k = idx; k + 2 < c.size(); ++k) {
        if (c[k] >= 'a' && c[k] <= 'h') from_f = c[k] - 'a';
        else if (c[k] >= '1' && c[k] <= '8') from_r = c[k] - '1';
    }

    for (const auto& m : legal) {
        if (m.to_sq() != to_sq) continue;
        if (type_of(pos.piece_on(m.from_sq())) != pt) continue;
        if (from_f >= 0 && file_of(m.from_sq()) != File(from_f)) continue;
        if (from_r >= 0 && rank_of(m.from_sq()) != Rank(from_r)) continue;
        if (promo != NO_PIECE_TYPE) {
            if (m.type_of() != PROMOTION || m.promotion_type() != promo) continue;
        } else if (m.type_of() == PROMOTION) {
            continue;
        }
        return m;
    }
    return Move::none();
}

static bool is_quiet_position(const Position& pos) {
    if (pos.checkers()) return false;
    MoveList<LEGAL> legal(pos);
    if (legal.size() == 0) return false;
    for (const auto& m : legal) {
        if (m.type_of() == PROMOTION) return false;
        if (pos.capture(m) && pos.see_ge(m, Value(1))) return false;
    }
    return true;
}

// Greedy tactical settlement: play best positive-SEE capture or queen promotion until quiet (max 6 plies)
static bool settle_tactical(Position& pos, StateInfo* st_buf, int max_plies) {
    for (int d = 0; d < max_plies; ++d) {
        if (pos.checkers()) return false;
        MoveList<LEGAL> legal(pos);
        if (legal.size() == 0) return false;
        Move best = Move::none();
        int best_score = 0;
        static const int PV[7] = {0, 100, 320, 330, 500, 900, 20000};
        for (const auto& m : legal) {
            if (m.type_of() == PROMOTION) {
                if (m.promotion_type() == QUEEN) {
                    int sc = 800 + (pos.capture(m) ? PV[type_of(pos.piece_on(m.to_sq()))] : 0);
                    if (sc > best_score) { best_score = sc; best = m; }
                }
            } else if (pos.capture(m) && pos.see_ge(m, Value(1))) {
                PieceType vic = m.type_of() == EN_PASSANT ? PAWN : type_of(pos.piece_on(m.to_sq()));
                PieceType att = type_of(pos.piece_on(m.from_sq()));
                int sc = PV[vic] * 10 - PV[att];
                if (sc > best_score) { best_score = sc; best = m; }
            }
        }
        if (best == Move::none()) return !pos.checkers();
        pos.do_move(best, st_buf[d]);
    }
    return is_quiet_position(pos);
}

static const uint8_t BKT[25] = {
    0, 1, 1, 1, 2, 2, 2, 3,
    3, 3, 4, 4, 4, 5, 5, 5,
    6, 6, 6, 6, 7, 7, 7, 7, 7
};

static bool encode_and_label(
    const Position& pos,
    const Eval::NNUE::Network& net,
    Eval::NNUE::AccumulatorStack& acc_stack,
    Eval::NNUE::AccumulatorCaches& caches,
    uint8_t src,
    uint8_t split,
    EnvPos& out
) {
    if (pos.checkers()) return false;
    int nf = pos.count<ALL_PIECES>();
    if (nf < 5 || nf > 32) return false;
    // Also require both sides have kings and skip extreme mate-like positions
    std::memset(&out, 0, sizeof(out));
    int k = 0;
    int wk = -1, bk = -1;
    for (int s = 0; s < 64; ++s) {
        Piece p = pos.piece_on(Square(s));
        if (p == NO_PIECE) continue;
        int c = (color_of(p) == BLACK) ? 1 : 0;
        int pt = int(type_of(p)) - 1; // 0..5
        out.sq[k] = uint8_t(s);
        out.pc[k] = uint8_t(c * 6 + pt);
        if (c == 0 && pt == 5) wk = s;
        if (c == 1 && pt == 5) bk = s;
        ++k;
    }
    if (wk < 0 || bk < 0 || k != nf) return false;
    out.nf = uint8_t(k);
    out.stm = (pos.side_to_move() == BLACK) ? 1 : 0;
    out.wk = uint8_t(wk);
    out.bk = uint8_t(bk);
    out.src = src;
    out.split = split;

    // Reset SF rule50 to 0 for pure position evaluation? No, Eval::evaluate reads pos.rule50_count().
    // Keep rule50 as in the game (usually < 20 on quiet moves), matching live play!
    acc_stack.reset();
    auto [psqt_v, pos_v] = net.evaluate(pos, acc_stack, caches);
    acc_stack.reset();
    Value sf_v = Eval::evaluate(net, pos, acc_stack, caches, 0);

    // Convert SF internal units to Heracles cp (divide by 3.5, matching evaluation/README.md)
    int sf_cp = int(sf_v) * 1000 / 3500;
    int psqt_cp = int(psqt_v) * 1000 / 3500;
    int pos_cp = int(pos_v) * 1000 / 3500;
    if (out.stm) { sf_cp = -sf_cp; psqt_cp = -psqt_cp; pos_cp = -pos_cp; }
    sf_cp = std::clamp(sf_cp, -20000, 20000);
    psqt_cp = std::clamp(psqt_cp, -20000, 20000);
    pos_cp = std::clamp(pos_cp, -20000, 20000);

    int phase = 0, mat = 0;
    int h_stm = her_eval_cold(reinterpret_cast<const unsigned char*>(pos.piece_array().data()),
                              out.stm, &phase, &mat);
    int h_w = out.stm ? -h_stm : h_stm;
    out.phase = uint8_t(std::clamp(phase, 0, 24));
    out.bkt = BKT[out.phase];
    out.mat = int16_t(mat);
    out.sf_eval = int16_t(sf_cp);
    out.h_eval = int16_t(std::clamp(h_w, -20000, 20000));
    out.sf_psqt = int16_t(psqt_cp);
    out.sf_pos = int16_t(pos_cp);
    return true;
}

int main(int argc, char** argv) {
    // Usage: sf_dataset <forbidden_fens.txt> <out.bin> <max_positions> <seed> <pgn1> [pgn2 ...]
    if (argc < 6) {
        std::cerr << "Usage: sf_dataset <forbidden.fen> <out.bin> <max_pos> <seed> <pgn...>\n";
        return 1;
    }
    const char* forbid_path = argv[1];
    const char* out_path = argv[2];
    size_t max_pos = std::stoull(argv[3]);
    uint64_t rng = std::stoull(argv[4]) | 1ULL;

    Attacks::init();
    Position::init();
    her_init();

    auto net = std::make_unique<Eval::NNUE::Network>();
    Eval::NNUE::EvalFile ef{std::nullopt, ""};
    net->load_internal(ef);
    if (!ef.current.has_value()) {
        std::cerr << "Failed to load embedded SF19 network\n";
        return 2;
    }
    auto acc_stack = std::make_unique<Eval::NNUE::AccumulatorStack>();
    auto caches = std::make_unique<Eval::NNUE::AccumulatorCaches>(*net);

    // Load forbidden 6-ply positions (both orientations)
    std::unordered_set<uint64_t> forbidden;
    {
        std::ifstream ff(forbid_path);
        std::string line;
        StateInfo st;
        while (std::getline(ff, line)) {
            if (line.empty()) continue;
            Position p;
            if (!p.set(line, false, &st)) {
                forbidden.insert(board_sig(p, false));
                forbidden.insert(board_sig(p, true));
            }
        }
    }
    std::cerr << "Loaded " << forbidden.size() << " forbidden 6-ply signatures\n";

    std::ofstream out(out_path, std::ios::binary);
    if (!out) { std::cerr << "Cannot open " << out_path << "\n"; return 3; }

    auto next_u64 = [&]() {
        rng ^= rng >> 12; rng ^= rng << 25; rng ^= rng >> 27;
        return rng * 0x2545F4914F6CDD1DULL;
    };

    std::unordered_set<uint64_t> seen_pos;
    seen_pos.reserve(max_pos * 2);

    size_t total_games = 0, skipped_forbid = 0, n_quiet = 0, n_off = 0, n_val = 0;
    std::vector<EnvPos> buf;
    buf.reserve(65536);

    auto flush_buf = [&]() {
        if (!buf.empty()) {
            out.write(reinterpret_cast<const char*>(buf.data()), buf.size() * sizeof(EnvPos));
            buf.clear();
        }
    };

    const std::string START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
    std::vector<StateInfo> st_game(512);
    StateInfo st_off[8];

    auto process_game = [&](const std::vector<std::string>& tokens) {
        if (tokens.size() < 20) return;
        ++total_games;
        Position pos;
        pos.set(START_FEN, false, &st_game[0]);

        // Parse all moves first up to ply 240
        std::vector<Move> moves;
        moves.reserve(std::min<size_t>(tokens.size(), 240));
        uint64_t ply6_sig = 0;
        bool has_ply6 = false;
        for (size_t i = 0; i < tokens.size() && moves.size() < 240; ++i) {
            Move m = parse_san(pos, tokens[i]);
            if (m == Move::none()) break;
            pos.do_move(m, st_game[moves.size() + 1]);
            moves.push_back(m);
            if (moves.size() == 6) {
                uint64_t s0 = board_sig(pos, false);
                uint64_t s1 = board_sig(pos, true);
                if (forbidden.count(s0) || forbidden.count(s1)) {
                    ++skipped_forbid;
                    return;
                }
                ply6_sig = std::min(s0, s1);
                has_ply6 = true;
            }
        }
        if (!has_ply6 || moves.size() < 20) return;
        uint8_t split = ((splitmix64(ply6_sig) >> 56) < 13) ? 1 : 0; // ~5.1% val

        // Replay and sample well-spaced positions across all 48 TWIC archives (50% quiet GM + 50% off-policy settled)
        pos.set(START_FEN, false, &st_game[0]);
        bool prev_tact = false;
        int taken_q = 0, taken_o = 0, last_taken = -10;
        for (size_t ply = 0; ply < moves.size(); ++ply) {
            Move next_m = moves[ply];
            bool next_tact = pos.capture(next_m) || next_m.type_of() == PROMOTION;

            if (ply >= 8 && (n_quiet + n_off) < max_pos) {
                int ph = pos.count<KNIGHT>() + pos.count<BISHOP>() + 2 * pos.count<ROOK>() + 4 * pos.count<QUEEN>();
                // Stream 0: quiet GM position, well-spaced (>=4 plies apart), strongly boosting endgames (ph <= 6)
                uint64_t r0 = next_u64() & 15;
                bool keep_ph = (ph <= 6) ? true : (ph <= 12) ? (r0 < 10) : (ph <= 19) ? (r0 < 5) : (r0 < 3);
                if (taken_q < 8 && (int)ply - last_taken >= 4 && !prev_tact && !next_tact && keep_ph && is_quiet_position(pos)) {
                    uint64_t sig = board_sig(pos, false);
                    if (seen_pos.insert(sig).second) {
                        EnvPos rec;
                        if (encode_and_label(pos, *net, *acc_stack, *caches, 0, split, rec)) {
                            if (std::abs(rec.sf_eval) <= 1000 || (next_u64() & 3) == 0) {
                                buf.push_back(rec);
                                ++n_quiet;
                                if (split) ++n_val;
                                ++taken_q;
                                last_taken = (int)ply;
                            }
                        }
                    }
                }
                // Stream 1: 1 or 2 random legal moves + tactical Q-settlement (rich material imbalances & search-tree leaves!)
                uint64_t r1 = next_u64() & 15;
                bool try_off = (ph <= 6) ? (r1 < 7) : (r1 < 4);
                if (taken_o < 8 && try_off && (n_quiet + n_off) < max_pos) {
                    int nrand = 1 + (int)(next_u64() & 1);
                    Position p2;
                    StateInfo s0, s1;
                    p2.set(pos.fen(), false, &s0);
                    bool ok_r = true;
                    for (int rr = 0; rr < nrand; ++rr) {
                        MoveList<LEGAL> leg(p2);
                        if (leg.size() <= 1) { ok_r = false; break; }
                        Move rm = leg.begin()[next_u64() % leg.size()];
                        p2.do_move(rm, rr == 0 ? st_off[0] : s1);
                    }
                    if (ok_r && settle_tactical(p2, st_off + 1, 6)) {
                        uint64_t sig = board_sig(p2, false);
                        if (seen_pos.insert(sig).second) {
                            EnvPos rec;
                            if (encode_and_label(p2, *net, *acc_stack, *caches, 1, split, rec)) {
                                if (std::abs(rec.sf_eval) <= 1200 || (next_u64() & 3) == 0) {
                                    buf.push_back(rec);
                                    ++n_off;
                                    if (split) ++n_val;
                                    ++taken_o;
                                }
                            }
                        }
                    }
                }
            }
            pos.do_move(next_m, st_game[ply + 1]);
            prev_tact = next_tact;
            if (buf.size() >= 65536) flush_buf();
        }
    };

    for (int fi = 5; fi < argc && (n_quiet + n_off) < max_pos; ++fi) {
        std::ifstream in(argv[fi]);
        if (!in) { std::cerr << "Cannot open PGN " << argv[fi] << "\n"; continue; }
        std::string line;
        std::vector<std::string> toks;
        bool in_moves = false;
        bool skip_fen_game = false;
        while (std::getline(in, line) && (n_quiet + n_off) < max_pos) {
            if (!line.empty() && line.back() == '\r') line.pop_back();
            if (line.empty()) continue;
            if (line[0] == '[') {
                if (in_moves) {
                    if (!skip_fen_game) process_game(toks);
                    toks.clear();
                    in_moves = false;
                    skip_fen_game = false;
                }
                if (line.rfind("[FEN ", 0) == 0) skip_fen_game = true;
                continue;
            }
            in_moves = true;
            if (skip_fen_game) continue;
            // Tokenize SAN moves, ignoring move numbers, comments {}, variations ()
            size_t i = 0, n = line.size();
            while (i < n) {
                while (i < n && std::isspace((unsigned char)line[i])) ++i;
                if (i >= n) break;
                if (line[i] == '{') { while (i < n && line[i] != '}') ++i; if (i < n) ++i; continue; }
                if (line[i] == ';') break;
                size_t j = i;
                while (j < n && !std::isspace((unsigned char)line[j])) ++j;
                std::string t = line.substr(i, j - i);
                i = j;
                if (t == "1-0" || t == "0-1" || t == "1/2-1/2" || t == "*") continue;
                size_t dot = t.rfind('.');
                if (dot != std::string::npos) {
                    t = t.substr(dot + 1);
                    if (t.empty()) continue;
                }
                if (t[0] == '$' || t[0] == '(' || t[0] == ')') continue;
                toks.push_back(t);
            }
        }
        if (in_moves && !skip_fen_game && (n_quiet + n_off) < max_pos) process_game(toks);
        std::cerr << argv[fi] << ": games=" << total_games
                  << " skip_forbid=" << skipped_forbid
                  << " quiet=" << n_quiet << " off=" << n_off
                  << " val=" << n_val << "\n";
    }
    flush_buf();
    std::cout << "DONE total=" << (n_quiet + n_off)
              << " quiet=" << n_quiet << " off=" << n_off
              << " val=" << n_val << " games=" << total_games
              << " skipped_forbid=" << skipped_forbid << "\n";
    return 0;
}
