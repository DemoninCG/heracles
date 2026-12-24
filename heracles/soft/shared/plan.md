# P5 · Exact code sharing when callers disagree about speed

[§21.4](../../../docs/AGENT_DISCUSSION_ROUND_TABLE.md) asks when a
common speed order fails. Use actual P1 histograms from the original
H64/H112 matched pairs and the D31 catalog. Each caller takes a
pre-existing input stream with a *different* distribution of signs
and saturations. Choose reader bodies that can be installed once,
paying the bytes for each distinct body and the best installed cost
at every caller. This is a compiler benchmark: no release change
or claim that it pays to introduce calls into the current inlined
engine. Hold dispatch price and distance fixed. Include RTS in each
body. Test the common base ABI first (no long-compare constant), then
grant the extra register to all bodies. Do not mix incompatible ABIs.

1. Start from all 3,348 layouts where possible. Keep bytes even when
   a slower body was pruned from the D31 cost catalog. Drop a body
   only with a witness no larger and no slower at **any** current
   caller. Compare single program, local-frontier nomination by any
   caller and joint search. Count distinct preference orders and
   quantify lost budget decisions over the nontrivial range in steps
   of 2 bytes. Pin all prices, visits and grammar.
2. With different preferences, first-hit assignment is invalid.
   Enumerate installed sets, charging the last installed body as a
   terminal option. For prefixes with at least one more installation,
   per caller the best prefix price can be **settled** when as cheap
   as any remaining body and **forgotten** when as bad as the worst.
   Only carry exact prices between these limits. Compare the resulting
   sweep to a naive vector of best prices. Order by total clocks, then
   size and name. Test whether a different order reduces the ambiguous
   overlap further. Stop each run at 250k simultaneous keys or 20 CPU s;
   retain timeouts. Check small fronts with independent group partition
   or exhaustive enumeration and reprice all reported winners.
3. Report speed and storage scaling separately from the opportunity in
   the player. Compare estimated extra benefit with 0.2% at the current
   width, before paying for dispatch. Only consider a guest design if
   it clears that optimistic bar. This pilot tests the deterministic
   layer. Use P2 guards and `build/soft/shared/` only.
