# Early quiescence NNUE skips (closed)

27 December 2026 · [Observation plan](plan.md) · [Threshold fit plan](fit-plan.md)

This study measured how many narrow-window quiescence NNUE misses in Heracles 3.6 could be skipped early using parent-score and material margins beyond 3.6's existing `Q_MARGIN=31` shortcut.

## Measurement summary (`python -B research/early/fit.py`)

On the held-out `measure` split (3,341,486 genuine neural writes across 512 searches at 16,384 counts):

| Table (`target-penalty-features`) | Skipped writes | % of all writes | False static % | False final % | Severe final (`≤ β−100`) |
|---|---:|---:|---:|---:|---:|
| `static-8-detail` | 289,310 | 8.66% | 4.28% | 2.70% | 317 |
| `static-32-move` | 101,102 | 3.03% | 0.66% | 0.35% | 30 |
| `static-128-move` | 55,085 | 1.65% | 0.20% | 0.09% | 1 |
| `final-8-detail` | 478,245 | 14.31% | 10.16% | 4.24% | 834 |
| `final-32-move` | 167,130 | 5.00% | 6.59% | 0.57% | 82 |
| `final-128-move` | 103,467 | 3.10% | 4.81% | 0.16% | 11 |

## Status · Closed

At conservative error rates (`< 0.6%` false final cutoffs), the rule touches only **1.6%–5.0%** of neural writes (at most ~1–2% total search speed, before charging for the gate and lost cache entries). This is incremental micro-optimization of Heracles 3.6 rather than an architectural advance; closed without porting or playing games.
