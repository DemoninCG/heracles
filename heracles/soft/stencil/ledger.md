# P19 laboratory log

## Choose the cut

The `partition_ch` scatter has a removable `ADDQ` in each of two
positive-path stores. P6 counted 837,255 positive, 421,898 zero and
1,595,316 negative results. Even deleting both `ADDQ`s and the
advance for zero saves at most 136 ticks. Opening the continuation
table layout could change more than that. First test the higher
ceiling in `n1_gen`. P8 had missed its call-interface gate by one
tick, but the two leaper loops alone spend 95,892,052 clocks on
offset-table work and loop backs.

Start from P13a. Private portable trace `b3e45755…`: 851,664 knight,
737,436 bishop, 930,980 rook, 407,168 queen and 2,766,904 king
directions. Match the full submissions, total reads, positive cells
and captures to the old H64 executed PCs on each subset. In the ray
case the existing PC observations are pooled over bishop, rook and
queen. New histogram distinguishes each direction and first contact.

## Before any new stock panel

The board's 64 real cells and padded sentinel give a maximum of
seven potentially productive probes. On the last read **zero must
also exit**. A six-read variant misses a pawn on `a1` along the
diagonal from `h8`. The word interpreter checked 92,128 first-contact
cases per program. Eager omits 144 and search 142 sentinel reads
in that challenge. Every other read prefix matched. The actual
no-book 68000 interpreter agreed with a separately compiled portable
generator at 2,560 constructed inputs per arm, plus N1's 44 empty,
one singleton and 83 longer lists, including scoring and Q. The ABI
trampoline dirties nine registers and checks all eleven saved ones.
Three preflight builds and interpreter checks passed, peak 72.2°C.

Freeze `78db085c1c68f668677297edb41e90f197fc4289a94087d24eab3a1a9dd04c4d`.
The compiler generates 1,072 direction candidates (including the
leaper controls). `direct` growth 660 bytes, `eager` 1,372, `search`
1,504. Forecast savings 982.378 / 1,444.141 / 1,508.131 ticks.
At this cap the DP kept one queen recurrence, made the other seven
queen directions eager and deferred some probes of every bishop
and rook direction. 19,567 joins. Gain over greedy at this budget
only 88,106 **clocks** (<1 tick). Do not infer a measurable search
win from the size of the Cartesian product.

## H64 decisions

| Player | Ordinary | Late | Second | Panel | Saved vs P13a |
|:--|--:|--:|--:|--:|--:|
| P13a | 40,855 | 60,346 | 42,996 | 144,197 | — |
| `direct` | 40,575 | 60,005 | 42,624 | 143,204 | 993 |
| `eager` | 40,444 | 59,827 | 42,467 | 142,738 | 1,459 |
| `search` | 40,434 | 59,774 | 42,464 | 142,672 | 1,525 |

Both stronger arms passed over unrolling. But `search` saved only 66
ticks against `eager`, needing **286**. Freeze `search` and `direct`.
Against P13a, the H64 full savings were **30,969** and **21,502**
ticks. The incremental 9,467 ticks over unrolling cleared the bar on
the full test too (all three subsets faster). Production H64 `search`
used 156,896 bytes, diagnostic 157,108. Only **76 bytes** remain in
the latter. The production disk has no free allocation block.

## Executed vs forecast

P19b's private interpreter collected all three H64 records, peak
75.8°C. Zero unidentified sites. All direction PC hits and their
clocks matched on each subset. The old PC data identify the total
last-slider exits but not which piece ended the list; check those
three duplicated DBRA exit surcharges and terminal branches as a sum.
All other shell counts and clocks matched individually. Outside
the region, hits and clocks tied among the three builds on each
subset. This equality is over the observed engine span. There is no
claim about the entire operating system or interrupt schedule.

| Arm | Observed region clocks | Model error (clocks) | Stock saved − forecast (ticks) |
|:--|--:|--:|--:|
| `direct` | 413,329,196 | 0 | +10.622 |
| `eager` | 356,196,180 | 0 | +14.859 |
| `search` | 348,278,886 | 0 | +16.869 |

The independent decoder agrees with the formula for 23,008 fragment
events including unlinked choices. Omitting the carry and branch
on delayed positive contacts underprices 575,694 events by **8,059,716**
clocks, more than the entire real `search` advantage over `eager`.
Aggregating misses can matter more than optimizing the solver.

The independent exact-size DP reproduced all 344 frontier points
over 511 attainable sizes. Across 1,109 integer budgets (768…1,876
fragment bytes), marginal bidding lost on 478, worst loss 1,246,082
clocks at 954. Forcing a single ray mask including the recurrence
lost on 1,065, worst 38,885,122 at 1,468. At our cap their regrets
were only 88,106 and 6,474,936 clocks. They are models of shared
budget choices, not additional stock builds.

## Unchanged transfer

The two source deltas were identical at both widths, including
context. No H112 traffic was needed to generate them. `search`
saved **1,602** panel and **30,714** full ticks against P13a.
`direct` saved **1,036** and **21,283** respectively. The additional
566 panel and 9,431 full ticks both cleared their bars (330 and
5,052), with strict improvements on each subset. H112 `search`
production/diagnostic 155,826/155,967; free heap 218,458 and
minimum untouched stack 33,720 bytes. Startup 2,160 ticks on both
cores, vs 1,680 at H64. All four decisions passed.

Campaign peak 77.8°C over 1,200 readings. H64 stock screens
including links and live checks 133.28 s wall, H64 qualifications
455.20 s, H112 screens plus qualifications 601.35 s. These exclude
development, the H64 interpreter preflight, P19b and the independent
rebuilds. [24 records](evidence/hashes.json) sealed at `0edfdc0c…`,
offline regeneration passed. [P19b](profiles/hashes.json) separately
sealed at `95594458…`.

The price replay passed, peak 76.2°C. Four `python3 -SB` extractions
and fresh compilations reproduced the exact UCI executables, applications,
linked certificates and [disks](README.md#reproduce) after restoring the
five dates. Rebuild 147 thermal readings, peak 76.2°C.

Do not spend the remaining diagnostic space on further delays:
the unconstrained optimum of this grammar saves **1,985,602**
more clocks, only 16.05 panel ticks. Instead, [P20](../streams/plan.md)
starts with the emitted value, then finds compatible enclosing
loops. Test the value representation alone and the loop schedule
alone as well as the two together. This addresses the operator's
choice of cut in P19.
