# D1b · Is X01's evaluator over-scaled, or its tempo too high?

**Locked 2026-12-19, before any D1 or D1b game.** This is a companion to
[D1](plan.md). `play.py` pins this file for the `calib-*` stages.

## Why

M4 tried 48 cp edits of two scalar knobs, the side-to-move constant and the
neural gain. In both cases the lower setting looked good:

* **Lower side-to-move constant:** 67.19% against X01 at 4,096 counts. Against
  the opposite edit it scored 23½/32 at 4,096 counts and again at 98,304.
* **Lower neural gain (×⅔):** 62.50% against X01. Against the opposite edit it
  scored 26/32 at 4,096 counts and 26½/32 at 98,304.

Each of those comparisons is only 16 pairs, and the two were the best of eight
edits. M7 then deliberately projected both knobs out of its directions;
`heads.py` diagnostics show they explain under 2% of D1's packages. Neither knob
has been tried as a small step against X01.

## Arms (`calib.py` → `calib.json.gz`)

Only buckets 3–7 (phase above six) change, as in M4.

| Arm | Change | Static RMS at M7 forecast roots, cp |
|---|---|---:|
| K90 | W1 and B1 × .9 (neural output before material) | 11.1 |
| K80 | × .8 | 22.2 |
| T8 | B1 − 128 (side to move −8 cp) | 8.0 |
| T16 | B1 − 256 (−16 cp) | 16.0 |
| K90T8 | both | 15.4 |

Every arm passes `trials/integer.py`'s overflow checks. None costs a Mac
cycle.

## Games (`play.py`, same rules as D1)

| Stage | Arms | Counts per move | Rows of `starts.json.gz` | Games |
|---|---|---:|---|---:|
| `calib-short` | all five, each vs X | 2,048 | 0–399 (same as D1 short) | 4,000 |
| `calib-mid` | the selected arm vs X | 16,384 | 860–1159 | 600 |
| `calib-deep` | the selected arm vs X | 98,304 | 1160–1319 | 320 |

**Selection rule, fixed now.** Pick the arm with the highest mean pair score
in `calib-short`. Ties go to the smaller static change. `play.py` recomputes
the rule from the ledger and refuses any other arm. All three stages run
regardless of results.

## Tests

The short stage is a five-arm screen, so it doesn't by itself support a claim.

* **Primary (one):** the selected arm against X at 16,384 counts on fresh
  rows, judged on the lower 95% limit of the mean pair score, using D1's
  estimand. Passing (limit above zero) means a calibration step beats X01
  at medium work.
* **Deep stage:** descriptive only, resolving about ±4 pp.
* **Short-stage reporting:** every arm's interval, labelled as a screen.

## Interpretation, written before results

| Short stage | Primary at 16,384 | Reading | Next |
|---|---|---|---|
| A lower setting leads | Pass | The evaluator's calibration, not its knowledge, is the cheapest lever | Combine with the best D1 package and test at the real clock on Max Plus |
| A lower setting leads | Fail | The M4 signal is budget-specific, or was winner's curse | — |
| All arms at or below zero | — | The M4 knob results don't extend to small steps | — |
