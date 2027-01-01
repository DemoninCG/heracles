# Which number deserves to be learned at the tactical frontier?

05:55 UTC · 27 December 2026. Before selecting any pairs. [The early teacher comparison](../continuations/README.md) concerned two proposed first moves under a prior screen. [The one-bit experiment](../live/questions.md) suggests testing the teaching targets on the *actual comparison questions* of selective search. The score scale and incentive to have the move differ between engines and between search and static judgment.

## Ask two different positions the same question

Use only the 512 exposed live development histories. At 16,384 counts take the last completed in-window root attempt of ordinary H. Keep genuine neural stand-pat requests in narrow quiescence, outside auxiliary calls and mate windows. In root orientation the question is `value ≥ k`. At an even ply `k = beta`. At an odd ply `k = 1−beta`: the local question asks about the complementary event. Use only boards within 160 cp of this threshold on H's scale. Collect across two **different candidate first moves**, with the **same k**. Deduplicate the same position and clock at the same threshold within each first move. Require distinct endpoints.

Sample at most one pair per turn in each of four cells:

- Same side to move on both boards, or opposite sides;
- The two H static answers to the common root question agree, or disagree.

Use fixed seeded reservoir sampling before seeing any teacher or referee. Never substitute a pair from a different cell or turn if a cell is empty. Distinguish the data-dependent, incomplete population from all live play. A pair shares a critical numerical question in two different lines. Neither side is necessarily forced to enter its endpoint and a rank comparison does not resolve the whole root game.

Recover the legal history to each board through the actual parent calls, retaining public moves for repetition. Record H, the static S teacher and both with active color reversed; clear en passant for the counterfactual. Compare the integer H, the actual fail-soft tactical returns, S, its change to the board-only component of H, the `Raw`, `U`, `R`, `D`, `A` readouts, and `Scale`, `Risk`, `Guard` and `Edges` contact corrections. These models have not been trained on this set. The same development histories have previously informed the study, so this is exploration.

## Searched labels and independent opinion

For every distinct endpoint with the same preceding history, take fresh one-thread 16 MiB Stockfish 19 and Patricia 5.1 assessments at depths 4 and 8. Restart games between boards. Grade independently with Reckless 0.9.0 and Viridithas 20 at depth 12. Record simultaneous scores at completed depths, PV first moves and work. Count terminal positions directly. Preserve the original history and translate all judgments into the original mover's perspective. Do not sum judgments across plies.

Each comparison first uses the two independent referees. Require both to prefer the same endpoint by 20 cp on their own scales; retain undecided counts. Report the rate of agreement with that preference, half credit on ties. For a broader ensemble use the third engine only against the *other* independent referee: take a majority prediction of Stockfish 8, Patricia 8 and Reckless 12 versus Viridithas 12 and vice versa. A referee's own votes never enter its predictor. Report the two-referee mean with opening-cluster uncertainty.

Use 50/50 Stockfish 8 plus Patricia 4 and 50/50 with both at 8, alongside the existing 75/25 middlegame weighting with 50/50 for phase ≤6. For these blends map each engine/depth's absolute cp to its empirical percentile among absolute endpoints, restore its sign, then combine. Estimate these distributions without labels from the engine judging the prediction and excluding the same one of five folds assigned by opening cluster. Use the pair's mean phase for the regime. This prevents the engine with larger units automatically dominating a blend.

Report the four sampling cells, particularly the difference between opposite-side and same-side comparisons. Also separate pairs whose actual H returned values were both their stand pats from pairs in which either value changed during tactical search. The selected margins and the fail-soft contract can make H's live return an unfair direct score predictor. Report the effect of the agreement requirement. A good label for sorting a fixed sample can be a poor output inside a selective search; conclusions about players require games.
