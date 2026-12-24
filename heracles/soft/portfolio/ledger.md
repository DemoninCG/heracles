# P14 laboratory log

Run [the frozen portfolio comparison](plan.md) on the two endpoint
callers `00` and `77`. Both use the P8 dual-entry bodies, but at `00`
only the root among the three search functions uses private calls.
Reuse exactly three prior measurements. As in P9, the host hash
includes intermediate iteration traces. The guest checks the final
move, score, depth and count for every search; it does not export
an additional intermediate-iteration trace.

Nominations `a08312c1…`. Budget one: fastest-first picks `bv`, while
all cap-coverage selectors pick `b0`. At two and three they add `g0`
then `bp`. At four `00` first discriminates the retention policies:
eager picks `gv` but nested picks `r0`. The latter's P8 byte price
was dominated. At five and six it can add `gv` and `bv`. `77` has
no such distinction in the predictions. Score both and report any
ties. This deliberately tests the P13b counterexample; it does not
estimate how often a new caller would have one.

## Results

All 27 new stock screens matched the host submissions and counts.
190.10 s in the new panels, peak 74.4°C. No guest run on behalf
of another selector. The price errors (actual minus prediction)
range from −3 to +10.598 ticks; mean absolute 4.088. Using each
P9 baseline instead of the short-node pilot to set the level gives
−3 to +8, mean absolute 2.741. Maker × SEE residual within each
caller ranges from −4 to +4. All 210 within-caller rankings agreed,
including some near ties; same fastest fit at all 974 caps.

| Caller | Strategy | Sum of missed ticks over 487 caps at budgets 1…6 |
|:--|:--|:--|
| `00` | Fastest first | 264,598 / 264,598 / 235,606 / 235,606 / 141,622 / 54,052 |
| `00` | Eager P8 Pareto then plan | 63,519 / 16,283 / 9,320 / 7,076 / 6,816 / 6,816 |
| `00` | Nested, unpruned and oracle | 63,519 / 16,283 / 9,320 / 2,504 / 260 / 0 |
| `77` | Fastest first | 251,292 / 251,292 / 222,236 / 222,236 / 127,724 / 39,524 |
| `77` | All three planners and oracle | 48,760 / 9,236 / 2,372 / 260 / 0 / 0 |

Direct subset enumeration agreed with shortest paths. `00` at
155,468…155,499 really loses **213 ticks** to discarding `route`
(147,415 vs 147,202). At budget four, nested loses on **more**
caps than eager (133 vs 33), for much less total loss. At budget
five its maximum miss is higher (260 vs 213). Do not claim a
uniform win; we optimized the sum. The two `bv` screens are the
fastest but remain experimental, per P13. Manifest `10710c86…`.
Offline replay matched all subsets, objectives and decisions. Peak
65.5°C. At two new screens the nested planner captures 93.873%
and 96.342% of the opportunity, versus 0.439% and 0.463% from the
two fastest-first sets. With an already known generous cap this
is the wrong objective: the fastest prediction alone would suffice.
