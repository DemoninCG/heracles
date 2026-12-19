# D61 · Which history survives a budget neither search chose?

After [D59](dividend/result.json)
`79b9f5d4f6dad6b95eab6b1a2e41752013d41981d5c0f03aac6d65baa23ce134`
and [D60](forecast/result.json)
`cf98b43041ff89d4d7884acc5560f6a6cf443b8fa2d6debf4ad53a9c91f6112c`.
Before any new searches or splitting ordering effects. D60 is closed.
Leave the source search, including its last iteration and submission,
entirely intact. Investigate what *ordering state* it should pass on.
These are isolated host diagnostics on exposed development positions.

## The ambiguity

D59's FF−EE was +0.407 ply at the cap, −0.056 over the upper half.
Its H contribution averaged −0.127 over that half. The endpoint is
often the first poll after **FF itself** decided to finish. That can
favor FF at the last poll and hurt it just before. Also H is three
arrays. Only quiet history is decayed on entry. It can change pruning
and reductions directly, as well as sort order. Capture history and
countermoves follow different rules. Test quiet first, without stopping
earlier, cutting a new game or altering score acceptance.

## Measurement

* D59 source histories and early E/full F states, including the separate
  33 salvage cases. Play the two actual plies. **102,400 counts** at
  every successor (D26's original nominal soft allowance), independent
  of the outcome, elapsed time or level costs on either path. No time
  callbacks or shifted credit. Forced one-count returns remain. Run
  D59's four TT × H cells. With F's TT run all eight combinations of
  Q quiet history, C capture history and K countermoves, including the
  two already measured. All three use the ordinary subsequent decay,
  updates and reads. Restore the chronological F after the forks.
* Reuse D59's P driver, independent dependency shadow, board checks and
  rules. Repeat all 3,261 chronological searches, 355 early ones and the
  probe survey. Require identical D59 source and survey lines, identical
  completed iterations in the common prefix of every overlapping fork,
  same whole answer on equal stops and equal effective inputs. Verify
  every submission and count. One process per leg, four workers, save
  failures. Stop on mismatch. Host ceiling **769 million counts**:
  339,575,504 chronological guards + 65,724,672 early guards + 363,520,000
  for successors. No new games, guest, inference or labels.

## Decisions

* Report D59 primary by half, all 355, salvage and primary from ply 40.
  T and H as in D59; split H **at full T** by averaging all six Q,C,K
  orders and check with subset weights. Give both mean completed ply
  over the upper half of polls and completed depth at 102,400. Count
  changes of submitted move directly at cap. Bootstrap 10,000 samples
  of whole openings, `default_rng(321261)`, pooled primary and all,
  percentile 95%. Report effects of dropping each array's last iteration
  alone and all three together, not just attribution. Verify areas by
  enumeration. These are depth diagnostics, not a value model for moves.
* Primary mechanism: on hard stops only, retain the last **completed**
  Q with full T,C,K. Fund a separate cost and stability study only if
  on **both** halves of all 355 it adds ≥0.08 mean area ply and positive
  depth at cap, also positive area on both primary halves, with pooled
  all-case 95% lower area endpoint >0. No other nomination. Ignore copy
  costs here: a failure with a free snapshot ends this line.
* Method: for each primary half, use D59 to estimate the vector of mean
  ply effects (FF−EE, T, H) over D61's upper half. Parent: D59 endpoint
  depths. Challenger: D59 upper-half means. Use sum of three absolute
  errors. Retain averaging even for one-sided stops for another rehearsal
  only if it cuts the error by ≥25% on each half. Also report each
  component: require both halves within 0.05 ply to read that component's
  magnitude from one-sided area alone. This is paired calibration, not
  independent transfer. As a control, re-anchor both searches to the
  first poll after the last FF finish through 102,400, then do the same
  with EE. Compare FF−EE at each endpoint and across each upper half
  (forced uses 102,400). This changes only the measurement, never the
  trajectories. Repeat D59's frozen top-quarter review against the new
  FF/EE submissions and report both yields without refitting.
