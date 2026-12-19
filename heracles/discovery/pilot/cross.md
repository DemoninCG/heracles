# D30 · Does the saved time survive a different Mac emulator?

Locked after [D28 confirmation](edges/result.json), while D29 is running.
Production JIT and interpreter share an opcode model. A change that
trades reads for control flow could benefit from an emulator artifact.
Use the very same installed R (`d03-ref`) and Q (`d28-Q`) disks in
both [Max Plus and MAME](../../../research_notes/Superoptimizing%20Heracles%20for%20tournament%20play/machine.md#L45).
Infrastructure preflight only: MAME 0.277 booted R and answered NEW_GAME
with full TT. No MAME searches or strict replays yet.

* **Strict Max Plus**: JIT, .95, omit all four production accelerators.
  Replay the 203 handoff submissions on each disk. Compare to stored JIT
  totals on 56 ordinary, 96 late. Include all 51 special interruptions
  for parity. Require exactly the same move, score, completed depth and
  counts as the frozen SprintAD host on every command.
* **Independent machine**: `/usr/bin/mame` SHA-256
  `f9a7b566ec6c146ff20f8f79140d99bb30bff4a14890170092a208e568f27267`,
  macplus 4M v3, same local ROM split into the two physical chips,
  keyboard disconnected, no HLE, private raw System 6 disk copy.
  Time with the engine's own elapsed ticks, not host time. Also log
  frame and low-memory tick boundaries around each SEARCH. Require
  full TT, live Q bank, command success, and the same parity as above.
  Use NEW_GAME for each cold reset (clears caches and TT); no snapshot.
  Warm history always uses PLAY_MOVE. Exact cap 102,400, no clock/book.
* Fixed exposed **subset** by index, not estimated gain: cold 0,8,16,24,
  first warm triple (32–34), late triples 0 and 16 (0–2,48–50).
  Two ordinary groups and two late histories, all through the third
  search. One boot per arm plus a second R boot with an extra 37 frames
  of settling. This is an A/A timing check, not an independent sample.
  No resampling. Stop and document any failure. Compare the sums for
  ordinary and late separately with production on **those indices**.
  Report pair signs, delivery, absolute differences and saved percentage
  points. Accept relative ranking for further engineering if both strict
  and external gains in each suite are positive, within 0.50 pp of the
  corresponding production saving, and external gain exceeds twice
  absolute A/A drift. No claim of physical 68000 contention fidelity.
* **Method test:** can a single reference measurement improve absolute
  prediction? Fit `k = sum(MAME R) / sum(production R)` on the four
  cold searches only. Compare unit vs fitted multiplier by absolute
  error in ticks summed over all remaining R and all Q decisions. Keep
  as a MAME cost estimator for study only if fitted error is at least
  halved overall and no worse on either arm's late subset. Do not alter
  emulators, tournament budgets or D29 readout. This tests calibration
  on familiar histories, not generalization to new instruction mixes.
