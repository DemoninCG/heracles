# P1 · frozen D32 layout test (20 December 2026)

[Pilot and handoff](README.md) · [S3](../../../../soft/README.md) ·
[W3](../../w2/extension.md). Locked before fitting or building new players.
These are within-width, fixed-work engineering comparisons. Do not use
the running W3 games, change their players or reselect the width.

## Controls

Use the quiet-joint S3 restores, seed 2. SHA-256 of each 800 KiB disk:

* H64 `W64_s2-unroll`: `597ec1dc5d614d9543618cb74fb1f8908a48a289511e560cdc5be27bd150a891`
* H112 `W112_s2-loop`: `6a0c7d9e8fb647e82f3ac72d27248314bdc13834a645a34a9b3fab8631824afb`

Keep private builds under `heracles/build/wide_pairs/` and the ledger
here under `evidence/`. Share the P12 thermal slice with the match for
searches, at most two new workers. Use the sealed single-slot guard
for serial Retro68 builds. No training, search edits, assembly changes,
runtime permutations or alternative pair bodies.

## Lock the layouts, then predict

1. Fit each width once on the [D31 design lines](../../../../discovery/pilot/lanes/design.json)
   (SHA-256 `c2b5cf4b92a3d47817963dfc7cdc2c18ba2b2ae6f0ba7a7c33f06624424c2ced`).
   128 full histories at 65,536 counts, including 64 additional warm-up
   searches at 10,240 two plies earlier. Count all visits including the
   warm-ups. Check disjoint root keys (first four FEN fields) against
   all scoring suites and W3 clock starts. No calibration on the pilot.
2. Check the host trace against each original, both views, 16 joint
   bins in low-major order (`negative, zero, 1..127, saturated`),
   marginals, symmetry and independent scalar path counts. Multiply
   total visits by [2:84's 16 clock costs](../../../../discovery/pilot/lanes/nomination.json).
   Keep identity, orient the existing pairs, and solve minimum-weight
   perfect matching using the cheaper direction of every edge. Ties:
   smaller lane low; lexicographically first sorted list of undirected
   edges, emitted in that order. Check the optimum with a separate
   integer program. Save the fit counts, maps (new index → old) and
   inverses for both widths before reading scoring activations.
3. On the original S3 hosts count the same paths on ordinary, late and
   second. Save counts and projections for all arms **before timing**.
   Divide nominal pair clocks saved by S3 ticks × 123,728 clocks/tick.
   Drop any nonidentity arm below 0.2% aggregate predicted tick saving.
   These are exposed fixed-work checks, not new strength evidence.

## Build and decide

* Move each complete Rice plane, B0 and all 16 role/phase columns of
  W1 together. Keep codebook and B1. Require exact round trip of the
  header, all installed logical weights and all LUT entries after
  inverse mapping (repair the low-word borrow), unchanged lane and
  score certificates, and correct direct pointers and stored deltas
  for all 7,616 move paths. Verify the linked readout and update code.
* Use the [S3 checks](../../../../soft/qualify.py): first display, 2 MiB
  TT by tick 2,400 on both cores, 256 KiB evaluation cache, accelerators,
  quiet lookup, >120 KiB free heap, same stack reservation and intact
  watermark, perft, all 299 JIT and 51 interpreter submissions identical
  to the width's own control. Require no extra disk blocks. Rebuild the
  selected disk from the archived recipe and verify it byte for byte.
* Use the original S3 timings, requiring exact reproduction by a private
  identity build. For each width, retain the eligible arm with fewest
  total ticks on ordinary, late and second, **strictly faster on all
  three and ≥0.2% fewer ticks in aggregate**. Ties favor orientation
  over matching. Otherwise keep identity. Report each width separately,
  including all attempted arms. No clock-match inference.
