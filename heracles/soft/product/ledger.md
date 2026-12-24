# P13 laboratory log

The additive P9d byte residuals have a clue: subtract each row and
column's error, adding back the shared origin once, and every
interaction is either zero or **32**. Across 64 installed forks only
CODE 2, DATA 0 and RELA 2 change length. CODE tracks unity text
rounded up to four, plus 24,936; CODE + DATA is 16 mod 32; RELA
has zero interaction. Fit alignment from the data, excluding any
new cells. P8 `guard` costs zero bytes in its old context, yet
adds 14 instruction bytes. `both` and `route` have identical P8
sizes but differ by 14 too.

P13b locked `011d1ac8…` before P13a builds or grid links. Generating
all 960 size and objective rows took 10.877 ms CPU, excluding reading
calibration data. `77rv` forecasts 155,392 bytes vs 155,360 by
adding installed P8 deltas. P13a's independent tick prediction
is 144,195 / 2,192,567 H64. First source preflight found a Python
module-name collision with Lasso's `traffic`; selected the P10
module explicitly. Regenerating on the P9 tree and applying both
orders of patches gave the same assembly `094db75e…`. Independent
word construction gives 1,628 and 722 bytes.

## P13a · Fixed pair on top of P9

Locked `52b59eed…`. Panel met all gates, 40,855 / 60,346 / 42,996 =
**144,197**. H64 full 644,632 / 856,981 / 690,961 = **2,192,574**;
P9, P10 and P11 comparisons passed. Panel / full residual vs
adding the P8-relative changes to P9: +2 / +7 ticks, +32 bytes on
both disks. 155,392 / 155,604 bytes, heap 165,886, stack ≥34,316,
startup 1,680. Hunk `3835286c…`. Wall 329.87 s.

Same hunk on H112 after H64 full. Panel 47,106 / 68,435 / 50,302 =
**165,843**, full 753,353 / 984,908 / 808,877 = **2,547,138**.
All gates passed. Residual +1 / +9 ticks, +0 / +32 bytes. Production
154,322, diagnostic 154,463, heap 219,962, stack ≥33,720, startup
2,160. Wall 313.65 s. Both matched all P9 caller and evaluator
certificates and repeated the interpreter kernel checks, including
all four P11 cases. Peak 75.1°C.

Throughput +0.55227% / +0.47422% over P9, +6.05936% / +6.23943%
over P2a, +13.54650% / +13.71806% over W2. This is an integration
result. Price residuals are much smaller than the P7 × P8 union's:
changing AB/Q allocation is different from swapping below their
unchanged interfaces.
Player manifest `0753488f…`. Source regeneration, both patch
orders, full linked and live checks and offline replay passed.
Independent `python3 -SB` extractions and fresh UCI, application,
normalized code and complete disk comparisons passed on both
widths, `a70d369b…` / `4a5f9188…`. Peak 73.5°C.

## P13b · Held-out installs

First grid launch collided with an unrelated `capacity.py`. Gave
the product folder import priority before freezing `a8342f3c…`.
15 real assembly jobs, control identical, 0.539 CPU s. All 896 new
applications linked and installed in 77.259 CPU s (197.57 s wall
in the 14-plane loop). Peak 74.8°C. CODE 2, DATA 0 and RELA 2 and
the installed byte count **all exact** at every unseen cell.

| Forecast | Exact / 896 | Error (actual − predicted) | False fits | False rejects |
|:--|--:|--:|--:|--:|
| P9b local + P8 changes | 44 | −27…49 | 12,707 | 979 |
| P9d installed + P8 changes | 334 | 0…64 | 18,336 | 0 |
| Aligned | 896 | 0 | 0 | 0 |

All caps 154,906…156,099. Include the original plane in selection.
Global proxy frontier: `7700`, `77g0`, `77b0`, `77gv`, `77bp`,
`77bv`. Local lost 26 feasible caps and nominated 30 infeasible
programs; adding installed deltas nominated 160 infeasible. The
aligned forecast matched all 1,194 choices. At fixed caller pairs,
52,808 tasks have a solution and 23,608 are empty. The local rule
gave 5,049 infeasible, 590 missing and 433 strictly slower feasible
nominations (up to 454 proxy ticks). Adding installed deltas gave
7,328 infeasible nominations. Aligned matched all. Scoring CPU 27 ms.

With **real final prices**, early installed-size Pareto retains
six products but loses the first 32 global budgets. At fixed callers
it loses 832 feasible budgets and 1,696 optima. Example: P8 `both`
and `route` both used 154,930 bytes, so `route` was thrown away. At
`00` and 155,468 bytes, `route` fits, `both` doesn't. `guard` is 213
proxy ticks worse. Separate raw-text residues retained 450 products,
lost nothing but kept **every** kernel pair. Prices are production
bytes; neither the proxy objective nor synthetic byte caps modify
eligibility for the frozen player trial.

## P13c · Price the worst possible alignment

Follow-up [protocol and bound](dominance.md). Retrospective: the
15 axis images (`i0` or `0j`) identify the same layout as all 64.
With the seven P8 images reconstruct **all** 960 prices, both the
installed bytes and common objective. This reuses the P9b pilot
data, the P9 `77` stock timing for the unit, and raw text sizes.
It is a 22-image *size calibration*, not a 22-build experiment.

The sharp one-coordinate substitution test needs only integer
ceil division and a relocation difference. 33,024 independent
signed inner/outer alignment cases checked over two periods each
way. Eliminate all but `7`, `7`, `0grb`, `0pv` at each axis:
69 unordered pairs, **12** products. Close the two object groups,
then repeat: 66 more pairs to leave **8** products for final
pricing. Compare with 450 after grouping text residues, six after
unsafe eager pruning. No misses or regret in the reduced model.
The prototype took 0.45 ms CPU to calibrate and prune the leaves.

Exhaust every subset of frozen choices (including the trivial
singleton domains). The nested reduction matched the brute force
front at all 1,944 combinations of settings, 3,531 distinct cap
breakpoints, retaining 4,050 of 15,360 final scores across them.
Don't confuse fewer final scores with that speedup on a four-axis
menu. Closed-object work and comparisons count too.
Next [measure an entire small product](../portfolio/plan.md).

Manifest `edf7e0dc…`. Checked every new application's resource fork
against the installed disk. The 960 applications are distinct. H64
`77rv` matched the independent P13a build down to the five allowed
dates. Direct per-cap comparison reproduced every sweep. Peak 73.1°C.
Offline re-emission of sources, layout calibration, full cap sweep
and partial-domain replay passed; peak 70.0°C.
