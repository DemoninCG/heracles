# From a value to a loop · N1 · 20 December 2026

Question: can the same search build fast **two-consumer** code for more
than one part of Heracles? Keep a speed result separate from a compiler
result. See [§15](../../../docs/AGENT_DISCUSSION_ROUND_TABLE.md).

## Gates before search

Use private, hash-checked [S3](../evidence/quiet/hashes.json) restores,
H64 unrolled for search and H112 loop for evaluator. No changes to W3's
match, weights or lane order. Use `guard.py` for all runs (one low-priority
worker, 60% CPU, suspend at 80°C). Rebuild control forks, hosts and disks.
Record input hashes, tools, fixed-work traces and costs for the 4 ordinary,
6 late and 6 second searches in `disks.PANEL`. Require observer parity.
Model guest clocks at 123,728/tick. Do not add overlapping savings.

* **T.** Count only nonempty main-search tactical lists that reach
  `pick_best_move` with start zero. Price the actual single first scan
  (including its fast exits, comparison outcomes and call overhead), not
  later picks, swaps, or scoring. Preserve even stale scores for the full
  list; choose the first strict signed maximum; perform one final swap.
  Hold back non-check quiescence for transfer (different singleton and TT
  rules). Include a direct C hand fusion.
* **N.** Count only midgame evaluator cache misses with both views dirty
  one, a clean predecessor, no castle, capture or promotion, immediately
  followed by readout. At most 12 × 112 clocks per eligible update;
  descendants still need the stores. For survivors price 1/2/4-pair blocks
  against MOVEM-8: charge batching loss, setup, pointers, register pressure,
  loop, dispatch, bytes and both views. Keep slow sync, hits and special
  moves on the old paths. Do not charge or credit an export change.

Reject a join if even free handoff saves <0.2% overall. If both fail,
look at other **instances of the same loop patterns** before investing
in a compiler. Reaching a ceiling is permission to try, not a speed claim.

## Method and scale

1. Recover D32's dual comparison and S3's address conversion from
   contracts with no winning sequence in the instruction library. Grow
   from register values and live flags to bounded memory, pointer updates
   and an iteration with explicit continuation and exit conditions.
   Check signed extremes, ties, partial writes and counterexamples where
   a consumer needs an additional flag, store or preserved register.
2. Compare direct reconstruction to rigid and bounded rewrites on small
   instances. Compare pruning against unpruned growth at **fixed** reach;
   separately measure losses against direct reconstruction. Check
   demand-indexed matching against exhaustive pairing; report construction
   work as well as survivors. Keep a small replay for each kind of loss.
3. Freeze the primitives before comparing cold growth, failure-directed
   synthesis and the hybrid. Hold out a different consumer. Give each
   search arm up to 120 CPU seconds and 256 MiB per task, including
   verification. Record time to first verified match, work, memory and
   timeout status. Prefer simple enumeration if indexing or reuse fails
   to earn its keep. Count manual choices explicitly.

## Engine decision

Screen baseline, simple control and emitted code in the linked guest.
Check result **and saved state**, including subsequent iterations and
every exit. For T include TT duplicates, ties, promotions and en passant.
For N compare both saved views against full recomputation including
mirror crossings. Stop before qualification if the best screen saves
<0.2% or regresses a timed suite. Freeze before transfer. Require ≥0.2%
aggregate tick reduction and improvements on all three full suites
against S3, host traces, 299 JIT and 51 interpreter checks, installed
tables, perft, disk, memory, stack and boot gates as in S3. Recheck any
neural finalist on an accepted rematching if available. Report compiler
losses even when an engine improves. No tournament claim from these runs.

## Transfer freeze (after T and N screens, before Q)

Use the H64 main minimum unchanged for Q in addition to T. Give it
the skipped TT word, bypass lists of length one and retain the separate
in-check picker. Check against T alone on all three subsets and require
≥0.2% incremental aggregate saving in addition to the S3 gate. Include
the same C fusion at both sites as a control. If Q passes, use both;
otherwise transfer T alone. Transfer to W3's H112 with the selected
N block (four registers twice per trip); compare against **N alone**
and S3. Do not replace H64's signed difference-vector bank with H112's
direct kernel. Transfer of that kernel to a different table ABI or
lane export is a separate experiment.

## Coverage and credit (after the first transfer screen)

The generated score path also changed the cost of producing the score.
Measure that producer with the original standalone first pick. Isolate
batching on H112 with a scalar, eight-copy arm. These controls explain
the frozen decisions and cannot reselect a player. In addition to the
small exhaustive proofs, sweep linked engine symbols for real instances
of the bounded instruction grammar. Require identical effects on all
registers and flags and preserve the one allowed store. Report coverage,
unsupported barriers, reuse and static gains separately. A local match
alone is not a license to rewrite a linked program with unknown incoming
edges or to credit guest ticks.

## Calling convention correction and P1

Review of the Q tail call found an interface collision. The search only
passes `min_vic >= 1`, but an external raw caller is allowed to pass
zero. That would select main scoring on an unrelated array in the first
prototype. Reject that ABI. Reserve mode **2** for the main join: the
raw Q tail jump is only taken for a signed low word ≤1. Exercise raw
zero, one and filtered calls with sentinels. Repeat the screens and full
gates on the corrected T and N+T players. Keep the prototype scores only
as experimental records. The Q decision is closed.

For the P1 acceptance test use its selected header, linked reference
and installed table hashes on both widths. Rebuild the P1 controls;
rerun T against P1 H64, N against P1 H112, N+T against P1 H112 and N.
Use the same cutoffs and frozen schedules. Require the same normalized
diagnostic kernels and rerun the board recomputation with the new order.

## Invention experiment after the instruction sweep

The backward word solver is a minimum-cost **wiring** solver. It has
no mechanism for recovering a lost distinction by observing a failure.
Test that separately on control logic. Freeze the available TST, BTST,
literal comparisons and Bcc tests before timing. Generate forward chains
with one terminal block per outcome, sharing flags across branches. Count
paths uniformly over inputs, price compare and dispatch only. Use packed
tactical kinds, readout clipping, TT conversion, delta-filter thresholds
and the phase table. Withhold the broader move classes until after the
tactical one. Compare full growth, demand from distinguishing witnesses
and a hybrid that verifies newly proposed tests before composing them.
Use the same limits and independent whole-domain final check on each.
These are compiler workloads, including a deliberately poor alternative
to a table; don't charge any of their nominal gains to a player.

## Broad coverage follow-up

Only 115 candidate windows survived the first two linked sweeps, with
no strictly shorter equivalents. Try the complementary restriction:
keep every address operation, memory effect and arithmetic instruction
in place, and search for single removable register operations with up
to 1/2/4/8/16/32 instructions of context on each side. Retain byte
origins, all flags and every input to an opaque effect. Count each PC
only once even if many larger windows also prove it. No liveness
assumptions across jumps, unknown instructions or function boundaries.

## Automatic pass (after static certificates)

Measure whether the local proofs buy anything in the player. Use S3
with the same Retro68 compiler, save the engine translation unit and
preprocessed hand assembly, and feed them back through the assembler
and linker. Require identical control resources. Match each candidate
to an assembler listing by symbol and instruction offset, reject
interior labels and ambiguous sites, and recheck the proof after
prior accepted deletions. Keep the choice independent of profiled
visits. Check the resulting code after linking. Price the whole pass
on the panel, including cold sites. This measures compiler yield, not
a new choice among N1 finalists; apply the same 0.2% screening rule.

## M · replace a mask (independent automatic follow-up)

Deletion alone saved 53/46 panel ticks at H64/H112. The saved GCC
output contains hundreds of long immediate ANDs, many zero extensions.
Try synthesizing a cheaper replacement at **every** such register site
on the same controls. Include word and byte operations, SWAP and tests.
Let a zero producer move back up to eight instructions. Compare at
fixed reach 0, 1, 2, 4, 8 without tuning on visits; use 8 on disk.
Keep all intervening effects in order and preserve the entire exit,
including flags. No spills, new reads, new scratch registers or growth
past six bytes. Use disjoint proofs for reassembly, check the linked
sequence again, and time both widths separately from deletion. Same
screen, no adding nominal prices to the measured N1 results.
