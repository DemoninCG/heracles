# F2: re-testing the written-off search backlog (pre-registered)

Written 2026-12-19 at about 18:20 NZDT, while F1-16k was running and before
any F1 result had been read. Method: [../PROPOSAL.md](../PROPOSAL.md).
Ports: [../PORTS.md](../PORTS.md).

## Why

`docs/TRIED_IDEAS.md` lists search ideas judged on 100–800 games (±18–29
Elo) and left "inconclusive" or "cut". Their real effects are probably a few
Elo either way, well below what those tests could see. A mirror factorial
measures all of them at once to about ±5 Elo.

## Switches (k = 11), with "off" = X01

| Switch | Idea | Earlier result |
|---|---|---|
| SPC | small ProbCut | +4.8 ± 18.4 (800 g); re-check +3.3 [−2.7, +9.3] |
| LMRDS | deeper/shallower LMR re-search | +8.3 ± 18.3 (800); re-check −6.7 (H0) |
| ALPHARED1 | depth −1 after alpha rises | +10.4 ± 20.8 (600); re-check −0.9 |
| DRAW | ±1 draw-score jitter | +5.8 ± 20.6 (600); re-check +1.0 |
| QSMC | qsearch move-count pruning | +2.6 ± 18.2 (800) |
| CORR | pawn + continuation correction history | −2.9 ± 20.5 (600) |
| CONTH | two-ply continuation history | −8.1 ± 29.4 (300, cut) |
| SE | singular extensions + multi-cut + negative extensions | −3.5 ± 29.4 (300, cut) |
| R50 | 50-move evaluation damping | −27.9 ± 45.4 (100, cut) |
| HIND | hindsight depth adjustment | +0.6 ± 20.7 (600) |
| THREAT | pawn-threat quiet ordering | +1.2 ± 21.0 (600) |

The earlier results were equal-time 68000 games at 1800+30 against FE (the
re-checks are host games at 100k nodes against X01), so they are not
directly comparable.

## Design

* **Engine.** The switchboard with the F2 ports, frozen as
  `heracles-method/heracles/build/F2/heracles_switch`. Its sha256 is recorded
  in the design files after the gates pass. No F2 game starts before the
  gates pass:
  * `gates.py` (G0–G4) on this binary;
  * `gates_f2.py` (S0–S3).
* **Mirror factorial, as in F1.** Seed 20261220, with 16-line orthogonal
  blocks over 11 columns of the 16×16 Sylvester Hadamard matrix.
* **Stages, in this order:**
  * F2-16k: 16,384 counts on `8moves_v3` lines [20000, 26000), 6,000 pairs.
  * F2-98k: 98,304 counts on lines [20000, 24000), 4,000 pairs.
  * The two stages share lines [20000, 24000), and so share their rows.
* **Rules and compute.** As F1: the tuning harness's adjudication, P12 under
  `mguard.py 1200`.

## Decisions

1. **Effects.** Report each switch's effect at 98k with a 95% interval: the
   quasi-binomial logistic fit with robust errors, as F1.
2. **Candidates.** Switches whose 98k interval lies above zero.
3. **Grading the 16k screen against 98k.**
   * The screen selects every switch with a positive 16k estimate and
     z16 ≥ 1.
   * Report how many 98k positives it selected and how many of its picks
     were ≤ 0 at 98k.
   * Pool F1 and F2 (19 switch pairs, 4 of them measured in both) for the
     ladder: sign agreement and the errors-in-variables slope.
   * This grades the screen; it does not change any decision above.
4. **Confirmation C.** It replaces F1's separate C1 (F1 plan amendment, same
   time).
   * The package is the F1 candidates plus the F2 candidates, played as one
     package against unchanged X01 at 98,304 counts, both sides.
   * Pentanomial SPRT on [0, 5] Elo, α = β = 0.05, capped at 3,000 pairs.
   * `8moves_v3` lines [24000, 27000).
   * A 95% interval that excludes zero at the cap counts as positive.
   * Two F2 switches whose effects clearly interact (for example SPC with
     SE) are not separated here. The package is what gets confirmed.
5. **After C.** A confirmed package needs its 68000 cost before any Mac
   decision. The F2 ports exist only on the host, so each confirmed switch is
   then ported to the Mac build, priced in guest ticks, and charged with F1's
   exchange rate. That step comes after C and is not part of F2.

## Incidents

Logged before results are read. Games are deterministic and resume by line.
