# Live search: which scores deserve another look?

27 December 2026 · Protocol before new turns, grading or intervention results

The [previous study](../continuations/README.md) ranked stopping points on complete trees. It gave the ranking rule every backed-up Heracles score, spent no time acquiring the tree and found several right moves justified by a bad answer on the next turn. The next question is whether comparable information can be acquired **during a selective search**, cheaply enough to affect the actual move for the better.

## Predictions

1. **Information:** a path's score range equals twice the perturbation radius. On a fixed finite game a modified alpha–beta traversal should recover *all* paths within a chosen range without scoring every leaf. It must match direct enumeration on values, occurrence identities and ranges, including ties. A counterexample rejects the algorithm as stated.
2. **Availability:** in the actual player, ordinary cutoffs, scouts, repeated attempts, cached bounds and speculative skips can destroy that guarantee. Separate a bound justified by an explicit model from a numerical signal about what the engine did. Audit the signals against full information where available. Count how much of a selected list is actually usable, and which decisions it changes once the entire search is rerun.
3. **Value:** if path information really locates valuable work, it should improve *the submitted moves* over a comparable number of upgrades bought on the incumbent line, its nearest challenger, by a local margin or at random. Mere frequency of switches, agreement with a teacher and a favorable finite-game example cannot establish this. Include a control spending the extra time on ordinary search.
4. **Continuation:** if gains rely on a continuation the player cannot find, they should shrink when the opponent chooses a real defense and the player must follow through. Include a comparison where time saved on the first decision is available after seeing the reply. Separate this from preparing a specific future position.

## Sampling

- Sample external tournament main lines from The Week in Chess, issues 1586–1588, chosen outside the documented older trials. Accept standard starts of at least 26 plies. Choose a nonterminal turn between ply 16 and the last move (at most ply 159), at least two legal options, with intact history. Do not filter by an engine, result, player identity, rating, material balance, side or surprise.
- Remove duplicate sampled boards and eight-ply families, including reflections as in the earlier trials. Reject previously studied continuation turns and the 3.6 release openings. Keep each six-ply family inside one partition; use it as the unit for clustered errors. Cap four samples per six-ply family. Preserve the game prefixes, excluding names, results and unplayed continuations.
- `pilot` (64 turns) is for instrumentation and calibration. `dev` (512) is for investigation. Keep `test` (1,024) unseen for a frozen comparison if a candidate warrants it. Smaller power-of-two prefixes may be used for cost or mechanism work on the first two sets. Reserve extra issues if necessary. The sample describes these tournament positions, not positions all players will necessarily reach.
- Use the old 600 turns only for construction, falsification and verifying continuity with the previously published results. The first exact finite-tree test uses the 684 proposals from those histories. It consumes no new test turns.

## Evidence

For actual search use cold reproducible controls first, followed by history-preserving play. Require baseline parity including interrupted returns. Report raw counts, time and work separately; count teacher requests, alternatives, cache effects and controller costs. Keep the original 3.6 release and Simple control immutable. Treat Stockfish 19 static calls as an offline experimental instrument. They do not fit on a Plus.

For grading, use a stronger search on every distinct submitted child from a given history under symmetric conditions. Include judges outside the teacher family, keep unresolved choices visible and cluster comparisons by opening. Freeze exact live comparisons, costs, sample sizes and a decision rule in dated notes before using each new set. Diagnostics added after seeing results must be identified. Equal-Mac-time paired games are still required for a strength claim.
