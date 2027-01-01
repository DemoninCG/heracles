# Graded choices versus whole games

Development checks are based on choices. The full teacher and Q-written treatments are ahead there; the primary sparse first-contact rule is inconclusive, and the eight-key replay loses to twice the ordinary work. Before interpreting small differences, measure the cost, failure rate and outcomes of uninterrupted play. This tests the principle under fixed host work. Stockfish remains an offline instrument and cannot be included in a Plus image.

## Starts and protocol

Obtain fresh main lines from the public TWIC archives before issue 1586, with no engine screening or result-based selection. Use positions after 16 plies from games of at least 26 plies, White on move, at least two legal choices, no claimable draw and at most one pawn of material imbalance (1/3/3/5/9). Exclude the prior 1,200 release openings and previous decision roots. Keep the live position study's six-ply clusters apart from these match openings, deduplicate the first eight plies and the opening board under symmetries, and cap four starts per six-ply family. Shuffle the groups with a fixed seed before assigning sets. Do not open confirmation results during development.

Each opening is played twice with colors reversed. Start from the same FEN without prior repetition history, reset the players for each game, book off, no pondering or external tables. Use normal repeated-position and 50-move claims, automatic draws and checkmate, and log games reaching 400 additional plies, counted as draws. Check every move, preserve all move lists, and audit fixed counts and caller totals. Use the opening as the pairing unit; group correlated starts by six-ply cluster for uncertainty. Published Elo, if any, is the logistic transformation of the paired score, with its own interval. Never convert an artificial teacher price into a physical strength claim.

## Staging

First use a small calibration block for runtime and state parity, then freeze arms and spans in advance of each comparison. Short matches can reveal gross failures at little cost. Negative or inconclusive findings there cannot exclude a change of sign at tournament depth. Rerun a promising direction with genuinely new openings, and measure guest costs for practical substitutes. Match sets, the human position study, and any later training data must remain identifiable and separate.

## Screen A, 04:13 UTC, before any of these games

`screen.exe`, SHA-256 `49099a7f7587450a1eb194fba54677463da7c5d18dccb95655cb2450bd7ff284`. Clean state on `new`, ordinary memory carried across own turns. A three-pair identical-player check on `smoke` reproduced all turn records and gave 50%. The archive parser reported one invalid game in issue 1585, skipped by the predefined rule. All 1,804 selected prefixes were legal and the four partitions were disjoint by six-ply cluster.

Each comparison uses the whole **screen** set of 256 color-reversed pairs (168 opening clusters), against H at 16,384 counts. Start and stop at the specified counts; no early decision. Same openings across comparisons, so compare differences of pair scores directly. Count actual paid calls in each game. All candidate choices use the same clock-independent stop rules.

| Treatment | Counts | Purpose |
|---|---:|---|
| `both64` | 16,384 | Combined live path/window rule |
| `timing64` | 16,384 | Timing alone, no location rule |
| `window64c24` | 16,384 | Simpler signal and limited correction, exploratory nomination |
| `H` | 32,768 | Price of a second allowance |
| `r2` | 16,384 | Previously a main score, now a quiescence request |
| `r4` | 16,384 | Previously a quiescence score, now a main request |
| `r8` | 16,384 | Only Q-written scores used in Q |
| `r12` | 16,384 | Q-written scores everywhere |

For R2/R4 the host observer retains the original writer's input and actually waits to query the teacher until the other role uses that score. This is a way to measure the information in that event; the observer's board snapshots do not fit the Plus. Never assign the cost of the cached lookup alone to the entire operation.

Compare `both64` to `timing64` and H. Also ask if any treatment produces a large enough advantage to warrant a harder and more costly investigation. A candidate for a confirmatory test needs a credible route to its cost on the Plus and to transferring its benefit to a smaller model. These comparisons diagnose opportunity and are not a release selection procedure.
