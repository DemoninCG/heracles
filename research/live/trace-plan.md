# What carries from one iteration into the next?

Before observing the pilot searches · 27 December 2026. The fixed-game pass has already run; see [geometry](geometry.md). Its main warning is that few large substitutions can invalidate many old cutoffs. Re-evaluate through the actual player.

### Decision point

Replay the complete game prefix and use the 3.6 Simple algorithm with empty history and caches at the sampled turn. Use the release's incremental 112-neuron implementation for speed; require parity against the reference. Count main and quiescence entries as in 3.6. Instrument the last successfully **completed, in-window root attempt** at `N = 16,384` counts. Keep the actual submitted move (including any salvage) for grading. Ignore the unfinished tree for selecting requests. No teacher information enters this first search.

Candidate observations are actual neural stand-pat requests in that attempt, including ordinary evaluation-cache hits. Exclude inherited parent bounds, material skips, checks, the special ending regimes, auxiliary null-move and exclusion subtrees. Record the containing root move, ply, original call window and each ancestor return on the live call stack, including scouts and reductions. Transposition-table cutoffs can terminate a branch without revealing a fresh stop. Don't manufacture descendants. Repeated attempts are occurrences. Deduplicate targets by position key and 50-move clock.

### What can be ranked?

Try the following orders on the 64 pilot turns. Compare eight and 64 slots per turn (fewer when exhausted); break ties with the same pseudorandom function of the board key. Move information is never obtained from a future iteration.

- **Range:** max minus min of the returned scores on this occurrence's actual path, including the H stand score. Orient all scores towards the root. Treat this as a heuristic estimate in a selective tree.
- **Interval:** take each fail-low as an upper bound, fail-high as a lower bound, and in-window as a point. Intersect information down the path using the optimistic range in [geometry.md](geometry.md). Record whether the range is determined. This assumes the selective calls' own bound contracts only, without a guarantee about missing branches, equal depths or exact game values.
- **Entry:** distance of the stand score outside the incoming window, zero inside. This includes artificial scout thresholds.
- **Distance:** absolute difference of the oriented static score from the completed root score.
- **Two lines:** prioritize the incumbent and highest scoring alternative from completed root children. Within each favor paths that follow returned local winners and end at stand pat. Use remaining slots elsewhere if needed.
- **Random:** key order only.

### Interventions

For each order, re-run the search with an extra lookup on actual quiescence requests. Where the board matches one of the chosen keys, replace the stand score by Stockfish 19 static, mapped as in the last study. Pay once per encountered key, reuse in this turn. Keep the normal H evaluation cache intact. All search cutoffs, learned history, transpositions, later visits and the final submission follow from the changed score. Keep both hits and unused slots.

1. **Replay** the first `N` from a clean state with those keys installed. The player could only use this procedure by paying for both passes. Compare with the initial move for causal sensitivity, and with ordinary `2N` for a work comparison.
2. **Continue** a `2N` search ordinarily until the stop check where `N` would have interrupted. Activate the chosen set then, including on an H cache hit. All earlier work and private state are retained. Compare to ordinary `2N`. Measure how many chosen boards return and how many extra scores matter.

Use unmodified `N` and `2N`, and a control installing these same lookups but always returning H. Compare with a full evaluator swap separately. A changed move is a sensitivity measure. Only later independent scoring, answer tests, transfer across unseen turns and measured machine cost can support a playing claim. Pilot is for instrumentation, opportunity and failure analysis; before using `dev` fix which procedures are compared and how they will be scored.
