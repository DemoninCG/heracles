# Heracles 3.3: real-time selection (R1) and anchor rating (G1), pre-registered

Written 2026-12-20 at about 00:05 NZDT. No R1 or G1 game had been played; a
single smoke pair at line 34690 checked the driver only.

## Why a selection step

The user asked for the confirmed C package to become Heracles 3.3 and be rated
against the anchors. Porting it to the 68000 showed the following.

* **Exactness.** All 299 fixed-work searches match the host exactly
  ([verify_v33.json](verify_v33.json)). The host 3.3 matches the confirmed C
  binary exactly ([gate_v33.json](gate_v33.json)).
* **Speed.** It costs **24.3% more 68000 time per node** than X01
  ([variants/](variants/)), even after an incremental pawn key, hoisted
  continuation keys and a memory fix that keeps all accelerators.
* **Cost per feature:**

  | Feature | Extra time per node |
  |---|---:|
  | Correction history | +11.2% |
  | Continuation history | +10.3% |
  | Singular extensions | +5.2% |
  | Switch scaffolding | +1.7% |
  | Alpha reduction | about 0 |
  | K90T8 head | 0 |

* **What that implies.** F1's exchange rate is 141 Elo per doubling at 98k.
  At that rate the full package's real-time gain over X01 shrinks from +58.8
  at equal nodes to roughly +13. "Lite" (K90T8 + ALPHARED1 only, no switch
  code, X01's speed) keeps an estimated +25 to +33.

These are estimates, so the choice is made by real-time games.

## R1: real-time selection

* **Players** (Mac disks under `heracles-method/heracles/build/tune/`):
  * **full** = `v33b` (K90T8 + ALPHARED1 + CORR + CONTH + SE).
  * **lite** = `lite` (K90T8 + RC_ALPHARED1).
  * **X01** = `x01chk`, whose application fork is X01's `d756cb41…`.
  * All three passed 299/299 guest = host parity with a 2 MB TT.
* **Matches.** lite against X01, then full against X01. Each is 500
  colour-reversed pairs on `8moves_v3` lines [27000, 27500), the same lines
  for both.
* **Clock.** Cyclic 40/2 on Max Plus JIT 0.95 ([rt_match.py](rt_match.py),
  trials/pairs.py's clock), book off, no score adjudication. P12 under
  `mguard.py 1200`, with one power-saver hold over both matches.
* **Decision.**
  * 3.3 = the candidate with the higher Elo against X01, if its 95% interval
    excludes zero.
  * If the two estimates are within 10 Elo, choose lite: X01's speed, 256 KB
    more free memory, less code.
  * If neither beats X01, stop and ask the user.

### R1 amendment (2026-12-19, 23:35 NZDT, user's question about time)

**No R1 score had been read.** R1-lite had about 65 finished pairs, counted
only. Fixed 500-pair matches would take about 1¾ hours. A shorter clock
would bias the choice:
* the two candidates differ in depth-dependent features (F2: SE and ALPHARED1
  change sign between 16k and 98k);
* the speed penalty is worth more Elo at low depth.

The clock therefore stays at cyclic 40/2 and both matches **stop
sequentially**. They use the tuning agent's pentanomial SPRT (α = β = 0.05),
evaluated on the longest complete prefix of lines every 25 finished pairs,
with lines [27000, 27500) as the cap.

* **R1-lite: lite against X01**, resumed with its finished pairs. Bounds
  [0, +15] Elo.
* **R1-head: full against lite** (replaces full against X01). Bounds
  [0, +10] Elo for full.
* **Decision:**
  * H1 in R1-head: 3.3 = full.
  * Otherwise 3.3 = lite, provided R1-lite accepts H1 or ends at the cap with
    a 95% interval above zero.
  * If neither condition holds, stop and ask the user.
  * At the R1-head cap, the original rule applies: the higher point estimate,
    with ties within 10 Elo going to lite.

### Decision (2026-12-19, 23:31 NZDT): the user chose lite as 3.3

The user put the baseline rating first. **3.3 = lite.** The remaining
features move to the 3.4 work.

* **R1 was stopped.** R1-lite had 80 finished pairs; they are kept in
  `rt/R1-lite.jsonl` and were never scored or used. R1-head never ran.
* **Incident during the stop.** SIGTERM to `mguard.py` ended the monitor
  without its cleanup, which left the match running unguarded on the normal
  profile for a few seconds.
  * The workers were killed by hand and the scope removed (CPU at 55–58 °C
    throughout).
  * `mguard.py` now turns SIGTERM into its normal cleanup, which a test
    confirmed.
* **The release build.** With the flag alone, `-DHERACLES_V33` now builds
  lite. Its Mac application fork, `4e92d4e7…`, and its host program are
  byte-identical to the verified lite build (`build/tune/v3.3`, disk
  `1177d087…`).

## G1: anchor rating of the chosen 3.3

* **Players and opponents.** The chosen disk is rebuilt identically as
  `heracles-3.3`. It plays `rr_heracles.py adaptive` (variant
  `heracles-mac-40in2`, out `match/rr_runs_v33`) against chessmaster's anchors
  at authentic 40/2, as for 3.1 and 3.2.
* **Size.** **300 scored games**, twice the 150-game standard, on 12 workers
  (P12). The harness's own guard pauses at 80 °C, resuming at 77.
* **Fit.** As for 3.2: prior (2400, 180), reporting the flat-prior headline,
  the anchors-fixed interval and the shared-scale sd.
* **Kappa chain.** The rating anchors the chain: a future engine's FIDE
  difference from 3.3 = its Max Plus 40/2 self-play difference ÷ kappa
  (2.373).
