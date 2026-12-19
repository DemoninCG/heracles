# D32 · Can the joint program beat its working halves on the Mac?

[D31 decision](lanes/result.json) `017378ca61a8faccd2b728f7b8cdc94bb77b34d96c0d72a9268b3b3c740f8ec5`.
Locked before exporting, assembling or timing a new layout. D29 closed
the player screen. This is an exact engineering experiment, not another
player screen. Four builds from Q, no changes to the nominations.

| Disk | Neural order | Readout | Predicted saving vs Q, ordinary / late / second |
|---|---|---|---:|
| Q | original | D03 rotation | parent, stored timing |
| P | D31 plus | D03 rotation | 0.070 / 0.022 / 0.061% |
| B | original | D31 plus programs in their selected slots | 0.400 / 0.325 / 0.419% |
| J | D31 plus | same programs as B | 2.148 / 0.791 / 2.032% |
| G | D31 G | D31 G programs | 1.276 / 0.552 / 1.214% |

P and B are **legal** partial implementations, not retuned. The D31
matching and `plus_same` controls price separate retuning in the model.
G has the same optimizer, unroll and matching but no dual-use comparison.
Predicted interaction `(P+B−J−Q)/Q` = 1.677 / 0.444 / 1.553 pp. Only J
can advance. Price and verify even the controls. One batch of mechanical
corrections if needed; no retuning or substitution.

* Keep the Huffman dictionary and permute its symbol stream by input
  row. Move bias, both roles' output weights and every bend in all eight
  phases. No runtime shuffle. Invert to compare with frozen AD, including
  all decoded weights, 98,304 LUT cells and bounds. Check actual boot
  tables including direct and signed inverse addresses and differences;
  compare the linked D28 consumer and older make, picker, W2 kernels.
* On linked bytes prove every distinct new pair program over **all**
  `−8191..8191` × `−8191..8191` logical inputs. Require only whitelisted
  operations, exact signed-word loads modulo zero words, legal aligned
  addresses, advances, register and join conditions, and the nominated
  cost in each of 16 cells. Check setup, argument order, EXG, two 24-pair
  trips and return. Also independently check the original D03 program
  for P by identity. Exercise J's live update with the bank and forced
  null. Require every handoff check, host trace and JIT decision plus
  96 second-workload submissions against the *old* oracle per disk.
* Require D28 disk, boot, TT, heap and stack minima. Inspect build IDs,
  report exact ticks and compare with Q and SprintAD. J must save ≥0.5%
  ordinary and second, ≥0.1% late vs Q, with the same floors on the full
  299 interpreter checks vs Q's interpreter. For a **coordination** claim
  require ≥0.25 pp interaction ordinary and second, nonnegative late.
  Keep generating dual comparisons only with ≥0.1 pp improvement J vs G
  on ordinary and second (Q denominator) and no late loss. Require all
  three tests to retain J.
* Independently check J at all D30 strict JIT stops and the same 13 MAME
  searches vs Q. Compare to production JIT on corresponding indices.
  Require positive ordinary and late savings, within 0.50 pp of production.
  Test D30's fitted factor on J vs unit and vs the post-hoc 0.95 control;
  keep it for future MAME estimates only if it beats **both** by summed
  absolute error in each subset. No adjustment to tournament accounting.
