# Where is a static judgment used?

03:59 UTC · Development follow-up. Upgrading all first writes in quiescence produced 91 panel improvements and 35 losses, versus 90 and 35 for upgrading every neural score. The two treatments disagreed on 158 moves; the panel split those 39/39. The scores are shared. We have yet to separate the benefit of a new score from the benefit of a later lookup by a different caller.

Use a four-factor table on the same 512 turns at 16,384 counts. The **writer** is the first caller on a neural cache miss. The **reader** is the current use, including that first use. M = normal positive-depth static evaluation, Q = genuine quiescence stand pat. Store H and, where needed for observation, S at the original writer board. Preserve the same replacement address, cache tag, rule-50 handling and all other memory effects as the real cache. Count the number of distinct cache lifetimes that *actually* need S, including any first use on a hit. No new S result is to affect search or its counters before a selected read. Count any intervening cache alias. Leave terminal rules and rare emergency evaluations alone.

| Bit | Writer | Reader |
|---|---|---|
| 1 | M | M |
| 2 | M | Q |
| 4 | Q | M |
| 8 | Q | Q |

Measure every combination, including zero, M-written (3), Q-written (12) and full (15). The four controls must match the previous active experiment on submitted move, score, depth and counts. Main pruning, correction updates, the tactical search, both caches, ordering and later decisions remain live. The table's values are effects of **policies**; different policies can reach different boards. This separates the static cache uses only; a score can still act through a search-table bound, causing work in the other role.

Primary mechanism comparison: factor 8 versus baseline, factor 4 versus baseline, 12 versus 8, and Q reads (10) versus M reads (5). Does a deferred cross-role call alone recover much at a small fraction of the S budget? Compute each factor's average marginal effect across all 24 addition orders, with within-turn differences and family clustering. Compare one-factor-only and drop-one results for sign changes. Use the same judges, windows, depths and diagnostics as in [dev-plan.md](dev-plan.md). This is exploratory because the original role result is exposed.
