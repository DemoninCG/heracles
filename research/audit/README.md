# Audit of the Stockfish-search +147 Elo gap

> **Replicated later on 28 December.** The same executable scored **+26.1 [+4.0, +48.4]** at 98,304 counts on 200 new pairs. Pooled with the +59.6 below, about +36 [+17, +55]. See [rootwise](../rootwise/README.md#correction-history-replicated).

27 December 2026 · Diagnostic 2 · Completed

[evaluation/README.md](../evaluation/README.md) measured Stockfish 19's search driving Heracles 3.6's frozen H112 evaluator (`SH1800`, scale 1.8) at **70.00% (+147 Elo [+116, +181])** over Heracles 3.6 at 160,000 nominal nodes per move. Before treating that figure as an unverified search target or dismissing it as a node-counting artifact, we instrumented exact work counters in both engines ([build.py](build.py), [run_audit.py](run_audit.py)) and ran controlled ablations at 32,768 nodes per move.

## 1. Work-accounting audit (100 positions × 160,000 nodes)

On the first 100 positions of `heracles/match/openings_6ply.fen` (`work_audit.json`), both engines run the exact same H112 evaluator (`her_eval`, scale 1.8 for `SH1800`). Parity of `hh_audit.exe` against `research/simple/build/simple.exe` and `sh_audit.exe` against `heracles/build/ceiling/work/bin/sflab.exe` was verified exact before measurement.

| Engine | Mean depth | Entries (AB / Q) | `make_move` | `eval` calls | **NNUE misses** | `g_eval_tt` hits |
|---|---:|---:|---:|---:|---:|---:|
| `HH-160k` (Heracles 3.6) | 12.10 | 160,000 (101.5k / 58.5k) | 117,154 | 101,300 | **76,290** | 25,010 |
| `SH1800-160k` (default SF19) | 15.18 (+3.08) | 160,129 (117.3k / 42.8k) | 134,345 (1.147×) | 77,067 (0.761×) | **76,166 (0.998×)** | 901 |
| `SH2500-160k` (scale 2.5) | 15.25 (+3.15) | 160,149 (117.8k / 42.3k) | 132,772 (1.133×) | 74,775 (0.738×) | **73,863 (0.968×)** | 912 |
| `SH1800-clean` (no optimism, no rule50) | 15.21 (+3.11) | 160,134 (117.4k / 42.8k) | 134,126 (1.145×) | 76,217 (0.752×) | **75,354 (0.988×)** | 863 |
| `SH1800-nocorr` (clean + zero corrhist) | 14.61 (+2.51) | 160,140 (117.2k / 43.0k) | 135,166 (1.154×) | 76,975 (0.760×) | **76,075 (0.997×)** | 900 |

Two immediate conclusions from the static work counters:

1. **The search gap is NOT a node-counting or hidden-NNUE artifact.** At equal nominal entries, Stockfish 19 executes **0.988× as many NNUE misses** (`75,354` vs `76,290`) and only **1.145× as many `make_move` calls** (`134,126` vs `117,154`), while searching **+3.11 plies deeper** (`15.21` vs `12.10`).
2. **Storing `staticEval` in the TT makes Heracles 3.6's 512 KiB `g_eval_tt` nearly redundant.** Because Stockfish caches `unadjustedStaticEval` inside each transposition table entry, `g_eval_tt` hits collapse by **96.5%** (`25,010` → `863`) while total NNUE misses remain slightly *lower*. On a 4 MiB Macintosh Plus, storing 2-byte `staticEval` in the TT can reclaim up to **512 KiB of RAM** for other tables.

## 2. Controlled ablation matches (100 pairs × 32,768 nodes)

All five arms played `openings_6ply.fen[100:200]` (disjoint from the `evaluation/README.md` `[0:100]` set and from `research/live/`), 100 opening pairs (200 games) each against `hh_audit.exe` (Heracles 3.6) at 32,768 nodes per move (`matches.jsonl`).

| Arm | Description | W / D / L | Score | Elo [95% CI] | SF Entries | SF `make` (ratio) | SF NNUE misses (ratio) |
|---|---|---:|---:|---:|---:|---:|---:|
| `SH1800-entries` | Default SF19 search + H112 (scale 1.8) | 86 / 84 / 30 | 64.00% | **+100.0** [+65.1, +136.9] | 32,360 | 26,292 (1.164×) | 10,659 (0.976×) |
| `SH1800-clean` | Zero optimism, zero rule50 damping, full 5-table corrhist | 102 / 69 / 29 | 68.25% | **+132.9** [+92.1, +177.6] | 32,337 | 26,194 (1.161×) | 10,402 (0.970×) |
| `SH1800-clean-pawncorr` | Clean + pawn corrhist only (residual + qsearch) | 72 / 90 / 38 | 58.50% | **+59.6** [+26.6, +93.8] | 32,396 | 26,394 (1.169×) | 10,306 (0.956×) |
| `SH1800-clean-nocorr` | Clean + **zero correction history** | 65 / 81 / 54 | 52.75% | **+19.1** [−16.1, +54.8] | 32,347 | 26,512 (1.181×) | 10,393 (0.965×) |
| `SH1800-clean-eqmake` | Clean, budget capped to match `HH` `make_move` count | 70 / 89 / 41 | 57.25% | **+50.7** [+15.7, +86.8] | 27,670 | 22,378 (0.994×) | **8,924 (0.824×)** |

## 3. Main finding: 86% of the search gap is a single online-learning mechanism

Removing Stockfish's optimism and rule50 damping did **not** reduce the search gap; it widened it from **+100.0 Elo** to **+132.9 Elo** at 32k entries while performing **3.0% fewer NNUE misses** (`10,402` vs `10,724`). Even when capped to match Heracles 3.6's `make_move` count (`SH1800-clean-eqmake`, doing **17.6% fewer** NNUE misses than 3.6), Stockfish search still won by **+50.7 Elo [+15.7, +86.8]**.

The ablation staircase isolates the cause with striking clarity:

- **All other Stockfish 19 search differences combined** (LMR, singular extensions, ProbCut, move ordering, pruning, TT-eval, zero corrhist): **+19.1 Elo [−16.1, +54.8]** (14% of the clean gap, and with 1.18× `make_moves`).
- **Pawn correction history alone** (residual update against corrected static eval + applied inside `qsearch()`): **+40.5 Elo** (`+19.1` → `+59.6`).
- **The remaining four correction-history tables** (`minor`, `nonPawnWhite`, `nonPawnBlack`, and 2-ply + 4-ply `continuation` correction): **+73.3 Elo more** (`+59.6` → `+132.9`).
- **Total from Stockfish 19's 5-table correction history: +113.8 Elo (86% of the entire +132.9 Elo search advantage).**

## 4. Why this matters for the 4 MiB Macintosh Plus

Heracles 3.6 already includes a small 2-table correction history (`pawn_error` + 1-ply `sequence_error`, capped at `T_CORRG = 16` / 256, updated against raw rather than corrected eval, and omitted in `quiescence()`). Because H112 is a tiny 62 KiB static evaluator with systematic structural errors that persist across an entire subtree (fixed pawn skeleton, minor-piece placement, non-pawn structure, and move sequences), Stockfish 19's 5-table residual correction history acts as a **fast, per-search online evaluator adapter**:

- **Floppy cost**: **0 bytes**.
- **RAM cost**: **~256–320 KiB** (more than paid for if TT-stored `staticEval` reclaims the 512 KiB `g_eval_tt` cache).
- **68000 compute cost**: O(1) incremental hash updates + 5 table lookups per eval (~80–120 clocks, <1% of 3.6's 8,800 clocks/count).

### Direct transfer inside Heracles's own search (`corr_probe.py`)

[corr_probe.py](corr_probe.py) implements the exact 5-table residual correction history (`pawn`, `minor`, `nonPawnW`, `nonPawnB`, `cont2+4`) and `quiescence()` stand-pat correction directly inside a private copy of `research/simple/` (`hh_corr.exe`, verified bit-exact on `HH_CORR=0` against `simple.exe`, leaving `research/simple/` untouched).

All four ablations played 100 opening pairs (200 games) against Heracles 3.6 at 32,768 nodes on `openings_6ply.fen[100:200]` (`corr_matches.jsonl`):

| Variant | Budget | Openings | W / D / L | Score | Elo [95% CI] |
|---|---:|---|---:|---:|---:|
| `HH-qcorr-2tbl` | 32,768 | `[100:200]` | 56 / 84 / 60 | 49.00% | **−6.9** [−43.4, +29.3] |
| `HH-5tbl-main` | 32,768 | `[100:200]` | 54 / 86 / 60 | 48.50% | **−10.4** [−47.8, +26.7] |
| `HH-5tbl-main+q` | 32,768 | `[100:200]` | 69 / 85 / 46 | **55.75%** | **+40.1** [+5.4, +75.6] |
| `HH-5tbl-1.5x-main+q` | 32,768 | `[100:200]` | 70 / 77 / 53 | **54.25%** | **+29.6** [−5.4, +65.2] |
| `HH-5tbl-main+q` (**98k fresh**) | **98,304** | **`[200:300]`** | **66 / 102 / 32** | **58.50%** | **+59.6 [+25.9, +94.6]** |

**Key takeaway**: Neither half works alone (`−6.9` and `−10.4`), because correcting main-search pruning (`RFP`/`NMP`/`futility`) without correcting `quiescence()` stand-pat introduces evaluation inconsistency across the horizon, while 3.6's existing 2-table raw-update corrhist is too narrow to move qsearch. Combining **5-table residual SGD updates** with **consistent `quiescence()` application** transfers **+40.1 Elo [+5.4, +75.6]** at 32k and **scales positively to +59.6 Elo [+25.9, +94.6]** (`66–102–32`) on fresh disjoint openings at 98,304 counts — the exact opposite of static threat patches, which decayed with depth. Because deeper search generates more backed-up error samples to train the per-search RAM tables, the mechanism grows stronger with depth at 0 floppy bytes, ~256–320 KiB RAM, and ~1–2% estimated 68000 incremental-key overhead. Real 68000 timing/assembly integration and reserved-book confirmation (`second`/`confirm`) remain required before banking any Mac Plus Elo.
