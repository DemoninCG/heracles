# D38 · Does a second signature survive the first import?

After [D35b](bridge/result.json) and [D37 boot readback](spool/audit.json),
while the separate replication and interpreter checks run. This is a
fixed-tree funding test. No scores enter the search. No game, label,
model or guest cost here. No subsequent use unless D37 passes.

## Physical proposal

A second **negative** test, not a history ID. Keep Scope on every slot.
Answer only after a stock refusal that would otherwise be a direct
non-PV AB cutoff. No q return, static estimate or immediate pass rescue.
Require full-size table, verified key, real endpoints, finite nonsingleton
context, history in bounds and target clock + stored span <100. A zero,
fingerprint or special never gets a new permission. Use Scope's exact
predecessor distance tests for that span. No proof by matching a hash.

* In D37's 128 KiB, 16,384 cells of 8 bytes. Address by **slot address**,
  not key. For 12-byte entries, consecutively numbered, `(ptr>>2)&16383`
  is just a relabeling of `number&16383` (stride three, odd). The high
  16 bits of the entry address make an exact ownership tag; the other
  two low bits are constant across the whole allocation. One long for
  the signature, one word for tag, one spare. No TT size or key change.
* Retain on the proof stack one bit per required descendant, OR upward,
  keep only the successful child on cutoff, cut at capture/pawn, copy
  through successful null as Scope does. Clear on every fresh proof.
  A real writer with finite multi context (1..0fff or 2000..efff)
  and stored depth ≥m **always** publishes with its tag. m = 1, 3 or 5.
  No protected move-only overwrite changes ownership. Nonpublishing
  writers need no invalidation: exactly the same qualification must
  precede **every** side read, including propagation. No retained score
  survives a clear. Test the actual score write serial on every match.
* Import zero as zero, reconstruct a fingerprint using all its 12 bits,
  saturate anything special. For a multi import read its matching cell.
  Absent (including depth too small) means all ones, except **L** below.
  Admission also requires current ownership. Charge for all maintenance,
  including q and shallow TT estimates, even when the residual never pays.

## Programs

* **N**: index `key&31`; reject on any eligible predecessor bit.
  **L**: same, but on a multi import miss, **lift** the old proof's 12
  bits back to all 32 possible bins. Bits 0..3 are repeated at 12..15,
  duplicate the resulting word in both halves. Never use a missing cell
  to admit the source itself.
* **I**: independent `key>>4 & 31`. **X**: same bits as I but a
  predecessor only vetoes if **that predecessor** hits *both* the main
  mask and the second signature. Two different blockers can separately
  hit one each. **Y**: as X using `key>>7 & 31`. Collisions may refuse
  good evidence. Use the full 4,096-bin shadow to check projection at
  publication, every propagated import and every proposed cutoff. Even
  success here does not authorize acting on a single score. A dynamic
  test needs independent validation of repeated use and parent evidence.

## Measurement and selection

* Replay all three D35 blocks once (20,695,976 counts). Reproduce every
  iteration, submission and the complete D35 streams including the
  footer by digest. Record clock, depth and eligibility, signatures,
  current ownership and actual predecessor tests. Check effective interval
  unions and shadow sufficiency again offline. Ordinary and late first;
  seal before measuring second. Exposed data. Stop for a new lock on
  infrastructure failures. Never credit a stopped original. Where
  intervals overlap, credit their union only. Charge even for operations
  in nested searches that could disappear.
* Price gross counts at each workload's mean J clocks/count using
  123,728 clocks/tick. Extra clocks: 24 per proof start, 24 per draw or
  successful null, 20 per edge plus 48 per reversible edge (+14 for
  shifted index in I/X, +20 in Y), 28 per true store plus 104 per
  publication. 52 per TT import plus 92 per qualifying side lookup,
  56 for L per missing multi. 32 per denied AB match plus 72 per
  depth/window/ply-eligible direct refusal; 96 per eligible extra probe
  passing scope/clock/depth gates even if evicted, 56 per eligible
  predecessor for resident probes (+14 I/X or +20 Y, +40 X/Y for
  joint test), 60 per extra return. Charge for a full scan even if a
  veto could short circuit. These are stipulated tariffs for development
  not a linked timing result. Report also at double cost.
* **Discovery change**: the cheap selector uses the true final tag hit
  but assumes perfect reconstruction of signatures through all prior
  imports from the 4,096-bin shadow. Compare with pricing the actual
  **lossy chain**, same events, costs and budget. Rank all 15 programs
  and pass (0) by mean net percentage on ordinary and late, ties by
  higher ordinary, then pass, N L I X Y, then smaller m. The actual
  selector is primary. Retain the selector change for ≥0.10 pp higher
  actual net on second without lower late net. Measure lost coverage
  even on a tie. Separately compare allowing X/Y to the restricted
  actual solve without them: keep the paired-test grammar for ≥0.10 pp
  on second without lower late net. No substitution.
* A new lock for a repeated policy requires **actual** primary net
  ≥0.40% both ordinary workloads, ≥1.25% late, nonnegative at double
  cost on all three, and at least 20 distinct roots with completed
  covered work per suite. Otherwise park this implementation. A pass
  or a failure does not condemn every new representation. Record the
  physical budget, all charged counts, raw outcomes and gate decisions.
