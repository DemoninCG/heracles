# P22 · Can a consumer recover the flags its producer never wrote?

The P19b execution profile gives `ab_entry` 5,158,903,520 clocks.
One stack location alone has 1,835,940 24-clock clears — exactly
the number of outer move-loop iterations in the independent P6
trace. Slot identity is **not** variable identity. GCC reused that
same slot for several other purposes. Look for a representation
change in the source. Contrast with `movegen_tactical_q` whose
whole body is just 51,979,392 clocks. The latter would need to
eliminate over two thirds of its clocks to qualify on its own.

## Contract discovery experiment first

Use the sealed P19 `search` continuation machine. Give the pass the
P6 control idiom, nonzero-yield rule, immutable move encoding,
tactical-list type, and typed observations of consumers. Have it
recover simple flags, writes, rejected paths, successors and the
minimum features needed for demanded values from the program.
Separate **entry label**, **next label** and **move type**. A zero
yield repeats the inner loop without resetting the per-move locals.
A nonzero yield resumes at the *next* label after an outer reset.
Keep every reachable yield, even a cold or unobserved one.

1. Compute a finite fixed point allowing every opaque chess test to
   take either outcome. Independently exhaust simple paths between
   resets, including retries that can change a flag. Reject an
   unconditional equality if two paths share a proposed key and
   disagree. Repeat for the demanded cuts. Emit a concrete conflicting
   pair of paths for a failed rule. Try a mutated domain, an extra
   consumer, and renaming. Make the transfer facts explicit.
2. Independently run native P6 dispatch. Match all submissions and
   original entry/exit counts. Check flag values **on each consumer**,
   retaining rejected-duplicate state up to that point. Count actual
   disagreements with the least costly invalid shortcut. Verify the
   latest linked parent cost separately; static successes are not
   throughput measurements.
3. Only after that, freeze eligibility for a machine-code campaign.
   Compare flag deletion, payload initialization elimination and
   grouping on fixed code. Regenerate caller proofs after every
   recompile. A tight H64 diagnostic cap can reject a transformation
   even when the source is shorter. Use P2 qualification and no
   selection on H112. Do not credit an AI invention for a hand-supplied
   type fact. Avoid new emulator work if there is no credible price.

Private `build/soft/yields`, power-saver, nice 15 and the shared
guard. All timing gates remain those in [P2](../paths/plan.md).
