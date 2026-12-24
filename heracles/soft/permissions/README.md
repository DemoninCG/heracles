# P18 · When does a proposed edit take effect?

**Requiring a positive witness fixed all 60 silent singleton failures
from P17.** Both new methods recovered the exact rule and function
owners on all 662 challenges, including two-root prerequisites.
Adaptive probing reduced the mean number of compiles needed for a
timing design, but often lost on discovery alone. It also produced
*more* incorrect timing rankings.

[Protocol](plan.md) · [lab log](ledger.md) · [summary](evidence/report.json)
· [individual decisions](evidence/cases.json.xz) · [manifest](evidence/hashes.json)

## What a witness buys

Query the baseline and each single edit. Record which functions change.
If an edit does nothing, compare two programs that differ only in that
edit, with some always-active edits already enabled. A positive answer
identifies the affected functions. A negative answer eliminates any
hypothesis whose prerequisites were all present. The sequential rule
tries single roots then pairs. The [adaptive rule](design.py) chooses
the context with the largest chance of distinguishing two remaining
hypotheses per new compile. Even duplicate effective outputs cost a
query. Neither method sees the true rule during discovery.

This works under a restrictive grammar: every dependent edit needs all
of one or two **roots**, with no chains, negation or exclusion. Every
local input produces a distinct normalized image in the underlying
menus. The challenges reindex two complete sets of real H64 compiler
outputs and stock emulator observations. They are synthetic restrictions
on known menus, not 662 independent source experiments.

## Count code and measurements separately

Each program connects one local configuration of the left region
to one of the right. Shared switches and prerequisites restrict the
possible edges. A compile supplies code for **both endpoints**; a
timing supplies just **one equation**, the sum of their costs.

* **Code:** match as many pairs of still-uncovered vertices as possible.
  Each pair saves one compile. Cover the remaining vertices individually.
  Independent exact set cover agreed in every case.
* **Timing:** take a spanning forest, preferring already paid edges.
  Alternating sums along the tree predict every other edge in the
  component. The number of extra compiles equals full incidence rank
  minus already observed rank. Binary elimination confirmed both ranks.
  The number of charged discovery requests still includes aliases.
* **Order:** collecting a minimum code cover first never increased this
  minimum. Each extra edge in a minimum cover must have an endpoint
  that no other paid or new edge covers. It therefore cannot close a
  cycle. Those edges extend a basis of the paid edges and can all be
  used for calibration. Which basis we pick still affects accuracy.

| Mean over 331 cases per menu | P15 sequential | P15 adaptive | P16 sequential | P16 adaptive |
|:--|--:|--:|--:|--:|
| Discovery compiles | 13.80 | 13.71 | 13.80 | 13.71 |
| Through complete code coverage | 17.49 | 16.79 | 23.27 | 21.88 |
| Through full timing rank | 19.89 | **18.26** | 28.56 | **26.62** |
| Actual panels in that design | 13.51 | 13.51 | 22.40 | 22.40 |
| All distinct legal panels | 38.62 | 38.62 | 38.62 | 38.62 |

The two-root family supplied 426 of 540 and 420 of 642 saved timing-design
compiles. With just one dependent and one root, adaptive discovery
needed **11.4 vs 10** compiles. The mixture matters.

## Timing is still approximate

The adaptive designs reversed 40 / 311 pairs vs 6 / 33 sequentially.
Their directed qualification errors were 395 false passes and 245
false refusals on P15, zero and 64 on P16. A forest exactly identifies
an *additive model*. It does not eliminate timing residuals. Retain
the emulator for close decisions.

With the [guarded launcher](../regions/README.md#reproduce), run
`run heracles/soft/permissions/audit.py` for the offline replay.
The [auditor](audit.py) checks all requested images and reconstructs
decoded objects on a representative of each family per policy. No
player, game, external request or new guest run is involved.
