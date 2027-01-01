# Does the teacher still help on the same lines?

27 December 2026 · Stage 3, experiment 1 · Written before running the new comparisons

The [first review](../../reports/Stronger%20chess%20on%20the%20Macintosh%20Plus.md) leaves two plausible explanations for the host evaluator swap. A stronger evaluator can (J) judge the same futures better and (D) change which futures are investigated. They can interact. Test them separately on a small game in which we can afford to finish every line. No inherited search bound will count as a point score.

## Fixed sample

Use the existing reviewer's 600 screened turns (`errors.jsonl`, SHA-256 `e7a23b3e9d5f43d58097949cfb96ef35c125b752784c23d9121438ba6b413eba`). I have seen the original aggregate and some individual results. This is an explanatory study on exposed data. No selection by grade or size of swing.

- **Primary pair:** the ordinary 160,000-count choice and the same search with Stockfish 19's static evaluator (`x1`, `hs`). 271 disagreements. For a control use the ordinary 160,000 and 1,280,000-count choices (`x1`, `x8`), 161 disagreements. The latter pair is proposed entirely by Heracles. The groups overlap.
- Score every choice with the already recorded 600,000-node forced-move Stockfish WDL grade. Reuse grades only at the end. This judge shares a model family with the teacher and has a finite horizon. Report a grade comparison, never a game score or Elo. Keep all 600 turns in means: where proposals agree, the difference is zero by construction. Tied predictions split credit. Estimate uncertainty on paired differences, clustering by opening. Use the control to check whether conclusions depend on where the candidates came from.

## Crossing the roles

For each distinct proposal restore the game history, play that move, and let the opponent reply. Give the mover one answer. At each resulting board take a fixed tactical continuation: allow stopping outside check, all legal captures and promotions for two more plies, and all evasions whenever in check, continuing past the horizon to resolve check. Preserve terminal results and apply Heracles' draw convention. Also record the zero-extra-ply control, still resolving checks. Use neither pruning margins nor the release's selective capture filter in this common game.

Rescore every allowed stopping point twice: **H** = 3.6 Simple's static score; **S** = Stockfish 19 static at zero optimism divided by 3.5 and truncated as in the reviewer swap. Both use Heracles' special ending rules. Always back up from the original mover's perspective.

For the *same* proposal give each version of Simple 16,384 fresh counts after the move. Observe the work spent on each reply and each answer in the first two main-search plies. Use the three most investigated legal moves at each decision, breaking ties (including unvisited moves) in the same deterministic order. This produces an H list and an S list. Also take their union U and the complete legal list F. Compare each list with **both** endpoint evaluators. Repeat with restricted lists for just the reply or just the answer. With one move forced or no recorded work the common ordering still applies. Record coverage. The pilot buys only lists; its selective scores supply no endpoints.

## Predictions and decision rule

- **J:** S beats H even with F. A positive, precise difference with both candidate sources would support pursuing better cheap judgments. Check whether it survives tactical extension.
- **D:** H recovers most of the difference on S lists and there is little advantage to S on F. A positive selector contrast substantially larger than the evaluator contrast favors investigating allocation first. Missing an opponent reply can flatter a move; missing our answer can do the opposite. Separate those errors even if they cancel.
- **Interaction:** if a role's advantage depends heavily on the other role, or results reverse on the control, avoid choosing an architecture from the primary pair alone. Wide intervals leave the effect unresolved.

For the four H/S cells (lists first), compare `(HS−HH + SS−SH)/2` with `(SH−HH + SS−HS)/2`. These split the diagonal contrast symmetrically. Report the interaction `(SS−SH)−(HS−HH)` and `FS−FH` separately. The decomposition concerns this fixed experiment. It cannot apportion the historical +424 Elo.

## How much of the stronger score is actually needed?

On F with tactical continuation, take every strict reversal between H and S. Place an integer cut between S's backed-up values, at the upper midpoint. Count the minimum number of individual static score occurrences we would have to replace to put the winner above or at that cut and the loser below it. Compare two requirements:

1. the other occurrences keep H;
2. the other occurrences can independently take either H or S, and the result must hold in every case.

At a disjunction take the cheapest sufficient child; at a conjunction add the costs. Prove the recurrence and check on small games by enumeration. Compare to random spending at the same expected number of calls. A small first number alone is an oracle result; the gap to the second measures what a learner could lose by trusting the rest of its replacements. Neither includes the work of recognizing where to spend. Look for actual chess examples on both sides, including harmful teacher reversals.

No release edits or claim of a deployable player. Record failures, deviations and the cost of the probe. Strong conclusions require new starts, independent grading and ultimately full games on the Plus.
