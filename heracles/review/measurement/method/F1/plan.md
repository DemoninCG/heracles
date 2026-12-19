# F1: calibrating the method on switches with known effects (pre-registered)

Written 2026-12-19, before any F1 game. Proposal: [../PROPOSAL.md](../PROPOSAL.md).
Approved by the user: P12 as the default research setup, sharing the tuning
agent's `8moves_v3` host-test openings, and the plan in full.

## Engine and gates

* `heracles_switch` is built from the `method/m1` worktree: the tuning branch
  `5eca709` plus [../switchboard.patch](../switchboard.patch).
  * F1 runs a frozen copy, `heracles-method/heracles/build/F1/heracles_switch`,
    with sha256 `1dd8cffa8c0e96b9e81931736bcd4cb72045c045ef975dd8e5a66e4937356e93`.
  * Builds without `-DHERACLES_SWITCHBOARD` are byte-identical to the tuning
    branch: `heracles_uci`, `heracles_tune` and all four `-DRC_*` builds.
* Gates ([../gates.py](../gates.py), [../gates.json](../gates.json)) all
  passed before this plan was written:
  * All switches off reproduces X01.
  * Each switch reproduces its compile-time build.
  * θ5000 through options reproduces the tuning build.
  * Each runtime head reproduces a compiled-in copy.
  * 44 recorded D1 games (5,713 moves) replayed move for move, through one
    engine pair reconfigured and reset between games.

## Design

* **Factors (k = 8), with "off" = X01 except for NODES:**
  * NODES: on = n·2^¼ search counts per move, off = n·2^−¼. The two levels
    differ by a factor of √2.
  * G8 and K90T8: output heads. K90T8 is applied on top of G8 when both are
    on, giving four checked heads.
  * THETA: θ₅₀₀₀.
  * The runtime switches SPC, DRAW, ALPHARED1 and LMRDS.
* **Mirror pairs.** Opening line L plays row x against −x, once with each
  colour.
* **Rows.** Each block of 16 lines uses 8 random distinct non-constant
  columns of the 16×16 Sylvester Hadamard matrix, with random signs and row
  order. The generator is seeded by (20261219, block start), in
  [../factorial.py](../factorial.py).
* **Openings.** `8moves_v3` lines [20000, 24000): 4,000 pairs at each depth.
  Both depths use the same lines and rows.
* **Rules.** The tuning harness's: Syzygy WDL ≤ 5, resign, draw adjudication
  and a 400-ply cap. `ucinewgame` fully resets the engine.
* **Stages, in this order:**
  * F1-16k: n = 16,384.
  * F1-98k: n = 98,304.
  * The 98k stage runs whatever the 16k results show.
* **Compute.** P12: power-saver hold, `mguard.py 1200`, and 12 workers pinned
  to CPUs 0–11.

## Analysis

* **Model.** A quasi-binomial logistic fit of each pair's mean score for x
  against −x, with no intercept. The coefficients in Elo are each factor's
  on-vs-off effect.
* **Errors.** Robust (sandwich) standard errors.
* **Reported alongside:**
  * a fit with an intercept, whose intercept should be about 0;
  * the simple linear contrast;
  * the pentanomial counts, draw rate, game lengths and adjudication reasons.

## Questions and decision rules

### Q1. Does the factorial reproduce effects measured one at a time?

These are prior estimates against X01. Differences of background and opponent
are possible, so this is a consistency check for gross failure.

| Factor | Prior at 98k | Prior at 16k |
|---|---|---|
| G8 | −37.0 ± 14.3 | −21.4 ± 11.2 |
| K90T8 | +13.1 ± 12.6 | +22.1 ± 12.0 |
| THETA | +4.11 ± 3.01 | — |
| SPC | +3.30 ± 3.08 | — |
| DRAW | +0.98 ± 2.93 | — |
| ALPHARED1 | −0.87 ± 3.10 | — |

Sources: the D1 and D1b games for G8 and K90T8; the tuning agent's 3,000-pair
SPRTs at 100k for the rest.

* Each factor gets z = (F1 − prior)/√(SE_F1² + SE_prior²).
* **Consistent** if Σz² has p ≥ 0.01 against χ² with 6 degrees of freedom at
  98k and 2 at 16k, and no single |z| exceeds 3.29.
* LMRDS (−6.67 ± 3.94) is reported but excluded from the test. Its SPRT
  stopped early at H0, which biases the estimate.
* **If inconsistent:** find the cause before F2 uses the machinery.

### Q2. Does 16k predict 98k?

16k becomes the screening depth for F2 if both of these hold:

* **(a)** every factor with |z98| ≥ 2.58 has the same sign at 16k;
* **(b)** no factor with |z16| ≥ 2.58 has the opposite sign at 98k with
  |z98| ≥ 1.96.

Also reported: a through-origin errors-in-variables (Deming) slope of 98k
effects on 16k effects. If (a) or (b) fails, F2 screens at 98k.

### Q3. What is a node worth?

* Report NODES at both depths.
* Elo per doubling of nodes is twice that value.
* Elo per 1% speed is 0.0287 times that value.
* This is a measurement only, with no decision attached.

### Q4. Candidates

* Any of THETA, SPC, DRAW, ALPHARED1, LMRDS or K90T8 whose 95% interval at 98k
  lies above zero joins one package.
* **C1, the package against unchanged X01 at 98k (both sides at 98,304
  counts):**
  * pentanomial SPRT on Elo bounds [0, 5], α = β = 0.05, capped at 3,000
    pairs;
  * `8moves_v3` lines [24000, 27000);
  * a 95% interval that excludes zero at the cap counts as positive (the
    tuning agent's amended rule).
* If nothing qualifies, C1 doesn't run.

## Incidents

Any crash, restart or deviation is logged in the README before results are
read. Games are deterministic and the runner resumes by line, so a restarted
stage reproduces the same games.

## Amendment (2026-12-19, about 18:20 NZDT, while F1-16k was running; no F1 result read)

**C1 is merged into F2's confirmation C** ([../F2/plan.md](../F2/plan.md)):
* The package becomes F1's Q4 candidates together with F2's candidates.
* It is played once against X01, under exactly C1's rules and openings, after
  F2.
* Reason: one confirmation instead of two saves about an hour of play. It
  also tests the winners together, which is how the method is meant to
  confirm.

Q1–Q3 and the F1 stages are unchanged.
