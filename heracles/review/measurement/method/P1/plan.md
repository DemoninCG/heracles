# P1: a decision-level proxy at target depth, judged by Stockfish (pre-registered)

Written 2026-12-19 at about 18:45 NZDT. At that time only F1-16k had finished;
no F1-98k or F2 result existed. Method: [../PROPOSAL.md](../PROPOSAL.md).

## Question

Can a cheap per-decision measurement predict switches' 98k game effects
better than 16k games of the same cost? If not, it is dropped (the user's
kill rule from the discussion of entry 7).

Earlier per-decision proxies failed on three counts:
* they judged shallow decisions;
* they used X01's own scale as judge;
* they could not see calibration, which acts through the whole tree.

P1 changes all three:
* **Real decisions:** each sample is a complete 98,304-count search, the real
  decision at the real depth, so calibration and pruning act exactly as in
  play.
* **Independent judge:** Stockfish 19.
* **Real positions:** taken from real 98k games, lopsided ones included.

## Procedure

* **Positions.** From the D1 98k games (`descent/deep.json.gz` and
  `calib-deep.json.gz`, 640 games):
  * every position after the 10 opening plies whose recorded mover's score
    is within ±1000 cp;
  * shuffled with seed 20261221 and taken in that order.
* **Design.** The same mirror factorial as the game experiment, run twice:
  * **P1-F1:** F1's eight factors (with NODES: n·2^(±¼) counts).
  * **P1-F2:** F2's eleven switches.
  * Rows come from `factorial.rows` (16-position orthogonal blocks), with
    seeds 20261221 and 20261222.
* **Each position p, with row x:**
  * The switchboard searches p cold (`ucinewgame`, the game history as
    `position ... moves`) once with setting x and once with −x, giving moves
    m and m̄.
  * If m = m̄, then y_p = 0.
  * Otherwise Stockfish 19 evaluates each with `go nodes 100000 searchmoves
    <move>`: 1 thread, 16 MB hash, `ucinewgame` before each, WDL on.
    Here E = (W + D/2)/1000 for the mover, and y_p = E(m) − E(m̄).
* **Estimate.** Least squares of y on x without intercept, with robust
  errors. That gives each factor's proxy effect in expected score per
  decision.
* **Equal cost.** Each run gets exactly the P12 wall time its game screen
  used:
  * P1-F1 gets F1-16k's game time (885 s);
  * P1-F2 gets F2-16k's game time, as reported in its run log.
  * Only positions finished within the budget count, taken in the fixed
    order.

## Kill rule

* **Truth:** the 98k effects of F1-98k and F2-98k, 19 factor measurements
  with standard errors.
* **Two predictors:** (a) the P1 proxy effects; (b) the 16k game effects of
  F1-16k and F2-16k.
* **Scoring.** Each predictor is mapped to Elo by one through-origin scale,
  fitted by weighted least squares with weights 1/SE₉₈² and leave-one-out.
  Score: the weighted mean squared error of the left-out predictions.
* **Decision.** P1 survives if its error is below the 16k games' error.
  Otherwise the proxy is dropped.
* **Also reported, not decisive:**
  * the Pearson and Spearman correlations with the truth;
  * the same restricted to the 16 small factors, leaving out NODES, G8 and
    K90T8;
  * how often the two searches chose different moves.

## Runs

* After the confirmation C, in P12, as `proxy.py`.
* Engine: the F2 switchboard binary (pinned), which also covers F1's factors.
* Stockfish: `/home/corban/engines/stockfish/stockfish/stockfish-linux-x86-64-universal`
  (Stockfish 19), pinned by sha256 in the run record.
