# D41 · Could the missing cycle even be played?

After [D40](threshold/result.json)
`7c768ce6259f2e11d945350fc516e1946ca525c28aeca25d84847afb27f7e514`.
Before new observations or enumeration. D38 paid 0.47 pp on ordinary
work just to maintain its extra signature, including millions of edges
whose information was never used. Try spending nothing on the way up.
On a refusal, intersect the old mask with **possible return paths**,
using the algebra of the existing 48-bit board keys. Like the
[upcoming repetition test](https://github.com/official-stockfish/Stockfish/blob/sf_17.1/src/position.cpp)
the one-step test uses the difference of two keys. The question here
is whether a specific *cached proof* could even contain the path.

## Candidate contract

* D38 scope before the tag lookup: only refused non-PV direct AB returns,
  full TT, real endpoints, finite multi word, target clock + span <100,
  valid history, no current EP. No q, static estimate, pass or positive
  witness exception. No permission from a matching move. Same stock
  eligibility per predecessor: at distance d a return i plies in the
  future requires d+i even, d+i≥4 and 1≤i≤span. Only try a negative test
  if its hash bit hit. Every veto needs to be disproved separately.
* **O**. At span 1 or 2 an odd eligible d can only use i=1. Test
  `(H0 xor Hd) & 65535` against a boot-time bitset for the moving
  color, covering every nonpawn noncapture displacement including the
  change of side. H0 is now; Hd is the actual history key d back.
  Two colors × 8 KiB. Require no remaining castling rights. **K**
  also allows current rights by using a second pair of bitsets then,
  covering all rights changes and both castlings. No pawn double step
  is reversible here. No present bit proves a move.
* **D**. For d=2 and span 2–3, only i=2. Require no rights **at root**,
  ply and halfmove both ≥3 and d within the real prefix. The last two
  steps are ordinary reversible edges; neither starts with an EP field.
  Write the last two differences as a (our side), b (theirs). A return
  in two steps needs a' xor b' = a xor b. Exhaustively require that the
  fixed opposite-color edge-pair map is injective on 48-bit deltas, with
  direction folded. Thus a'=a, b'=b and the **first** unseen position
  H0 xor H1 xor H2 must have a bit in the retained proof too.
* **T**. For d=1 and span 3–4 only i=3. Same guards. If x,y,z are the
  future differences then x xor y = z xor b. By the same check, y=b.
  The two intermediate keys must therefore have low nibbles u,v with
  `u xor v = (H0 xor H1) & 15`. Require both bits in the old proof,
  allowing the 12–15 fold to 0–3, including two equal bits. A 4,096
  word table of possible differences suffices. Never treat the order
  move as part of the retained evidence. Stop the coupled arms if
  injectivity fails. Unhandled vetoes stand.

## Work and verification

* Enumerate the key tables and displacements twice: engine constants
  and attacks vs independent generator and chess geometry; include
  every rights mask. Require all cross-color pairs and all 4,096
  expanded masks checked. No extra hot word or per-store work. Largest
  table set 40 KiB, within G's reservation. Boot, disk space and actual
  speed must still be bought in any implementation.
* Run `short_roots.py`. One unchanged SprintAD host replay of D38's
  248 exposed searches (20,695,976 counts). Reproduce D35 streams,
  D38 probe identities, suffixes, toll populations, every iteration
  and submission. Independently carry the full 48-bit tree of retained
  reversible edges through cutoffs, resets, table writes, imports and
  overwrites. A successful synthetic pass cuts older **repetition**
  dependence; use the original shadow for draw/clock and span. Check
  every proposed rescue against every parity-eligible retained key at
  its actual distance; stop on one conflict. Check the path keys are
  covered by both projections. Archive suffixes, paths and results for
  independent offline checks. One documented mechanical correction
  allowed. No intervention, guest, calls, labels or games.
* Negative control: misuse O/K one-step absence at **any** eligible
  odd distance through span four. Log actual retained hits that would
  slip through and a witness if any. A 4,096-bin overlap alone is not
  such a witness. Also count proposed rescues vetoed by that coarse
  shadow. Retain the distance-aware full-key checker for future path
  proposals if it catches at least one false grant and distinguishes
  at least one coarse false alarm on each ordinary workload.

## Selection and prices

* Programs O and K each crossed with 1, 2 (only the one-step test up to
  that span), D2, D3 (add D; up to span 2 or 3), T3, T4 (add D and T;
  up to 3 or 4). Minimum stored depths 1, 2, 3. Also pass. At spans
  ≥3 try only with the D/T guards; span 4 needs T. Compare O/K 1,2
  alone vs admitting the coordinated D/T paths. Rank by mean ordinary
  and late **net** percentage then higher ordinary, then prefer pass,
  earlier suffix in the above list, O before K, smaller depth. Full
  grammar primary. Seal before collecting second. Keep the extra
  grammar if ≥0.10 pp net ahead there with no late regression.
* Credit the union of completed `(probe,return]` counts, zero on
  interrupted searches. Charge fully even for nested events. Use D40 G
  mean clocks/count at 123,728 clocks/tick. Stipulated marginal clocks:
  32 per denied AB match, 72 per direct refusal, 100 per in-scope
  D38 multi probe passing program span/depth (even with wrong rights),
  56 per eligible predecessor scanned, 88 per O/K lookup, 84 per D,
  96 per T and 60 per rescue. Charge for every eligible predecessor on
  scans passing guards, even after a veto. Report double cost too.
  No charge for pass.
* Same funding gates as D38: on both ordinary blocks require ≥0.40%
  net, late ≥1.25%, ≥20 distinct roots covered and double-cost net
  nonnegative everywhere. Only a passing primary funds a **separate**
  repeated-policy experiment. No substitution. No bound use authorized
  by this study. A future change still needs independent dynamic proof
  checks, host/guest comparison and fresh clocked games.
