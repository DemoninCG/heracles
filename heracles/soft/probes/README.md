# P17 · Which program should we compile next?

**The adaptive rule saved a compile on the disjoint menu and lost
on average with overlap.** A worse problem: every rule sometimes
claimed success without ever enabling a requested edit. [P18](../permissions/README.md)
tests a remedy.

[Protocol](plan.md) · [log](ledger.md) · [measurements](evidence/report.json)
· [manifest](evidence/hashes.json)

For each compiled function, [keep all possible sets of influential
edits](learn.py). Query one program and observe a tuple of opaque
function images. Two images for one output are assumed equal exactly
when the inputs agree on its influential edits. This strong condition
held for all 59 functions on each original menu. Each next query
tries to split the remaining hypotheses. `discount` additionally
penalizes expected copies of images already in hand. After discovery,
[complete a minimum set of donors](../overlap/donors.py).

| Fixed menu, 720 relabellings each | Mean probes | Mean total compiles | Worst | Won / tied / lost vs singles |
|:--|--:|--:|--:|--:|
| P15 singles | 7 | 11 | 11 | — |
| P15 information | 6.80 | 10.80 | 11 | 144 / 576 / 0 |
| P15 discount | 6.70 | **10** | 10 | 720 / 0 / 0 |
| P16 singles | 7 | **18** | 18 | — |
| P16 information | 6.98 | 18.60 | 20 | 16 / 288 / 416 |
| P16 discount | 7.66 | 18.17 | 19 | 48 / 504 / 168 |

Giving away the scopes takes eight and sixteen compiles respectively.
Every procedure reconstructed every normalized image on the original
menus and their permutations. On the original labels the selected
donors also reproduced all 64 decoded objects in each menu. The P16
compiler CPU sums were 65.887 / 71.961 / 68.180 s for singles /
information / discount and 58.683 s with supplied scopes. These are
the costs of selected historical compiles. No new guests or players.

## When equality lies

Reindex each real menu so one requested edit has no effect unless
another bit is set. Singletons missed the dependent bit in **60 of
60** cases, silently mispredicting 16 programs each. Information alone
was silently wrong on 23 / 21 cases; discount on 15 / 13. A contradiction
or two donors that disagree are detectable failures. A consistent table
is not sufficient evidence that all meaningful contexts were seen.
Applying the true permissions before lookup gave zero errors when
donors could be collected in the underlying unrestricted space.

These are repeated offline challenges, not independent observations.
With the [guarded launcher](../regions/README.md#reproduce), run
`run heracles/soft/probes/experiment.py` to replay from [P9d](../callers/relink.md)
and [P16](../overlap/README.md). The learner receives only requested
responses. The evaluator has every answer for scoring.
