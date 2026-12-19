# Heracles 3.2 — Oracle Move-Loss Analysis

- Engine: **Heracles 3.2** (`/tmp/opencode/heracles-v32/heracles/engine/heracles_uci`)
- Heracles budget: **100,000 nodes/move** (≈ 40/2 Mac Plus average: ~580 NPS × ~173 s/move ≈ 100k nodes)
- Oracles: **Stockfish 19** (depth 14, MultiPV=2 root + WDL), **Patricia 5.1** (depth 14)
- Sample: **1440 positions** (120 per dataset category + 120 6-ply openings), seed 20261216
- Loss: `max(0, oracle_best_cp - oracle_after_H_move_cp)` from side-to-move POV, capped at 1000 cp; exact oracle best move = 0. Lower is better. 95% CIs are 400-resample bootstraps.

## Overall

| Oracle | Mean CPL (95% CI) | Median | p90 | ≥100cp blunder | ≥300cp blunder | Best-move match |
|---|---:|---:|---:|---:|---:|---:|
| Stockfish | 32.2 (26.1–39.1) | 0.0 | 73.2 | 7.2% | 1.9% | 47.1% |
| Patricia | 15.2 (11.3–19.5) | 0.0 | — | 1.7% | — | 52.1% |

- Stockfish WDL expected-score loss: **1.350 percentage points/move**.

## By Position Category (dataset labels)

| Category | n | SF mean CPL (95% CI) | SF median | SF ≥100cp | SF match | Pat mean CPL | Pat ≥100cp |
|---|---:|---:|---:|---:|---:|---:|---:|
| mg_normal | 120 | 13.7 (9.1–18.0) | 0.0 | 4.2% | 58.3% | 5.5 | 0.0% |
| king_center | 120 | 18.1 (12.1–27.5) | 0.0 | 5.8% | 51.7% | 11.3 | 0.0% |
| opp_castle | 120 | 31.5 (19.9–43.7) | 0.0 | 12.5% | 50.8% | 14.7 | 2.5% |
| imbalance | 120 | 27.9 (20.3–36.3) | 0.0 | 6.7% | 50.0% | 6.8 | 0.0% |
| adv_passer | 120 | 41.0 (24.2–65.3) | 0.0 | 10.8% | 50.8% | 25.7 | 5.0% |
| pawn_end | 120 | 46.4 (22.4–78.4) | 0.0 | 10.8% | 44.2% | 22.1 | 2.5% |
| minor_end | 120 | 11.9 (7.2–18.0) | 0.0 | 2.5% | 45.0% | 5.2 | 0.8% |
| rook_end | 120 | 22.5 (10.1–41.4) | 0.0 | 4.2% | 40.0% | 14.3 | 1.7% |
| queen_end | 120 | 78.4 (38.8–122.7) | 0.0 | 12.5% | 44.2% | 32.3 | 3.3% |
| big_material | 119 | 28.8 (17.4–41.0) | 2.0 | 3.4% | 37.8% | 9.3 | 0.8% |
| other_end | 120 | 55.6 (27.6–89.5) | 0.0 | 10.8% | 43.3% | 28.5 | 3.3% |
| opening_6ply | 120 | 10.9 (6.5–16.5) | 0.0 | 1.7% | 49.2% | 6.8 | 0.0% |

## Derived Position Tags (overlapping)

| Tag | n | SF mean CPL (95% CI) | SF median | SF ≥100cp | SF ≥300cp | SF match | Pat mean CPL |
|---|---:|---:|---:|---:|---:|---:|---:|
| oracle_sharp:only_move_gap>=100 | 224 | 74.4 (48.2–104.3) | 0.0 | 17.9% | 7.1% | 74.6% | 25.3 |
| eval:stm_behind(<=-100) | 434 | 68.9 (51.7–87.5) | 0.0 | 12.9% | 5.1% | 40.6% | 34.4 |
| oracle_best:king_move | 295 | 58.2 (39.8–80.5) | 0.0 | 10.5% | 5.4% | 41.4% | 30.1 |
| material:stm_down | 538 | 56.0 (42.2–72.9) | 0.0 | 10.6% | 4.1% | 47.6% | 27.8 |
| phase:endgame | 615 | 42.3 (29.7–56.4) | 0.0 | 8.0% | 3.4% | 43.6% | 20.2 |
| oracle_sharp:medium_25-99 | 382 | 42.1 (31.7–53.1) | 0.0 | 10.7% | 1.6% | 50.8% | 13.6 |
| tactics:quiet_no_captures | 708 | 37.5 (27.4–48.2) | 0.0 | 6.8% | 3.1% | 44.6% | 16.9 |
| king:stm_king_center | 714 | 31.6 (23.9–40.5) | 0.0 | 5.7% | 2.4% | 45.8% | 12.9 |
| phase:middlegame | 368 | 31.5 (23.1–42.5) | 0.0 | 7.6% | 1.4% | 46.7% | 13.5 |
| pawn:stm_has_passed | 412 | 31.2 (21.9–41.1) | 0.0 | 6.3% | 2.2% | 48.8% | 15.0 |
| oracle_best:piece_move | 584 | 30.4 (23.8–39.5) | 0.0 | 7.5% | 1.2% | 42.0% | 13.7 |
| oracle_best:capture | 68 | 28.6 (8.4–59.8) | 0.0 | 4.4% | 1.5% | 63.2% | 21.7 |
| tactics:any_capture | 731 | 27.1 (22.6–33.3) | 0.0 | 7.5% | 0.7% | 49.5% | 13.6 |
| tactics:any_checking_move | 669 | 24.9 (17.7–31.7) | 0.0 | 6.1% | 1.2% | 48.4% | 10.7 |
| tactics:winning_capture | 31 | 23.8 (8.4–43.3) | 0.0 | 9.7% | 0.0% | 48.4% | 9.5 |
| tactics:forced_or_tactic | 32 | 23.0 (8.5–44.0) | 0.0 | 9.4% | 0.0% | 50.0% | 9.2 |
| oracle_best:pawn_push | 328 | 20.4 (16.2–25.6) | 0.0 | 5.8% | 0.6% | 51.2% | 8.1 |
| eval:stm_ahead(>=100) | 534 | 19.6 (15.7–24.2) | 0.0 | 6.6% | 0.6% | 52.6% | 6.1 |
| phase:early_full_material | 456 | 19.1 (15.4–23.2) | 0.0 | 5.7% | 0.2% | 52.2% | 9.9 |
| material:stm_up | 453 | 19.1 (15.0–23.3) | 0.0 | 6.4% | 0.4% | 45.3% | 5.7 |
| oracle_best:check | 138 | 18.1 (5.9–35.5) | 0.0 | 3.6% | 0.7% | 58.7% | 5.2 |
| material:equal | 448 | 16.9 (12.9–21.7) | 0.0 | 3.8% | 0.7% | 48.4% | 9.7 |
| oracle_sharp:wide_gap<25 | 833 | 16.3 (12.5–21.4) | 0.0 | 2.6% | 0.6% | 38.1% | 13.2 |
| eval:balanced(-99..99) | 471 | 12.7 (9.2–16.1) | 0.0 | 2.5% | 0.4% | 46.9% | 7.8 |

## Heracles Move-Choice Style

| Move class chosen by Heracles | Count | Share | Stockfish best move same class |
|---|---:|---:|---:|
| capture | 66 | 4.6% | 68.2% |
| capture_check | 10 | 0.7% | 60.0% |
| check | 128 | 8.9% | 74.2% |
| pawn_push | 316 | 22.0% | 61.7% |
| piece_move | 571 | 39.7% | 73.2% |
| king_move | 324 | 22.5% | 70.4% |
| castle | 24 | 1.7% | 54.2% |
| promotion | 0 | 0.0% | 0.0% |

## Oracle Agreement

- SF best move == Patricia best move: **52.4%**
- Pearson r(SF CPL, Patricia CPL): **0.410**
- Mean CPL SF 32.2 vs Patricia 15.2

