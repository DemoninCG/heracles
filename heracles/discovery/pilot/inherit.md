# D53 · When the first move differed, what did the earlier searches leave behind?

[D51](pace/result.json)
`462377b65bc04b9db22eeee0645170c1015cbeda407cb0d2e1e0d1d454dd161a`
is closed. The first stop difference immediately changed the move
on only 3/64 legs. The remaining 61 could have diverged because of
**another** stop change, because earlier work altered persistent tables,
or both. The question is which inputs can reproduce the two decisions
at the first different submitted move. This is conditional on divergence,
not a random sample of moves. No additional games, altered player, clocks,
teacher or attribution of game points. No choice based on which side won.

## Intervention

* All 64 first move differences in D51, in recorded order. Rebuild
  each leg from the common starting moves using the verified Y host
  code (the two disks have identical fixed-work semantics). Replay
  **every** earlier player search separately with that disk's recorded
  stop as in `parity.py`: forced or hard poll by exact count, otherwise
  by completed depth. Supply the actual played moves. Match every
  submission (move, score, depth, count) with the guest, including
  the divergent turn. Verify identical live board, list order, clocks
  on the board and game-history keys before the divergent search.
* On the identical prefix cross three binary inputs R→Y: **T**, all
  65,536 two-way TT buckets and age; **H**, all persistent quiet and
  capture history and countermoves, before normal aging; **S**, current
  stop instruction as defined above. Use freshly cleared eval cache
  and scratch for all eight cells; no soft limit or last-score clock
  adjustment. Compare both endpoints with the uninterrupted replays,
  including every completed iteration. Compare all identical inputs.
  Check legality of every completed and submitted move independently.
  Retain the full lines. No write to a measured tree. These are host
  interventions at given stopping rules, **not** equal-time or necessarily
  equal-work comparisons. The rules themselves may depend on earlier
  search state and time. Do not infer a total causal effect of the clock.
* Count when a single switch changes the move conditional on the other
  two (four edges per factor). Give R's move 0, Y's move 1 and any
  third move ½ for an attribution of **identity**, not merit. Average
  marginal changes over all six orders, verify independently via subset
  weights. Report negative shares, third choices and exact R/Y recoveries
  under either fixed stop. Average both colors per opening first. Show
  first and second 16 openings separately, full paired bootstrap of the
  32 openings (10,000, `default_rng(321253)`). Study one persistent
  input next only if its mean share ≥0.25 in each half, full lower
  endpoint >0 and ≥1/4 of its edges change moves on each half. Highest
  pooled qualifying share wins, tie T. Otherwise defer localization.

## Discovery cost

* D45–46 used a single warm turn. Compare cheap reconstructions of the
  two target moves: **cold** at the complete played prefix vs **last**
  with only the preceding player search replayed on each side, using
  its recorded stop and then forcing the two actual moves even if that
  search now chose differently. No earlier player turn means cold.
  Cold also uses the recorded target stop separately per player. Score
  both exact moves recovered jointly, individual hits, and *any*
  predicted divergence. Report cost and false confidence from the latter.
  Keep last rather than cold for this diagnostic only if it recovers
  ≥4 additional complete pairs in **each** half and costs ≤60% of full
  replay overall. If even the better reconstruction misses ≥1/4 of
  pairs, require full histories for attribution. No retroactive changes
  to D45–47 or to the games.
* Preflight: 86,460,114 earlier and 13,965,237 target counts for the
  two chronological controls. Allow 1,048,576 counts as a safety ceiling
  per depth request; stop on touching it. Stop before exceeding 360
  million host counts in total including controls. Preserve partial
  records on error. Use one run, no tuning, stop on an unexplained
  difference. No inference of prospective transfer or playing strength.
