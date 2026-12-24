# P2 lab log

## Baselines and routing

* Rebuilt Lasso `joint-compact` in new trees, matched both tournament
  disks byte-for-byte after restoring the archived HFS dates, and
  replayed 157,041 / 179,910 panel ticks. Peak 73.5°C.
* H64 `demand.py`: 1,406,745 picker calls, 199,776 singletons, 296,087
  longer lists with no improvement, 910,882 swaps; 8,203,073 comparisons
  and 1,609,784 strict updates. Four linked sites (three AB, one Q).
  MOVEM alone costs 95.66M clocks (0.492%); both pointer arguments
  conservatively priced as register pushes plus stack reloads cost
  another 78.78M. The sites actually push memory operands.
* Only 26,620 of 760,599 SEE calls take the free exit; avoiding **all**
  their frame saves/restores buys at most 0.02685%. Reject early
  shrink-wrapping in isolation. The TT probe is inlined; don't charge
  a fictitious call. Both keys hit six and eleven empty ways respectively
  on this panel, so matching a 16-bit tag does not imply occupancy.
  2,854,469 scored quiets also warrant a look at the inner loop.
* Pick the **remaining** picker (N1 removed the first main tactical
  call). This is an operator-chosen application of the solver, not a
  blind test of region invention. Starting observation: the arrays are
  exactly 32,768 bytes apart; `-32768` is a legal signed displacement
  but `+32768` isn't. A postincremented winning score address puts
  its move back in range. Credit this insight to the operator and test
  whether the solver can also find it from the layout.

## Fork harness

First run: 144 continuation pairs, 15,970 valid arm children over
seven shared setups. The union, hot-only, plain Pareto and full exposed
exit map all missed **zero** reachable frontiers at both radii. Dropping
the byte coordinate lost a feasible point on **all 144** at both radii.
Increasing k from 1 to 2 closed 63 reach gaps (1,197 cap decisions).
At k=2 direct state DP took 0.327 CPU seconds versus 4.183 for path
retention and 0.599 even for plain child Pareto. Adopt direct
regeneration of small exit arms plus exact budget composition, discard
the explicit suffix product here. The benchmark has an immutable split,
independent tails, fixed branch costs and no loop-carried aliasing;
this is not a negative theorem about path-sensitive liveness.

## P2a · H64 selection

The fixed four-argument `stack` path needs 156,621 ticks (420 saved).
Private register call `pair` takes 155,388, general-array inline `dual`
154,681, layout-dependent inline `local` 154,313. All four won every
subset. Freeze `local` and strongest control `dual`. The difference
is just 368 ticks vs 310 required; 2,360 of 2,728 saved ticks did
**not** require the stronger memory contract. Test both unchanged.
Independent re-encoding found four distinct sites with the expected
inline programs; all four arms passed 5,355 interpreter comparisons
each, including repeat picks and stale tails. First build and screen
32–34 s/arm; differential build and interpreter 18–20 s/arm.

## P2b · price after linking

First comparison rejected the ELF as a byte oracle: the installed
resource rebases absolute addresses. Verify those sites against ELF
relocations, compare the other bytes, compress the actual resource.
The earlier 77 KB estimate applies to **H64**. At H112, CODE 2 is
50,356 bytes, wrapped 29,244. Gross difference 21,112 B, not a
bootable disk measurement. On 19 H64 / 5 H112 alternatives isolated
compression missed the whole-resource delta by median 13 / 6 B, worst
26 B at both. Three false fits in 792 budget decisions. Exact payload
compression took a median 3.30 / 2.23 ms CPU. Keep local prices for
ordering only; fully reprice finalists. No boot or TT credit here.

## P2c · staging

First host build failed because `stage` was also a local in AB; counted
via a helper. Replayed all 248 timed H112 submissions, 7,802,252 NNUE
reads, 2,990,210 fused. 2,241,114 reads differed from the root bucket;
698,412 first/changed buckets. Root alone (AB table and mask, edge
directory) 0.202% optimistic. Even granting free immediate data at the
consumer, 0.279% including those root sites. Allowing the corresponding
midgame producer work as well gives about 0.45%. Drop those operand
specializations in isolation. Constant-trip control costs another
0.596%, but static expansion can remove it too. `nnue_apply_both_m68k`
itself is already straight-line within each update path.

## P2d · one block, many contracts

Sharing one installed terminal across differently constrained incoming
edges changes the result. On 630 pairs / 7,026 feasible cap decisions,
one representative per local frontier point misses 207 fronts / 284
decisions. **Even retaining all local price ties loses 201 / 273.**
For example with A0=B, A1=X, one edge wants A0=B+64, the other A1=B.
With only 6 bytes left, `MOVEA.L A3,A1; MOVEA.L (A2),A0; RTS` meets
both if A3=B and (A2)=B+64. It is dominated for either task alone;
two private bodies need at least 8 bytes. k=1 loses 17 / 25, k=2
none here (the bodies are at most three instructions before RTS).
Retaining coverage masks and solving the subset partition matches all
pair optima. However, the 12-entry sample already tries 26,841 splits.

Trying each possible fastest block and serving **all** its eligible
edges at once worked. Through 12 entries, all optima agreed with the
partition solver; 12 took 55 ms CPU instead of 111, but the faster
solver already cost 11.82 s at 28 and ran out of budget at 32. The
last completed sample had 23,891 distinct uncovered masks but just 32
price points. The next target is repeated ordering work.

H64 full gates passed for `local` and `dual`: 2,325,430 and 2,330,948
ticks, 20,464,839 nodes. Savings from using the layout: 1,504 / 2,420 /
1,594 ticks. Qualification wall 246 / 243 s. Peak 76.5°C.

Sweep in nondecreasing clocks, pruning uncovered masks that can no
longer finish. This took 0.768 CPU seconds at 28 (15.4× faster than
trying every first block), 1.901 at 32 and 2.345 at 36. At 36, only
46 undominated blocks, 12,602 peak simultaneous masks and 34 final
price points. Exact on this bounded grammar. No evidence for a
universal crossover to approximation. Timed stops apply to discovery;
replay checks the completed scales and records the interrupted one.

## P2a · unchanged H112

Panel `local` 177,290, `dual` 177,645; full 2,706,065 / 2,711,528
ticks at 20,465,055 nodes. Both qualified vs Lasso, improving every
timed subset. The layout increment passed full (5,463 ≥ 5,424 ticks)
but **missed panel by one** (355 < 356). Treat the two as tied for
transfer attribution, even though `local` won all six subsets. Keep
the faster frozen selection as primary and `dual` as the more general
alternative. No repeats to fish for a different decision. Wall 330 /
303 s including transfer screens and checks. Peak 76.5°C.

Sealed 22 records. Replay passed, both `local` trees extracted with
site packages disabled, and four fresh builds reproduced the UCI
executables, applications, linked sites and complete tournament disks.
H112 `local` leaves 267 / 126 resource bytes before the production /
diagnostic ceilings. Carry that hard pair of constraints forward.

## Follow-through · independent denominators

`local` remained the common reference through [P3](../contracts/README.md),
[P4](../tiles/README.md), [P6](../regions/README.md) and
[P8](../ports/README.md), with a measured matched lean baseline
where needed. [P7](../compose/README.md) and [P9](../callers/README.md)
integrated earlier winners. [P10](../returns/README.md) and
[P11](../virtual/README.md) both began at P8; [P12](../preserve/README.md)
found an executed counterexample to transferring a physical-register
exemption. [P13](../product/ledger.md) combined the P9 caller,
P10 exit and P11 representation. Full 2,192,574 / 2,547,138 ticks,
+6.059% / +6.239% throughput over P2a. Installed and diagnostic
images both fit without the compressed loader.

The byte question evolved from P2b's compressed marginals to a
different uncompressed 32-byte alignment effect. [P13c](../product/dominance.md)
gives a worst-case substitution test. [P14](../portfolio/ledger.md)
then allocated stock measurements over real byte frontiers.
[P15](../groups/README.md) recovered the caller split with seven
compiles and the 64-way ranking with 15 timings. [P16](../overlap/README.md)
found two overlapping scopes with the same seven-probe rule. Its
28 timings beat all 44 matched alternatives on constrained choices.
It still missed one close qualification. Keep these optimizer results
separate from player comparisons and from model attribution.

[P17](../probes/README.md) saved one compile on the disjoint menu
by discouraging repeated images but did worse on the overlapping
one. Requiring one edit to enable another produced silent errors.
[P18](../permissions/README.md) recovered all 662 hidden-rule
challenges with positive witnesses in a restricted grammar. The
matching and forest solutions need different numbers of programs:
18 vs 28 on the original P16, including the seven probes. Both
forests identify the additive prices; they need not give the same
estimate on an unmeasured edge. Keep the emulator for qualification.

[P19](../stencil/README.md) returned to real transformations.
Allowing bounded scans with a displaced base beat conventional
direction unrolling by 9,467 / 9,431 full ticks. Full totals
2,161,605 / 2,516,424 (+7.579% / +7.536% over `local`).
Searching which coordinates to delay failed over the simpler
bounded scan (66 of 286 required panel ticks). P19b's independent
prices matched the executed cut exactly. Even unlimited bytes
within that grammar buy only another 16 panel ticks.

[P20](../streams/README.md) found three loops from their output
and predicted the order of all three individual stock interventions.
Opening both stores and loops: 2,147,745 / 2,502,453 full ticks,
+8.273% / +8.137% over `local`. The increment over stores alone
passed H64; at H112 it missed the panel bar by 30 ticks despite a
full pass. P20b assigned the entire 2,386,944-clock grouping loss
to code *outside* the generated loops, still in the same function.

[P21](../filters/README.md) independently specialized the tactical
pawn loop on P19. H64 screen savings 7 / 178 / 391 ticks for tagged
stores, also predicates, also loop cloning. Only the third passed
over P19; the 213-tick increment over the second failed. Full totals
2,153,100 / 2,507,985 (+8.004% / +7.898% over `local`).

[P20 + P21](../combined/README.md) joined the two frozen diffs in
both orders on P19. Every timed subset improved against both parents
on both panels and both full suites. Full 2,139,233 / 2,494,018,
**+8.704% / +8.502%** over `local`. Sibling addition missed full
prices by −7 / +4 ticks (actual minus predicted) and underestimated
H64 diagnostic bytes by 32. It left just 82. The two independent
disk rebuilds matched.

[P22](../yields/README.md) independently returned to P19.
After a rejected quiet move, the next handler can disagree with the
history flag. That happened 267 times; all were tactical moves that
cannot reach the two consumers. Successor tests matched both flags
on all 435,884 reads. Deleting the flags saved 533 H64 panel ticks;
omitting only the history initializer overflowed production. Doing
both saved just 27 ticks, lost on ordinary and overflowed diagnostic.
Only `flags` advanced. It qualified unchanged at both widths:
2,154,736 / 2,509,613 full ticks, **+0.319% / +0.271%** over P19
or **+7.922% / +7.828%** over `local`. The fastest tested endpoint
is the [P20 + P21 union](../combined/README.md#reproduce). The
increment of `flags` on that union is unmeasured.
