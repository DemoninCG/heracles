# Handoff · calibrating X01's evaluator for strength

**From the round-table lead, 2026-12-19.** This track is separate from the
round table's methodology work. Its goal is to turn a measured calibration
gain into a stronger Macintosh Plus player and to establish that gain at the
real tournament clock. Read [plan-b.md](plan-b.md) first; it was locked before
any of the games below. [D1](plan.md) is the round table's own experiment and
stays with the lead.

> **Update, 2026-12-19 evening (lead).** The method experiments in
> [`../method/`](../method/README.md) re-measured K90T8 with far more games.
> * **F1, a mirror factorial of 4,000 pairs per depth:**
>   * K90T8 = **+23.5 ± 3.2** Elo at 16,384 counts and **+22.6 ± 2.9** at
>     98,304, averaged over G8 on and off.
>   * D1b's point estimate of +13 was low but within its wide interval.
> * **Confirmation C:** K90T8 then went into a five-switch package with
>   correction history, continuation history, singular extensions and
>   ALPHARED1. The package beat unchanged X01 by **+58.8 [+40.3, +77.6]** at
>   98,304 counts (SPRT H1, 358 pairs).
> * **What this means for this track:**
>   * Calibration is a large, real gain at the target depth.
>   * Correction history (CORR, +24 at 98k) also corrects the evaluation's
>     scale, and the package came out sub-additive. **Tune the calibration
>     knobs with CORR on**, not on bare X01.
>   * The switchboard engine (`method/m1`, `heracles_switch`) loads heads at
>     run time (`setoption name HeadFile`). It runs factorial or SPSA games on
>     P12 at about 5,000 98k games per hour.

## What is known

Readout heads are 8 phase buckets × (bias B1, 48 side-to-move weights, 48
other weights) of integer parameters. An arm changes only buckets 3–7,
phase above six. No arm adds computation on the Mac.

**Screen at 2,048 counts** (`calib-short.json.gz`, 400 colour-reversed
opening pairs per arm against X01, fresh TWIC 1590–1596 and 1667–1675
families, host). Game pp is points over 50%.

| Arm | Change | Game pp vs X01 | ≈ Elo |
|---|---|---:|---:|
| K90T8 | W1, B1 × .9; B1 − 128 (side to move −8 cp) | **+7.19 [+4.13, +10.25]** | +50 |
| T8 | B1 − 128 | +5.94 [+3.00, +8.88] | +42 |
| K80 | W1, B1 × .8 | +5.69 [+2.83, +8.54] | +40 |
| T16 | B1 − 256 | +5.69 [+2.64, +8.74] | +40 |
| K90 | W1, B1 × .9 | +0.06 [−2.75, +2.88] | 0 |

**Caveats on the screen.**
* K90T8 was the best of five, so its estimate is inflated by selection.
* K90 ≈ 0 next to K80 ≈ +5.7 is unexplained. K80 − K90 is +5.62
  [+1.53, +9.72] pp, paired by opening.
* At 2,048 counts, games run at about 60+1 depth, far shallower than 40/2.

**Earlier hints.** M4 tried 48 cp versions of the same knobs, which were far
too large. The lower setting of each won at 4,096 and at 98,304 counts
([round table entry 4](../../../../docs/AGENT_DISCUSSION_ROUND_TABLE.md)).

**Pre-registered confirmations.**

* **16,384 counts, primary** (`calib-mid.json.gz`, 300 fresh pairs):
  K90T8 scored **+3.17 [−0.20, +6.53]** pp against X01, about +22 Elo
  [−1, +46]. The pre-registered test therefore narrowly fails. The gain looks
  real but smaller than at 2,048 counts, partly because the screen's +7.19
  carried a best-of-five selection bonus. Running more games or tuning at
  the target budget is the first job.
* **98,304 counts** (`calib-deep.json.gz`, 160 pairs, descriptive): **+1.88
  [−1.67, +5.42]** pp, about +13 Elo [−12, +38].

**The gain shrinks as search deepens.** Selection inflates the first figure.

| Counts | Elo vs X01 |
|---:|---:|
| 2,048 | +50 |
| 16,384 | +22 |
| 98,304 | +13 |

At the real 40/2 depth the effect is probably about +10 to +15 Elo. That is
worth having, but needs about 600+ pairs at ~100k counts to resolve.

**Tune at the target budget, not at 2,048.** The cheap decision grader did
not see these gains, under either X01 or the external judges, so it can't
stand in for games here (see `forecast-calib-*.json.gz`).

**Possible mechanism, untested.** The tempo shift may act mainly through the
shallow-depth pruning conditions (RFP, razoring, null move, futility), whose
influence falls as depth grows. A host dissection (apply −8 cp only in pruning
conditions, or only in returned leaf values) would show whether to retune
margins or the evaluator.

Reduce the ledgers with `python3 -B analyze.py FILE`.

## Suggested work, in order

1. **Read the confirmations before tuning.** If the 98,304 result is
   unresolved or negative, the gain may be specific to the budget. Test at
   the target budget before building anything.
2. **Find the optimum, not just a good point.** Gain and tempo look roughly
   additive at 2,048 counts. Candidate methods:
   * a small grid around (×.8–.9, −8 to −16 cp) at ~100k host counts;
   * SPSA over both knobs;
   * per-bucket tempo.

   Two cautions:
   * The search margins (RFP, futility, razor, lazy pads) were tuned for the
     current scale, so retune them jointly. The tuning agent's θ5000 is a
     starting point. Its SPSA left the evaluator's scale fixed, which may be
     why it found little.
   * Use fresh openings for any confirmation.
3. **Combine with the other ready candidates.**
   * BIG10 net: +6.95 [+0.28, +13.63] at host 100k against FE retrains;
     see `/home/corban/heracles-tune/heracles/tune/README.md`.
   * SPSA θ5000, and SPC if the screen supports it.

   A new net changes the readout, so re-derive the calibration on it rather
   than reusing these exact integers.
4. **Mac build.**
   * Write the chosen W1/B1 into X01's `nnue_data.h`. The heads here are
     already in X01's lane order, the J permutation (`trials/integer.py
     export`).
   * Regenerate the host fixed-work reference from the new host build.
   * Require guest = host on JIT and interpreter (the exact32 299-submission
     flow), with disk and heap checks.
   * Timing should match X01, since the activation statistics that the lane
     programs were tuned on don't change. Measure it anyway.
5. **Strength at the real clock.** Play the frozen disk against the X01 disk
   on Max Plus, cyclic 40/2, book off, colours reversed, fresh openings, with
   a pre-registered stopping rule. The trials/discovery match drivers already
   implement the protocol.

## Practicalities

* **Thermal guard.** Run every heavy job under the shared guard:
  ```
  py=/home/corban/chessmaster/.venv/bin/python
  $py -B heracles/recursive/caller/guard.py SCRIPT ...
  ```
  It caps all research jobs at one logical CPU in total and pauses at 80°C.
  The lead's D1 stages finished at 10:23 on 19 December, so the budget is
  free. Agree on turns before overlapping match jobs with any other agent.
* **Faster option (added 19 December, after T1).** The multi-core guard in
  [`../throughput/`](../throughput/README.md) has the same 80 °C pause rule
  with a wider CPU ceiling. Under the power-saver profile on all 12 threads
  ("P12"), it ran about 10.4 times today's slot: about 5,200 games per hour at
  98,304 counts. The mean was 69 °C, the peak 75.8 °C, and nothing paused in a
  20-minute soak. All 15,642 replayed games were identical to their records.
  Use one worker process per thread, each with its own seats:
  ```
  powerprofilesctl launch -p power-saver -r "Heracles research" -- \
      $py -B heracles/review/measurement/throughput/mguard.py 1200 LOG.tsv \
      $py -B YOUR_SCRIPT ...
  ```
  * Jobs check they are inside the guard with `mguard.inside()` rather than
    `play.py`'s `guarded()`, which expects the single slot.
  * Only one P12 job should run at a time. It uses the whole machine.
* **Openings.**
  * Rows 1320–1399 of `starts.json.gz` are unspent.
  * For more, sample new TWIC issues with `starts2.py`'s filter, excluding
    all 32,997 public keys and this file's 4,200.
  * Record what you use in the round table or the coordination log.
* **Launch method.** Detach long chains with `setsid nohup … &`. A child of
  the tool's shell dies when the call ends; it happened here once.
* **Tools to reuse.** Heads and LUT checks: `calib.py`, `heads.py`,
  `trials/integer.py`. Host games: `play.py`, which wraps
  `resolution/matches.py` with fresh state per game, probe replay and
  determinism checks.
