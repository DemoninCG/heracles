# S1 · Soft boundaries in search (2026-12-20)

Written before the runs. [Handoff](../../research_notes/Soft-Boundary-Superoptimization.pdf)
· [round table §§9–10](../../docs/AGENT_DISCUSSION_ROUND_TABLE.md#97-what-id-fund-first)
· [I1a](../review/measurement/v34/README.md#i1--the-combined-player)
· [W2](../review/measurement/w2/README.md). The control is **W64_s2-unroll**,
not the engine in the default checkout. Use private restores under
`heracles/build/soft`, the single-slot guard (60% of one thread, pause
at 80 °C or sensor loss), serial builds and one match worker. Leave the
parallel W3 ranges and outputs alone.

## Q · a change in play

Can the parent communicate a more useful bound to quiescence? I1a found
most wrong shortcuts on the corrected-only path. Reproduce the observer
on H64's own trees, forcing the 12 plies of each archived v34 warm
trajectory. Match every iteration and submission to the unobserved
reference at 98,304 counts. Use turns 2–6 per side. First 32 openings
fit, last 32 check. These trajectories are public development data.

Only at the existing shortcut site, after all its guards, expose the
negated **raw** and **corrected** parent evaluations less beta. Grow
predicates `score >= margin` (multiples of 4 cp from 0 through 96).
Allow conjunction, disjunction and a second step in either direction:
`A_hi OR (A_lo AND B)`, `hi > lo`. Include both single-channel controls,
in particular today's corrected ≥32. Minimize false stand-pat highs plus
9 times those short by ≥100 cp, subject to skipping **at least** as many
evaluations as the incumbent on fit. Break ties by fewer tests, more
skips, then deterministic enumeration order. Compare pruning locally
dominated predicates with retaining the whole language. Freeze the
full-search winner; no picking a different arm on check. Report skips,
false highs and severe misses. Drop the proxy if check doesn't cut the
weighted error by 10% at ≥98% of incumbent skips.

If the winner differs, play it even if the proxy fails: **48 reversed
pairs** on `8moves_v3` [24500,24548), 98,304 counts, v34 host rules,
fresh processes each leg. Replay one pair for determinism. Fixed sample,
paired 95% interval, no sequential decisions. This small screen measures
direction and tests the path to games; it cannot resolve small gains.
Require fresh large games before adopting a policy. A better skip proxy
does not establish a stronger engine.

## E · exact implementation

* Reproduce the rotation loss and replay the eviction. Check the low-byte
  clipping conflicts over all signed words and R02's three wires over
  all 512 inputs. Keep provisional proposals out of the verified library.
* Test a bounded recursive instruction search on real MC68000 integer
  kernels. Compare rigid joins, `k=1`, `k=2`, and direct resynthesis.
  Compare one winner, cost Pareto, physical groups, exposed ends and a
  cost beam of matching size against retaining everything. Distinguish
  local proof from whole-tree reachability. Prefer the simpler policy on
  a tie. Report the limits of the grammar and timing model.
* Price history gravity, including transfer to correction history, and
  the redundant predecessor-key computation between correction and quiet
  history. Compare against the hand port and isolate the contributions.
  Reject any mismatched trace or invalid index. Include conversion and
  caller costs in the linked player. Use all 299 W2 fixed-work checks;
  price the sum of ordinary, late and second ticks, excluding special.
  Keep a speed candidate only if it improves all three and fits the
  800 KiB disk, with 2 MiB TT, existing accelerators, >120 KiB observed
  free heap, stack margin, perft and interpreter gates. Measure Q against
  its own host if ported; its tree may differ. Report guest speed, not
  inferred Elo. No changes to the tournament reference.

**Transfer (added during Q collection, before E):** H64 is a comparison
point, not a prediction of the 3.4 release. Apply the frozen exact package
to the archived **W112_s2-loop** as well, with its own flags, memory
layout, reference checks and timing denominator. Do not reselect kernels
on that result or transfer the H64 policy fit.

**Screen (before linking E):** To limit emulator work, use the first
4 ordinary, 6 late (two complete triples), and 6 second searches with
the original count limits for development. Rebuild the reference and
check its application hash. Compare hand `MULS; SWAP` at the original
sites, synthesized unscaled and lifted arithmetic, shared keys alone,
lifted + shared/missing keys, and that combination with a second table
in the unused quiet decoder slots. Use the fewest total ticks (then
smallest fork) for the 299-search gate and width transfer. The screen
is part of those 299, not independent evidence. Price the frozen Q
rule separately on that short panel with its own host. One serial
guest/build job and the single match worker can overlap under the
guard's **shared** one-logical-CPU ceiling, each individually capped
at 60%. Both jobs run at reduced priority.

## S2 · When must a history key exist?

Written after the 16-search screen selected `joint`, during its full
gates. Extend `joint` across **another** boundary: from the caller's move
loop through the dispatcher to after the child's TT cutoffs. The current
caller eagerly computes a key even for children that can never read it.
Instead of a second table, ask which incoming calls need a real push.
Treat root, real, null, and same-ply singular exclusion as separate
cases. Preserve null permission and the excluded move. Require that
the key exists before any correction, continuation, or descendant can
use it. Check actual parent keys against the eager implementation at
every reached active node in the diagnostic host.

Compare composition with existing arguments, a producer repair using
the integer argument alone, and both together. Compare their verified
solutions, including the conversion cost and complete linked fork, with
`joint` on the same short H64 screen. Carry forward the fastest (then
smallest) only if it saves at least another **0.2%** of total ticks and
wins on all three subsets. Require the same full gates and transfer as
S1, now also beating `joint` in each suite. No Q policy changes.

## S3 · Quiet partition, from the tables to the loop back edge

Written after S2 stopped, before collecting partition frequencies.
Use S1 `joint` as control. Reopen the boundary on **both** sides of
the ordinary quiet score: its two indices and its use of flags after
shifting. Keep the old collision classes, move order (including ties),
score rounding, unscored middle and both partition limits.

* **Index.** Try both orders of the two 6-bit history coordinates.
  Search for shifts around a byte write of the current piece that
  make the history address into the continuation address. Keep only
  permutations of the existing 15-bit XOR index; apply the same
  permutation to every producer and consumer. Charge a 1,024-word
  previous-key table if used. Verify every key pair including null,
  all decoded moves and every installed table word in the winner.
* **Loop.** The existing score-minus-moves displacement is +32,768,
  one byte past the signed addressing limit. Reverse the two arrays to
  free a register for a counter. Search branches and DBcc, allowing
  an advancing fetch to meet a back edge without another pointer
  update. Price by sign and last/not-last on the original H64 panel.
  Verify each action and next state, including a one-item list.
* Price index alone, loop alone and both on the same 16 searches as
  S1. Advance the fastest (ties: smaller fork) only at **≥0.2%** fewer
  ticks and a win on all three subsets against `joint`. Reapply all
  S1 gates at H64 and H112. Require a win over `joint` in every timed
  suite at each width and a ready 2 MiB TT by tick 2,400 on both cores.
  Do not select between arms again on transfer.

**Additional transfer, added while S3 was running:** the seed-2 H128
archive is now available. If H64 and H112 qualify, apply the complete
selected package without retuning to W96_s2-loop and W128_s2-loop.
Compare each to its own W2/W3 archive, including H128's `-Os` Mac
build, shared update code and tighter RAM and boot limits. Require
all three timed suites to improve over that width's reference with
the same correctness, startup and capacity gates. No intermediate
`joint`-only build or width selection in this transfer.

## R · Retaining a child for two future joins

During S3 qualification, return to the open problem from the first
rotation trial. Can grouping for one right join lose an optimum at
the next one? Use all 32 rotations, children of length 0…4 from the
17-operation MC68000 rotation set, two successive one-instruction
consumers, `k=1`, replacements of length 0…2. Four instructions
suffice to offer a direct optimum followed by two cancellations.
Compare one winner, suffix, both ends, a size-matched cost beam,
and keeping as many instructions as ancestors could expose. Also try
specializing retention to the first consumer, before seeing the second.
Count **whole** missed clock/byte points and retained children. Replay
an eviction through both joins. Reject any purported safe rule that
misses a point; check the tree version against unpruned growth on the
actual history shifts too. This test does not select another engine.

## S4 · Is a second cache probe worth removing?

After freezing S3, test the suggestion at the end of round-table §14.
Use the three timed suites of each frozen S3 player. Mark a miss in
the quiescence shortcut code, then check the actual next evaluator
probe sees the same board, phase, slot, tag and contents. Require the
original host traces. Count only real repeated probes; exclude early
returns, endgames, hits and predicted bounds.

First price just the instructions from `eval_position` to `.ev_miss`
on that path. Give the caller all the necessary registers and the
new entry point for free. At the measured 123,728 guest clocks/tick
reject this particular join on a width if even that ideal saving is
below 0.2% of its aggregate clocks. This is a model for the duplicated
work only, not a bound on other ABI or code generation changes.
