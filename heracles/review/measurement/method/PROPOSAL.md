# M1 proposal: a games-based method for testing larger changes

Status: **proposal**, 2026-12-19, by the lead. Nothing here has run yet except
T1, the throughput test it builds on ([../throughput/](../throughput/README.md)).

## Why games, and why this shape

* **Only games have tracked skill so far.** D1/D1b: the cheap grader's
  forecasts had no rank correlation with game results across ten variants
  (Spearman −0.08 / +0.08).
* **Effects change with depth.** For G8 (pp vs X01 at 2k → 16k → 98k):
  +0.3 → −3.1 → −5.3. For K90T8: +7.2 (selection-inflated) → +3.2 → +1.9.
  16k agreed in sign with 98k both times; 2k did not. 98k searches run about
  3 plies deeper than 16k (median depth 12 vs 9).
* **Games are noisy.** One colour-reversed pair gives a standard error of
  about 200/√pairs Elo at 16k and 170/√pairs at 98k. A ±5 Elo answer needs
  about 6,150 pairs at 16k or 4,440 at 98k.

## Four levers, which multiply

1. **Throughput (done, T1).** Twelve threads under the power-saver profile
   and the 80 °C guard run 10.4x today's slot: about 5,200 98k games per
   hour.
2. **Mirror factorial: many changes in the same games.**
   * Every change under test becomes a switch.
   * Each game pairs a random setting of all switches against its exact
     opposite (every switch flipped).
   * Every game then carries information about every switch. Each switch's
     effect comes out as precisely as if it had all the games to itself.
   * Effects between pairs of switches cancel out of these games, so they
     cannot bias the answers.
   * This is the game design SPSA already uses (θ+cΔ against θ−cΔ). Here it
     measures switches, with confidence intervals, instead of taking a step.
   * With 8–15 switches it gives 8–15 answers for the price of one.
3. **Cheap screening at 16k.** A 16k game costs about a sixth of a 98k game.
   This lever is valid only if 16k effects predict 98k effects for real
   changes, which F1 below tests directly.
4. **Sequential stopping.**
   * Confirmation tests stop as soon as the answer is clear (pentanomial
     SPRT, as the tuning agent uses). That saves about 2x on average.
   * In a factorial screen every game serves every switch. So early stopping
     only saves time when all switches are decided early, and retiring a
     clearly harmful switch mostly makes the other comparisons cleaner.
   * Adjudicating decided games (tablebases, resign and draw rules, as in
     the tuning harness) makes games about 20% shorter.

**What a ±5 Elo answer costs:**

| Setup | Cost |
|---|---|
| Today: one change per test, 98k, one slot | about 18.5 hours |
| P12, one change per test, 98k | about 1.7 hours |
| P12, 8-switch mirror factorial, 98k | 8 answers in about 1.7 hours, about 13 minutes each |
| P12, 8-switch mirror factorial, 16k screen | about 3 minutes each (16k answers; F1 decides whether they transfer to 98k) |

## The pipeline for a larger change

0. **Switchboard build.**
   * Each candidate becomes a runtime switch in one host build, with its
     parameters as runtime values.
   * With every switch off, the build must reproduce X01 exactly.
   * With a switch on, it must reproduce that idea's own compile-time build
     exactly.
1. **Price it on the 68000.**
   * Measure exact guest ticks per node, as the tuning agent does.
   * F1 measures how many Elo extra nodes are worth. That converts a speed
     cost into Elo, or gives each side node odds so that screens are
     effectively equal-time.
2. **Screen.**
   * A mirror factorial of 8–15 candidates at 16k (or 98k where F1 says 16k
     misleads).
   * New features usually need their settings tuned, so each enters at two
     settings, and the winners get a short joint SPSA at 16k.
3. **Confirm.** The surviving changes together, as one package against
   unchanged X01 at 98k. Use a pentanomial SPRT on fresh openings, with the
   "95% interval excludes zero at the cap" rule.
4. **Mac.** Export, exact guest = host parity, then Max Plus cyclic 40/2.
5. **Keep score of the ladder.** Each confirmation adds a pair of 16k and
   98k numbers. Where 16k stops predicting 98k for some kind of change, that
   kind is screened at 98k.

## F1: the first experiment (validates the machinery and the ladder)

**Switches (8).** Most have effects measured one at a time already:

| Switch | What it is | Known effect |
|---|---|---|
| NODES | +41% search counts (×√2) for the side with the switch on | unknown; the exchange rate between speed and skill |
| G8 | D1 readout package (head) | 98k −37 Elo [−65, −9]; 16k −21 |
| K90T8 | D1b calibration head (×0.9, −8 cp tempo, buckets 3–7; applied on top of G8 when both are on) | 98k +13 [−12, +38]; 16k +22 |
| THETA | SPSA stage-1 constants θ₅₀₀₀ | 100k +4.1 [−1.8, +10.0] |
| SPC | small ProbCut (RC_SPC) | 100k +3.3 [−2.7, +9.3] |
| DRAW | draw-score jitter (RC_DRAW) | 100k +1.0 [−4.8, +6.7] |
| ALPHARED1 | depth −1 after raising alpha | 100k −0.9 [−6.9, +5.2] |
| LMRDS | deeper/shallower LMR re-search | 100k −6.7 [−14.4, +1.1] |

**Design.**
* Blocks of 16 openings use the rows of an orthogonal two-level array in
  random order. Each row plays its mirror, with colours reversed.
* Games use the tuning harness's rules: UCI, adjudication, Syzygy WDL ≤ 5.
* Openings are `8moves_v3` lines [20000, 24000), the same lines as the tuning
  agent's host SPRTs. So F1 is paired with those one-at-a-time tests.
* The same openings are used at both depths. The Max Plus range stays
  untouched.

**Size.**
* 4,000 pairs at 16k: about ±6 Elo per switch, about 20 minutes.
* 4,000 pairs at 98k: about ±5 Elo per switch, about 1.5–2 hours, at P12.

**Questions, with decision rules to be fixed in a pre-registration before
any game:**
1. **Does the factorial reproduce known effects?** The anchors G8 and K90T8,
   and the tuning agent's numbers, should fall within their joint intervals.
   A clear miss means the machinery is wrong, and nothing below is trusted.
2. **Does 16k predict 98k?** Measure the slope between the two sets of
   effects and the sign agreement, using the switches whose effects are
   clearly non-zero.
3. **What is a node worth?** NODES gives the Elo of +41% nodes at 16k and at
   98k. This exchange rate prices every Mac speed cost.
4. **The inconclusive candidates get a second read** (THETA, SPC, DRAW) with
   fresh games.

**Engineering before F1.**
* A switchboard build on a new branch from `tune/x01`:
  * RC_* `#ifdef`s become runtime options.
  * θ comes in through the existing HERACLES_TUNE options.
  * A head-file option installs G8 and K90T8.
* Each of the four exactness gates above must pass.
* A mirror-factorial runner under `mguard.py`, plus the analysis.
* Estimated at about half a day, mostly the exactness checks.

## F2 and beyond: the written-off backlog, then new ideas

* `docs/TRIED_IDEAS.md` lists about a dozen search features judged at ±18–29
  Elo and left "inconclusive" or "cut". They are flags on the
  `review/search-ideas` branch, on an older engine, and need porting to X01:
  * QSMC, SPC, LMRDS, ALPHARED1, CORR, CONTH, SE (singular extensions +
    multicut), HIND, THREAT, DRAW.
* After F1, one 12–15-switch factorial can re-test all of them at about
  ±5 Elo in an afternoon.
* The recursive work's learned search components can enter the same way,
  with their measured Mac costs. Examples are the reply signal in ordering,
  the learned reduction byte and the depth rules.

## The decision-level proxy pilot (later)

* F1 and F2 provide the benchmark: per-switch effects at 98k with known
  error bars.
* A new decision-level proxy gets the same compute as the 16k screen. It is
  kept only if it predicts those 98k effects better than the 16k games do.
* That kill rule is fixed before the pilot starts.

## What this method cannot do

* **It cannot measure interactions.** Mirror games cancel them on purpose.
  The confirmation stage tests the winners together, which catches harmful
  combinations, but it does not explain them.
* **Screens measure self-play among variants.** Only the confirmation is
  against X01, and only the Mac test is at real time.
* **Fixed-count host games ignore speed.** The 68000 price must be added
  separately, by step 1.
