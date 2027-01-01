"""What one per cent of the clock buys at each timescale, and what a better
evaluator may cost, from the measured 3.6 profile rather than a model of it.

    python -B research/rootwise/budget.py
"""

import math

CLOCK = 7_833_600
MOVE = 180.                     # seconds per move, cyclic 40/2
COUNTS = 890.17*MOVE            # release suite rate
PER_COUNT = 8284.74             # docs/AGENT_DISCUSSION_EXACT_SPEED.md, entry 77
NETWORK = 2937.46+375           # fused views, plus chains (entry 47's 375/node)
MISSES = .477                   # neural evaluations per count (research/audit)
SLOPE = 141                     # self-play Elo per doubling, measured at 98k


def main():
    total = CLOCK*MOVE
    print(f"one move: {total/1e9:.2f}e9 clocks, {COUNTS:,.0f} counts, {COUNTS*MISSES:,.0f} network evaluations")
    print(f"1% of the clock costs about {SLOPE*math.log2(1.01):.1f} Elo and buys, per event:")
    for name, n in (("count", COUNTS), ("network evaluation", COUNTS*MISSES), ("interior node, depth 2+", COUNTS*.046),
                    ("interior node, depth 4+", COUNTS*.01), ("iteration", 12), ("root move", 1), ("ten-move phase", .1)):
        print(f"  {name:26s} {total*.01/n:14,.0f} clocks")
    rest = PER_COUNT-NETWORK
    print(f"\nmeasured split per count: network {NETWORK:,.0f} ({100*NETWORK/PER_COUNT:.0f}%), everything else {rest:,.0f}")
    print(f"a free network would be worth {SLOPE*math.log2(PER_COUNT/rest):.0f} Elo; "
          f"a free search {SLOPE*math.log2(PER_COUNT/NETWORK):.0f}")
    print("envelope/README assumed 4,500 of 8,800 (51%). Same designs, measured share:")
    for name, extra in (("H224", 1.0), ("H112 + 16 second-layer units", 2860/NETWORK),
                        ("H112 + threat inputs", 1200/NETWORK)):
        new = PER_COUNT+NETWORK*extra
        print(f"  {name:30s} {new/PER_COUNT:.2f}x time per count = {-SLOPE*math.log2(new/PER_COUNT):.0f} Elo")
    print("\nclocks one evaluation may cost and still break even, if the evaluator lets the search use 1/r of the counts")
    print("(Stockfish static at 160k: +282 at r=4, +98 at r=8, -45 at r=16)")
    for r in (1.5, 2, 3, 4, 8):
        print(f"  r={r:<4g} {(r*PER_COUNT-rest)/MISSES:10,.0f} clocks   ({(r*PER_COUNT-rest)/NETWORK:.1f}x today's network)")


if __name__ == "__main__":
    main()
