# Heracles 3.3

> **FIDE figures here are on the scale used until 30 December 2026.** Current ones: 3.3 is about 2363 today and 2493 on the 1990s scale, 3.6 about 2630 and 2707. See [`rating/README.md`](../../../../rating/README.md).

Plan, decisions and amendments: [plan.md](plan.md).

## What 3.3 is

**3.3 = X01 + the K90T8 readout head + ALPHARED1**, built with
`-DHERACLES_V33`. Source:
* branch `method/m1`, worktree `/home/corban/heracles-method`;
* the release identity is in `heracles/engine/version.h`;
* the head is in `heracles/engine/nnue_data_v33.h`, written by
  [make_v33_data.py](make_v33_data.py).

**Identity:**
* Mac application resource fork
  `4e92d4e7c2df1d66cca13b0f806a1f250de73ceb2278050fff08235c8f11ef9d`;
* disk `build/tune/v3.3/mac.dsk`, sha256 `1177d087…`;
* the banner reads "HERACLES 3.3" and UCI `id name Heracles 3.3`.

**Measured value:**

| Change | F1 at 98,304 counts (mirror factorial) | 68000 cost per node |
|---|---|---:|
| K90T8 | **+22.6 ± 2.9** Elo | 0 |
| ALPHARED1 | +6.4 ± 2.9 (F1), +10.3 ± 2.8 (F2) | about 0 (within ±1%) |

## Checks (all passed)

* **Host gate** ([gate_lite.json](gate_lite.json)). Over 200 searches, every
  info line and move matches the switchboard binary used in confirmation C,
  configured with SW_ALPHARED1 and the K90T8 head.
* **Guest = host** ([variants/verify-lite.json](variants/verify-lite.json)).
  All 299 exact32 fixed-work searches match on Max Plus: move, score, depth
  and node count. The TT is 2 MB; disk space and memory are unchanged from
  X01.
* **Release build.** `-DHERACLES_V33` alone is byte-identical to the
  verified build: the same application fork and the same host program.
* **Untouched builds.** Builds without the flag stay byte-identical to
  `tune/x01`, and the default Mac build reproduces X01's application fork
  `d756cb41…`.

## Why not the whole confirmed package

Confirmation C found +58.8 Elo at equal nodes for K90T8, ALPHARED1, CORR,
CONTH and SE. Ported exactly to the 68000, the full package passes the same
gates ([gate_v33.json](gate_v33.json), [verify_v33.json](verify_v33.json),
[check_pkey.json](check_pkey.json)). It is, however, **24.3% slower per
node** than X01.

The cost per feature comes from builds with one feature each, all exact
([variants/](variants/)):

| Build | Extra 68000 time per node |
|---|---:|
| Switch scaffolding alone | +1.7% |
| ALPHARED1 | +1.2% (the scaffolding) |
| CORR, correction history | **+11.2%** |
| CONTH, continuation history | **+10.3%** |
| SE, singular extensions | +5.2% |
| All | +24.3% |

* **Already fixed in the port, with identical values:**
  * an incremental per-ply pawn key, checked against a full rescan on every
    read in 40 games;
  * continuation keys hoisted out of the scoring and update loops;
  * the edge accelerator kept: 3.3's tables had crowded it out until the
    interface reserve went from 256 KB to 128 KB. Measured with `-DMEMDIAG`,
    3.3 has 167 KB free afterwards and the interface uses 3 KB.
* **What remains.** The rest is hard 68000 work:
  * continuation history replaces the hand-written quiet scorer with C and
    adds multiply-based gravity updates;
  * correction history adds a lookup and update at every evaluated node.
* **The trade-off.** At F1's exchange rate (141 Elo per doubling at 98k),
  the three costly features give back about 46 of their equal-node Elo.
* **The decision.** The user chose the zero-cost part as 3.3 and moved CORR,
  CONTH and SE to the 3.4 work: hand-optimized 68000 code, then real-time
  confirmation.

## Real-time testing

[rt_match.py](rt_match.py) plays Mac against Mac on Max Plus at cyclic 40/2,
using trials/pairs.py's clock. With 12 threads (P12), a 40/2 game takes about
37 s of one thread, roughly 20 games per minute. A sequential stop
(pentanomial SPRT on the complete prefix of lines) keeps matches short.

The R1 selection was stopped by the user's decision after 80 lite-vs-X01
pairs. Those pairs were not scored.

## Anchor rating (G1): Heracles 3.3 = 2457 FIDE (95% interval 2432–2490)

**Run:** `match/rr_heracles.py adaptive`, Heracles 3.3 (disk `1177d087…`)
against chessmaster's 20 dedicated-computer anchors at authentic 40/2,
20 Dec 2026 00:05–02:06 NZDT. 300 scored games, 12 workers on P12. Both
guards paused at 80 °C; the peak was 77.0 °C with no pauses during play.
Records: `heracles/match/rr_runs_v33/`.

**Headline (the games alone, flat prior, anchor uncertainty carried):**

| Fit | Games used | Median | Mean ± sd | 95% interval |
|---|---:|---:|---:|---:|
| Played games only | 300 | 2455 | 2466 ± 32 | 2423–2536 |
| **With adjudicated stops (headline)** | **361** (300 played + 61 adjudicated) | **2457** | **2459 ± 15** | **2432–2490** |
| With adjudicated stops, anchors fixed at means | 361 | 2482 | 2483 ± 13 | 2456–2508 |

* **Shared-scale uncertainty:** sd 27 Elo for this opponent mix (not in the
  intervals above). Total sd with it: 31 Elo; 95% half-width about 61.
* **Prior check:** the (2400 ± 180) prior moves the median by 0 Elo.
* **Bounds over unresolved games:**
  * 14 unclear stops counted as Heracles wins give 2462; counted as losses
    give 2434.
  * Including the 6 ply-cap games (no position to adjudicate), 20 games as
    wins give 2465 and as losses give 2426.

**The stopped games.** 81 of 381 games stopped without a result:
* **75 had a stop position**, of which 61 were adjudicated by chessmaster's
  standard post-hoc adjudicator (`rr_adjudicate.py`, Stockfish 19 depth 20
  and Syzygy ≤ 5): **55 Heracles wins and 6 losses**, plus 14 unclear.
  * 51 harness stops (promotion-spawn errors on the anchor's board after a
    Heracles promotion): 50 Heracles wins, 1 unclear.
  * 23 machine stops (mostly emulator errors): 5 wins, 5 losses, 13 unclear.
  * 1 promotion stop (Montreux promoted): Heracles loss.
* **After adjudication**, Heracles scores 89.5/109 = 82.1% against the
  Portorose, against 71.6% in its completed games.
* **The 14 unclear stops** are excluded from the headline; the bounds above
  cover them.
* **The 6 ply-cap games** are not adjudicable.

**Opponents (with adjudications, from 3.3's side):**

| Anchor (FIDE) | Games | Score | Share |
|---|---:|---:|---:|
| Mephisto Montreux (2350) | 159 | 132.0 (83.0%) | 44% |
| Mephisto Portorose (2302) | 109 | 89.5 (82.1%) | 30% |
| Saitek RISC 2500 (2242) | 43 | 35.0 (81.4%) | 12% |
| All other anchors (≤ 2126) | 50 | 48.0 (96.0%) | 14% |

**Goodness of fit.**
* Sum z² = 19.3 over 12 anchors (p ≈ 0.08; chessmaster's variants range
  from 6 to 46). The largest residuals are the Montreux (+2.96) and Alm32
  (−2.27) at the anchors' nominal ratings.
* The anchors' own fitted ratings have posterior sd 35–50 Elo (from the
  278-game pool), which the fit carries through; those residuals are well
  inside one anchor sd.
* The Montreux's 3.3 result (83%) is also well above its result against 3.1
  and 3.2 (79% and 50%), and the Portorose's moved up with adjudication.

**What this sets up.** 3.3 is the anchor for the kappa chain: a later
engine's FIDE difference from 3.3 is its Max Plus 40/2 self-play difference
from the 3.3 disk divided by kappa 2.37. For comparison, the earlier
releases were rated from 48 games: 3.2 at 2356 [2270–2455], 3.1 at 2402
[2303–2514], 3.0 at 2334. Those intervals are several times wider than 3.3's.
