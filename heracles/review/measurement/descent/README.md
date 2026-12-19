# D1 / D1b · Do the grader's choices add up, and is X01 miscalibrated?

19 December 2026 · [round table, entry 6](../../../../docs/AGENT_DISCUSSION_ROUND_TABLE.md)
· plans locked before any game: [D1](plan.md), [D1b](plan-b.md) · [all numbers](results.json)
· [calibration handoff](HANDOFF-calibration.md).

## Results

**D1 test.** Combine M8's eight frozen readout choices (gap-weighted) into one
readout change. Play it against unchanged X01 on fresh openings.

* **Primary: G8 vs X01 at 2,048 counts fails** (+0.31 [−2.65, +3.27] game pp).
* The chosen direction is right: G8 beats its mirror image A8 by **+5.56
  [+1.31, +9.81]** at 2,048.
* Any step costs more as it grows. At 98,304 counts G8 is clearly worse than
  X01: **−5.31 [−9.28, −1.34]**, about −37 Elo.

**D1b test.** Small steps of two scalar knobs, the side-to-move constant
("tempo") and the neural gain.

* **At 2,048 counts, four of five arms beat X01 by 5.7–7.2 pp**, about
  40–50 Elo.
* **The rule's pick, K90T8, gains less as depth grows:**

  | Counts | Game pp vs X01 | Verdict |
  |---:|---:|---|
  | 2,048 | +7.19 | best of five, so inflated by selection |
  | 16,384 | +3.17 [−0.20, +6.53] | primary; misses by 0.20 |
  | 98,304 | +1.88 [−1.67, +5.42] | about +13 Elo, unresolved |

**The cheap grader.** It did not predict either result. Across the ten arms,
the rank correlation between its predictions and the 2,048-count games is
−0.08 (`native`) and +0.08 (`blend`). The plain count of changed moves
manages +0.59.

All game intervals are paired over opening families, ±1.96 SE, points
above 50% in pp. Caps scored as losses change no verdict.

| Stage | Counts | Pairs | Arm | Game pp vs X01 | ≈ Elo |
|---|---:|---:|---|---:|---:|
| short | 2,048 | 400 | G4 (r = 4, 11.3 cp) | +1.94 [−1.01, +4.89] | +13 |
| | | | **G8 (r = 8, 22.5 cp)** | +0.31 [−2.65, +3.27] | +2 |
| | | | A8 (mirror of G8) | −5.25 [−8.33, −2.17] | −37 |
| | | | S8 (signs only) | −5.81 [−8.72, −2.90] | −41 |
| | | | G16 (r = 16, 45 cp) | −11.38 [−14.24, −8.51] | −80 |
| mid | 16,384 | 300 | G8 | −3.08 [−6.22, +0.06] | −22 |
| deep | 98,304 | 160 | G8 | −5.31 [−9.28, −1.34] | −37 |
| calib-short | 2,048 | 400 | **K90T8** (gain ×.9, tempo −8 cp) | +7.19 [+4.13, +10.25] | +50 |
| | | | T8 (tempo −8 cp) | +5.94 [+3.00, +8.88] | +42 |
| | | | K80 (gain ×.8) | +5.69 [+2.83, +8.54] | +40 |
| | | | T16 (tempo −16 cp) | +5.69 [+2.64, +8.74] | +40 |
| | | | K90 (gain ×.9) | +0.06 [−2.75, +2.88] | 0 |
| calib-mid | 16,384 | 300 | K90T8 | +3.17 [−0.20, +6.53] | +22 |
| calib-deep | 98,304 | 160 | K90T8 | +1.88 [−1.67, +5.42] | +13 |

**Paired contrasts at 2,048 counts** (same openings):

| Contrast | Game pp |
|---|---:|
| G8 − A8 | +5.56 [+1.31, +9.81] |
| S8 − G8 | −6.12 [−10.24, −2.01] |
| G16 − G8 | −11.69 [−15.63, −7.75] |
| G8 − G4 | −1.62 [−5.70, +2.45] |
| K90T8 − K90 | +7.12 [+2.83, +11.42] |
| K90T8 − T8 | +1.25 [−3.06, +5.56] |
| K80 − K90 | +5.62 [+1.53, +9.72] |
| T8 − T16 | +0.25 [−3.82, +4.32] |

**Forecasts recorded before games.** `race.py` on the 640 M7 forecast
families, pp per root against X01, with the share of 2,048-count roots
whose move departs from X01's:

| Arm | Blend | Native | Departures |
|---|---:|---:|---:|
| G4 | +.264 | +.225 | 21.9% |
| S8 | +.265 | +.227 | 30.3% |
| G8 | +.179 | +.155 | 29.8% |
| G16 | +.084 | +.116 | 40.5% |
| A8 | −.027 | −.060 | 32.5% |
| K90T8 | +.173 | +.168 | 24.7% |
| K80 | +.146 | +.088 | 22.6% |
| T8 | +.131 | +.094 | 21.7% |
| K90 | +.113 | +.091 | 18.2% |
| T16 | +.003 | −.019 | 28.5% |

Only G4's blend grade clears 1.96 SE, at 2.28. The package forecasts are
in-sample for the directions' signs. The calibration forecasts were made
**after** the 2,048-count calibration games, as a diagnostic.

## Files

| File | What it is |
|---|---|
| `heads.py` → `packages.json.gz`, `menu.json` | D1 heads and the race menu |
| `calib.py` → `calib.json.gz`, `menu-calib.json` | D1b heads |
| `starts2.py` → `starts.json.gz` | 1,400 families from TWIC 1590–1596 and 1667–1675 |
| `play.py`, `run_all.sh`, `run_rest.sh` | The game stages, under the thermal guard |
| `analyze.py`, `report.py` → `results.json` | Reductions |
| `forecast-*.json.gz` | Grader outputs |
| `around.py` | Builds signed probes around any base, for a later step (unused) |

About `starts.json.gz`:

* Its 4,200 six-, eight- and ten-ply keys are disjoint from the 32,997
  earlier public keys. **Add them to the exclusion chain.**
* Rows 0–1319 are spent; rows 1320–1399 are not.

## Checks and incidents

**Checks every stage passed before play:**

* The X seat reproduced 20 archived M7 cold submissions.
* Each arm passed determinism and seat-swap checks on a witness opening.
* Standalone probes with compiled-in heads replayed both seats of each arm's
  first opening. The `replayed` field counts these turns: 1,258 to 1,272 for
  the short stages and 199 to 327 for the others.

The guard held every job to 60% of one CPU and paused at 80°C; the peak was
80.0°C.

**Incidents, all recorded before any result was read.**

1. **`starts.py` failed.** It reproduced R05's 3,328 rows, then found too
   few further families. `logs/starts.log` has the trace. The plan's
   deviation section was written before any game.
2. **A broken guard check stopped the first launch** before any game (the
   cgroup path parse).
3. **The second launch was killed** when its parent tool shell exited, after
   164 records. The partial file is kept unread in `logs/failed/`. The engines
   are deterministic, so the relaunch reproduced those games. Later chains
   were started with `setsid`.
4. **After `calib-short`, the remaining stages were reordered**
   (`run_rest.sh`) so that K90T8's confirmations came before G8's deep stage.
   Every stage ran exactly as planned.

**Hashes.** `logs/locked-*.sha256` records the plan and code hashes at each
point. `play.py` records the plan hash in every ledger.

## Reproduce

Run from this directory with `py=/home/corban/chessmaster/.venv/bin/python`.
The scripts need the pinned research environment of
[`../resolution/reproduce.md`](../resolution/reproduce.md).

```sh
$py -B heads.py packages.json.gz menu.json
$py -B calib.py calib.json.gz
$py -B ../../../recursive/caller/guard.py -I starts2.py INPUTS starts.json.gz 1400
setsid nohup ./run_all.sh > logs/run_all.log 2>&1 < /dev/null &
python3 -B report.py results.json
```

Games are deterministic at fixed counts, so reruns reproduce every ledger
except the timing fields.
