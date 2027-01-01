// Host observer, linked with an unmodified Stockfish 19 source tree.
#include <cstdlib>
#include <iostream>
#include <memory>
#include "attacks.h"
#include "evaluate.h"
#include "nnue/network.h"
#include "nnue/nnue_accumulator.h"
#include "position.h"

namespace {
using namespace Stockfish;
std::unique_ptr<Eval::NNUE::Network> net;
std::unique_ptr<Eval::NNUE::AccumulatorStack> stack;
std::unique_ptr<Eval::NNUE::AccumulatorCaches> caches;
}

extern "C" void open_teacher(const char* weights) {
    Attacks::init();
    Position::init();
    net = std::make_unique<Eval::NNUE::Network>();
    Eval::NNUE::EvalFile file{std::nullopt, ""};
    net->load_external({}, weights, file);
    if (!file.current) {
        std::cerr << "Cannot load Stockfish 19 net " << weights << '\n';
        std::exit(2);
    }
    stack = std::make_unique<Eval::NNUE::AccumulatorStack>();
    caches = std::make_unique<Eval::NNUE::AccumulatorCaches>(*net);
}

extern "C" int teacher_raw(const char* fen) {
    Position position;
    StateInfo st;
    if (position.set(fen, false, &st) || position.checkers()) {
        std::cerr << "Invalid static query: " << fen << '\n';
        std::exit(2);
    }
    stack->reset();
    return Eval::evaluate(*net, position, *stack, *caches, 0);
}
