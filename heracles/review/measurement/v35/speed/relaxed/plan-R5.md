# R5: the R4 factorial on the new network

Written before the first game. R4 was stopped after about 100 of 4,096 pairs when the network was about to change; its games were never analysed and are not used.

**Same as `plan-R4.md`:** 63 factors, 4,096 pairs, openings 12,000 to 16,096, 98,304 counts, seed 3605, all decision rules.

**Different**
- Engine `s_c3q`: the switchboard tree (`sb`, `eb55b67`) with the network `n_c3q`, which won its match by +11.5 +- 3.1 Elo (3,000 pairs). At the centre it searches identically to the match engine on 60 openings at 49,152 counts.
- The readout rule T=16 is no longer a candidate: on this network it was 0.36% slower in the searches.
- Time prices of rules are taken from the old network; the bundle's match uses measured ticks.

**After it:** the bundle plays the new exact line at equal Mac time on openings [6000, 9000).
