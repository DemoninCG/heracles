# P4 · Change the representation to pay fewer address updates

P2c found about 0.6% in loop control at H112. Every one of 7.8M
readouts also advances the LUT address 112 times, at 8 clocks per
ADDA.W. Can the producer's numeric representation and the consumer's
addressing mode be selected together? If a lane sum is pre-scaled
by **eight** instead of four, four adjacent signed 16-bit outputs
can share one 8-byte stride. That removes half the pointer advances,
with no extra LUT storage. The low lane can still borrow one unit
from the high word. Use displacement +1 to compensate as before.
Credit this hypothesis to the operator. A static scheme can coexist
with expansion; v35 also has a different, dynamic lazy-base prototype.

**First falsifier:** for both frozen P2a nets, independently decode all
Rice rows. Bound each lane in both directions even for arbitrary piece
types on up to 32 distinct occupied squares, the existing W2 envelope.
Report the full 64-square relaxation and independent multiplicity
relaxations too. A new layout must preserve the original on every
supported input. Never infer an input guarantee from observed visits.
If unsafe, price mixed formats and identify obligations that block
generalization before spending build budget. Separate representation,
boot format and static control removal.

## Second hypothesis after the range census

**Keep every pair and all training weights.** A producer may double
*one lane* independently of its packed neighbor. Use the second data
constant for the second clipping limit: replacing the base step by
LEA d16(An),An still costs 8 clocks. A consumer can instead double
an unsafe index *only after* the clip and sign checks. An ADD.W costs
4 clocks and runs only when the table is read by index, never on
negative or saturated values. If this is the upper lane and the low
lane borrowed 1, compensate for **2**, not 1, at the final address.
For a fixed 8-byte tile the cheapest independent choices follow from
the signed range proof. Check the language against a small exhaustive
oracle and price it with the P1 **design** counts. Contrast:

* original pair stride and scaling; unroll inner bodies only (`flat`);
* 4-lane tiles, original scaling, double on demand (`late`);
* 4-lane tiles with per-lane scale selection (`mixed`).

The first comparison isolates layout, the second asks if the extra
producer changes pay. No new model calls. The operator supplied the
tile grammar and MC68000 primitive set. The generator must select
representation, upper-borrow fix, thresholds and both consumer bodies.
Use the exact P2a `local` players to isolate this work from P3. Preserve
logical values **after inversion** of the new internal representation,
including every table and reachable accelerator vector. Keep public
interfaces, widths, board, search and training data fixed. The packed
accumulators, LUT and internal calls that exchange them form one cut.
Use host code with the original representation. Require algebraic
range and address checks, independent no-book interpreter diagnostics
and linked body checks as well as P2's player gates. Use H64 for
development, freeze the fastest qualified tile (resource size then
name on ties), transfer algorithm unchanged to H112. No retuning from
H112. Give the unqualified control a panel, too. Require ≥0.2% fewer
ticks and all subsets faster on both panel and full to credit any
increment. Run full for the winner against the original player and
any necessary controls. This is fixed work, not Elo.

## Budget experiment

Use the existing v35 `disk_compress` sources under P2's private guarded
Podman adapter. Compare original, lean boot (library pruning, symbol
and segment cleanup), packed boot (lean plus DEFLATE and its loader),
then static expansion. At H112 price both lean and packed with the
same expansion, including `-DMEMDIAG` fits. Separate unrolling from
changed representation; count only the new net bytes and improvement
**over the best fitting uncompressed version** for compression. Need
≥8 KiB, 2,400-tick boot or earlier, full caches, and ≥0.3% additional
H112 throughput for compression. If all candidates fit lean, do
not credit compression for them. No per-root specialization. Private
`build/soft/tiles/`, power-saver, nice 15 and P2 thermal guards throughout.
