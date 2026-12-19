## Mate / Practical-Score Context

- Positions where SF root eval is a forced mate for side-to-move: **54** (3.8%); side-to-move is already being mated: **35** (2.4%).
- Heracles moves that deliver mate: **61**; moves that allow mate: **49** (of which **14** were from a SF root that was not yet a forced mate, i.e. avoidable defensive collapses; 35 were already in a forced-mate loss).
- Mean Stockfish WDL expected-score loss: **1.350 pp/move**.

## Evaluation Calibration (non-mate positions, Heracles score vs Stockfish best eval)

Both scores are side-to-move POV centipawns; forced-mate scores are excluded. Positive bias = Heracles is more optimistic than Stockfish.

| Group | n | Mean H score | Mean SF best | Mean bias (H-SF) | MAE | Median abs err | Pearson r |
|---|---:|---:|---:|---:|---:|---:|---:|
| ALL | 1324 | 17.7 | 30.1 | -12.4 | 143.2 | 103.5 | 0.926 |
| adv_passer | 115 | 67.9 | 94.5 | -26.5 | 139.7 | 116.0 | 0.934 |
| big_material | 113 | -121.6 | -158.6 | +37.0 | 231.9 | 234.0 | 0.967 |
| imbalance | 120 | 60.3 | 108.5 | -48.2 | 214.0 | 234.0 | 0.970 |
| king_center | 120 | 58.1 | 102.0 | -44.0 | 80.0 | 51.0 | 0.949 |
| mg_normal | 119 | 39.1 | 72.4 | -33.3 | 84.1 | 43.0 | 0.923 |
| minor_end | 117 | 12.2 | 16.5 | -4.3 | 146.6 | 92.0 | 0.932 |
| opening_6ply | 120 | 38.6 | 34.4 | +4.2 | 24.1 | 18.0 | 0.817 |
| opp_castle | 119 | 92.3 | 124.4 | -32.1 | 121.2 | 93.0 | 0.875 |
| other_end | 98 | -120.3 | -136.4 | +16.1 | 164.1 | 175.5 | 0.944 |
| pawn_end | 113 | 120.5 | 135.4 | -14.9 | 191.8 | 130.0 | 0.949 |
| queen_end | 51 | -220.3 | -202.4 | -17.9 | 330.0 | 251.0 | 0.924 |
| rook_end | 119 | 24.5 | 4.6 | +19.9 | 109.4 | 73.0 | 0.943 |

## WDL Practical Loss by Category (Stockfish expected score)

| Category | SF mean CPL | SF WDL loss pp | SF match-best |
|---|---:|---:|---:|
| adv_passer | 41.0 | 3.759 | 50.8% |
| big_material | 28.8 | 0.434 | 37.8% |
| imbalance | 27.9 | 2.099 | 50.0% |
| king_center | 18.1 | 2.268 | 51.7% |
| mg_normal | 13.7 | 2.571 | 58.3% |
| minor_end | 11.9 | 0.125 | 45.0% |
| opening_6ply | 10.9 | 1.548 | 49.2% |
| opp_castle | 31.5 | 2.628 | 50.8% |
| other_end | 55.6 | 0.380 | 43.3% |
| pawn_end | 46.4 | 0.001 | 44.2% |
| queen_end | 78.4 | 0.019 | 44.2% |
| rook_end | 22.5 | 0.365 | 40.0% |

## Heracles Move-Class Error Profile

| Heracles move class | n | H share | SF best same class share | SF mean CPL | SF ≥100cp | SF match-best |
|---|---:|---:|---:|---:|---:|---:|
| capture | 66 | 4.6% | 4.7% | 10.5 | 3.0% | 65.2% |
| capture_check | 10 | 0.7% | 0.6% | 34.4 | 20.0% | 60.0% |
| check | 128 | 8.9% | 9.6% | 12.7 | 3.1% | 63.3% |
| pawn_push | 316 | 22.0% | 22.8% | 20.7 | 5.1% | 53.2% |
| piece_move | 571 | 39.7% | 40.6% | 26.8 | 6.8% | 42.9% |
| king_move | 324 | 22.5% | 20.5% | 66.9 | 12.3% | 37.7% |
| castle | 24 | 1.7% | 1.3% | 8.3 | 0.0% | 54.2% |

## Worst Heracles Moves by Stockfish Loss

| # | Category | SF loss | Pat loss | H move | SF best | H eval | SF eval | FEN |
|---:|---|---:|---:|---|---|---:|---:|---|
| 1 | adv_passer | 1000 | 1000 | b1e1 | d4b2 | -449 | -660 | `2r3k1/3n4/3Pp3/4Pp1p/3Qp1p1/4Pq2/3B4/1R4K1 w - - 0 1` |
| 2 | other_end | 1000 | 98 | f6g6 | g7e7 | -1002 | -1362 | `2Q5/p5r1/1p3k2/1P4p1/3KP2p/7P/3R4/8 b - - 0 1` |
| 3 | other_end | 1000 | 1000 | d7c7 | c6d4 | -1620 | -1813 | `8/3k4/2n5/6P1/R2P2K1/5Q2/8/8 b - - 0 1` |
| 4 | other_end | 1000 | 0 | c4d3 | f7c7 | -1140 | -1449 | `8/5R2/2k5/8/2K5/8/8/qr6 w - - 0 1` |
| 5 | other_end | 1000 | 1000 | f6f5 | h7h6 | -1060 | -890 | `8/7k/5p2/6p1/2p5/3p2RP/6Q1/7K b - - 0 1` |
| 6 | pawn_end | 1000 | 16 | g7h7 | g7g8 | -10000 | -1366 | `8/4K1k1/7p/7P/8/8/5P2/8 b - - 0 1` |
| 7 | pawn_end | 1000 | 1000 | a8a7 | a8b7 | -1855 | -1491 | `k7/8/8/PPK5/8/2P5/8/8 b - - 0 1` |
| 8 | queen_end | 1000 | 55 | h8g8 | h8h7 | -10000 | -1579 | `7k/6p1/3Q3p/P4p2/2P4P/8/1P1K4/8 b - - 0 1` |
| 9 | queen_end | 1000 | 0 | d2c3 | d2d3 | -1823 | -1360 | `8/5Q2/8/5P2/6P1/7K/3k4/8 b - - 0 1` |
| 10 | queen_end | 1000 | 13 | e2d3 | e2d2 | -1637 | -1089 | `8/5p2/5q2/p6k/P2p4/8/4K3/8 w - - 0 1` |
| 11 | queen_end | 1000 | 0 | c3c2 | c3b2 | -10000 | -663 | `8/8/4Q3/3K4/8/2k5/8/8 b - - 0 1` |
| 12 | queen_end | 1000 | 0 | b5c6 | b5b6 | -10000 | -1247 | `8/8/8/1K6/3k4/8/8/3q4 w - - 0 1` |
| 13 | queen_end | 1000 | 28 | c5b4 | c5d6 | -1130 | -991 | `8/8/8/2k5/7K/8/Q7/8 b - - 0 1` |
| 14 | rook_end | 1000 | 1000 | h6h7 | d1d7 | -476 | -742 | `4R3/8/2p2p1k/p7/P7/7P/6RK/3r4 b - - 0 1` |
| 15 | queen_end | 850 | 1 | e4d3 | e4e3 | -1615 | -940 | `8/8/3K4/p7/P3k3/1P6/8/Q7 b - - 0 1` |

## Supplementary Forcing Positions

| Type | n | SF mean CPL (95% CI) | SF median | SF ≥100cp | SF ≥300cp | SF match | Pat mean CPL |
|---|---:|---:|---:|---:|---:|---:|---:|
| supp:in_check | 120 | 28.9 (9.3–50.6) | 0.0 | 7.5% | 3.3% | 63.3% | 4.4 |
| supp:winning_capture | 120 | 38.2 (16.3–63.9) | 0.0 | 11.7% | 3.3% | 73.3% | 34.4 |

### Worst Supplementary Moves

| # | Type | SF loss | Pat loss | H move | SF best | FEN |
|---:|---|---:|---:|---|---|---|
| 1 | supp:winning_capture | 1000 | 0 | e8e6 | c7g3 | `1r2R3/2Qn4/p5kp/8/8/1P3P2/PKP5/8 w - - 1 56` |
| 2 | supp:in_check | 995 | 0 | f7g6 | f7g8 | `2q5/2P1Qkp1/3B4/3P3p/8/4P2P/6P1/7K b - - 2 53` |
| 3 | supp:in_check | 810 | 223 | e3f2 | e3e2 | `5Q2/3p1ppk/4p2p/3bP3/3R1P2/1r1RK3/6PP/2q5 w - - 10 40` |
| 4 | supp:winning_capture | 635 | 1000 | e4f3 | g8d8 | `2b3r1/Rppk1pbp/8/2Q5/1P1Pp1P1/1P3N1P/1q2BK2/2R5 b - - 3 24` |
| 5 | supp:winning_capture | 629 | 236 | c4b5 | f3e4 | `r3r1k1/p4ppp/1q6/8/2B1bN2/1PR1nP2/PQ4PP/4K2R w K - 0 24` |
| 6 | supp:winning_capture | 421 | 61 | d2a5 | f7f6 | `2R5/3p1Q1p/1p1P3k/r5p1/p1p4P/b5q1/3B2P1/3R3K w - - 11 50` |
| 7 | supp:in_check | 414 | 0 | g5h4 | g5g4 | `4R3/p1p2Q2/4n1p1/6k1/7P/P7/1PP1r3/K7 b - - 0 35` |
| 8 | supp:in_check | 319 | 6 | d3e3 | d3e4 | `8/5p2/8/4P3/2p5/1k1K4/8/8 w - - 0 65` |
| 9 | supp:winning_capture | 246 | 54 | b8c6 | c7b6 | `1nb1k2r/2qp1ppp/8/4P3/4n3/7P/P2Q1PP1/2R1KBNR b Kk - 1 16` |
| 10 | supp:winning_capture | 246 | 0 | e5d3 | d6c7 | `8/pB4q1/1p1k4/4n1NQ/5P2/2P3PP/r7/4R1K1 b - - 0 41` |
| 11 | supp:winning_capture | 215 | 201 | c4a4 | g5f5 | `6k1/P4pp1/3Q3p/1N4q1/2r1b3/4P2P/5PPR/3K4 b - - 0 33` |
| 12 | supp:winning_capture | 176 | 88 | e1f2 | d3c4 | `5rk1/1p3pp1/5q2/PN1p2bR/2r5/1N1B3P/6P1/4Q1K1 w - - 6 34` |

