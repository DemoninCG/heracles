# Train on what remains after the captures

06:52 UTC · 27 December 2026 · after [comparing matched questions](../verdicts/plan.md) and their [four-ply tactical continuations](../verdicts/settle-plan.md). A representation can improve the static ordering and have its advantage disappear as soon as ordinary chess tactics are resolved. The attack graph's 6.82-point advantage over H fell to 0.35 points after four plies with the release SEE filter. The full teacher retained 5.56. This is a reason to change the training question, the representation and the evaluation criterion.

### Fresh histories

Use TWIC main lines earlier than 1568. Exclude all prior live position, match and readout six-ply groups and their selected boards; exclude the earlier study and release match root boards as before. Require the ordinary starting position, no parsing errors, at least 32 plies, unique eight-ply board with at most four games per normalized six-ply family. Select the pool in blocks of five issues descending from 1567 until at least 8,208 eligible games or 60 issues. Use a fixed seed to place whole six-ply groups into 7,168 fit, 512 validation and 512 measurement games. No evaluation, result or strength filter.

Select up to three positions per game after ply 16 and before the last recorded move or ply 160, whichever comes first. Sample without replacement, at least eight plies apart. Require two or more legal moves, no claimable draw and distinct boards after symmetry normalization. Retain the first 24 attempted random lengths per game. Keep the actual public prefix. This deliberately gives more positions to long games; group all inference by six-ply family. Record all exclusions and source hashes.

### Matched tactical questions

Use H at 16,384 counts per turn. Sample different root proposals facing the same narrow root score threshold in the last completed in-window attempt, using the [matched question definition](../verdicts/plan.md). Distinguish same and opposite active sides, and same and opposite H answers. Aim for up to six pairs per cell per turn, with no duplicate pair of endpoints within a turn. Keep empty cells empty. Preserve the original static scores and check each sampled history. Use a stable deterministic selection independent of S and all grade labels.

Reopen the tactical alternatives with the ordinary SEE filter, no delta pruning, no TT and four additional plies. Include all evasions in check. Preserve repetition, fifty-move and low-material handling as in the matched-question expansion. Keep the winning stop for H and for S, including their orientations. Record both estimates on each chosen continuation. A tied stand pat comes first. Mark artificial horizon material and terminal leaves. This lets a fit learn either the value of an input position or what its own tactical continuations need to say to recover a good comparison.

Label the sampled endpoints by additional offline Stockfish and Patricia searches; specify depths, resource handling and calibration before generation. The earlier live and matched-question studies are excluded from training. The labels generated for this investigation must remain separate from the independent game referee. No player will see historical future moves or an external engine during play.
