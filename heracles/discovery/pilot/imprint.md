# D56 · Can the search frame be half a table entry?

[D55](stamp/result.json)
`6b370a92502bedd652087fdd617cddb07017193f755fb5cbf9a88f36c99f1b29`
funded the writer and occupancy test. On the timing workloads 148,106
of 4,345,218 calls only changed the move. The linked writer takes 18
argument bytes, saves five registers and reserves four more bytes.
Before new production code, builds or timing. Exact speed, from D49 Y.

## Ordered field

1. **C**, common assembly. Let the stack itself supply big-endian
   `move:score` and `depth:flag` as one long and one word. D55's
   operator pair plus [Splus](stamp/writers/Splus.json) and
   [LF](stamp/writers/LF.json) constant Q word. Use a word ply.
   Convert the age to its resident units in the **once per turn**
   producer, add four mod 256. OR into the incoming low byte.
   Overwrite just the low score word in the register on mate. No
   callee saves, locals, calls or per-store depth clamp. Handle
   zero move on matches, re-evaluate age and both ways at write.
   Test validity for key hits and vacancy with the original flag bits.
   Check final proof overrides first. Preserve null base and every
   installed size down to the 32 KiB allocation; under 16 index bits
   means ordering only, including on a zero clock or a synthetic pass.
2. **V**: C with D55's reachable-occupancy shortcut. Compare key
   then test the whole tag for zero at each way in turn. On a match,
   including an empty zero-key hit, still write the key on full writes.
3. **P**: V with [Lplus](stamp/writers/Lplus.json) lines 35–55.
   On a match skip the key write. Use the packed depth:tag as is.
   Test freshness by XOR of the low bytes <4. Clear the low byte of
   the resident and subtract 512 for flag bit 1, then compare **signed**
   against the entire incoming word. Its low byte 1..255 cannot cross
   the next depth; the adjusted resident may be negative.
4. **A**: P with LF/Lplus address and key carry. The **bucket**, never
   a chosen way, and its key stay live from the probe (including a
   miss) across recursion. Each search frame has its own values; no
   mutable last-probe global. Preserve the ordinary probe including
   validity checks and the independent post-search hint. Use C locals
   and two extra long arguments; charge spills. During the call there
   is no table reinitialization and the paired board is restored.

## Tests before full timing

* Exhaust the packed comparison over its numerical factors. Inspect
  all linked C call sites, argument byte counts, stack layout, global
  relocations and bounds, D40 gateway and D49 exchange code. Keep
  the host binary identical. No other guest semantic change. Private
  interpreter lab: check ≥20,000 writer calls per arm against independent
  expected bytes **and** the original Y host C; require identical linked
  writer body after relocation. Include collisions, both ways, key
  zero, protected and inherited moves, ties, depth and mate boundaries,
  age wrap, proof overrides, null base and all Mac sizes. Check saved
  registers D3–D7/A2–A6. Include A's caller argument formation on real
  searches. No sampling write loads from the D54 pack.
* Require raw whole-table agreement versus host Y after **each**
  of the nine short production searches, including the two later
  turns. Use dense starting states and the actual booted TT. Check
  the D49 physical invariants, both neural diagnostics, patterned
  reservation, ≥4,096 installed bytes free, ≥262,144 observed heap
  free, ≥32,768 stack slack, 1,572,864 TT bytes and ≤2,400 ticks to
  publication. Preserve every failure. Allow one documented mechanical
  correction before timing; stop on unexplained mismatch.

## Decisions

Seal by sum of the same nine short ticks, ties Y C V P A. Reuse Y.
Run full handoff and all 299 JIT submissions per eligible new arm.
Report marginal increments C−Y, V−C, P−V, A−P. Retain a primitive
for another implementation if its incremental ordinary and second
savings are ≥0.025 pp of Y each with no late loss. Compare the short
selector with only Y/C/V against adding the two side proposals; keep
expanding the field this way if it buys ≥0.10 pp on second without an
ordinary or late loss. Report second regret and uniform expectation.

Require the short winner to save ≥0.25% on ordinary **and** second
and ≥0.15% on late over Y, then the same gates on all 299 interpreter
submissions. The target is a fraction of the earlier exchange rewrite:
at 0.19 stores/count and 14,000 clocks/count, 0.25% needs about 184
clocks per store. Require fresh-root application identity and repeat
the diagnostics for acceptance. Report cumulative vs SprintAD. No
replacement winner, repeats for speed, games, teacher or model calls.
