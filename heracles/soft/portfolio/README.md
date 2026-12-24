# P14 · Which programs should an expensive optimizer time?

With **two** additional screens the planner captured **93.87% and
96.34%** of the measured saving available across 487 byte caps per
caller. Picking the fastest predicted programs first captured less
than 0.5% in each. That contrast concerns a program library serving
many budgets. With one known generous budget, the fastest program
was already predicted correctly.

[Plan](plan.md) · [ledger and full regret table](ledger.md)
· [nominations](evidence/protocol.json) · [measurements](evidence/screens.json)
· [comparison](evidence/report.json)

## Hold the program choices fixed

Take the public (`00`) and private (`77`) endpoints from [P13](../product/README.md).
For each, cross five maker and three static exchange implementations.
Freeze the subsets to time before seeing any new stock prices. Reuse
two prior baselines and P13a's `77rv`; measure the other **27** H64
disks at identical work. The prior scaled pilot + child estimates
missed by 4.09 ticks on average (absolute), or 2.74 when anchored to
that caller's stock baseline. All 210 within-caller orders and all
974 predicted winners matched.

## Optimize a finite measurement budget

Keep the unchanged baseline. Choose at most *b* additional programs
before learning which cap applies. At each cap take the fastest
measured fit. Minimize summed regret, i.e. ticks above the fastest
possible fit across all integer caps from the original to the largest
fork in each menu. The caps are synthetic, equally weighted and
highly correlated.

The [planner](portfolio.py) builds a shortest path over increasingly
large, increasingly fast choices. Charge the current time multiplied
by the number of caps it serves, then advance to the next choice.
An [independent enumeration](audit.py) checks every budget 1…6
using both the predicted and measured prices.

| Extra screens | `00` covered | `77` covered | Fastest-first `00` / `77` |
|:--|--:|--:|--:|
| 1 | 76.10% | 80.69% | 0.44% / 0.46% |
| 2 | 93.87% | 96.34% | 0.44% / 0.46% |
| 3 | 96.49% | 99.06% | 11.35% / 11.97% |
| 4 | 99.06% | 99.90% | 11.35% / 11.97% |
| 5 | 99.90% | 100% | 46.71% / 49.41% |
| 6 | 100% | 100% | 79.66% / 84.34% |

The nested pruning rule, unpruned planner and hindsight optimum
achieved the same total regret in all twelve cases. P8 single-axis
Pareto tied them at `77` and at small budgets on `00`, then lost
the 1,628-byte maker. At `00` caps 155,468…155,499, it could spend
seven or more runs without recovering `route`'s **213** measured
ticks. The nested planner at budget four still missed more caps
than the eager planner, 133 vs 33, while losing fewer ticks overall.

The 27 screens took 190.10 s wall. This study prices search decisions;
none of these new screens promotes a player. With the [guarded
launcher](../regions/README.md#reproduce), `run heracles/soft/portfolio/audit.py`
recomputes the forecasts, subsets and decisions offline. The complete
fresh screen driver `portfolio.py` requires P13's installed products.
