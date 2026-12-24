# P19 · Can the optimizer remove a loop's coordinate?

Start at [P13a](../product/README.md), H64 only for development.
The P6 PC record has 2,766,904 king and 851,664 knight probes in
`n1_gen`. Removing just their offset loads, extensions, additions
and loop backs is worth 95,892,052 clocks or about 775 panel ticks
before replacement costs. There are also 5,861,880 ray reads.
In contrast, even removing both increments on the positive path
and the entire zero-path increment of `partition_ch` would save
only 16,771,264 clocks, 136 ticks vs 289 needed. Park that local
change. This comparison does not bound alternative history layouts.

## Freeze before timing

The operator supplies this routine, its register cut, the padded
board domain, the move packing rule and a language of conditional
readouts. The backend must recover the ordered offset lists, derive
an end to each recurrence from the board domain, choose which probes
actually need coordinates and lower to code. No new model calls.
Keep the complete pawn prefix, caller interfaces, Q tail jump,
mode-2 reduction and public raw-list behavior. The board and output
are disjoint. Keep the order of every capture, including ties.

* `direct`: partial-evaluate the direction tables, including the
  shared slider loop. Replace offset loads and extension by MOVEQ;
  keep a target square and unbounded inner recurrence. Hoist the
  color mask in all arms.
* `eager`: open the board representation too. With a base at the
  origin, fold a leaper's entire address into displacement and rebuild
  the target only on capture. Derive a finite sequence for each ray.
  Keep the displacement in a register before **every** read. The
  last read may be empty: in that case the omitted successor must be
  a sentinel. No speculative reads through a blocker.
* `search`: also allow the code address of a hit to encode the
  displacement. Delay individual offsets until a positive hit,
  paying for any extra transfers. Enumerate every subset of nonfinal
  probes per ray and retain the direct recurrence as an option.
  Choose within a single **1,504-byte text growth** budget, allowing
  for diagnostic space and alignment. Optimize summed H64 panel
  clocks, then bytes and deterministic ties. No installed-size
  inference; check the real links. Compare budget composition with
  simply buying locally cheap changes first.

Obtain per-direction histograms from a private copy of the portable
generator on the fixed panel. Require unchanged complete submissions
and agreement with the old PC counts before using them. Forecast
differences within the changed code. Check the synthesized routes
against a separate board walk, with a too-short bound as negative
control. Exercise raw and scored modes and Q on interpreter disks,
including guard words, preserved registers, all origins and both
colors. Match linked bodies and recover branch displacements. Retain
P13a's other contracts and live tables. Freeze code and forecasts
before looking at any new stock timing. Charge all failed builds.

Time all three H64 arms. Pick the fastest passing one then installed
bytes, testing ≥0.2% fewer ticks and strict improvement in all three
subsets first on the panel then full. Qualify the winner and `direct`
if eligible, freezing the H64 decision and source hunks before H112.
Require both capacity limits, memory, work and independent rebuilds
as in [P2](../paths/plan.md). Only claim an incremental win over
`direct` with the same gates on both. If `search` cannot clear the
panel bar against `eager`, do not claim a separate search win.
These are fixed-work comparisons. All compute via the shared guard,
power-saver, nice 15, private `build/soft/stencil` only.
