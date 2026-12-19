# D1 · Do the grader's choices add up?

**Locked 2026-12-19, before any D1 forecast or game.** Lead entry 6 of the
[round table](../../../../docs/AGENT_DISCUSSION_ROUND_TABLE.md). `play.py`
pins this file's hash; any change after the first game is visible.

## Question

M8 found that the frozen `cold.blend` grade picks the better of two
opposite 16 cp readout edits on average: **+2.12 [+0.22, +4.03]** game pp
over a coin at 2,048 counts. No single pick beat X01: +1.95 [−1.17, +5.07].
Entry 2.4 argued that descent accumulates many improvements that are each
too small to verify. D1 tests that directly. Combine all eight frozen
choices into one readout change and play it against X01.

## Arms (`heads.py` → `packages.json.gz`)

`d_i` is M7's 16 cp step for direction i. The two signs are mirror images
to within four integer units. `w_i = gap_i / RMS(gap)` uses only M8's frozen
`cold.blend` forecast, in M8's name order:

| Direction | advance | center | developed | king | mobility | pair | pawns | shelter |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| w | .176 | 1.411 | −.816 | −.754 | −.000 | 1.815 | 1.000 | .671 |

Each package adds `round((r/16) Σ w_i d_i)` to X01's integer readout. Buckets
0–2 (phase ≤ 6) never change. "Static RMS" is the change in the raw static
score at the 1,280 M7 forecast roots above phase six.

| Arm | Construction | Static RMS, cp |
|---|---|---:|
| **G8 (primary)** | r = 8 | 22.5 |
| A8 (control) | mirror image of G8 | 22.5 |
| G4 | r = 4 | 11.3 |
| G16 | r = 16 | 45.0 |
| S8 | signs instead of w (mobility −1), r = 8 | 27.6 |

No game result from M4, M6 or M8 builds any arm. Every package passes the
project's overflow checks in `trials/integer.py`. Nothing new is computed at
play time. A readout package costs no Mac cycles.

## Forecasts before games

Run `race.py native` and `race.py blend` on `menu.json` (each package
against X) over the 640 M7 forecast families, before any game. They don't
change the schedule. They are in-sample for the signs, so they test whether
the grader's *level* tracks the games, not whether the signs are right.

## Openings (`starts.py` → `starts.json.gz`)

These continue R05's public sampler: TWIC 1635–1666, seed 321905, the same
filter. The sampler must reproduce R05's 3,328 rows exactly and then take
1,536 new families. Their six-, eight- and ten-ply keys are disjoint from all
32,997 earlier public keys. Rows used:

* **short:** 0–399
* **mid:** 400–699
* **deep:** 700–859

Rows 860 onward stay unspent.

## Games (`play.py`)

These follow M8's rules:

* fresh start per game;
* ten free opening plies;
* persistent state within a game;
* colours reversed;
* claimable draws;
* no adjudication;
* 400 searched plies counts as a draw.

| Stage | Matchups | Counts per move, both sides | Games |
|---|---|---:|---:|
| short | G8, A8, G4, G16, S8, each vs X | 2,048 | 4,000 |
| mid | G8 vs X | 16,384 | 600 |
| deep | G8 vs X | 98,304 | 320 |

All three stages run regardless of results. There are no extensions. A
documented infrastructure failure restarts that whole stage under a new name.

**Estimand.** For arm a against X on one family, Y = 100 × (a's points over
both games / 2 − ½), in game pp. Report the mean over families, SE = SD/√n
and 95% limits at ±1.96 SE. Also report pentanomial counts, W/D/L and a
version with caps scored as losses for the arm.

**Primary test (one).** G8 vs X at 2,048 counts. It passes if the lower 95%
limit is above zero, including with caps scored against G8. Passing means
the grader's choices added up to progress over X01 at short work.

**Secondary (descriptive, no multiplicity correction).**

* A8 vs X.
* G8 − A8, paired by family (directionality).
* G4 / G8 / G16 (step size).
* S8 vs G8 (weights).
* G8 at 16,384 and 98,304 vs X (transfer). The deep stage resolves about
  ±4 pp, so a null there is expected to be unresolved.

**Checks.**

* Everything runs under the guard: 60% of one CPU, pausing at 80°C.
* The X seat must reproduce archived M7 cold submissions on 20 panel roots.
* Each arm passes determinism and seat-swap checks on a witness opening.
* Standalone probes with compiled-in heads replay each arm's first family.

## Interpretation, written before results

| G8 vs X | A8 vs X | Reading | Next |
|---|---|---|---|
| > 0 | < 0 | Directional information accumulates | Iterate: refit directions around G8, grade, step. Plan a Mac build |
| ≈ 0 | < 0 | Directions inform singly but don't add | Smaller steps, or account for interactions |
| ≈ 0 | ≈ 0 | M8's effect doesn't survive combination | Reconsider the grader's role |

If G8 wins at short work but not at 98,304 counts, that indicates budget
dependence; grade at higher counts next.

A Mac claim needs its own plan: export with the J permutation, guest parity,
and Max Plus cyclic 40/2 against X01.

## Deviation, recorded before any game (2026-12-19 08:05)

`starts.py` reproduced R05's 3,328 rows exactly, then stopped short of
1,536 new families. TWIC 1635–1666 holds fewer than that after R05's
exclusions. Its log is kept in `logs/starts.log`.

The openings now come from `starts2.py`, using TWIC 1590–1596 and 1667–1675,
which this project never used. The filter is unchanged, and the sampler
excludes all 32,997 earlier public keys. It requests 1,400 families. The row
ranges, arms, budgets and tests above and in `plan-b.md` are unchanged. If
fewer than 1,320 families are usable, both plans' mid and deep ranges shrink
in proportion, and this section is amended before any game.
