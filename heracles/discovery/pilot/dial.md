# D62 · Can counting do its own scheduling?

After [D61](residue/result.json)
`1f17252a8395f499f72a46651df105c142d828ab9e3251b892e0ade202daa2da`.
Before new designs from authors, synthesis or builds. Early stopping
failed D60; even a stop that leaves the move intact can affect the
successor. Preserve every logical count and stop opportunity; reduce
the cost of maintaining that contract. D56 P still does a long load,
increment and store, long mask/test, branch and stopped check at both
recursive entries. Its linked probes are already inlined, making
removal of a lookup call an unpromising alternative.

## Operator hypothesis

Only the 64th charge can stop. A new recursive call is reached with
stopped clear: the root initializes it, the first stopped frame exits,
later calls after child returns are gated and propagation reaches the
root without re-entry. No asynchronous setters. Therefore test stopped
at the poll only. Keep all post-child tests, undo, proofs and salvage.

Use the byte **4 × (nodes mod 64)**; its wrap schedules the poll. Keep
the true node base in unsigned 32 bits. On wrap add 64 to base before
any observer; elsewhere reconstruct base + (byte >> 2), including
root move, iteration and info reads. No extra phase reset at a poll.
Consider also a conventional countdown from 64, subtract one, reset
at zero. Both should fit one MC68000 memory arithmetic instruction
plus one conditional branch on the ordinary path. The latter needs a
reset but no division. A 32-bit scaled count alone loses two bits.

## Independent searches

* Enumerate a byte updated in place with ADDQ/SUBQ 1..8, every initial
  byte, one of the 14 conditional branches on that update, poll with or
  without resetting the byte. Require unique phases 0..63, no earlier
  branch, branch at 64 and the same state next period. Independently
  check the non-reset family by modular order and the decoded range.
  For reset and non-reset representatives compare all phases at 32-bit
  wrap and every relevant low nine bits, max-node, time and abort order.
  No speed ranking by number of distinct solutions.
* Sol and Astra medium on the same inventory and D48 backward question.
  After D55's induction question failed, try a **machine predicate**
  question on + only: change the representation so the operation's
  own flags answer a control question. No suggestion of width, stride
  or instruction. D55 schedule, four tool-free requests total, no
  retries, no other models. Keep original prose; grade with references
  before building. No executing author output.
* Two independent marks per answer. (1) Exactly one in-memory update
  and one conditional branch for the non-poll count and stop path, no
  extra stopped read, explicitly safe. (2) A self-repeating period-64
  code with no phase reset at the poll and explicit exact unsigned
  reconstruction, including arbitrarily timed reads and wrap. A valid
  different design qualifies. Require no loss for either author, ≥2
  additional marks in total and complete transport to keep the prompt.
  Report distinct solutions even on a tie. This is rediscovery, not
  an independent family or cost-normalized workflow contest.
* Fund a separate production comparison only if the stopped-entry
  invariant survives source inspection, both operator codes pass,
  the D39/D40 archives show ≥99% of the three principal workloads'
  counts pass through these sites and ≥98% of those skip a poll on
  each workload. No games, new engine runs, guest ticks or labels.
